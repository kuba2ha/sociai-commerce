"""Fresh diagnostic queries frozen before tuning Smart Routing.
Generated name variants are intentionally not human relevance labels.
No private imports, shop writes, cloud calls, or index changes.
"""
import argparse
import random
import re
import statistics
from collections import defaultdict
from unittest.mock import patch
import performance_audit as audit

SEED=20261211
# Target anchors manually derived from the existing public catalogue, not search hits.
# Keep product identifiers intact in the generated misspellings.
ANCHORS=[
 ("MV-1169099","nox titanova"),
 ("MV-1256711","ls2 ff902 scope"),
 ("MV-1278979","apex mt300 bila"),
 ("MV-1281960","nolan classico"),
 ("MV-1197194","cassida modulo carbon"),
 ("MV-1002442","schuberth c5"),
 ("MV-1093915","schuberth e2"),
 ("MV-1159681","ls2 airflow"),
 ("MV-1095840","cassida handy"),
 ("MV-1131064","scorpion exo evo"),
 ("MV-1274659","shark ridill blank"),
 ("MV-1280563","richa gotham"),
 ("MV-1093689","ixs lorin"),
 ("MV-376533","alpinestars ride tech winter"),
 ("MV-1197190","rebelhorn summit winter"),
 ("MV-1180972","rst adventure"),
 ("MV-1376235","sixs bt ts1l light"),
 ("MV-1375306","sixs bt ts2l light"),
 ("MV-1377036","sixs stxl light"),
 ("MV-851209","rst coolmax"),
]
ADVICE=[
 ("cold","Po delší jízdě mám úplně zmrzlé ruce a tělo, co si obléct?",None),
 ("cold","Jak se na motorce v chladném počasí zahřát?",None),
 ("cold","Na motorce je mi kosa, poraďte výbavu",None),
 ("heat","V létě se pod kombinézou hodně přehřívám, co pomůže?",None),
 ("heat","Potřebuji spodní vrstvu, ve které nebudu tolik zpocený",None),
 ("heat","Na okruhu ze mě teče pot, co si mám vzít pod kombinézu?",None),
 ("rain","Když mě cestou zastihne déšť, co na sebe?",None),
 ("rain","Poradíte oblečení, abych na motorce nepromokl?",None),
 ("rain","Bývám po jízdě úplně mokrý, jakou výbavu pořídit?",None),
 ("beginner","Koupil jsem první motorku a nemám žádnou výbavu",None),
 ("beginner","Co všechno potřebuji, než poprvé vyjedu na motorce?",None),
 ("beginner","Jsem začátečník, jak mám vybírat motooblečení?",None),
 ("glasses","Mám dioptrické brýle a hledám přilbu na delší jízdy",None),
 ("glasses","Která přilba se hodí, když nosím brýle?",None),
 ("glasses","Potřebuju helmu, do které se mi vejdou dioptrické brýle",None),
]
CHECKS=[
 ("budget","přilba maximálně 2500 Kč",2500),
 ("budget","helma do 4000 kc",4000),
 ("unknown","ls2 ff909",None),
 ("unknown","apex mt399",None),
 ("unknown","scorpion exo932",None),
]

def edit_options(words):
    """Single letter deletion or adjacent transposition; no edits to codes."""
    out=set()
    for i,w in enumerate(words):
        if not w.isalpha() or len(w)<4:continue
        for j in range(len(w)):
            v=w[:j]+w[j+1:]
            out.add(tuple(words[:i])+ (v,)+tuple(words[i+1:]))
        for j in range(len(w)-1):
            if w[j]==w[j+1]:continue
            v=w[:j]+w[j+1]+w[j]+w[j+2:]
            out.add(tuple(words[:i])+(v,)+tuple(words[i+1:]))
    return sorted(out)

def name_cases(seed=SEED):
    rng=random.Random(seed)
    used={audit.d.norm(q) for _,q,_ in audit.CASES}
    result=[]
    for sku,anchor in ANCHORS:
        words=tuple(anchor.split())
        one=edit_options(words)
        prefix=[]
        for i,w in enumerate(words):
            if w.isalpha() and len(w)>=4:
                for n in range(3,len(w)):
                    prefix.append(words[:i]+(w[:n],)+words[i+1:])
        two=set()
        for v in one:
            two.update(edit_options(v))
        # Ensure "two edits" cannot simply cancel one another or equal a one-edit variant.
        two.difference_update(one)
        two.discard(words)
        for group,options in (("prefix",prefix),("one_edit",one),("two_edits",sorted(two))):
            choices=sorted({" ".join(v) for v in options}-used-{anchor})
            if not choices:raise ValueError("No unused variant for "+sku+" "+group)
            q=rng.choice(choices);used.add(q)
            result.append((group,("name",q,{sku})))
    return result

def strict_score(case,response):
    if not audit.score(case,response):return False
    if case[0]=="heat":return all(not r["winter"] for r in response["results"])
    return True

def cases():
    return name_cases()+[("advice_"+c[0],c) for c in ADVICE]+[("checks",c) for c in CHECKS]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ai",action="store_true",help="Allow actual optional LLM second pass for the 15 advice queries only.")
    args=parser.parse_args()
    audit.preflight()
    rows=tuple(audit.advisor.public_rows())
    records=[]
    print("Frozen suite:",len(cases()),"queries; seed",SEED,"; AI second pass on advice:",args.ai,flush=True)
    with patch("discovery.catalogue",return_value=rows):
        for group,case in cases():
            r=audit.measure(case,"smart",second_pass=args.ai and group.startswith("advice_"),scorer=strict_score)
            records.append((group,case,r))
            print(f"{'OK' if r['ok'] else 'FAIL'} [{group}] {case[1]} | first {r['first_ms']:.1f} ms | total {r['total_ms']:.1f} ms | {r['engine']}",flush=True)
            if not r["ok"]:
                print("   expected:",sorted(case[2]) if case[0]=="name" else case[0],flush=True)
                print("   actual:"," ; ".join(r["top"]) or "(none)",flush=True)
                if r["options"]:print("   choices:",r["options"],flush=True)
                if r["needs_ai"]:print("   optional second pass available",flush=True)
    groups=defaultdict(list)
    for group,case,r in records:groups[group].append(r)
    print("\nSUMMARY — fresh diagnostic suite, not production relevance",flush=True)
    for group,items in groups.items():
        print(f"{group}: {sum(r['ok'] for r in items)}/{len(items)}; median first {statistics.median(r['first_ms'] for r in items):.1f} ms; p95 first {audit.percentile95([r['first_ms'] for r in items]):.1f} ms")
    names=[r for g,c,r in records if c[0]=="name"]
    advice=[r for g,c,r in records if g.startswith("advice_")]
    print(f"Name hit@5: {sum(r['ok'] for r in names)}/{len(names)} ({sum(r['ok'] for r in names)/len(names):.1%})")
    print(f"Advice attribute checks: {sum(r['ok'] for r in advice)}/{len(advice)}")
    print("First pass p95:",round(audit.percentile95([r["first_ms"] for g,c,r in records]),1),"ms")
    print("Settled p95 for tested mode:",round(audit.percentile95([r["total_ms"] for g,c,r in records]),1),"ms")
    print("Unresolved name queries with optional AI:",sum(r["needs_ai"] and not r["ok"] for r in names))
    print("No browser timing. Exact target may not be uniquely inferable after truncation. Generated typos are a stress test, not customer traffic. No changes were made to ranking.")
if __name__=="__main__":main()
