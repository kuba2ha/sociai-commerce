"""Production skeleton for the public search API: tenants, keys, rate limits, cache, metrics, reload.

Nothing here opens a network port by itself; server.py stays loopback-only.
A tenant is one shop: its own database (catalogue separation), its own
publishable search key, allowed origins, rate limit and brand. There is no
admin API on this server; imports run as separate local commands.

tenants.json (kept outside Git, it names local paths):
{"tenants": [{"id": "demo", "key_sha256": "<sha256 hex of the key>", "db": "data/discovery-next/x.sqlite3",
              "origins": ["https://shop.example"], "rate_per_minute": 120, "burst": 30, "brand": "brand.json"}]}
"""
import gc
import hashlib
import hmac
import json
import math
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

TENANT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
MAX_QUERY = 300
MAX_TENANTS = 1000
MAX_ORIGINS = 20
LATENCY_BUCKETS_MS = (5, 10, 25, 50, 100, 250, 500, 1000, 2500)
# Metric labels come only from these closed sets, so the label count stays bounded.
METRIC_STATUSES = frozenset((200, 204, 400, 401, 403, 404, 405, 429, 500))
MAX_ROUTES = 16


def settle_memory():
    """Move the loaded, long-lived catalogue out of the cyclic garbage collector's work.

    A full collection otherwise walks millions of product objects and pauses every
    request for up to a second on 70 000 products. Plain reference counting still frees
    an index that is no longer used (the index holds no reference cycles).
    """
    gc.collect()
    gc.freeze()


def key_hash(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _bounded(config, key, default, low, high, kind=float):
    """A configured number within limits; anything else is a configuration error."""
    value = config.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{key} must be a number")
    if not low <= value <= high or (kind is int and value != int(value)):
        raise ValueError(f"{key} must be {low}–{high}")
    return kind(value)


class Generation:
    """One immutable loaded state of a tenant: its number and the service built from one file.

    A request takes one Generation and uses only it, so its answer, its cache key and its
    completer always belong to the same catalogue, even while a reload swaps in the next one.
    """
    __slots__ = ("number", "service", "_completer", "_lock")

    def __init__(self, number, service):
        self.number, self.service = number, service
        self._completer, self._lock = None, threading.Lock()

    def completer(self, factory):
        with self._lock:
            if self._completer is None:
                self._completer = factory(self.service)
            return self._completer


class Tenant:
    """One shop. Its Generation is swapped atomically when its database file changes."""

    def __init__(self, config, base, loader):
        self.id = config["id"]
        if not isinstance(self.id, str) or not TENANT_ID.fullmatch(self.id):
            raise ValueError("invalid tenant id")
        digest = config.get("key_sha256", "")
        # A configured shop always needs a key. Keyless access exists only as the
        # separate loopback development tenant (server.Local), never from this file.
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("key_sha256 must be 64 hex characters")
        self.key_sha256 = digest
        if not isinstance(config.get("db"), str) or not config["db"]:
            raise ValueError("db must be a file name")
        self.db = (base / config["db"]).resolve()
        origins = config.get("origins", ())
        if not isinstance(origins, (list, tuple)) or len(origins) > MAX_ORIGINS:
            raise ValueError(f"origins must be a list of at most {MAX_ORIGINS}")
        self.origins = tuple(origins)
        for origin in self.origins:
            if not isinstance(origin, str) or not re.fullmatch(r"https?://[a-z0-9.-]+(?::\d{1,5})?", origin):
                raise ValueError("invalid origin " + str(origin))
        self.rate = _bounded(config, "rate_per_minute", 120, 1, 100000) / 60.0
        self.burst = _bounded(config, "burst", 30, 1, 10000, int)
        self.brand = config.get("brand")
        self.loader = loader
        self.lock = threading.Lock()
        self.current = None
        self.loaded_mtime = None
        self.checked = 0.0
        self.reload(force=True)

    @property
    def generation(self):
        return self.current.number if self.current else 0

    @property
    def service(self):
        return self.current.service if self.current else None

    def accepts(self, key):
        if not self.key_sha256:
            return False  # Fail closed; the constructor already refuses a missing key.
        return isinstance(key, str) and bool(key) and hmac.compare_digest(key_hash(key), self.key_sha256)

    def reload(self, force=False, every=2.0):
        """Reload when the database file changed; the old generation serves until the new one is ready."""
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
            # Load in the background; requests keep using the current generation meanwhile.
            threading.Thread(target=self._load, args=(mtime,), daemon=True).start()
        return True

    def _load(self, mtime):
        try:
            service = self.loader(self.db)
            # One assignment publishes number and service together.
            self.current = Generation(self.generation + 1, service)
            self.loaded_mtime = mtime
            settle_memory()
        except Exception:
            self.loaded_mtime = mtime if self.current is None else self.loaded_mtime
            if self.current is None:
                raise
        finally:
            self.lock.release()


def load_tenants(path, loader):
    path = Path(path)
    config = json.loads(path.read_text(encoding="utf-8"))
    entries = config.get("tenants", ()) if isinstance(config, dict) else None
    if not isinstance(entries, list) or len(entries) > MAX_TENANTS:
        raise ValueError(f"tenants must be a list of at most {MAX_TENANTS}")
    tenants = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("a tenant must be an object")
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
        status = status if status in METRIC_STATUSES else "other"
        with self.lock:
            if route not in self.latency and len(self.latency) >= MAX_ROUTES:
                route = "other"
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
