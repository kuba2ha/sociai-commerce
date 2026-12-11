"""SOCIAI catalog search foundation: local SQLite FTS5, verified fitment.
Not the production public API. Import trusted catalog JSONL offline.
"""
import argparse, json, math, os, re, sqlite3, tempfile, unicodedata
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
DB=ROOT/'catalog_index.sqlite3'
COLD_GROUPS=('base_layer','jacket','gloves','balaclava','neck_warmer','pants','socks','mid_layer')
PART_GROUPS={'brake_pads','oil_filter','air_filter','chain_kit','battery','windscreen','mount','spare_part'}

def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c))))
def schema(c):
    c.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE products(id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, brand TEXT NOT NULL, price REAL NOT NULL, winter INTEGER NOT NULL, gender TEXT NOT NULL, stock INTEGER, source TEXT NOT NULL, image TEXT NOT NULL, description TEXT NOT NULL);
    CREATE INDEX category_winter_price ON products(category,winter,price);
    CREATE INDEX price_idx ON products(price);
    CREATE TABLE vehicles(id TEXT PRIMARY KEY, label TEXT NOT NULL, year INTEGER NOT NULL);
    CREATE TABLE vehicle_aliases(alias TEXT NOT NULL, vehicle_id TEXT NOT NULL REFERENCES vehicles(id), PRIMARY KEY(alias,vehicle_id));
    CREATE TABLE fitment(vehicle_id TEXT NOT NULL REFERENCES vehicles(id), product_id TEXT NOT NULL REFERENCES products(id), source TEXT NOT NULL, PRIMARY KEY(vehicle_id,product_id));
    CREATE INDEX fitment_product ON fitment(product_id);
    CREATE VIRTUAL TABLE search_fts USING fts5(product_id UNINDEXED, title, brand, description, aliases, tokenize='unicode61 remove_diacritics 2');
    """)
def checked_url(x):
    x=str(x or '')
    if x:
        u=urlsplit(x)
        if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Expected public HTTPS URL')
    return x
def require_text(x,key):
    s=x.get(key)
    if not isinstance(s,str) or not s.strip():raise ValueError('Missing '+key)
    return s.strip()
def build(source,target=DB):
    """JSONL records: vehicles first, then products, then fitment rows.
    Build a separate DB, replace target only after a successful complete import.
    Stop the local app before replacing the index, especially on Windows.
    """
    target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='sociai-index-',suffix='.sqlite3',dir=target.parent);os.close(fd)
    counts={'vehicle':0,'product':0,'fitment':0}
    try:
        with sqlite3.connect(tmp) as c:
            schema(c)
            with open(source,encoding='utf-8-sig') as f:
                for num,line in enumerate(f,1):
                    if not line.strip():continue
                    try:
                        r=json.loads(line);kind=r['type']
                        if kind=='vehicle':
                            i=require_text(r,'id');label=require_text(r,'label');year=r['year']
                            if type(year)!=int or not 1900<=year<=2100:raise ValueError('Invalid year')
                            c.execute('INSERT INTO vehicles VALUES (?,?,?)',(i,label,year))
                            aliases=r.get('aliases',[])
                            if not isinstance(aliases,list) or any(not isinstance(a,str) for a in aliases):raise ValueError('Invalid aliases')
                            for a in {norm(v) for v in aliases+[label] if norm(v)}:
                                c.execute('INSERT INTO vehicle_aliases VALUES (?,?)',(a,i))
                        elif kind=='product':
                            i=require_text(r,'id');name=require_text(r,'name');category=require_text(r,'category');price=r['price']
                            if type(price) not in (int,float) or not math.isfinite(price) or price<0:raise ValueError('Invalid price')
                            winter=r.get('winter',False);stock=r.get('stock');gender=r.get('gender','unknown')
                            if type(winter)!=bool or (winter and not require_text(r,'winter_evidence')):raise ValueError('Winter evidence missing')
                            if stock is not None and (type(stock)!=int or stock<0):raise ValueError('Invalid stock')
                            if gender not in ('unknown','men','women','unisex','kids'):raise ValueError('Invalid gender')
                            brand=str(r.get('brand',''));desc=str(r.get('description',''))
                            c.execute('INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?)',(i,name,category,brand,price,int(winter),gender,stock,checked_url(r.get('source')),checked_url(r.get('image')),desc))
                            aliases=r.get('aliases',[])
                            if not isinstance(aliases,list) or any(not isinstance(a,str) for a in aliases):raise ValueError('Invalid aliases')
                            c.execute('INSERT INTO search_fts VALUES (?,?,?,?,?)',(i,norm(name),norm(brand),norm(desc),' '.join(norm(a) for a in aliases)))
                        elif kind=='fitment':
                            c.execute('INSERT INTO fitment VALUES (?,?,?)',(require_text(r,'vehicle_id'),require_text(r,'product_id'),require_text(r,'source')))
                        else:raise ValueError('Unknown record type')
                        counts[kind]+=1
                    except Exception as exc:raise ValueError(f'Line {num}: {exc}') from exc
            if not counts['product']:raise ValueError('No products')
            c.execute("INSERT INTO search_fts(search_fts) VALUES('optimize')")
        # Explicit close before rename (Windows).
        c.close();os.replace(tmp,target)
        return counts
    except Exception:
        try:c.close()
        except Exception:pass
        Path(tmp).unlink(missing_ok=True)
        raise

def intent(query):
    s=norm(query)
    cold=bool(re.search(r'\b(?:zim\w*|chlad\w*|tepl\w*|zateplen\w*|mraz\w*|termopradl\w*)\b',s))
    cat=[]
    groups=[('jacket',r'\b(?:bund\w*|jackets?)\b'),('base_layer',r'\b(?:termopradl\w*|funkcni pradl\w*|spodni pradl\w*|termotr\w*)\b'),('gloves',r'\brukavic\w*\b'),('balaclava',r'\bkukl\w*\b'),('neck_warmer',r'\bnakrcnik\w*\b'),('pants',r'\bkalhot\w*\b'),('socks',r'\bponozk\w*\b'),('brake_pads',r'\b(?:brzdov\w*\s+destick\w*|brzdov\w*\s+oblozen\w*)\b'),('oil_filter',r'\bolejov\w*\s+filtr\w*\b'),('air_filter',r'\bvzduchov\w*\s+filtr\w*\b'),('chain_kit',r'\bretezov\w*\s+sad\w*\b'),('battery',r'\b(?:bateri\w*|akumulator\w*)\b'),('windscreen',r'\b(?:plexi|vetrn\w*\s+stit\w*)\b')]
    for k,pattern in groups:
        if re.search(pattern,s):cat.append(k)
    if cold and not cat:cat=list(COLD_GROUPS)
    # "do 2" means 2,000 only without an explicit unit.
    raw=''.join(c for c in unicodedata.normalize('NFKD',query.lower()) if not unicodedata.combining(c))
    m=re.search(r'\b(?:do|maximalne|max)\s*(\d+(?:[.,]\d+)?(?:[ \u00a0]\d{3})*)(?:\s*(tisic(?:e|u)?|k|kc|korun|kg|g|gramu|cm|mm)\b)?',raw)
    budget=None
    if m and m[2] not in ('kg','g','gramu','cm','mm'):
        budget=float(m[1].replace(' ','').replace('\u00a0','').replace(',','.'))
        if m[2] in ('tisic','tisice','tisicu','k') or (not m[2] and 0<budget<100):budget*=1000
    gender='women' if re.search(r'\b(?:damsk\w*|pro zen\w*)\b',s) else 'men' if re.search(r'\b(?:pansk\w*|pro muz\w*)\b',s) else None
    return {'categories':cat,'winter':cold,'max_price':budget,'gender':gender,'stock':bool(re.search(r'\bskladem\b',s)) and not bool(re.search(r'\b(?:i neskladem|nemusi byt skladem)\b',s))}

def resolve_vehicle(c,query,vehicle_id=None):
    if vehicle_id:
        r=c.execute('SELECT id,label,year FROM vehicles WHERE id=?',(vehicle_id,)).fetchone()
        return [dict(r)] if r else []
    words=norm(query).split()[:40]
    spans={ ' '.join(words[i:i+j]) for i in range(len(words)) for j in range(1,min(5,len(words)-i)+1)}
    if not spans:return []
    values=sorted(spans)
    sql='SELECT v.id,v.label,v.year,a.alias FROM vehicle_aliases a JOIN vehicles v ON v.id=a.vehicle_id WHERE a.alias IN ('+','.join('?'*len(values))+')'
    rows=c.execute(sql,values).fetchall()
    if not rows:return []
    longest=max(len(r['alias'].split()) for r in rows)
    years={int(w) for w in words if len(w)==4 and w.isdigit() and 1900<=int(w)<=2100}
    return list({r['id']:{'id':r['id'],'label':r['label'],'year':r['year']} for r in rows if len(r['alias'].split())==longest and (not years or r['year'] in years)}.values())

def search(query,vehicle_id=None,limit=24,db=DB):
    query=str(query).strip()
    if not 1<=len(query)<=500:raise ValueError('Dotaz musí mít 1–500 znaků.')
    if not Path(db).is_file():return {'results':[],'total':0,'message':'Index není vytvořen. Importujte katalog.','filters':{},'vehicle_options':[]}
    limit=max(1,min(int(limit),50));f=intent(query)
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row
        options=resolve_vehicle(c,query,vehicle_id)
        part=bool(set(f['categories']) & PART_GROUPS)
        if (part or vehicle_id) and len(options)!=1:
            return {'results':[],'total':0,'filters':f,'vehicle_options':options,'message':'Upřesněte motocykl (značku, model, rok a variantu). Bez ověřené kompatibility díl nedoporučujeme.'}
        where=[];params=[];joins='';order='p.price,p.id'
        if f['categories']:
            where.append('p.category IN ('+','.join('?'*len(f['categories']))+')');params.extend(f['categories'])
        if f['winter']:where.append('p.winter=1')
        if f['max_price'] is not None:where.append('p.price<=?');params.append(f['max_price'])
        if f['gender']:where.append('p.gender IN (?,?)');params.extend([f['gender'],'unisex'])
        if f['stock']:where.append('p.stock>0')
        if part:
            joins+=' JOIN fitment fit ON fit.product_id=p.id AND fit.vehicle_id=?';params.insert(0,options[0]['id'])
        if not f['categories']:
            # Strict lexical search for a normal product/model/SKU query.
            tokens=norm(query).split()[:20]
            expr=' AND '.join('"'+w+'"' for w in tokens)
            if not expr:return {'results':[],'total':0,'filters':f,'vehicle_options':options,'message':'Upřesněte hledaný produkt.'}
            joins+=' JOIN search_fts ON search_fts.product_id=p.id'
            where.append('search_fts MATCH ?');params.append(expr);order='bm25(search_fts),p.price,p.id'
        select='p.*'+(',fit.source AS compatibility_source' if part else '')
        clause=' WHERE '+' AND '.join(where) if where else ''
        sql='SELECT '+select+' FROM products p'+joins+clause
        rows=[dict(r) for r in c.execute(sql+' ORDER BY '+order+' LIMIT ?',params+[limit])]
        # Suggestions are scoped to recognized constraints, not full intent verification.
        for r in rows:r['sku']=r['id'];r['url']=r['source'];r['image_url']=r['image']
        return {'results':rows,'total':len(rows),'filters':f,'vehicle_options':options,'mode':'Indexovaný katalog · ověřené filtry','message':'Ověřené kompatibilní díly podle dodaných vazeb.' if part else 'Návrhy podle rozpoznaného účelu a parametrů. Další požadavky mohou vyžadovat upřesnění.'}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('--db',type=Path,default=DB)
    args=parser.parse_args();print(json.dumps(build(args.source,args.db),ensure_ascii=False))
if __name__=='__main__':main()
