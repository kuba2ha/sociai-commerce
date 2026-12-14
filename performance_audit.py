"""Read-only local performance audit of the actual Discovery request handler.

No browser timing, private data, cloud calls, index writes or model mocks.
Run with the existing Typesense key and already-built preview index.
"""
import math, os, statistics, time, sys
from unittest.mock import patch
import discovery as d
import discovery_assistant as assistant
import hybrid_lab as lab
import hybrid_preview as hybrid
import hybrid_policy as policy
import local_advisor as advisor

# New variants of known catalogue titles; not an independent production dataset.
CASES=[
 ("name","scopion exo",{"MV-392978","MV-1131064"}),
 ("name","shrk ridil",{"MV-1274659"}),
 ("name","schub e2",{"MV-1093915"}),
 ("name","nolan classco",{"MV-1281960"}),
 ("name","cassida moduo",{"MV-1197194"}),
 ("name","ls2 scope ii",{"MV-1256711"}),
 ("name","alpin ride tech summer",{"MV-880123"}),
 ("name","sixs light triko dl",{"MV-1375306"}),
 ("name","richa gtham",{"MV-1280563"}),
 ("name","rst coolmx",{"MV-851209"}),
 ("name","rebellhorn summit",{"MV-1197190"}),
 ("name","ls2 of616",{"MV-1159681"}),
 ("budget","prilba do 3500",3500),
 ("unknown","ls2 ff999",None),
 ("cold","Co bych si měl obléct, když na motorce mrznu?",None),
 ("heat","V kombinéze jsem zpocený, co si mám obléct?",None),
 ("rain","Co si mám vzít na sebe, když cestou prší?",None),
 ("beginner","Jakou výbavu mám pořídit na první jízdy?",None),
 ("glasses","Nosím dioptrické brýle, jakou helmu mám hledat?",None),
]
MODES=("rules","hybrid","llm","smart")

def score(case,response):
    kind,q,target=case
    rows=response.get("results",[])
    first=rows[:5]
    if kind=="name":
        return bool(target & {r["sku"] for r in first})
    if kind=="unknown":
        return not rows
    if not first:return False
    if kind=="budget":
        return all(r["category"] in d.HELMETS and r["price"] is not None and 0<=r["price"]<=target for r in rows)
    if kind=="cold":
        return all(r["winter"] and r["category"] in d.WARM for r in rows) and len({r["category"] for r in first})>=2
    if kind=="heat":
        return all(r["category"]=="base" and policy.evidence(r,"heat") for r in rows)
    if kind=="rain":
        return all(r["category"] in {"jacket","pants","gloves","boots"} and policy.evidence(r,"rain") for r in rows)
    if kind=="beginner":
        return all(r["category"] in d.HELMETS|{"jacket","gloves","pants","boots"} for r in rows) and len({r["category"] for r in first})>=3
    if kind=="glasses":
        return all(r["category"] in {"modular","integral"} and r["glasses"] for r in rows)
    raise ValueError("Unknown reference kind")

def percentile95(values):
    return sorted(values)[math.ceil(len(values)*.95)-1] if values else None

def measure(case,mode,*,second_pass=True,scorer=score):
    q=case[1]
    calls=[]
    original=lab.request
    def observed(base,path,*args,**kwargs):
        # Record durations/status only, never headers, keys or prompts.
        start=time.perf_counter()
        event={"kind":"embedding" if path=="/api/embed" else "llm" if path=="/api/generate" else "typesense","ok":False}
        try:
            res=original(base,path,*args,**kwargs)
            event["ok"]=True
            if isinstance(res,dict) and path in ("/api/embed","/api/generate"):
                for k in ("load_duration","prompt_eval_duration","eval_duration"):
                    if isinstance(res.get(k),(int,float)):event[k]=round(res[k]/1e6)
            return res
        finally:
            event["ms"]=round((time.perf_counter()-start)*1000,1)
            calls.append(event)
    flags={"SOCIAI_UNIFIED_PREVIEW":"0","SOCIAI_HYBRID_PREVIEW":"0" if mode=="rules" else "1","SOCIAI_AI_ADVISOR":"1" if mode in ("llm","smart") else "0","SOCIAI_SMART_ROUTING":"1" if mode=="smart" else "0"}
    with patch.dict(os.environ,flags),patch("hybrid_lab.request",side_effect=observed):
        start=time.perf_counter()
        first=assistant.assist(q)
        first_ms=(time.perf_counter()-start)*1000
        result=first
        second_ms=0
        if second_pass and mode in ("llm","smart") and first.get("ai_available") and len(q)>=3 and not first.get("demo_fitment") and not first.get("sizing") and not first.get("context",{}).get("pending"):
            start=time.perf_counter()
            result=assistant.assist(q,use_ai=True)
            second_ms=(time.perf_counter()-start)*1000
    return {"first_ms":first_ms,"second_ms":second_ms,"total_ms":first_ms+second_ms,
            "first_ok":scorer(case,first),"ok":scorer(case,result),
            "needs_ai":bool(first.get("ai_available")),"count":len(result.get("results",[])),
            "calls":calls,"engine":result.get("engine","rules"),"ai":result.get("ai_status",""),
            "top":[r["name"] for r in result["results"][:3]],
            "options":result.get("options",[])[:3] if not result["results"] else []}

def preflight():
    key=os.environ.get("SOCIAI_TYPESENSE_KEY")
    if not key:raise SystemExit("Missing SOCIAI_TYPESENSE_KEY. Use the same PowerShell session as Docker.")
    if not lab.request(lab.TS,"/health",timeout=3).get("ok"):raise SystemExit("Typesense not ready.")
    name,rows=hybrid.dataset()
    existing=lab.request(lab.TS,"/collections",key=key,timeout=5)
    if not any(c.get("name")==name and c.get("num_documents")==len(rows) for c in existing):
        raise SystemExit("Preview index missing/incomplete. Run python hybrid_preview.py first.")
    models=lab.request(lab.OL,"/api/tags",timeout=5).get("models",[])
    names={m.get("name") for m in models}|{m.get("model") for m in models}
    if not ({lab.MODEL,lab.MODEL+":latest"} & names) or advisor.MODEL not in names:
        raise SystemExit("Missing local model. Check ollama list.")
    print("Ready:",len(rows),"indexed records;",lab.MODEL,"+",advisor.MODEL,flush=True)

def main():
    modes=tuple(sys.argv[1:]) or MODES
    if any(m not in MODES for m in modes):raise SystemExit("Modes: rules hybrid llm smart")
    preflight()
    rows=tuple(advisor.public_rows())
    # Freeze public/synthetic input only. Actual request-handler and service code
    # run unmodified; no private data is loaded. Preflight isn't a timed query.
    summary={}
    with patch("discovery.catalogue",return_value=rows):
        for mode in modes:
            print("\nMODE:",mode,flush=True)
            records=[]
            for case in CASES:
                r=measure(case,mode);records.append((case,r))
                print(f"{'OK' if r['ok'] else 'FAIL'} | {case[1]} | first {r['first_ms']:.1f} ms | second {r['second_ms']:.1f} ms | {r['engine']} {r['ai']}",flush=True)
                for c in r["calls"]:
                    print("  ",c,flush=True)
                print("   TOP:", " ; ".join(r["top"]) or "(none)",flush=True)
                if r["options"]:print("   OPTIONS:",r["options"],flush=True)
            summary[mode]=records
    print("\nSUMMARY — handler timings, NOT browser timings")
    for mode,records in summary.items():
        names=[r for c,r in records if c[0]=="name"]
        advice=[r for c,r in records if c[0] not in ("name","budget","unknown")]
        first=[r["first_ms"] for c,r in records]
        total=[r["total_ms"] for c,r in records]
        events=[e for c,r in records for e in r["calls"]]
        print(f"{mode}: names top5 {sum(r['ok'] for r in names)}/{len(names)}; advice attributes {sum(r['ok'] for r in advice)}/{len(advice)}; checks {sum(r['ok'] for c,r in records if c[0] in ('budget','unknown'))}/2; first median {statistics.median(first):.1f} ms p95 {percentile95(first):.1f} ms; settled median {statistics.median(total):.1f} ms p95 {percentile95(total):.1f} ms")
        for kind in ("embedding","typesense","llm"):
            es=[e for e in events if e["kind"]==kind]
            if es:print(f"  {kind}: {len(es)} calls; failures {sum(not e['ok'] for e in es)}; median {statistics.median(e['ms'] for e in es):.1f} ms")
    print("No browser debounce, idle delay, network-to-browser or rendering included. Sequential requests, small development corpus, no forced cold start. Advice score checks attributes only, not human suitability.")
if __name__=="__main__":main()
