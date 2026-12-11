"""Opt-in local hybrid preview. No cloud calls or live shop actions.

Index only the public/synthetic benchmark corpus. Private local imports stay in
the existing rule search. Build explicitly, never in the request handler.
"""
import hashlib, json, os, re, time, math, functools
import discovery as d
import hybrid_lab as lab
import hybrid_policy as policy
import supplier_catalog
import discovery_photos

VERSION="v1"
def enabled():
    return os.environ.get("SOCIAI_HYBRID_PREVIEW")=="1"

def public_rows():
    return d.public_sample()+d.synthetic()+supplier_catalog.load(supplier_catalog.SAMPLE,public=True)

@functools.lru_cache(maxsize=1)
def dataset():
    rows=lab.corpus()
    digest=hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
    return "sociai_preview_"+VERSION+"_"+digest,rows

def build():
    key=os.environ.get("SOCIAI_TYPESENSE_KEY")
    if not key:raise SystemExit("Set SOCIAI_TYPESENSE_KEY in the same PowerShell session.")
    name,rows=dataset()
    existing=lab.request(lab.TS,"/collections",key=key)
    for c in existing:
        if c.get("name")==name:
            if c.get("num_documents")==len(rows):
                print("Index ready:",name,len(rows));return
            raise SystemExit("Incomplete preview index: "+name+". Do not delete other collections; inspect this index first.")
    created=False
    try:
        # Derive dimensionality from the actual local model response.
        first=lab.embed([rows[0]["name"]+" "+rows[0]["description"]])
        lab.request(lab.TS,"/collections",lab.schema(name,len(first[0])),key=key)
        created=True
        for i in range(0,len(rows),16):
            batch=rows[i:i+16]
            vectors=lab.embed([r["name"]+" "+r["description"] for r in batch])
            data=[dict(r,embedding=v) for r,v in zip(batch,vectors)]
            result=lab.request(lab.TS,"/collections/"+name+"/documents/import?action=create",
                "\n".join(json.dumps(r,ensure_ascii=False,allow_nan=False) for r in data),key=key,raw=True)
            if len(result)!=len(batch) or any(not r.get("success") for r in result):raise ValueError("Preview index import failed")
            print("Indexed",min(i+16,len(rows)),"/",len(rows),flush=True)
        print("Index ready:",name,len(rows))
    except BaseException:
        if created:
            try:lab.request(lab.TS,"/collections/"+name,method="DELETE",key=key)
            except Exception:print("Incomplete preview index:",name)
        raise

def semantic_intent(q,p):
    return p["use"] in ("heat","rain") or bool(p["glasses"] and re.search(r"\bdalnic\w*\b",q))

def residual_words(p):
    """Remove only recognised use-case language; preserve other requested terms."""
    words=d.intent(p["corrected"])["words"]
    # Numeric model tokens and recognised brands already have hard checks.
    noise=re.compile(r"^(?:potim|potit|poceni|potu|propoc\w*|odvod|odvadi|hork\w*|prodysn\w*|odvetr\w*|kombinez\w*|dest\w*|prsi|prset|nepromok\w*|vodotesn\w*|waterproof|vodoodol\w*|vodeodol\w*|dalnic\w*|chci|potrebuji|hledam|mam|jezdit|jezdim|jizd\w*|clovek\w*|hodne|dost|casto|velmi|silne|uplne|naprosto|totalne|strasne|cely|cela|cele|jsem|byvam|ve|pri|pod|pro|na|do|se|aby|mi|je|v|s)$")
    return [w for w in words if w not in p["brands"] and w not in p["model_tokens"] and not noise.fullmatch(w)]

def semantic_candidates(q,p,rows):
    # Explicit constraints remain conjunctive. Only known use-case phrases expand.
    terms=residual_words(p)
    return [r for r in policy.candidates(rows,p) if d.score(dict(r,sku=r["id"]),terms) is not None]

def rank(name,q,allowed,key):
    if not allowed:return []
    if len(allowed)<=5:return policy.rank_hits(allowed,allowed)
    # No external network and bounded waits; return original eligible rows only.
    v=lab.request(lab.OL,"/api/embed",{"model":lab.MODEL,"input":[q]},timeout=3)["embeddings"][0]
    if not v or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):raise ValueError("Invalid local vector")
    params=lab.search_params(name,q,v)
    params["filter_by"]="lab_key:["+",".join(str(r["lab_key"]) for r in allowed)+"]"
    params["per_page"]=min(30,len(allowed))
    data=lab.request(lab.TS,"/multi_search",{"searches":[params]},key=key,timeout=2)["results"][0]
    if "error" in data:raise ValueError("Local retrieval failed")
    lookup={r["id"]:r for r in allowed}
    out=[];seen=set()
    for hit in data.get("hits",[]):
        i=hit.get("document",{}).get("id")
        if i in lookup and i not in seen:out.append(lookup[i]);seen.add(i)
    out.sort(key=lambda r:r["source_kind"]!="public_demo")
    return out[:24]

def search(query,baseline):
    """Use hybrid only inside the existing eligibility boundary, or a narrow
    evidence-driven use case. Unknown constraints keep the original behaviour."""
    if not enabled():return baseline
    start=time.perf_counter()
    name,rows=dataset()
    key=os.environ.get("SOCIAI_TYPESENSE_KEY")
    if not key:return dict(baseline,engine="rules_fallback")
    p=policy.plan(query,rows)
    if p["blocked"]:return dict(baseline,engine="rules")
    # Keep private rows and their exact constraints on the original search path.
    if any(r["source_kind"]=="owner_upload" for r in baseline["results"]):
        return dict(baseline,engine="rules_private")
    semantic=semantic_intent(p["corrected"],p)
    if semantic:
        allowed=semantic_candidates(query,p,rows)
    else:
        ids={r["sku"] for r in baseline["results"]}
        allowed=[r for r in policy.candidates(rows,p) if r["id"] in ids]
        # Never replace an exact/ordinary query by an unrelated dense result.
        if len(allowed)!=len(ids) or not allowed or p["model_tokens"]:
            return dict(baseline,engine="rules")
    if not allowed:
        if semantic:return dict(baseline,results=[],total=0,advice="",message="V prezentačním katalogu chybí doložená shoda. Upřesněte požadavek.",engine="guarded_evidence")
        return baseline
    try:
        selected=rank(name,p["text"],allowed,key)
    except Exception:
        selected=[]
    engine="guarded_evidence" if len(allowed)<=5 else "guarded_preview"
    if not selected:
        if not semantic:return dict(baseline,engine="rules_fallback")
        selected=sorted(allowed,key=lambda r:r['source_kind']!='public_demo')[:24]
        engine="guarded_local_fallback"
    if semantic:
        seen={r["id"] for r in selected}
        # For this mixed-source local demo, include public evidence candidates even
        # if synthetic near-duplicates filled the retrieved window.
        selected=list(selected)+[r for r in allowed if r["source_kind"]=="public_demo" and r["id"] not in seen]
        selected.sort(key=lambda r:r["source_kind"]!="public_demo")
    source={r["sku"]:r for r in public_rows()}
    prior={r["sku"]:r for r in baseline["results"]}
    results=[]
    for hit in selected:
        r=source[hit["id"]]
        # Restore full trusted product attributes, URLs and provenance.
        item=discovery_photos.decorate(dict(r))
        item["description"]=r["description"][:650]
        item["reason"]=prior.get(r["sku"],{}).get("reason","Shoda s katalogovými atributy")
        if semantic:item["reason"]=("Popis uvádí prodyšnost nebo odvod potu" if p["use"]=="heat" else "Popis uvádí ochranu proti vodě" if p["use"]=="rain" else "Popis uvádí přípravu pro brýle")+(" · fiktivní vlastnost" if r["source_kind"]=="synthetic_demo" else " · údaj z katalogu")
        results.append(item)
    # Keep all baseline candidates on the ordinary path, in original order if omitted.
    if not semantic:
        seen={r["sku"] for r in results}
        results.extend(r for r in baseline["results"] if r["sku"] not in seen)
        # Real public records from the original eligible list must not disappear
        # behind a batch of synthetic candidates returned by the vector index.
        results.sort(key=lambda r:r["source_kind"]!="public_demo")
    return dict(baseline,results=results[:24],total=len(allowed) if semantic else baseline["total"],
        advice="" if semantic else baseline.get("advice",""),
        message="Lokální prezentační katalog; údaje o vhodnosti a skladovosti nejsou ověřené." if semantic else baseline["message"],
        filters=baseline["filters"]|{"categories":sorted(p["categories"]),"winter":p["winter"]},
        engine=engine,elapsed_ms=baseline.get("elapsed_ms",0)+round((time.perf_counter()-start)*1000))

if __name__=="__main__":build()
