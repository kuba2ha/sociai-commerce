"""Prepared catalogue scale diagnostic, no storefront, model or external service calls.

First pass clears spelling caches, not OS caches. Warm pass repeats the same
queries. Parallel tests use a shared read-only prepared snapshot in one Python
process. Synthetic records are not representative real inventory.
"""
import argparse
import concurrent.futures
import random
import statistics
import time
import discovery as d
import discovery_spell as spell
import scale_audit as scale
import performance_audit as audit

EXTRA=[
 ("broad_budget",("budget","helma do 6000 Kč",6000)),
 ("broad_budget",("budget","přilba do 9000 Kč",9000)),
 ("broad_budget",("budget","helma do 1800 Kč",1800)),
 ("broad_budget",("budget","helma do 12000 Kč",12000)),
 ("unknown_generated",("unknown","velmor zx999999",None)),
 ("unknown_generated",("unknown","zx999998",None)),
]

def report_memory(stage):
    """Own-process peak resident memory; includes imports and all live snapshots."""
    import sys
    try:
        if sys.platform=="win32":
            import ctypes as c
            from ctypes import wintypes as w
            class Counters(c.Structure):
                _fields_=[("cb",w.DWORD),("PageFaultCount",w.DWORD)]+[(k,c.c_size_t) for k in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
            kernel=c.WinDLL("kernel32",use_last_error=True)
            kernel.GetCurrentProcess.restype=w.HANDLE
            psapi=c.WinDLL("psapi",use_last_error=True)
            get=psapi.GetProcessMemoryInfo
            get.argtypes=[w.HANDLE,c.POINTER(Counters),w.DWORD]
            get.restype=w.BOOL
            counters=Counters()
            counters.cb=c.sizeof(counters)
            if not get(kernel.GetCurrentProcess(),c.byref(counters),counters.cb):raise OSError("Working set unavailable")
            peak=counters.PeakWorkingSetSize/1048576
            print(f"Memory {stage}: working set {counters.WorkingSetSize/1048576:.1f} MiB; peak {peak:.1f} MiB",flush=True)
        else:
            import resource
            peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1048576 if sys.platform=="darwin" else 1024)
            print(f"Memory {stage}: peak RSS {peak:.1f} MiB",flush=True)
    except (OSError,AttributeError,ImportError):
        print(f"Memory {stage}: unavailable",flush=True)

def workload(rows):
    cases=scale.cases(rows)+EXTRA
    random.Random(20261212).shuffle(cases)
    return cases

def signature(response):
    return {k:v for k,v in response.items() if k!="elapsed_ms"}

def parity_cases(cases):
    # A bounded, stratified subset keeps unprepared scans manageable at scale.
    groups={}
    for group,case in cases:
        groups.setdefault(group,[]).append(case)
    return [(g,c) for g,items in groups.items() for c in items[:2]]

def first_pass(prepared,cases):
    spell.corrected_word.cache_clear()
    spell.distance.cache_clear()
    return serial(prepared,cases)

def serial(prepared,cases):
    records=[]
    responses={}
    for group,case in cases:
        started=time.perf_counter()
        response=d.search(case[1],prepared=prepared)
        ms=(time.perf_counter()-started)*1000
        records.append((group,case[1],ms,audit.score(case,response)))
        responses[case[1]]=signature(response)
    return records,responses

def parallel(prepared,cases,workers):
    # Dispatch latency starts in the worker; throughput includes queue time.
    requests=[c for _,c in cases]*2
    def run(case):
        t=time.perf_counter()
        result=d.search(case[1],prepared=prepared)
        ms=(time.perf_counter()-t)*1000
        return ms,audit.score(case,result)
    t=time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results=list(pool.map(run,requests))
    seconds=time.perf_counter()-t
    values=[ms for ms,ok in results]
    print(f"Workers {workers}: {sum(ok for ms,ok in results)}/{len(results)} checks; {len(results)/seconds:.1f} requests/s; median {statistics.median(values):.1f} ms; p95 {audit.percentile95(values):.1f} ms; max {max(values):.1f} ms",flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size",type=int,choices=(10000,50000,170000),default=50000)
    args=parser.parse_args()
    report_memory("before corpus")
    t=time.perf_counter()
    rows=scale.make_corpus(args.size)
    print("Generated records:",len(rows),"in",round(time.perf_counter()-t,2),"s",flush=True)
    t=time.perf_counter()
    prepared=d.PreparedCatalogue(rows)
    print("Prepared snapshot build seconds:",round(time.perf_counter()-t,2),flush=True)
    report_memory("after snapshot")
    cases=workload(rows)
    print("Queries:",len(cases),"; spelling cache first pass cleared",flush=True)
    first,first_res=first_pass(prepared,cases)
    scale.report("First pass",first)
    warm,warm_res=serial(prepared,cases)
    scale.report("Repeated pass",warm)
    print("First vs repeat response mismatches:",sum(first_res[q]!=warm_res[q] for q in first_res),flush=True)
    for workers in (4,8):
        parallel(prepared,cases,workers)
    subset=parity_cases(cases)
    differences=[]
    for group,case in subset:
        baseline=d.search(case[1],rows=rows)
        if signature(baseline)!=first_res[case[1]]:
            differences.append(case[1])
    print("Full response parity against unprepared subset:",len(subset)-len(differences),"/",len(subset),flush=True)
    for q in differences:print("  DIFFERENT:",q,flush=True)
    report_memory("after parity")
    print("Memory is for this process only, including benchmark data and caches, not a deployment estimate. No API/browser, vector/LLM or production capacity measurement. Parallel timings exclude executor queue delay. First pass is cache-cleared spelling only. Parity is sampled; generated corpus has limited vocabulary and repeated structure.",flush=True)
if __name__=="__main__":main()
