"""Isolated local search experiment, NOT customer recommendations.
Compare lexical vs hybrid retrieval on the same small public/synthetic sample.
Only fixed loopback endpoints; no OpenAI, no private XLSX, no shop actions.
"""
import json, os, time, math, uuid, statistics, urllib.request, urllib.error
import discovery as d
import supplier_catalog
import hybrid_policy as policy

TS="http://127.0.0.1:8108"
OL="http://127.0.0.1:11434"
MODEL="bge-m3"
CASES=[
 ("hemla do 2",{"modular","integral","open"},None,2000,False),
 ("vikloppna hemla",{"modular"},None,None,False),
 ("scropion",None,"scorpion",None,False),
 ("shrk do 5000",None,"shark",5000,False),
 ("zimni budna",{"jacket"},None,None,True),
 ("je mi zima na motorce",{"base","jacket","gloves","pants","neck"},None,None,True),
 ("hodne se potim v kombineze",{"base"},None,None,False),
 ("chci jezdit v desti",{"jacket","pants","gloves","boots"},None,None,False),
 ("helma na dalnici pro cloveka s brylemi",{"modular","integral"},None,None,False),
 ("LS2 ff 902",{"modular"},"ls2",None,False),
 ("termo pradllo",{"base"},None,None,False),
 ("rukavcie na zimu",{"gloves"},None,None,True),
]
def request(base,path,body=None,method=None,key=None,raw=False,timeout=60):
    data=None if body is None else (body.encode("utf-8") if raw else json.dumps(body,ensure_ascii=False,allow_nan=False).encode("utf-8"))
    headers={"Content-Type":"text/plain; charset=utf-8" if raw else "application/json"}
    if key:headers["X-TYPESENSE-API-KEY"]=key
    req=urllib.request.Request(base+path,data=data,headers=headers,method=method)
    # No proxies or redirects: this lab only talks to its own local processes.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(req,timeout=timeout) as r:
        text=r.read().decode("utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()] if raw else json.loads(text)
def embed(texts):
    if not texts:return []
    r=request(OL,"/api/embed",{"model":MODEL,"input":texts},timeout=180)
    vs=r.get("embeddings",[])
    if len(vs)!=len(texts) or not vs or not vs[0] or any(len(v)!=len(vs[0]) or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in vs):
        raise ValueError("Invalid embedding response")
    return vs
def corpus():
    rows=d.public_sample()+d.synthetic()+supplier_catalog.load(supplier_catalog.SAMPLE,public=True)
    return [{"lab_key":i,"id":r["sku"],"name":r["name"],"brand":r["brand"],"category":r["category"],"description":r["description"][:2000],"text":d.norm(" ".join([r["name"],r["brand"],r["category_label"],r["description"][:2000]])),"price":r["price"] if r["price"] is not None else -1,"winter":bool(r["winter"]),"glasses":bool(r["glasses"]),"source_kind":r["source_kind"]} for i,r in enumerate(rows)]
def schema(name,dim):
    return {"name":name,"fields":[{"name":"lab_key","type":"int32"},{"name":"name","type":"string"},{"name":"brand","type":"string","facet":True},{"name":"category","type":"string","facet":True},{"name":"text","type":"string"},{"name":"price","type":"float"},{"name":"winter","type":"bool","facet":True},{"name":"glasses","type":"bool","facet":True},{"name":"embedding","type":"float[]","num_dim":dim}]}
def search_params(name,q,vector=None):
    p={"collection":name,"q":d.norm(q),"query_by":"text","num_typos":2,"prefix":False,"enable_typos_for_numerical_tokens":False,"enable_typos_for_alpha_numerical_tokens":False,"per_page":5,"exclude_fields":"embedding,text","drop_tokens_threshold":1}
    if vector is not None:p["vector_query"]="embedding:("+json.dumps(vector,separators=(",",":"),allow_nan=False)+", k: 30, alpha: 0.5)"
    return p
def passes(row,case):
    q,cats,brand,budget,winter=case
    if cats and row.get("category") not in cats:return False
    if brand and d.norm(row.get("brand",""))!=brand:return False
    if budget is not None and (row.get("price") is None or not 0<=row["price"]<=budget):return False
    if winter and not row.get("winter"):return False
    if "brylemi" in q and not row.get("glasses"):return False
    if q=="LS2 ff 902" and "ff902" not in d.norm(row.get("name","")).replace(" ",""):return False
    return True
def measure(case,rows):
    # This measures only listed catalogue attributes; NOT suitability, fitment or purchase advice.
    return sum(passes(r,case) for r in rows[:5])/5
def reference_passes(row,case):
    # Additional reference evidence for open-ended use cases. This is separate
    # from the original category-only metric, not a human relevance judgement.
    if not passes(row,case):return False
    if "potim" in case[0]:return policy.evidence(row,"heat")
    if "desti" in case[0]:return policy.evidence(row,"rain")
    return True

def evaluate(case,results,corpus_rows):
    expected=sum(reference_passes(r,case) for r in corpus_rows)
    matches=sum(reference_passes(r,case) for r in results[:5])
    return {"expected":expected,"returned":len(results[:5]),
            "precision":matches/len(results[:5]) if results else None,
            "coverage":matches/min(5,expected) if expected else None,
            "bad":len(results[:5])-matches}

def guarded(name,q,rows,key):
    p=policy.plan(q,rows)
    allowed=policy.candidates(rows,p)
    if not allowed:return [],p
    # Exact model and fully constrained tiny candidate sets need no embedding.
    if p["model_tokens"] or len(allowed)<=5:
        return policy.rank_hits(allowed,allowed),p
    # Numeric lab identifiers are generated by corpus(), never supplied by a user.
    # This bounded ID prefilter is an experiment, not the production indexing scheme.
    params=search_params(name,p["text"],embed([p["text"]])[0])
    params["filter_by"]="lab_key:["+",".join(str(r["lab_key"]) for r in allowed)+"]"
    params["per_page"]=min(30,len(allowed))
    res=request(TS,"/multi_search",{"searches":[params]},key=key)["results"][0]
    if "error" in res:raise ValueError(res["error"])
    return policy.rank_hits([h["document"] for h in res.get("hits",[])],allowed),p

def main():
    key=os.environ.get("SOCIAI_TYPESENSE_KEY")
    if not key:raise SystemExit("Set SOCIAI_TYPESENSE_KEY in the local PowerShell session first.")
    if not request(TS,"/health").get("ok"):raise SystemExit("Local Typesense not ready.")
    rows=corpus()
    print("Public/synthetic records:",len(rows),flush=True)
    started=time.perf_counter()
    for i in range(0,len(rows),16):
        batch=rows[i:i+16]
        vectors=embed([r["name"]+" "+r["description"] for r in batch])
        for r,v in zip(batch,vectors):r["embedding"]=v
        print("Embedded",min(i+16,len(rows)),"/",len(rows),flush=True)
    name="sociai_lab_"+uuid.uuid4().hex[:12]
    created=False
    try:
        request(TS,"/collections",schema(name,len(rows[0]["embedding"])),key=key)
        created=True
        for i in range(0,len(rows),50):
            batch=rows[i:i+50]
            result=request(TS,"/collections/"+name+"/documents/import?action=create","\n".join(json.dumps(r,ensure_ascii=False,allow_nan=False) for r in batch),key=key,raw=True)
            if len(result)!=len(batch) or any(not r.get("success") for r in result):raise ValueError("Index import failed")
        print("Index build seconds:",round(time.perf_counter()-started,2),flush=True)
        scores={"rules":[],"lexical":[],"hybrid":[],"guarded":[]};times={k:[] for k in scores};coverage={k:[] for k in scores};precision={k:[] for k in scores};bad={k:0 for k in scores};no_evidence={k:[] for k in scores}
        for case in CASES:
            q=case[0]
            print("\nQUERY:",q,flush=True)
            for mode in scores:
                start=time.perf_counter()
                if mode=="rules":
                    # Use exactly the same public/synthetic source as the test index.
                    data=d.search(q,rows=d.public_sample()+d.synthetic()+supplier_catalog.load(supplier_catalog.SAMPLE,public=True))
                    result=data["results"][:5]
                elif mode=="guarded":
                    result,p=guarded(name,q,rows,key)
                else:
                    v=embed([q])[0] if mode=="hybrid" else None
                    res=request(TS,"/multi_search",{"searches":[search_params(name,q,v)]},key=key)["results"][0]
                    if "error" in res:raise ValueError(res["error"])
                    result=[h["document"] for h in res.get("hits",[])]
                ms=round((time.perf_counter()-start)*1000,1)
                score=measure(case,result);scores[mode].append(score);times[mode].append(ms)
                ev=evaluate(case,result,rows)
                if ev["coverage"] is not None:coverage[mode].append(ev["coverage"])
                elif result:no_evidence[mode].append(q)
                if ev["precision"] is not None:precision[mode].append(ev["precision"])
                bad[mode]+=ev["bad"]
                cov="N/A" if ev["coverage"] is None else f'{ev["coverage"]:.0%}'
                pre="N/A" if ev["precision"] is None else f'{ev["precision"]:.0%}'
                print(f"  {mode}: {score:.0%} legacy@5 | coverage {cov} | precision {pre} | {ms} ms | "+ " ; ".join(r["name"] for r in result),flush=True)
                if mode=="guarded":
                    print("    parsed:",json.dumps({k:sorted(v) if isinstance(v,set) else v for k,v in p.items() if k not in ("text","corrections")},ensure_ascii=False),flush=True)
        print("\nSUMMARY (attribute matches@5, not full relevance)")
        for mode in scores:
            c=f"{statistics.mean(coverage[mode]):.1%}" if coverage[mode] else "N/A"
            p=f"{statistics.mean(precision[mode]):.1%}" if precision[mode] else "N/A"
            print(f"{mode}: legacy {statistics.mean(scores[mode]):.1%}; evidence coverage {c}; nonempty precision {p}; mismatched hits {bad[mode]}; median {statistics.median(times[mode]):.1f} ms")
            if no_evidence[mode]:print("  results returned for evidence-empty queries:",", ".join(no_evidence[mode]))
        print("Coverage excludes cases with no reference evidence in the corpus. Precision excludes empty responses; inspect coverage and mismatched hits together. Real-product suitability is not measured.")
    finally:
        if created:
            try:request(TS,"/collections/"+name,method="DELETE",key=key)
            except Exception:print("Temporary lab collection not removed:",name)
if __name__=="__main__":main()
