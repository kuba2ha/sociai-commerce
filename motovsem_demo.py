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
    f=core.parse(query)
    return core.search_filters(query,f,model,record=False,catalog=products())
