"""Repeated tenant reloads: memory, latency, generations and the gc.freeze lifecycle (0.6.2).

Runs in one process on a synthetic catalogue, like a server whose tenant database file
is replaced again and again. Each reload is forced (Tenant.reload(force=True)).

    python -m discovery_next.reload_audit --db data/discovery-next/synthetic-2000-v3.sqlite3 --reloads 30

Modes (how memory is settled after a load):
  freeze    gc.collect(); gc.freeze()                 (0.6.1)
  nofreeze  gc.collect()
  refreeze  gc.unfreeze(); gc.collect(); gc.freeze()  (old frozen objects get one more look)
"""
import argparse
import ctypes
import gc
import json
import sys
import tempfile
import time
import weakref
from pathlib import Path

from . import adaptive, knowledge, tenancy
from .search import Index

MODES = {
    "freeze": lambda: (gc.collect(), gc.freeze()),
    "nofreeze": lambda: gc.collect(),
    "refreeze": lambda: (gc.unfreeze(), gc.collect(), gc.freeze()),
}
QUERIES = ("zimní rukavice do 2000", "pánská bunda XL", "interkom pro dva", "helma", "kufry BMW R 1250 GS 2021",
           "rukavyce zimni")  # the last one builds the typo index (needs._NEAR)


def rss_mb():
    """Working set of this process in MB (Windows), else maximum resident size."""
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = (ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong)
        if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None
        return round(counters.WorkingSetSize / 2**20, 1)
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def run(db, reloads, mode):
    settle = MODES[mode]
    original = tenancy.settle_memory
    tenancy.settle_memory = settle
    indexes = []

    def loader(path):
        index = Index.open(path)
        indexes.append(weakref.ref(index))
        return adaptive.Adaptive(index)

    rows = []
    try:
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            config = {"id": "audit", "key_sha256": "0" * 64, "db": str(Path(db).resolve())}
            started = time.perf_counter()
            tenant = tenancy.Tenant(config, base, loader)
            first = time.perf_counter() - started
            for number in range(reloads + 1):
                if number:
                    started = time.perf_counter()
                    tenant.reload(force=True)
                    load = time.perf_counter() - started
                else:
                    load = first
                generation = tenant.current
                latencies = []
                for _ in range(4):
                    for query in QUERIES:
                        t = time.perf_counter()
                        generation.service.respond(query, 24)
                        latencies.append((time.perf_counter() - t) * 1000)
                t = time.perf_counter()
                gc.collect()
                full_gc = (time.perf_counter() - t) * 1000
                latencies.sort()
                rows.append({"generation": generation.number, "load_s": round(load, 2), "rss_mb": rss_mb(),
                             "frozen_objects": gc.get_freeze_count(),
                             "indexes_alive": sum(ref() is not None for ref in indexes),
                             "gc_garbage": len(gc.garbage), "full_gc_ms": round(full_gc, 1),
                             "query_ms_p50": round(latencies[len(latencies) // 2], 2),
                             "query_ms_max": round(latencies[-1], 2)})
    finally:
        tenancy.settle_memory = original
        gc.unfreeze()
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="Repeated tenant reloads (synthetic only)")
    parser.add_argument("--db", type=Path, default=knowledge.DATA / "synthetic-2000-v3.sqlite3")
    parser.add_argument("--reloads", type=int, default=20)
    parser.add_argument("--mode", choices=tuple(MODES), default="freeze")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        dataset = db.execute("SELECT value FROM meta WHERE key='dataset'").fetchone()[0]
    if dataset != knowledge.SYNTHETIC:
        print("Jen syntetická data.")
        return 2
    rows = run(args.db, args.reloads, args.mode)
    report = {"db": args.db.name, "mode": args.mode, "reloads": args.reloads, "rows": rows}
    print(json.dumps(report, indent=1))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
