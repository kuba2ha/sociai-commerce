"""Load and latency benchmark of the local server: catalogue sizes x concurrent users.

    python -m discovery_next.loadtest --sizes 1000 10000 70000 --users 1 10 25 50 100 \
        --requests 300 --out data/discovery-next/bench/report-0.6.0.json
    python -m discovery_next.loadtest --tree <copy of 0.5.4> --route legacy ...   (baseline, same machine)

Measures per size: fixture generation and import time, server start (index build),
resident memory, cold and repeated single-user latency, then for each user count:
p50/p95/p99, errors, throughput and server CPU. Queries are the DEV set (never the
holdout). The power state is recorded because this laptop throttles on battery.
Synthetic data only; the report is written outside Git (data/ is ignored).
"""
import argparse
import ctypes
import http.client
import json
import os
import platform
import random
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "data" / "discovery-next" / "bench"


# --- process metrics (Windows, standard library only) ----------------------
class _Memory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


class _Entry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def _children(pid):
    """Direct child process ids (worker processes)."""
    kernel = ctypes.windll.kernel32
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)
    entry, found = _Entry(), []
    entry.dwSize = ctypes.sizeof(_Entry)
    try:
        ok = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            if entry.th32ParentProcessID == pid:
                found.append(entry.th32ProcessID)
            ok = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return found


class Probe:
    """Working set and CPU seconds of a process and its worker processes."""

    def __init__(self, pid):
        self.pid = pid
        self.handles = {}

    def _handles(self):
        if os.name != "nt":
            return []
        for pid in [self.pid] + _children(self.pid):
            if pid not in self.handles:
                handle = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x0400, False, pid)
                if handle:
                    self.handles[pid] = handle
        return list(self.handles.values())

    def memory_mb(self):
        total = peak = 0
        handles = self._handles()
        for handle in handles:
            counters = _Memory()
            counters.cb = ctypes.sizeof(_Memory)
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                total += counters.WorkingSetSize
                peak += counters.PeakWorkingSetSize
        return (round(total / 2**20, 1), round(peak / 2**20, 1)) if handles else None

    def cpu_seconds(self):
        handles = self._handles()
        if not handles:
            return None
        total = 0.0
        for handle in handles:
            times = [wintypes.FILETIME() for _ in range(4)]
            if ctypes.windll.kernel32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
                kernel, user = times[2], times[3]
                total += ((kernel.dwHighDateTime << 32 | kernel.dwLowDateTime) +
                          (user.dwHighDateTime << 32 | user.dwLowDateTime)) / 1e7
        return total


def machine():
    info = {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count(),
            "processor": platform.processor()}
    if os.name == "nt":
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "$b=Get-CimInstance Win32_Battery; $c=Get-CimInstance Win32_Processor; "
                 "$m=Get-CimInstance Win32_ComputerSystem; "
                 "@{battery=$b.BatteryStatus; charge=$b.EstimatedChargeRemaining; cpu=$c.Name; "
                 "clock=$c.CurrentClockSpeed; ram_gb=[math]::Round($m.TotalPhysicalMemory/1GB,1)} | ConvertTo-Json"],
                capture_output=True, text=True, timeout=60)
            data = json.loads(out.stdout)
            data["power"] = {1: "battery (discharging)", 2: "AC"}.get(data.get("battery"), str(data.get("battery")))
            info |= data
        except (OSError, ValueError, subprocess.SubprocessError):
            info["power"] = "unknown"
    return info


# --- data -------------------------------------------------------------------
def ensure_db(tree, size, schema):
    """(db path, build seconds or None). Generation and import run in the measured tree."""
    folder = BENCH / f"f{size}-{schema}"
    db = BENCH / f"bench-{size}-{schema}.sqlite3"
    if db.is_file():
        return db, None
    timings = {}
    env = os.environ | {"PYTHONIOENCODING": "utf-8"}
    start = time.perf_counter()
    extra = ["--fitment-demo"] if schema == "v3" else []
    subprocess.run([sys.executable, "-m", "discovery_next.generate", "--products", str(size), "--out", str(folder)]
                   + extra, cwd=tree, check=True, capture_output=True, env=env)
    timings["generate_s"] = round(time.perf_counter() - start, 1)
    start = time.perf_counter()
    subprocess.run([sys.executable, "-m", "discovery_next.knowledge", "--source", "fixture", "--input", str(folder),
                    "--db", str(db)], cwd=tree, check=True, capture_output=True, env=env)
    timings["import_s"] = round(time.perf_counter() - start, 1)
    timings["import_products_per_s"] = round(size / timings["import_s"]) if timings["import_s"] else None
    return db, timings


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, tree, db, cache, workers=0):
        self.port = free_port()
        args = [sys.executable, "-m", "discovery_next.server", "--db", str(db), "--adaptive",
                "--port", str(self.port)]
        if "--local-rate" in (Path(tree) / "discovery_next" / "server.py").read_text(encoding="utf-8"):
            # Capacity, not the abuse limit: every simulated customer shares one loopback address.
            args += ["--local-rate", "100000"]
        if workers:
            args += ["--workers", str(workers)]
        if cache is not None:
            args += ["--cache", str(cache)]
        env = os.environ | {"SOCIAI_NEXT": "1", "PYTHONIOENCODING": "utf-8"}
        started = time.perf_counter()
        self.process = subprocess.Popen(args, cwd=tree, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.probe = Probe(self.process.pid)
        deadline = time.time() + 900
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("server exited: " + self.process.stdout.read().decode(errors="replace"))
            try:
                if get(self.port, "/next/status")[0] == 200:
                    break
            except OSError:
                time.sleep(0.2)
        self.start_s = round(time.perf_counter() - started, 1)

    def stop(self):
        self.process.terminate()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()


def get(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def path_for(route, query):
    q = urllib.parse.quote(query)
    if route == "legacy":
        return f"/next/search?mode=adaptive&limit=24&q={q}"
    return f"/next/v1/search?limit=24&q={q}"


def percentiles(values):
    values = sorted(values)
    if not values:
        return {}
    pick = lambda p: values[min(len(values) - 1, int(len(values) * p))]
    return {"n": len(values), "p50": round(pick(0.50), 1), "p95": round(pick(0.95), 1),
            "p99": round(pick(0.99), 1), "max": round(values[-1], 1), "mean": round(sum(values) / len(values), 1)}


def timed(port, path):
    started = time.perf_counter()
    try:
        status, _body = get(port, path)
    except OSError:
        status = 0
    return (time.perf_counter() - started) * 1000, status


def single_pass(server, route, queries):
    latencies, errors = [], 0
    for query in queries:
        ms, status = timed(server.port, path_for(route, query))
        latencies.append(ms)
        errors += status != 200
    return percentiles(latencies) | {"errors": errors}


def concurrent(server, route, queries, users, total, seed):
    rng = random.Random(seed)
    plan = [rng.choice(queries) for _ in range(total)]
    lock, latencies, errors = threading.Lock(), [], [0]
    position, statuses, good = [0], {}, []

    def worker():
        while True:
            with lock:
                if position[0] >= len(plan):
                    return
                query = plan[position[0]]
                position[0] += 1
            ms, status = timed(server.port, path_for(route, query))
            with lock:
                latencies.append(ms)
                errors[0] += status != 200
                # 0 = connection refused, reset or timed out; 429 = rate limited.
                statuses[str(status)] = statuses.get(str(status), 0) + 1
                if status == 200:
                    good.append(ms)

    samples, stop = [], threading.Event()

    def sampler():
        while not stop.wait(0.5):
            memory = server.probe.memory_mb()
            if memory:
                samples.append(memory[0])

    cpu_before = server.probe.cpu_seconds()
    watcher = threading.Thread(target=sampler, daemon=True)
    watcher.start()
    started = time.perf_counter()
    threads = [threading.Thread(target=worker) for _ in range(users)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - started
    stop.set()
    cpu_after = server.probe.cpu_seconds()
    cpu = None if cpu_before is None or cpu_after is None else round(100 * (cpu_after - cpu_before) / wall, 1)
    return percentiles(latencies) | {
        "users": users, "errors": errors[0], "error_rate": round(errors[0] / len(plan), 4),
        "throughput_rps": round(len(plan) / wall, 1), "ok_throughput_rps": round(len(good) / wall, 1),
        "statuses": statuses, "ok_latency_ms": percentiles(good), "wall_s": round(wall, 1),
        "server_cpu_percent_of_one_core": cpu, "server_ram_mb_max": max(samples, default=None)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discovery Next load benchmark (synthetic data, loopback)")
    parser.add_argument("--tree", type=Path, default=ROOT, help="source tree to measure (a copy for a baseline)")
    parser.add_argument("--route", choices=("v1", "legacy"), default="v1")
    parser.add_argument("--schema", default="v3", help="v3 for 0.6.0 databases, v2 for a 0.5.x tree")
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000, 70000])
    parser.add_argument("--users", type=int, nargs="+", default=[1, 10, 25, 50, 100])
    parser.add_argument("--requests", type=int, default=300, help="requests per user level")
    parser.add_argument("--cache", type=int, default=0, help="server answer cache during the user levels")
    parser.add_argument("--workers", type=int, default=0, help="server worker processes during the user levels")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from discovery_next import eval_dev
    queries = list(dict.fromkeys(q for _g, _l, q, _e in eval_dev.DEV))
    BENCH.mkdir(parents=True, exist_ok=True)
    report = {"machine": machine(), "tree": str(args.tree), "route": args.route, "queries": len(queries),
              "requests_per_level": args.requests, "cache_during_levels": args.cache, "workers": args.workers,
              "sizes": {}}
    for size in args.sizes:
        db, build = ensure_db(args.tree, size, args.schema)
        entry = {"build": build or "existing database reused"}
        # Cold vs repeated: a server with the answer cache on (0.6.0) or without one (legacy).
        server = Server(args.tree, db, None if args.route == "legacy" else 2048)
        try:
            entry["server_start_s"] = server.start_s
            entry["ram_after_start_mb"] = server.probe.memory_mb()
            entry["cold_single_user_ms"] = single_pass(server, args.route, queries)
            entry["repeated_single_user_ms"] = single_pass(server, args.route, queries)
        finally:
            server.stop()
        server = Server(args.tree, db, None if args.route == "legacy" else args.cache, args.workers)
        try:
            entry["workers"] = args.workers
            single_pass(server, args.route, queries)  # Python warm-up (imports, regex caches).
            entry["levels"] = [concurrent(server, args.route, queries, users, args.requests, seed=users)
                               for users in args.users]
            entry["ram_after_levels_mb"] = server.probe.memory_mb()
        finally:
            server.stop()
        report["sizes"][str(size)] = entry
        print(json.dumps({size: entry}, ensure_ascii=False), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
