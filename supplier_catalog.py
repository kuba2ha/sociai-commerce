"""Read authorized normalized local supplier CSV; no network or order actions."""
import csv, math, re
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
SAMPLE=ROOT/'samples/supplier_public.csv'
LOCAL=ROOT/'data/demo-source/supplier.csv'
REQUIRED={'supplier','sku','name','brand','category'}
def valid_url(value):
    if not value:return ''
    u=urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Pouze HTTPS adresa bez prihlasovacich udaju.')
    return value
def load(path,public=False):
    import discovery as d
    path=Path(path)
    if not path.is_file():return []
    rows=[];seen=set()
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not REQUIRED.issubset(reader.fieldnames or []):raise ValueError('Dodavatelsky CSV: chybi povinne sloupce.')
        for n,r in enumerate(reader,2):
            try:
                def v(k):return (r.get(k) or '').strip()
                if not all(v(k) for k in REQUIRED):raise ValueError('Prazdne povinne pole.')
                supplier=v('supplier');cat=v('category')
                if cat not in d.LABELS or cat=='helmet':raise ValueError('Neznama produktova kategorie.')
                sku='SUP-'+re.sub(r'[^a-z0-9]+','-',d.norm(supplier)).strip('-')+'-'+v('sku')
                if sku in seen:raise ValueError('Duplicitni SKU.')
                seen.add(sku)
                price=float(v('price_czk_vat').replace(' ','').replace(',','.')) if v('price_czk_vat') else None
                if price is not None and (not math.isfinite(price) or price<0):raise ValueError('Neplatna cena.')
                stock=int(v('stock')) if v('stock') else None
                if stock is not None and stock<0:raise ValueError('Neplatny sklad.')
                url=valid_url(v('url'));image=valid_url(v('image_url'))
                if public and not url:raise ValueError('Verejny vzorek vyzaduje zdroj.')
                rows.append(d.product(sku,v('name'),v('brand'),cat,price,None if public else stock,v('description'),'public_demo' if public else 'owner_upload',
                    supplier=supplier,source_note='Dodavatelsky vzorek, nikoli nabidka MotoVsem',winter=bool(v('winter_evidence')),winter_evidence=v('winter_evidence'),url=url,image_url=image,sizes=v('sizes'),pn=v('sku')))
            except (TypeError,ValueError) as e:raise ValueError(f'{path.name}, radek {n}: {e}') from e
    return rows
def stamp():
    return LOCAL.stat().st_mtime_ns if LOCAL.is_file() else -1
def public_fitment(model,year,part,budget=None,strict=False):
    import discovery as d
    if model!='mt07' or not 2014<=year<=2024 or part not in ('accessories','mount'):return []
    price=2359
    if budget is not None and (price>budget or strict and price==budget):return []
    return [d.product('SUP-motopoint-140.7108N','PUIG 7108N – nastavitelný držák SPZ','PUIG','mount',price,None,'Dodavatel uvádí Yamaha MT-07 700, 2014–2024. Před nákupem ověřte konkrétní variantu a montáž.','public_demo',
        supplier='Motopoint',category_label='Držáky',url='https://motopoint.cz/produkt/nastavitelny-drzak-spz-puig-7108n-cerny-210563',fitment_kind='supplier_reference',cart_allowed=False,reason='Kompatibilita uvedená dodavatelem; ověřit variantu',image_kind='missing')]
