"""Separate opt-in, loopback-only, read-only Discovery Next endpoint.

The legacy application and its routes are untouched. Queries are not logged.
Usage (PowerShell): $env:SOCIAI_NEXT = "1"; python -m discovery_next.server --db FILE
The adaptive service is a second opt-in: --adaptive (rules only) or --semantic
(adds the local embedding model), then /next/search?q=...&mode=adaptive.
The default mode stays unchanged.

--demo is a third opt-in: the sandbox page on /next/demo and its lexical
autocomplete on /next/suggest. Without it those paths do not exist.

0.6.4 opt-ins on top of --demo, all off by default:
  --events                 local interaction events (POST /next/demo/events, loopback page only;
                           GET /next/demo/events/status, POST /next/demo/events/clear)
  --relations FILE         explicit product relations for complementary products
  --experimental-ranking F frozen offline aggregate that may move verified products ≤ 2 places
Every other route stays read-only.

Versioned API (0.6.0), on for --adaptive/--semantic/--demo:
  GET /next/v1/search?q=&limit=&offset=&choose=&drop=&price_max=&size=&color=&brand=&stock=&sort=&owned=
      (0.6.5: owned = brand and model of the customer's own product; the reply may carry `advisor`)
  GET /next/v1/suggest?q=     GET /next/v1/status     GET /next/v1/metrics (only with --metrics)
With --tenants FILE every v1 call names its shop (X-Sociai-Tenant) and its
publishable key (X-Api-Key); each shop has its own database, origins and rate
limit. Without it there is one local tenant and no key. Still loopback only.
"""
import argparse
import concurrent.futures
import json
import os
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import VERSION, adaptive, complete, demo, knowledge, learning, recommend, semantic, tenancy
from .search import Index

PORT = 8791
FILTERS = ("price_max", "size", "color", "brand", "stock", "sort")
V1_ROUTES = ("/next/v1/search", "/next/v1/suggest", "/next/v1/status", "/next/v1/metrics")


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200, headers=()):
        self.status = status
        self.send(json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", status, headers)

    def send(self, body, content_type, status=200, headers=()):
        self.status = status
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in tuple(headers) + getattr(self, "cors", ()):
            self.send_header(name, value)
        if content_type.startswith("text/html"):
            self.send_header("Content-Security-Policy", demo.CSP)
            self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def sandbox(self, url):
        """True when the path belonged to the opt-in demo and was answered."""
        if self.server.demo is None:
            return False
        brand, completer = self.server.demo
        if url.path == demo.CONFIG_PATH:
            self.reply(brand | {"dataset": self.server.index.dataset, "api": "v1",
                                "semantic": self.server.adaptive.semantic is not None,
                                "events": self.server.collector is not None,
                                "ranking": self.server.adaptive.ranking})
        elif url.path == "/next/demo/events/status" and self.server.collector is not None:
            self.reply(self.server.collector.status())
        elif url.path == "/next/suggest":
            self.reply(completer.suggest(urllib.parse.parse_qs(url.query).get("q", [""])[0]))
        else:
            found = demo.static(url.path)
            if found is None:
                return False
            self.send(found[1], found[0])
        return True

    def allowed(self):
        # Exact Host and Origin checks also stop DNS rebinding from a web page.
        port = self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        origin = self.headers.get("Origin", "")
        self.local_origin = origin in ("",) + tuple("http://" + h for h in hosts)
        if self.headers.get("Host", "") not in hosts:
            return False
        # A tenant's own shop origin is checked per tenant on v1 routes.
        return self.local_origin or (self.server.tenants is not None and self.path.startswith("/next/v1/"))

    def do_GET(self):
        started = time.perf_counter()
        self.status, route = 500, "other"
        try:
            if not self.allowed():
                return self.reply({"error": "Pouze localhost."}, 403)
            url = urllib.parse.urlsplit(self.path)
            route = url.path if url.path in V1_ROUTES + ("/next/search", "/next/status") else "other"
            if url.path.startswith("/next/v1/"):
                return self.v1(url)
            index = self.server.index
            if url.path == "/next/status":
                return self.reply({"version": VERSION, "dataset": index.dataset,
                                   "products": len(index.products), "variants": index.variant_count(),
                                   "read_only": True})
            if self.sandbox(url):
                return None
            if url.path == "/next/search":
                params = urllib.parse.parse_qs(url.query)
                limit = params.get("limit", ["24"])[0]
                if not (limit.isascii() and limit.isdigit()):
                    raise ValueError("limit musí být 1–50.")
                query, mode = params.get("q", [""])[0], params.get("mode", ["rules"])[0]
                if mode == "rules":
                    return self.reply(index.search(query, int(limit)))
                if mode != "adaptive" or self.server.adaptive is None:
                    raise ValueError("Tento režim není zapnutý.")
                drop = params.get("drop", [])
                if len(drop) > 12 or any(len(item) > 60 for item in drop):
                    raise ValueError("Příliš mnoho vypuštěných podmínek.")
                public, internal = self.server.adaptive.respond(
                    query, int(limit), choose=params.get("choose", [""])[0], drop=drop,
                    filters={key: params[key][0] for key in FILTERS if key in params})
                if self.server.diagnostics:
                    public = public | {"diagnostics": internal}
                return self.reply(public)
            return self.reply({"error": "Nenalezeno"}, 404)
        except ValueError as error:
            return self.reply({"error": str(error)}, 400)
        except Exception:
            return self.reply({"error": "Interní chyba."}, 500)
        finally:
            if self.server.metrics is not None:
                self.server.metrics.observe(route, self.status, (time.perf_counter() - started) * 1000)

    def tenant(self):
        """(tenant, error reply) for a v1 call."""
        tenants = self.server.tenants
        if tenants is None:
            return self.server.local, None
        tenant = tenants.get(self.headers.get("X-Sociai-Tenant", ""))
        if tenant is None or not tenant.accepts(self.headers.get("X-Api-Key", "")):
            return None, ({"error": "Neplatný klient nebo klíč."}, 401)
        origin = self.headers.get("Origin", "")
        if origin and not self.local_origin:
            if origin not in tenant.origins:
                return None, ({"error": "Tento původ není povolen."}, 403)
            self.cors = (("Access-Control-Allow-Origin", origin), ("Vary", "Origin"))
        return tenant, None

    def v1(self, url):
        if self.server.local is None and self.server.tenants is None:
            return self.reply({"error": "Nenalezeno"}, 404)
        if url.path == "/next/v1/metrics":
            if self.server.metrics is None or not self.local_origin:
                return self.reply({"error": "Nenalezeno"}, 404)
            return self.reply(self.server.metrics.snapshot(self.server.cache))
        tenant, error = self.tenant()
        if error:
            return self.reply(*error)
        client = self.client_address[0]
        if not self.server.limiter.allow((tenant.id, client), tenant.rate, tenant.burst):
            return self.reply({"error": "Příliš mnoho dotazů. Zkuste to za chvíli."}, 429, (("Retry-After", "5"),))
        tenant.reload()
        # One immutable generation for the whole request: answer, cache key and completer agree.
        generation = tenant.current
        service = generation.service
        params = urllib.parse.parse_qs(url.query, max_num_fields=40)
        if url.path == "/next/v1/status":
            return self.reply({"version": VERSION, "api": "v1", "tenant": tenant.id,
                               "dataset": service.index.dataset, "products": len(service.index.products),
                               "generation": generation.number, "read_only": True})
        if url.path == "/next/v1/suggest":
            text = tenancy.clean_query(params.get("q", [""])[0])
            return self.reply(generation.completer(complete.Completer).suggest(text))
        if url.path != "/next/v1/search":
            return self.reply({"error": "Nenalezeno"}, 404)
        query = tenancy.clean_query(params.get("q", [""])[0])
        limit, offset = (params.get(k, [d])[0] for k, d in (("limit", "24"), ("offset", "0")))
        if not (limit.isascii() and limit.isdigit() and offset.isascii() and offset.isdigit()):
            raise ValueError("limit a offset musí být čísla.")
        drop = params.get("drop", [])
        if len(drop) > 12 or any(len(item) > 60 for item in drop):
            raise ValueError("Příliš mnoho vypuštěných podmínek.")
        choose = params.get("choose", [""])[0]
        owned = tenancy.clean_query(params.get("owned", [""])[0])
        filters = {key: params[key][0] for key in FILTERS if key in params}
        key = (tenant.id, generation.number, query, limit, offset, choose, tuple(drop),
               tuple(sorted(filters.items())), owned)
        body = self.server.cache.get(key)
        if body is None and self.server.pool is not None and tenant is self.server.local and not owned:
            body = self.server.pool.submit(_work, query, int(limit), choose, tuple(drop), filters,
                                           int(offset)).result(timeout=60)
            self.server.cache.put(key, body)
        if body is None:
            public, internal = service.respond(query, int(limit), choose=choose, drop=drop, filters=filters,
                                               offset=int(offset), owned=owned)
            if self.server.diagnostics:
                public = public | {"diagnostics": internal}
            body = json.dumps(public, ensure_ascii=False).encode()
            self.server.cache.put(key, body)  # Encoded once; a repeated query only copies bytes.
        return self.send(body, "application/json; charset=utf-8")

    def do_OPTIONS(self):
        """CORS preflight for a tenant's own shop origin; nothing else is answered."""
        origin = self.headers.get("Origin", "")
        tenants = self.server.tenants or {}
        port = self.server.server_address[1]
        if (self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}") and
                self.path.split("?")[0] in V1_ROUTES and any(origin in t.origins for t in tenants.values())):
            self.cors = (("Access-Control-Allow-Origin", origin), ("Vary", "Origin"),
                         ("Access-Control-Allow-Methods", "GET"),
                         ("Access-Control-Allow-Headers", "X-Api-Key, X-Sociai-Tenant"),
                         ("Access-Control-Max-Age", "600"))
            return self.send(b"", "text/plain; charset=utf-8", 204)
        return self.reply({"error": "Nenalezeno"}, 404)

    def refuse(self):
        self.reply({"error": "Pouze čtení."}, 405)

    do_PUT = do_PATCH = do_DELETE = refuse

    def do_POST(self):
        """Only the opt-in local event collector accepts writes, and only from the demo page itself."""
        collector = self.server.collector
        path = self.path.split("?")[0]
        if collector is None or path not in ("/next/demo/events", "/next/demo/events/clear"):
            return self.refuse()
        if not self.allowed() or not self.local_origin:
            return self.reply({"error": "Pouze localhost."}, 403)
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self.reply({"error": "Očekáváme application/json."}, 415)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > learning.MAX_BODY:
            return self.reply({"error": "Událost je příliš velká."}, 413)
        body = self.rfile.read(int(length))
        if path.endswith("/clear"):
            collector.clear()
            return self.reply(collector.status())
        try:
            stored, reason = collector.add(body)
        except learning.Rejected as error:
            return self.reply({"error": str(error)}, 400)
        return self.reply({"stored": stored, "reason": reason}, 202)

    def log_message(self, *args):
        pass


_WORKER = None


def _start_worker(db):
    """Each worker process holds its own read-only index (rules only)."""
    global _WORKER
    _WORKER = adaptive.Adaptive(Index.open(db))
    tenancy.settle_memory()


def _work(query, limit, choose, drop, filters, offset):
    """Encoded JSON, so the HTTP process only forwards bytes. A bad request becomes the same 400 reply."""
    try:
        public = _WORKER.respond(query, limit, choose=choose, drop=drop, filters=filters, offset=offset)[0]
    except ValueError as error:
        raise ValueError(str(error)) from None
    return json.dumps(public, ensure_ascii=False).encode()


class Server(ThreadingHTTPServer):
    # The listen backlog is fixed when the socket opens; the default of 5 made bursts
    # of new connections wait for the client's TCP retry (about 0.5 s on Windows).
    request_queue_size = 128
    daemon_threads = True


class Local:
    """Explicit loopback development mode (--db without --tenants): one tenant, no key,
    local origins only. A tenants file can never produce a keyless tenant."""
    id, rate, burst = "local", 50.0, 200

    def __init__(self, service):
        self.current = tenancy.Generation(1, service)
        self.service, self.generation = service, 1

    def reload(self):
        return False


def make_server(index, port=PORT, service=None, diagnostics=False, brand=None, tenants=None, metrics=False,
                cache_size=2048, events=None):
    """events: path of the local event file; switches the opt-in collector on (needs the demo)."""
    """brand: validated settings that switch the demo sandbox on; needs a service."""
    server = Server(("127.0.0.1", port), Handler)
    server.index = index
    server.adaptive, server.diagnostics = service, diagnostics
    server.demo = None if brand is None or service is None else (brand, complete.Completer(service))
    server.tenants = tenants
    server.local = Local(service) if service is not None and tenants is None else None
    server.limiter = tenancy.RateLimiter()
    server.cache = tenancy.ResponseCache(cache_size)
    server.metrics = tenancy.Metrics() if metrics else None
    server.pool = None
    server.collector = None
    if events is not None and server.demo is not None and server.local is not None:
        server.collector = learning.Collector(events, "local", server.local.current.number, service.ranking,
                                              known=lambda product: product in service.products)
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next local read-only endpoint")
    parser.add_argument("--db", type=Path, default=knowledge.default_db("synthetic"))
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--adaptive", action="store_true", help="enable mode=adaptive (rules only)")
    parser.add_argument("--semantic", action="store_true", help="adaptive mode with the local embedding model")
    parser.add_argument("--diagnostics", action="store_true", help="developer only: add routes and similarities")
    parser.add_argument("--demo", action="store_true", help="local UI sandbox on /next/demo (implies --adaptive)")
    parser.add_argument("--brand", type=Path, default=demo.BRAND, help="brand settings JSON for --demo")
    parser.add_argument("--tenants", type=Path, help="tenants.json: per-shop databases, keys and limits (v1)")
    parser.add_argument("--metrics", action="store_true", help="counts and latency on /next/v1/metrics")
    parser.add_argument("--cache", type=int, default=2048, help="answers kept in memory (0 = off, max 100000)")
    parser.add_argument("--local-rate", type=float, default=Local.rate,
                        help="requests per second for the local tenant (all loopback clients share it)")
    parser.add_argument("--events", action="store_true",
                        help="0.6.4 demo: local opt-in interaction events in data/discovery-next/events (needs --demo)")
    parser.add_argument("--relations", type=Path, help="0.6.4: explicit product relations JSON (complements)")
    parser.add_argument("--experimental-ranking", type=Path,
                        help="0.6.4: frozen offline ranking experiment JSON (off by default; restart without it to roll back)")
    parser.add_argument("--workers", type=int, default=0,
                        help="v1 searches in N processes (rules only; each holds its own index in memory)")
    args = parser.parse_args(argv)
    if os.environ.get("SOCIAI_NEXT") != "1":
        print('Discovery Next je vypnutý. Zapnutí v PowerShellu: $env:SOCIAI_NEXT = "1"')
        return 2
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}. Nejdřív spusťte generátor a import (DISCOVERY_NEXT.md).")
        return 2
    if not 0 <= args.cache <= 100000:
        print("--cache musí být 0–100000 odpovědí.")
        return 2
    brand = None
    if args.demo:
        try:
            brand = demo.load_brand(args.brand)
        except (OSError, ValueError) as error:
            print(f"Nastavení značky nelze načíst: {error}")
            return 2
    started = time.perf_counter()
    index = Index.open(args.db)
    service = None
    if args.adaptive or args.semantic or args.demo:
        ranker = None
        if args.semantic:
            try:
                ranker = adaptive.open_semantic(index)
            except semantic.Unavailable as error:
                print(f"Sémantika není k dispozici, běží jen pravidla: {error}", flush=True)
        service = adaptive.Adaptive(index, ranker)
    if args.events and not args.demo:
        print("--events potřebuje --demo.")
        return 2
    if (args.relations or args.experimental_ranking) and service is None:
        print("--relations a --experimental-ranking potřebují --demo nebo --adaptive.")
        return 2
    try:
        if args.relations:
            service.relations = recommend.load_relations(args.relations, set(service.products))
        if args.experimental_ranking:
            service.experiment = learning.Experiment.load(args.experimental_ranking)
            print(f"Experimentální řazení zapnuto: {service.experiment.version}", flush=True)
    except (OSError, ValueError) as error:
        print(f"Soubor relací nebo experimentu nelze načíst: {error}")
        return 2
    tenants = None
    if args.tenants:
        try:
            tenants = tenancy.load_tenants(args.tenants, lambda db: adaptive.Adaptive(Index.open(db)))
        except (OSError, ValueError, KeyError) as error:
            print(f"Konfiguraci klientů nelze načíst: {error}")
            return 2
    tenancy.settle_memory()
    server = make_server(index, args.port, service, args.diagnostics, brand, tenants, args.metrics, args.cache,
                         learning.EVENTS if args.events else None)
    if server.local is not None:
        if not 1 <= args.local_rate <= 100000:
            print("--local-rate musí být 1–100000 dotazů za sekundu.")
            return 2
        # Instance attributes: the class defaults stay for every other server.
        server.local.rate, server.local.burst = args.local_rate, max(Local.burst, int(args.local_rate))
    if args.workers:
        if (not 1 <= args.workers <= 32 or tenants or args.semantic or service is None
                or args.relations or args.experimental_ranking):
            print("--workers potřebuje --adaptive, 1–32 procesů, bez --tenants a bez --semantic.")
            return 2
        server.pool = concurrent.futures.ProcessPoolExecutor(args.workers, initializer=_start_worker,
                                                             initargs=(str(args.db),))
        # Start every worker now, so the first customers do not wait for index loading.
        list(server.pool.map(_work, ["rukavice"] * args.workers, [1] * args.workers, [""] * args.workers,
                             [()] * args.workers, [{}] * args.workers, [0] * args.workers))
    page = "demo" if args.demo else "status"
    print(f"Discovery Next: http://127.0.0.1:{args.port}/next/{page} "
          f"(index {len(index.products)} výrobků za {time.perf_counter() - started:.1f} s)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if server.pool is not None:
            server.pool.shutdown(cancel_futures=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # redirected Windows output is not UTF-8
    raise SystemExit(main())
