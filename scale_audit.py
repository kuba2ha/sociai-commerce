"""Local lexical scale experiment, NOT a production or end-to-end AI benchmark.

Keep the existing public/synthetic demo intact. Each temporary collection is
uniquely named and deleted after the experiment. No private data, cloud calls,
vector generation, checkout, or storefront changes.
"""
import argparse
import concurrent.futures
import contextlib
import json
import os
import statistics
import time
import uuid
import discovery as d
import hybrid_lab as lab
import hybrid_preview as preview
import performance_audit as audit
import relevance_audit as relevance

BRANDS=("Velmor","Ravento","Torvex","Aerlun","Norvanta","Kervalo","Soltrix","Veymont","Zeravo","Lunvex","Rivento","Orvani")
LINES={
 "modular":("Výklopná helma",("TourFlip","RoadFlip","MetroFlip"),2490),
 "integral":("Integrální helma",("TrackShell","RoadShell","SportShell"),2190),
 "open":("Otevřená helma",("CityJet","UrbanJet","CoastJet"),1290),
 "jacket":("Moto bunda",("WindTour","StormTour","MeshTour"),2290),
 "base":("Funkční prádlo",("AirLayer","ThermoLayer","DryLayer"),490),
 "gloves":("Moto rukavice",("RoadGrip","ColdGrip","AirGrip"),490),
 "pants":("Moto kalhoty",("RoadLeg","TourLeg","MeshLeg"),1490),
 "boots":("Moto boty",("RoadStep","TourStep","CityStep"),1590),
 "neck":("Kukla a nákrčník",("WindHood","AirHood","ColdHood"),190),
 "intercom":("Interkom",("RoadTalk","DuoTalk","TourTalk"),1490),
}
COLORS=("černá","šedá","červená","modrá","bílá")

def make_corpus(size,base=None):
    rows=list(preview.public_rows() if base is None else base)
    if size<len(rows) or size>10000:raise ValueError("This first scale experiment supports base size through 10000")
    cats=tuple(LINES)
    for i in range(size-len(rows)):
        cat=cats[i%len(cats)]
        title,lines,price=LINES[cat]
        brand=BRANDS[(i//len(cats))%len(BRANDS)]
        line=lines[(i//(len(cats)*len(BRANDS)))%len(lines)]
        color=COLORS[(i//17)%len(COLORS)]
        code="ZX"+str(100000+i)
        sku="SCALE-"+str(i+1).zfill(6)
        name=f"{brand} {line} {code} – {title} {color} (DEMO)"
        winter=cat in d.WARM and (i//len(cats))%3==0
        rows.append(d.product(sku,name,brand,cat,price+(i*137)%8000, None if i%7==0 else i%12,
            "Fiktivní zátěžový vzorek, nikoli nabídka zboží.",
            winter=winter,sizes="XS,S,M,L,XL",group=sku))
    if len({r["sku"] for r in rows})!=size:raise ValueError("Duplicate SKU")
    return rows

def schema(name):
    return {"name":name,"fields":[
        {"name":"title","type":"string"},
        {"name":"category","type":"string","facet":True},
        {"name":"price","type":"float"},
        {"name":"brand","type":"string","facet":True}
    ]}

def document(row):
    # Reuse normalized name/model aliases, but not prose or private metadata.
    tokens,_,_=d.text_fields(row["name"],row["brand"],row.get("pn",""),row["sku"],"")
    return {"id":row["sku"],"title":" ".join(dict.fromkeys(tokens)),
            "category":row["category"],"brand":d.norm(row["brand"]),
            "price":row["price"] if row["price"] is not None else -1}

@contextlib.contextmanager
def temporary_index(rows,key):
    name="sociai_scale_"+uuid.uuid4().hex[:16]
    created=False
    start=time.perf_counter()
    try:
        lab.request(lab.TS,"/collections",schema(name),key=key,timeout=30)
        created=True
        for offset in range(0,len(rows),250):
            batch=rows[offset:offset+250]
            data="\n".join(json.dumps(document(r),ensure_ascii=False,allow_nan=False) for r in batch)
            result=lab.request(lab.TS,"/collections/"+name+"/documents/import?action=create",data,key=key,raw=True,timeout=60)
            if len(result)!=len(batch) or any(not r.get("success") for r in result):
                raise ValueError("Temporary lexical index import failed")
            if offset==0 or offset+len(batch)==len(rows) or (offset+len(batch))%2500==0:
                print("Indexed",offset+len(batch),"/",len(rows),flush=True)
        meta=lab.request(lab.TS,"/collections/"+name,key=key,timeout=10)
        if meta.get("num_documents")!=len(rows):raise ValueError("Document count mismatch")
        print("Index build seconds:",round(time.perf_counter()-start,2),flush=True)
        yield name
    finally:
        if created:
            try:lab.request(lab.TS,"/collections/"+name,method="DELETE",key=key,timeout=30)
            except Exception:print("Cleanup failed for temporary collection:",name,flush=True)

def cases(rows):
    # Reuse existing title regression set unchanged. Add exact generated model
    # lookups at evenly spaced positions, never train/tune on results here.
    base=relevance.name_cases()+[("checks",c) for c in relevance.CHECKS]
    added=[r for r in rows if r["sku"].startswith("SCALE-")]
    if added:
        for i in range(min(10,len(added))):
            row=added[i*(len(added)-1)//max(1,min(10,len(added))-1)]
            q=row["brand"]+" "+row["name"].split()[2]
            base.append(("generated_exact",("name",q,{row["sku"]})))
    return base

def params(name,case):
    kind,q,target=case
    p={"collection":name,"q":d.norm(q),"query_by":"title","num_typos":2,
       "prefix":True,"enable_typos_for_numerical_tokens":False,
       "enable_typos_for_alpha_numerical_tokens":False,
       "drop_tokens_threshold":0,"per_page":5,"include_fields":"id"}
    if kind=="budget":
        # Explicit structured category/price input for the raw index benchmark.
        # This is not a free-language query parser.
        p["q"]="*"
        p["filter_by"]="category:=[integral,modular,open] && price:>=0 && price:<="+str(int(target))
    return p

def indexed(name,case,lookup,key):
    p=params(name,case)
    response=lab.request(lab.TS,"/multi_search",{"searches":[p]},key=key,timeout=10)["results"][0]
    if "error" in response:raise ValueError("Typesense search failed: "+str(response["error"])[:200])
    return {"results":[lookup[h["document"]["id"]] for h in response.get("hits",[])]}

def timed(fn,case):
    t=time.perf_counter()
    result=fn(case)
    ms=(time.perf_counter()-t)*1000
    return ms,audit.score(case,result)

def report(label,records):
    print(label,flush=True)
    for group in dict.fromkeys(g for g,_,_,_ in records):
        sub=[(ms,ok) for g,q,ms,ok in records if g==group]
        print(f"  {group}: {sum(ok for ms,ok in sub)}/{len(sub)}; p95 {audit.percentile95([ms for ms,ok in sub]):.1f} ms",flush=True)
    values=[ms for g,q,ms,ok in records]
    print(f"  total: {sum(ok for g,q,ms,ok in records)}/{len(records)}; median {statistics.median(values):.1f} ms; p95 {audit.percentile95(values):.1f} ms; max {max(values):.1f} ms",flush=True)
    for g,q,ms,ok in records:
        if not ok:print("  MISS:",g,q,flush=True)

def run_size(rows,key,parallel=False):
    workload=cases(rows)
    lookup={r["sku"]:r for r in rows}
    print("\nCATALOGUE:",len(rows),"records;",len(workload),"queries",flush=True)
    with temporary_index(rows,key) as name:
        # One untimed warmup per path. Includes Python query parsing, candidate
        # scan and result decoration on rules; raw index + loopback + ID lookup
        # on Typesense. Neither path invokes embeddings or LLM.
        start=time.perf_counter()
        prepared=d.PreparedCatalogue(rows)
        print("Prepared local catalogue build seconds:",round(time.perf_counter()-start,2),flush=True)
        modes={"current_rules":lambda c:d.search(c[1],rows=rows),
               "prepared_rules":lambda c:d.search(c[1],prepared=prepared),
               "typesense_lexical":lambda c:indexed(name,c,lookup,key)}
        baseline={}
        mismatches=[]
        for label,fn in modes.items():
            fn(workload[0][1])
            records=[]
            for g,c in workload:
                t=time.perf_counter()
                response=fn(c)
                ms=(time.perf_counter()-t)*1000
                ok=audit.score(c,response)
                records.append((g,c[1],ms,ok))
                if label in ("current_rules","prepared_rules"):
                    comparable={k:v for k,v in response.items() if k!="elapsed_ms"}
                    if label=="current_rules":baseline[c[1]]=comparable
                    elif comparable!=baseline[c[1]]:mismatches.append(c[1])
            report(label,records)
        print("Prepared vs current rules full response mismatches:",len(mismatches),flush=True)
        for q in mismatches:print("  DIFFERENT:",q,flush=True)
        if parallel:
            for label in ("prepared_rules","typesense_lexical"):
                fn=modes[label]
                start=time.perf_counter()
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                    results=list(executor.map(lambda c:timed(fn,c),[c for _,c in workload]*2))
                seconds=time.perf_counter()-start
                print(f"{label} 4 concurrent workers: {len(results)} requests; {sum(ok for ms,ok in results)} checks passed; {len(results)/seconds:.1f} requests/s; p95 {audit.percentile95([ms for ms,ok in results]):.1f} ms",flush=True)
    print("Temporary index test finished:",len(rows),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size",type=int,default=10000)
    args=parser.parse_args()
    base=make_corpus(len(preview.public_rows()))
    if not len(base)<args.size<=10000:parser.error("--size must be above the base count and at most 10000")
    key=os.environ.get("SOCIAI_TYPESENSE_KEY")
    if not key:raise SystemExit("Set SOCIAI_TYPESENSE_KEY in the existing PowerShell session.")
    if not lab.request(lab.TS,"/health",timeout=3).get("ok"):raise SystemExit("Local Typesense not ready.")
    print("Lexical scale experiment. No BGE or Qwen calls; no production traffic.",flush=True)
    run_size(base,key)
    run_size(make_corpus(args.size,base),key,parallel=True)
    print("\nNot directly equivalent engines: rules parse natural language and decorate products; raw lexical uses title tokens, a supplied budget filter, and ID restoration. Generated items and regression hit@5 do not represent real customer traffic. No vectors, browser, API handler or production capacity claim.")
if __name__=="__main__":main()
