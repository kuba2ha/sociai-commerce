"""Opt-in local structured assortment preview. No network, fitment or order actions.

Separate from legacy search and indexes. A product category is not evidence of
compatibility. Demo fixtures are fictional; private rows require source notes.
"""
import json, math, os, re
from pathlib import Path
from functools import lru_cache
import discovery as d
import moto_domain as domain
import supplier_catalog
ROOT=Path(__file__).resolve().parent
SAMPLE=ROOT/"samples"/"structured_assortment.jsonl"
LOCAL=ROOT/"data"/"demo-source"/"structured_assortment.jsonl"
FIELDS={"sku","topic","name","brand","price","stock","sizes","specs","source","url","heads"}
SPEC_KEYS={"material","gender","season","construction","level","viscosity","oil_standard","fluid","tyre_size","chain_pitch","volume_l","heating","membrane","ventilation"}
# Explicit, finite grammar. Unknown residual text is never silently discarded.
LIMIT=re.compile(r"^(do|pod|max|maximalne)\s+(\d+(?:[.,]\d+)?)\s*(?:kc|czk|korun)\b")
SIZE=re.compile(r"^velikost\s+(xxxs|xxs|xs|s|m|l|xl|xxl|xxxl|2xl|3xl|\d{2})\b")
SPECS=(
 ("viscosity",r"\d{1,2}\s*w\s*-\s*\d{2}"),
 ("oil_standard",r"jaso\s*m[ab]2?"),
 ("fluid",r"dot\s*(?:5[.,]1|[345])"),
 ("tyre_size",r"\d{2,3}\s*/\s*\d{2,3}\s*(?:zr|r|b|-)\s*\d{2}"),
 ("level",r"(?:level|uroven)\s*[12]"),
 ("chain_pitch",r"(?:520|525|530)"),
 ("volume_l",r"\d{1,3}\s*(?:litru|litry|l)"),
)
ALLOWED_SPECS={"oil":{"viscosity","oil_standard"},"fluid":{"fluid"},"tyres":{"tyre_size"},"chain":{"chain_pitch"},"back_protector":{"level"},"hard_luggage":{"volume_l"},"soft_luggage":{"volume_l"}}
def enabled():return os.environ.get("SOCIAI_STRUCTURED_ASSORTMENT")=="1"
def canonical(key,value):
    s=d.norm(value)
    if key=="level":return re.sub(r"^(?:level|uroven)\s*","",s)
    if key=="volume_l":return re.sub(r"\s*(?:litru|litry|l)$","",s)
    if key=="fluid":s=s.replace(",",".")
    return re.sub(r"\s+","",s)
def load(path,demo=False):
    path=Path(path)
    if not path.is_file():return ()
    rows=[];seen=set()
    with path.open(encoding="utf-8-sig") as file:
        for i,line in enumerate(file,1):
            if not line.strip():continue
            try:
                x=json.loads(line)
                if not isinstance(x,dict) or set(x)-FIELDS:raise ValueError("unknown field")
                for k in ("sku","topic","name","brand","source"):
                    if not isinstance(x.get(k),str) or not x[k].strip():raise ValueError("missing "+k)
                topic=x["topic"]
                if topic not in domain.BY_ID or domain.BY_ID[topic][2]!="missing" or domain.BY_ID[topic][1] in ("service","vehicle"):raise ValueError("unsupported topic")
                heads=x.get("heads")
                if not isinstance(heads,list) or not heads or any(not isinstance(v,str) or domain.EXACT.get(d.norm(v))!=topic for v in heads):raise ValueError("invalid product-head aliases")
                sku=("DEMO-STRUCT-" if demo else "LOCAL-STRUCT-")+x["sku"]
                if sku in seen:raise ValueError("duplicate SKU")
                seen.add(sku)
                price=x.get("price");stock=x.get("stock")
                if price is not None and (type(price) not in (int,float) or not math.isfinite(price) or price<0):raise ValueError("invalid price")
                if stock is not None and (type(stock) is not int or stock<0):raise ValueError("invalid stock")
                sizes=x.get("sizes",[])
                if not isinstance(sizes,list) or any(not isinstance(v,str) or not v.strip() or "," in v for v in sizes):raise ValueError("invalid sizes")
                specs=x.get("specs",{})
                if not isinstance(specs,dict) or set(specs)-SPEC_KEYS or any(not isinstance(v,str) or not v.strip() for v in specs.values()):raise ValueError("invalid specs")
                if demo and x["brand"]!="SOCIAI LAB":raise ValueError("demo must use fictional brand")
                url=supplier_catalog.valid_url(x.get("url",""))
                if demo and url:raise ValueError("demo cannot link to real product")
                label=domain.BY_ID[topic][4][0]
                r=d.product(sku,x["name"]+(" (DEMO)" if demo else ""),x["brand"],topic,price,stock,"Fiktivní testovací údaje." if demo else "Lokální autorizovaný import.","synthetic_demo" if demo else "owner_upload",category_label=label,sizes=",".join(sizes),url=url,cart_allowed=False,image_kind="missing",attribute_source=x["source"],structured_specs=dict(specs),structured_heads=tuple(d.norm(v) for v in heads))
                rows.append(r)
            except (TypeError,ValueError,AttributeError) as e:
                raise ValueError(f"{path.name}: row {i}: {e}") from e
    return tuple(rows)
def stamp(path):
    try:
        s=path.stat();return s.st_mtime_ns,s.st_size
    except FileNotFoundError:return None
@lru_cache(maxsize=2)
def cached(sample_stamp,local_stamp):
    return load(LOCAL) if local_stamp is not None else load(SAMPLE,True)
def rows():return cached(stamp(SAMPLE),stamp(LOCAL))
def parse(topic,tail):
    tail=tail.strip().rstrip(".?!")
    filters={"price":None,"strict":False,"size":None,"specs":{}}
    while tail:
        m=LIMIT.match(tail)
        if m:
            if filters["price"] is not None:return None
            filters["price"]=float(m[2].replace(",","."));filters["strict"]=m[1]=="pod"
        else:
            m=SIZE.match(tail)
            if m:
                if filters["size"] is not None:return None
                filters["size"]=m[1].upper()
            else:
                for key,pattern in SPECS:
                    if key not in ALLOWED_SPECS.get(topic,set()):continue
                    m=re.match(r"^(?:"+pattern+r")(?=\s|$)",tail)
                    if m:
                        if key in filters["specs"]:return None
                        filters["specs"][key]=canonical(key,m[0]);break
                else:return None
        tail=tail[m.end():].strip()
    return filters
def search(topic,query,records):
    hit=domain.recognize(query)
    if not hit or hit[0]!=topic or hit[3]:return None
    f=parse(topic,hit[2])
    if f is None:return None
    matches=[]
    for row in records:
        if row["category"]!=topic or hit[1] not in row["structured_heads"]:continue
        p=row["price"]
        if f["price"] is not None and (p is None or p>f["price"] or f["strict"] and p==f["price"]):continue
        if f["size"] and f["size"] not in row["sizes"].upper().split(","):continue
        specs=row["structured_specs"]
        if any(k not in specs or canonical(k,specs[k])!=v for k,v in f["specs"].items()):continue
        item=dict(row,reason="Fiktivní parametry pro test." if row["source_kind"]=="synthetic_demo" else "Shoda s údaji lokálního importu; ověřte zdroj.",cart_allowed=False)
        matches.append(item)
    matches.sort(key=lambda r:(r["source_kind"]=="synthetic_demo",r["price"] is None,r["price"] or 0,r["sku"]))
    return matches[:24]
def preview(topic,query):
    if not enabled():return None
    data=rows()
    if not any(r["category"]==topic for r in data):return None
    return search(topic,query,data)
def main():
    data=rows()
    print("Structured records:",len(data),"topics:",len({r["category"] for r in data}))
    print("Fictional:",sum(r["source_kind"]=="synthetic_demo" for r in data),"local:",sum(r["source_kind"]=="owner_upload" for r in data))
    print("Local only; no fitment, real size confirmation or live stock guarantee.")
if __name__=="__main__":main()
