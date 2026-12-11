"""Independent, read-only MotoVsem sample. No live inventory, no crawling."""
import csv
from pathlib import Path
import app as core

SAMPLE=Path(__file__).resolve().parent/'samples'/'motovsem.csv'

def products():
    with SAMPLE.open(encoding='utf-8',newline='') as f:
        rows=list(csv.DictReader(f))
    for r in rows:
        r['price']=float(r['price'])
        r['stock']=int(r['stock']) if r['stock'] else None
    return rows

def search(query,model=''):
    import ai_search
    import re
    rows=products()
    normalized=ai_search.normalize(query)
    candidates,hard=ai_search.shortlist(query,rows)
    def local(local_model=''):
        # Keep hard constraints, but preserve ordinary text matching.
        text=re.sub(r"\b(?:do|pod|maximalne|nejvyse)\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gramu|gram)\b"," ",normalized)
        f=core.parse(text)
        for k in ('categories','helmet','max_price','min_price','homologation','size','in_stock'):
            if k in hard:f[k]=hard[k]
        d=core.search_filters(query,f,local_model,record=False,catalog=candidates)
        if hard.get('max_weight_g') is not None and not d['results'] and not f['words']:
            ordered=sorted(candidates,key=lambda r:r['price'])
            d.update(results=ordered,total=len(ordered))
        d['filters']=hard
        return d
    if model=='openai':
        d=ai_search.search(query,rows,lambda:local())
    else:
        d=local(model)
    if hard.get('max_price') is not None:
        d['message']+=f" Rozpočet: {hard['max_price']:g} Kč."
    if not d['results']:
        d['message']+=" Vzorek není kompletní katalog MotoVšem."
    return d
