"""Production skeleton for the public search API: tenants, keys, rate limits, cache, metrics, reload.

Nothing here opens a network port by itself; server.py stays loopback-only.
A tenant is one shop: its own database (catalogue separation), its own
publishable search key, allowed origins, rate limit and brand. There is no
admin API on this server; imports run as separate local commands.

tenants.json (kept outside Git, it names local paths):
{"tenants": [{"id": "demo", "key_sha256": "<sha256 hex of the key>", "db": "data/discovery-next/x.sqlite3",
              "origins": ["https://shop.example"], "rate_per_minute": 120, "burst": 30, "brand": "brand.json"}]}
"""
import hashlib
import hmac
import json
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

TENANT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
MAX_QUERY = 300
LATENCY_BUCKETS_MS = (5, 10, 25, 50, 100, 250, 500, 1000, 2500)


def key_hash(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class Tenant:
    """One shop. The service is swapped atomically when its database file changes."""

    def __init__(self, config, base, loader):
        self.id = config["id"]
        if not TENANT_ID.fullmatch(self.id):
            raise ValueError("invalid tenant id")
        digest = config.get("key_sha256", "")
        if digest and not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("key_sha256 must be 64 hex characters")
        self.key_sha256 = digest
        self.db = (base / config["db"]).resolve()
        self.origins = tuple(config.get("origins", ()))
        for origin in self.origins:
            if not re.fullmatch(r"https?://[a-z0-9.-]+(?::\d{1,5})?", origin):
                raise ValueError("invalid origin " + origin)
        self.rate = float(config.get("rate_per_minute", 120)) / 60.0
        self.burst = int(config.get("burst", 30))
        self.brand = config.get("brand")
        self.loader = loader
        self.lock = threading.Lock()
        self.generation = 0
        self.loaded_mtime = None
        self.checked = 0.0
        self.service = None
        self.reload(force=True)

    def accepts(self, key):
        if not self.key_sha256:
            return True  # A local tenant without a key (loopback development only).
        return bool(key) and hmac.compare_digest(key_hash(key), self.key_sha256)

    def reload(self, force=False, every=2.0):
        """Reload when the database file changed; the old service serves until the new one is ready."""
        now = time.monotonic()
        if not force and now - self.checked < every:
            return False
        self.checked = now
        try:
            mtime = self.db.stat().st_mtime_ns
        except OSError:
            if force:
                raise
            return False  # Keep serving the last good index if the file is being replaced.
        if not force and mtime == self.loaded_mtime:
            return False
        if not self.lock.acquire(blocking=force):
            return False  # Another thread is already loading.
        if force:
            self._load(mtime)
        else:
            # Load in the background; requests keep using the current service meanwhile.
            threading.Thread(target=self._load, args=(mtime,), daemon=True).start()
        return True

    def _load(self, mtime):
        try:
            service = self.loader(self.db)
            self.service, self.loaded_mtime = service, mtime
            self.generation += 1
        except Exception:
            self.loaded_mtime = mtime if self.service is None else self.loaded_mtime
            if self.service is None:
                raise
        finally:
            self.lock.release()


def load_tenants(path, loader):
    path = Path(path)
    config = json.loads(path.read_text(encoding="utf-8"))
    tenants = {}
    for entry in config.get("tenants", ()):
        tenant = Tenant(entry, path.parent, loader)
        if tenant.id in tenants:
            raise ValueError("duplicate tenant " + tenant.id)
        tenants[tenant.id] = tenant
    if not tenants:
        raise ValueError("no tenant configured")
    return tenants


class RateLimiter:
    """Token bucket per (tenant, client). Memory is bounded."""

    def __init__(self, max_clients=10000):
        self.buckets = OrderedDict()
        self.lock = threading.Lock()
        self.max = max_clients

    def allow(self, key, rate, burst, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            tokens, last = self.buckets.pop(key, (burst, now))
            tokens = min(burst, tokens + (now - last) * rate)
            allowed = tokens >= 1
            self.buckets[key] = (tokens - 1 if allowed else tokens, now)
            while len(self.buckets) > self.max:
                self.buckets.popitem(last=False)
            return allowed


class ResponseCache:
    """LRU of public answers. The key includes the index generation, so a reload never serves stale data."""

    def __init__(self, size=2048):
        self.items = OrderedDict()
        self.size = size
        self.lock = threading.Lock()
        self.hits = self.misses = 0

    def get(self, key):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                self.hits += 1
                return self.items[key]
            self.misses += 1
            return None

    def put(self, key, value):
        if self.size <= 0:
            return
        with self.lock:
            self.items[key] = value
            self.items.move_to_end(key)
            while len(self.items) > self.size:
                self.items.popitem(last=False)


class Metrics:
    """Counts and latency histograms per route and status. Never the query text."""

    def __init__(self):
        self.lock = threading.Lock()
        self.started = time.time()
        self.requests = {}
        self.latency = {}

    def observe(self, route, status, ms):
        with self.lock:
            key = f"{route} {status}"
            self.requests[key] = self.requests.get(key, 0) + 1
            buckets = self.latency.setdefault(route, [0] * (len(LATENCY_BUCKETS_MS) + 1))
            for i, edge in enumerate(LATENCY_BUCKETS_MS):
                if ms <= edge:
                    buckets[i] += 1
                    break
            else:
                buckets[-1] += 1

    def snapshot(self, cache=None):
        with self.lock:
            data = {"uptime_s": round(time.time() - self.started), "requests": dict(self.requests),
                    "latency_ms_buckets": {"edges": list(LATENCY_BUCKETS_MS) + ["inf"],
                                           "counts": {k: list(v) for k, v in self.latency.items()}}}
        if cache is not None:
            data["cache"] = {"hits": cache.hits, "misses": cache.misses, "entries": len(cache.items)}
        return data


def clean_query(text):
    """Bounded, printable input; control characters are removed, not interpreted."""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text or "")
    if len(text) > MAX_QUERY:
        raise ValueError(f"Dotaz je delší než {MAX_QUERY} znaků.")
    return text
