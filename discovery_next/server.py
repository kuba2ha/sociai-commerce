"""Separate opt-in, loopback-only, read-only Discovery Next endpoint.

The legacy application and its routes are untouched. Queries are not logged.
Usage (PowerShell): $env:SOCIAI_NEXT = "1"; python -m discovery_next.server --db FILE
The adaptive service is a second opt-in: --adaptive (rules only) or --semantic
(adds the local embedding model), then /next/search?q=...&mode=adaptive.
The default mode stays unchanged.
"""
import argparse
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import VERSION, adaptive, knowledge, semantic
from .search import Index

PORT = 8791


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        # Exact Host and Origin checks also stop DNS rebinding from a web page.
        port = self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        origin = self.headers.get("Origin", "")
        return self.headers.get("Host", "") in hosts and origin in ("",) + tuple("http://" + h for h in hosts)

    def do_GET(self):
        if not self.allowed():
            return self.reply({"error": "Pouze localhost."}, 403)
        try:
            url = urllib.parse.urlsplit(self.path)
            index = self.server.index
            if url.path == "/next/status":
                return self.reply({"version": VERSION, "dataset": index.dataset,
                                   "products": len(index.products), "variants": index.variant_count(),
                                   "read_only": True})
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
                public, internal = self.server.adaptive.respond(query, int(limit))
                if self.server.diagnostics:
                    public = public | {"diagnostics": internal}
                return self.reply(public)
            return self.reply({"error": "Nenalezeno"}, 404)
        except ValueError as error:
            return self.reply({"error": str(error)}, 400)
        except Exception:
            return self.reply({"error": "Interní chyba."}, 500)

    def refuse(self):
        self.reply({"error": "Pouze čtení."}, 405)

    do_POST = do_PUT = do_PATCH = do_DELETE = refuse

    def log_message(self, *args):
        pass


def make_server(index, port=PORT, service=None, diagnostics=False):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.index = index
    server.adaptive, server.diagnostics = service, diagnostics
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next local read-only endpoint")
    parser.add_argument("--db", type=Path, default=knowledge.default_db("synthetic"))
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--adaptive", action="store_true", help="enable mode=adaptive (rules only)")
    parser.add_argument("--semantic", action="store_true", help="adaptive mode with the local embedding model")
    parser.add_argument("--diagnostics", action="store_true", help="developer only: add routes and similarities")
    args = parser.parse_args(argv)
    if os.environ.get("SOCIAI_NEXT") != "1":
        print('Discovery Next je vypnutý. Zapnutí v PowerShellu: $env:SOCIAI_NEXT = "1"')
        return 2
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}. Nejdřív spusťte generátor a import (DISCOVERY_NEXT.md).")
        return 2
    index = Index.open(args.db)
    service = None
    if args.adaptive or args.semantic:
        ranker = None
        if args.semantic:
            try:
                ranker = adaptive.open_semantic(index)
            except semantic.Unavailable as error:
                print(f"Sémantika není k dispozici, běží jen pravidla: {error}", flush=True)
        service = adaptive.Adaptive(index, ranker)
    server = make_server(index, args.port, service, args.diagnostics)
    print(f"Discovery Next: http://127.0.0.1:{args.port}/next/status", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # redirected Windows output is not UTF-8
    raise SystemExit(main())
