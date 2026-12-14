"""Opt-in semantic clarification for unresolved public-demo searches.
No automatic product substitution or constraint relaxation.
"""
import functools,hashlib,json,math,os,re,threading
from pathlib import Path
import discovery as d
import hybrid_lab as lab
from semantic_intent import PROTOTYPES,unit,classify

CACHE=Path(__file__).resolve().parent/"local_snapshot"/"semantic_prototypes.json"
LOCK=threading.Lock()
CHOICES={
 "cold":"Co si vzít na moto když mi je zima",
 "heat":"Pod kombinézou jsem úplně propocený",
 "rain":"Co si obléct když venku prší",
 "beginner":"Co mám koupit když začínám jezdit",
 "glasses":"Jakou helmu mám hledat když nosím brýle",
}
CONSTRAINT=re.compile(r"\d|\b(?:bez|ne|nechci|nikoli|krome|neni|nejsem|nejsou|jen|pouze|nesmi|skladem|ihned|velikost\w*|xs|xl|xxl|damsk\w*|pansk\w*|detsk\w*|cern\w*|bil\w*|seda|sede|sedou|cerven\w*|modr\w*|karbon\w*|pinlock|homolog\w*|ece|levn\w*|drah\w*|rozpocet|cena|cenou|cenov\w*|misto|namisto|jine?\w*\s+nez|mimo|vyjma|nemusi|nemam\s+rad\w*|nesnasim)\b")
QUESTION=re.compile(r"\b(?:co|jak|jakou|jaky|jake|ktera|kterou|porad\w*|potrebu\w*|mam|jsem|mi|me|chci|hledam|zacin\w*|teprve|byvam)\b")
OUTSIDE=re.compile(r"\b(?:objednav\w*|zasilk\w*|prodejn\w*|reklamac\w*|vratit|doraz\w*|cistit|vycist\w*|prani|pere|dobit|nabij\w*|olej\w*|servis\w*|technick\w*\s+kontrol\w*)\b")

def enabled():
    return os.environ.get("SOCIAI_SEMANTIC_SUGGESTIONS")=="1"

def question_like(q):
    s=d.norm(q)
    return len(s.split())>=4 and bool(QUESTION.search(s))

def eligible(q,rows):
    s=d.norm(q)
    if not question_like(q) or CONSTRAINT.search(s) or OUTSIDE.search(s):return False
    f=d.intent(s)
    if any(f[k] for k in ("part","negative","strict_weight","stock","size","homologation")) or f["max_price"] is not None:return False
    words=set(re.findall(r"[a-z0-9]+",s))
    brands={d.norm(r["brand"]) for r in rows}
    return not any(b in words or (len(b)>3 and any(len(w)>=3 and b.startswith(w) for w in words)) for b in brands)

def signature():
    return hashlib.sha256(json.dumps(PROTOTYPES,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def model_digest():
    for m in lab.request(lab.OL,"/api/tags",timeout=3).get("models",[]):
        if m.get("name",m.get("model")) in (lab.MODEL,lab.MODEL+":latest"):
            digest=m.get("digest")
            if isinstance(digest,str) and digest:return digest
    raise ValueError("BGE-M3 model identity unavailable")

def prepare():
    digest=model_digest()
    labels=[label for label,examples in PROTOTYPES.items() for _ in examples]
    texts=[x for examples in PROTOTYPES.values() for x in examples]
    vectors=lab.embed(texts)
    grouped={label:[] for label in PROTOTYPES}
    for label,v in zip(labels,vectors):grouped[label].append(unit(v))
    payload={"signature":signature(),"digest":digest,"vectors":grouped}
    CACHE.parent.mkdir(parents=True,exist_ok=True)
    tmp=CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload,allow_nan=False),encoding="utf-8")
    tmp.replace(CACHE)
    load_cached.cache_clear()
    return len(vectors)

@functools.lru_cache(maxsize=1)
def load_cached():
    data=json.loads(CACHE.read_text(encoding="utf-8"))
    if data["signature"]!=signature() or data["digest"]!=model_digest():raise ValueError("Rebuild semantic prototype cache")
    p=data["vectors"]
    if set(p)!=set(PROTOTYPES):raise ValueError("Invalid prototype labels")
    dims=set()
    for label,vs in p.items():
        if len(vs)!=len(PROTOTYPES[label]):raise ValueError("Invalid prototype count")
        for v in vs:
            unit(v)
            dims.add(len(v))
    if len(dims)!=1:raise ValueError("Invalid vector dimensions")
    return p

def predict(q):
    p=load_cached()
    vectors=lab.request(lab.OL,"/api/embed",{"model":lab.MODEL,"input":[q]},timeout=3)["embeddings"]
    if len(vectors)!=1:raise ValueError("Invalid query embedding")
    return classify(vectors[0],p)

def choices(prediction):
    label,similarity,margin,runnerup=prediction
    if label not in CHOICES or not math.isfinite(similarity) or not math.isfinite(margin) or similarity<.63:
        return []
    # The model can ONLY suggest a fresh query. Never assume a need.
    # Low margin permits a second candidate; "other" is not a shopping intent.
    labels=[label]
    if margin<.05 and runnerup in CHOICES and runnerup!=label:labels.append(runnerup)
    return [CHOICES[k] for k in labels]

def clarify(query,baseline):
    if not LOCK.acquire(blocking=False):
        return dict(baseline,ai_available=False,ai_status="busy")
    try:
        options=choices(predict(query))
    except Exception:
        return dict(baseline,ai_available=False,ai_status="fallback")
    finally:LOCK.release()
    if not options:return dict(baseline,ai_available=False)
    return dict(baseline,ai_available=False,ai_status="suggestions",engine="semantic_choices",
        suggestions=options,clarification="Myslíte některou z těchto potřeb?",
        advice="AI navrhuje nové obecné hledání. Původní upřesnění se nepřenáší; můžete také upravit vlastní dotaz.")

if __name__=="__main__":
    print("Prepared local semantic prototypes:",prepare(),flush=True)
