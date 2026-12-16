"""Local Discovery presentation catalogue. Never use as real inventory."""
import csv, re, functools, time, bisect, os, threading
from pathlib import Path
import app as core
import commerce2
import discovery_photos
import discovery_spell
import supplier_catalog
import catalog_expansion

ROOT=Path(__file__).resolve().parent
XLSX=ROOT/'data/demo-source/vyklopacky.xlsx'
LABELS={'helmet':'Helmy','modular':'Výklopné helmy','integral':'Integrální helmy','open':'Otevřené helmy','jacket':'Bundy','base':'Termoprádlo','gloves':'Rukavice','pants':'Kalhoty','boots':'Boty','neck':'Kukly a nákrčníky','intercom':'Interkomy'}
HELMETS={'modular','integral','open'}
WARM={'jacket','base','gloves','pants','neck'}
BIKES={'demo-mt07':'Yamaha MT-07 2020 (demo)','demo-cb500':'Honda CB500F 2022 (demo)'}
def norm(s):return core.norm(s)
def product(i,name,brand,cat,price=None,stock=None,description='',kind='synthetic_demo',**kw):
    return dict(sku=str(i),name=name,brand=brand,category=cat,category_label=LABELS.get(cat,cat),price=price,stock=stock,description=description,source_kind=kind,price_kind='demo' if kind=='synthetic_demo' else 'snapshot' if price is not None else 'unknown',homologation='',sizes='',image_url='',url='',winter=False,glasses=False,group=str(i),**{} ) | kw

def synthetic():
    rows=[]
    for b in ['Scorpion','Shark','HJC','Shoei','AGV','LS2','Nolan','Schuberth','Cassida','NOX','Airoh','Caberg']:
        for cat,title,base in [('modular','Výklopná cestovní helma',3490),('integral','Integrální silniční helma',2790),('open','Otevřená městská helma',1490)]:
            for j,color in enumerate(['černá','bílá','šedá']):
                i=f'DEMO-H-{len(rows)+1:03}'
                rows.append(product(i,f'{b} · {title} {color} (DEMO)',b,cat,base+350*j+100*(len(rows)//9%4),0 if j==2 else j+2,
                    'Syntetický model pro ukázku vyhledávání. '+title+'. '+('Modelová příprava pro dioptrické brýle.' if cat=='modular' and j==0 else ''),glasses=cat=='modular' and j==0,sizes='S,M,L,XL',group=f'{b}-{cat}'))
    for b in ['Alpinestars','Dainese','Oxford','RST','iXS','Held','Modeka','Revit']:
        for cat,title,base,warm in [('jacket','Moto bunda',3490,True),('base','Funkční prádlo',790,True),('gloves','Moto rukavice',990,True),('pants','Moto kalhoty',2490,True),('boots','Moto boty',2390,False),('neck','Moto nákrčník',290,True)]:
            for j,style in enumerate(['zimní','cestovní','letní']):
                winter=warm and j==0
                i=f'DEMO-C-{len(rows)+1:03}'
                desc='Syntetická položka. '+('Modelová tepelná izolace pro chladné počasí.' if winter else 'Modelová výbava pro '+('teplé počasí a odvětrání.' if j==2 else 'běžné cestování.'))
                rows.append(product(i,f'{b} · {title} – {style} (DEMO)',b,cat,base+250*(2-j),j+1,desc,winter=winter,sizes='S,M,L,XL'))
    for b in ['Sena','Cardo','Interphone']:
        for j in range(3):
            rows.append(product(f'DEMO-I-{b}-{j}',f'{b} · Komunikátor {j+1} (DEMO)',b,'intercom',1990+1000*j,j+1,'Syntetická ukázka interkomu, bez skutečných technických parametrů.'))
    rows+=catalog_expansion.synthetic()
    return rows+catalog_expansion.top_up(rows)

def public_sample():
    rows=[]
    with (ROOT/'samples/motovsem.csv').open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            cat='modular' if 'vyklop' in norm(r['category']) else 'open'
            rows.append(product(r['sku'],r['name'],r['brand'],cat,float(r['price']),None,r['description'],'public_demo',
                homologation=r['homologation'],sizes=r['sizes'],url=r['url'],image_url=r.get('image_url',''),glasses='dioptrick' in norm(r['description'])))
    rows.append(product("MV-392978","Scorpion EXO-930 Solid černá","Scorpion","modular",4290,None,"Výklopná silniční přilba s odnímatelnou bradovou částí a sluneční clonou.","public_demo",url="https://www.motovsem.cz/vyklopna-helma-scorpion-exo-930-solid-cerna-p392978/",winter=False,glasses=False,homologation="",sizes=""))
    rows.append(product("MV-1131064","Scorpion EXO-930 EVO Solid bílá","Scorpion","modular",5699,None,"Výklopná přilba; výklopné a otevřené provedení dle produktového popisu.","public_demo",url="https://www.motovsem.cz/vyklopna-helma-scorpion-exo-930-evo-solid-bila-p1131064/",winter=False,glasses=False,homologation="",sizes=""))
    rows.append(product("MV-1274659","Shark Ridill 2 Blank matná černá","Shark","integral",4990,None,"Integrální přilba s vnitřní sluneční clonou, přípravou pro Pinlock 70 a prostorem pro dioptrické brýle. Hmotnost 1470 g dle popisu.","public_demo",url="https://www.motovsem.cz/integralni-helma-shark-ridill-2-blank-matna-cerna-p1274659/?cid=530",winter=False,glasses=True,homologation="ECE 22.06",sizes="XS,S,M,L,XL,2XL"))
    rows.append(product("MV-1280563","RICHA GOTHAM 3 černá","RICHA","jacket",4640,None,"Textilní moto bunda s vyjímatelnou tepelnou vložkou.","public_demo",url="https://www.motovsem.cz/bunda-na-motorku-richa-gotham-3-cerna-p1280563/",winter=True,glasses=False,homologation="",sizes=""))
    rows.append(product("MV-1093689","iXS LORIN-ST X55051 šedo-černo-neonově žlutá","iXS","jacket",4999,None,"Moto bunda s vyjímatelnou tepelnou vložkou a ramenními a loketními chrániči dle popisu.","public_demo",url="https://www.motovsem.cz/bunda-na-motorku-ixs-lorin-st-x55051-sedo-cerno-neonove-zluty-p1093689/?cid=483",winter=True,glasses=False,homologation="",sizes=""))
    rows.append(product("MV-376533","Alpinestars RIDE TECH WINTER dlouhý rukáv","Alpinestars","base",2459,None,"Zimní funkční triko s dlouhými rukávy.","public_demo",url="https://www.motovsem.cz/termopradlo-s-dlouhym-rukavem-ride-tech-winter-alpinestars-sede-cerne-p376533/?cid=490",winter=True,glasses=False,homologation="",sizes=""))
    rows.append(product("MV-1197190","Rebelhorn Summit Winter WP Black","Rebelhorn","gloves",2299,None,"Dlouhé cestovní moto rukavice určené pro zimní podmínky.","public_demo",url="https://www.motovsem.cz/textilno-kozene-rukavice-rebelhorn-summit-winter-wp-black-p1197190/?cid=442",winter=True,glasses=False,homologation="",sizes=""))
    rows.append(product("MV-1180972","RST Pro Series Adventure-X CE BLU2","RST","jacket",8990,None,"Cestovní moto bunda s vyjímatelnou tepelnou vložkou kombinovanou s voděodolnou membránou dle popisu.","public_demo",url="https://www.motovsem.cz/bunda-na-motorku-rst-102409-pro-series-adventure-x-ce-blu2-p1180972/",winter=True,glasses=False,homologation="",sizes=""))
    return rows+catalog_expansion.public()

def owner_rows(path=XLSX):
    if not path.is_file():return []
    rows=[]
    for r in commerce2.xlsx_rows(path.read_bytes()):
        name=str(r.get('Název CZ','')).strip()
        ident=str(r.get('Id','')).strip()
        if not name or not ident:continue
        pn=str(r.get('Text (PN) CZ','')).strip()
        desc=str(r.get('1. E-shop popis CZ',''))
        h=re.search(r'\b22[.\- ]0[56]\b',desc)
        size=re.search(r'\b(?:vel\.?\s*)?(XS|S|M|L|XL|XXL|XXXL|2XL|3XL)\s*$',name,re.I)
        rows.append(product('OWNER-'+ident,name,str(r.get('Výrobce','')),'modular',None,None,desc,'owner_upload',
            group='OWNER-'+str(r.get('Id Virtuální') or ident),pn=pn,sizes=size[1].upper() if size else '',homologation=('ECE '+h[0].replace('-','.').replace(' ','.')) if h else '',glasses=bool(re.search(r'(?:vhodn\w*|prostor|pripraven\w*)[^.]{0,60}dioptrick',norm(desc)))))
    return rows

@functools.lru_cache(maxsize=2)
def _load(stamp,supplier_stamp):
    public=supplier_catalog.load(supplier_catalog.SAMPLE,public=True)
    private=supplier_catalog.load(supplier_catalog.LOCAL)
    # Private authorized rows override duplicate public supplier IDs.
    supplied={r['sku']:r for r in public+private}
    return tuple(discovery_photos.decorate(r) for r in public_sample()+synthetic()+owner_rows()+list(supplied.values()))
def catalogue():
    return _load(XLSX.stat().st_mtime_ns if XLSX.is_file() else -1,supplier_catalog.stamp())
_prepared_lock=threading.Lock()
_prepared_source=None
_prepared_snapshot=None

def prepared_enabled():
    return os.environ.get("SOCIAI_PREPARED_SEARCH")=="1"

def current_prepared():
    """Only reuse the same catalogue generation returned by the existing loader.
    Never serve an older snapshot after a failed rebuild. Explicit test/import
    rows are not routed through this shared local-demo cache.
    """
    global _prepared_source,_prepared_snapshot
    with _prepared_lock:
        rows=catalogue()
        if rows is _prepared_source and _prepared_snapshot is not None:
            return rows,_prepared_snapshot
        _prepared_source=_prepared_snapshot=None
        try:
            snapshot=PreparedCatalogue(rows)
        except Exception:
            # Existing rules remain available on a preparation failure.
            return rows,None
        _prepared_source,_prepared_snapshot=rows,snapshot
        return rows,snapshot

def status():
    import ai_search
    rows=catalogue()
    return {'total':len(rows),'owner':sum(r['source_kind']=='owner_upload' for r in rows),'public':sum(r['source_kind']=='public_demo' for r in rows),'synthetic':sum(r['source_kind']=='synthetic_demo' for r in rows),'ai_configured':ai_search.configured(),'openai_configured':ai_search.configured(),'local_advisor_enabled':os.environ.get('SOCIAI_AI_ADVISOR')=='1','unified_preview_enabled':os.environ.get('SOCIAI_UNIFIED_PREVIEW')=='1','hybrid_preview_enabled':os.environ.get('SOCIAI_HYBRID_PREVIEW')=='1','prepared_enabled':prepared_enabled(),'prepared_ready':prepared_enabled() and rows is _prepared_source and _prepared_snapshot is not None,'categories':LABELS,'vehicles':BIKES}

def intent(q):
    import ai_search
    s=ai_search.normalize(q)
    # Only recognised currency budgets; never turn weight into a price.
    s=re.sub(r'\b(?:do|pod|maximalne)\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gramu|gram|cm|mm)\b',' ',s)
    f=core.parse(s)
    cats=set()
    rules={'modular':r'\b(?:vyklop\w*|vyklap\w*|preklap\w*|modular\w*|flip.up)\b','integral':r'\b(?:integral\w*|full.face)\b','open':r'\b(?:otevren\w*|jet)\b','jacket':r'\bbund\w*\b','base':r'\b(?:termopradl\w*|termotr\w*|funkcni pradl\w*)\b','gloves':r'\brukavic\w*\b','pants':r'\bkalhot\w*\b','boots':r'\b(?:boty|obuv)\b','neck':r'\b(?:kukl\w*|nakrcnik\w*)\b','intercom':r'\binterkom\w*\b'}
    for k,p in rules.items():
        if re.search(p,s):cats.add(k);s=re.sub(p,' ',s)
    winter=bool(re.search(r'\b(?:zim\w*|tepl\w*|chlad\w*|zateplen\w*|mraz\w*|termopradl\w*|zahrat\w*|mrznu)\b',norm(q))) and not bool(re.search(r'\b(?:teple|teplem|horke|horkem)\s+pocasi\b',norm(q)))
    glasses=bool(re.search(r'\b(?:bryl\w*|dioptrick\w*)\b',s))
    if f['helmet'] and not cats:cats=HELMETS.copy()
    if winter and not cats:cats=WARM.copy()
    if 'base' in cats and 'termo' in norm(q):winter=True
    part=bool(re.search(r'\b(?:destick\w*|filtr\w*|retez\w*|padak\w*|drzak\w*|plexi|baterie|dil\w*)\b',norm(q)))
    p=re.search(r'\b(do|pod|maximalne|max)\s*(\d+(?:[.,]\d+)?)',s)
    budget=float(p[2].replace(',','.')) if p else None
    strict_budget=bool(p and p[1]=='pod')
    if p:s=s[:p.start()]+' '+s[p.end():]
    size=f['size']
    s=re.sub(r'\bvelikost(?:i)?\s*(?:xxxl|xxl|2xl|3xl|xl|xs|s|m|l|\d{2})\b',' ',s)
    s=re.sub(r'\b22[., ]?0[56]\b',' ',s)
    s=re.sub(r'\b(?:zim\w*|tepl\w*|chlad\w*|zateplen\w*|mraz\w*|bryl\w*|dioptrick\w*|oblec\w*|clovek\w*|pocasi|cestovn\w*|vylety|motork\w*|motorce|motocykl\w*|jezdit|nosim|termo\w*)\b',' ',s)
    words=[w for w in re.findall(r'[a-z0-9]+',s) if len(w)>1 and w not in core.STOP and w not in {'tisic','tis','kc','korun','toto','nejak','neco','nosim','zimu','proti','potreboval','chtel','jsem','aby','byla','taky','je','jak','jakou','jake','jezdim','jizdu','jizdy','kdyz','hodne','nejakou','nejake','zahrat','mrznu'}]
    # An explicit waterproof request is a hard filter on catalogue wording,
    # not a text match that "bez nepromokavé membrány" would also satisfy.
    proof=r'(?:nepromok(?:av|n|l)\w*|vodotesn\w*|waterproof)'
    waterproof=bool(re.search(r'\b'+proof+r'\b',norm(q)))
    words=[w for w in words if not re.fullmatch(proof,w)]
    return dict(waterproof=waterproof,categories=sorted(cats),winter=winter,glasses=glasses,part=part,max_price=budget,strict_budget=strict_budget,stock=f['in_stock'],homologation=f['homologation'],size=size,words=words,strict_weight=bool(re.search(r'\b\d+(?:[.,]\d+)?\s*(?:kg|g|gramu|gram)\b',norm(q))),negative=bool(re.search(r'\b(?:nechci|krome|nikoli|nikoliv|bez|ne)\b',norm(q))))

@functools.lru_cache(maxsize=8192)
def text_fields(name,brand,pn,sku,description):
    title=norm(' '.join([name,brand,pn,sku]))
    tokens=re.findall(r'[a-z0-9]+',title)
    # Model aliases with the exact same digits: EXO-930, EXO 930, EXO930.
    aliases=[m[1]+m[2] for m in re.finditer(r'\b([a-z]{2,12})[\s-]+(\d+[a-z0-9]*)\b',title)]
    aliases += [m[1] for m in re.finditer(r'\b([a-z]{2,12})\d+[a-z0-9]*\b',title)]
    return tuple(tokens+aliases),frozenset(re.findall(r'[a-z0-9]+',norm(description))),title

def score(r,words,fields=None):
    if not words:return 0
    ts,desc,title=fields if fields is not None else text_fields(r['name'],r['brand'],r.get('pn',''),r['sku'],r['description'])
    title_set=set(ts)
    points=0
    for w in words:
        if w in title_set:points+=12
        elif any(c.isdigit() for c in w):
            # Model identifiers are not approximate matches. A split identifier is fine.
            if w in re.findall(r'[a-z0-9]+',title.replace('-','')):points+=10
            elif w.isdigit() and any(re.fullmatch(r'[a-z]+'+re.escape(w),t) for t in ts):points+=8
            else:return None
        elif len(w)>=2 and any(t.startswith(w) for t in ts):points+=6
        elif w in desc:points+=3
        elif len(w)>=4 and any(t.startswith(w) for t in desc):points+=2
        else:return None
    return points

def contextual_name_score(row,words,brands,known_words):
    """Conservative second chance only for an anchored catalogue title.
    All terms must match title words or the exact model identifier.
    At most one residual alphabetic word may need up to two edits.
    """
    if not brands or not words:return None
    ts,_,title=text_fields(row['name'],row['brand'],row.get('pn',''),'', '')
    exact_code=any(any(c.isdigit() for c in w) and w in ts for w in words)
    # No approximate numbers, SKUs or alphanumeric identifiers.
    alpha={t for t in ts if t.isalpha() and len(t)>=4}
    points=0;edits=0;used_fuzzy=False
    for w in words:
        if w in ts:points+=12;continue
        if any(c.isdigit() for c in w):return None
        if len(w)>=2 and any(t.startswith(w) for t in ts):points+=6;continue
        if used_fuzzy or not w.isalpha() or w in discovery_spell.PROTECTED or w in known_words:return None
        # A three-letter residual is only trustworthy with an exact code anchor.
        if len(w)<(3 if exact_code else 4):return None
        ds=[discovery_spell.distance(w,t) for t in alpha if abs(len(w)-len(t))<=2 and discovery_spell.keeps_polarity(w,t,2)]
        if not ds or min(ds)>2:return None
        edits=min(ds);used_fuzzy=True;points+=5-edits
    return points if used_fuzzy else None

def brand_constraints(words,items):
    aliases={}
    for r in items:
        b=norm(r['brand'])
        if b:
            aliases[b]=b
            if b.endswith(' helmets'):aliases[b.split()[0]]=b.split()[0]
    found={a for a in aliases if a in words}
    return found

def matches_brand(row,brands):
    b=norm(row['brand'])
    return any(b==x or b.startswith(x+' ') for x in brands)

class PreparedCatalogue:
    """Explicit snapshot for repeated local searches, rebuilt on catalogue change.
    No global identity cache and no cross-tenant state. Treat rows as read-only.
    """
    def __init__(self,rows):
        self.rows=tuple(dict(r) for r in rows)
        names=[norm(r['name']) for r in self.rows]
        brands=[norm(r['brand']) for r in self.rows]
        self.vocab=discovery_spell.vocabulary(tuple(sorted(set(names))),tuple(sorted(set(brands))))
        self.known_words=discovery_spell.TERMS|{w for n in names for w in re.findall(r'[a-z]+',n)}
        self.aliases=set()
        self.by_brand={}
        self.by_category={}
        self.known=set()
        self.codes=set()
        self.fields=[]
        self.title_index={}
        self.description_index={}
        self.numeric_index={}
        self.category_price={}
        for i,(r,b) in enumerate(zip(self.rows,brands)):
            if b:
                self.aliases.add(b)
                if b.endswith(' helmets'):self.aliases.add(b.split()[0])
                # matches_brand accepts the exact brand or a space-separated prefix.
                parts=b.split()
                for n in range(1,len(parts)+1):
                    self.by_brand.setdefault(' '.join(parts[:n]),set()).add(i)
            self.by_category.setdefault(r['category'],set()).add(i)
            priority={'public_demo':2,'owner_upload':1,'synthetic_demo':0}[r['source_kind']]
            self.category_price.setdefault((r['category'],priority),[]).append((r['price'] is None,r['price'] or 0,r['sku'],i))
            fields=text_fields(r['name'],r['brand'],r.get('pn',''),r['sku'],r['description'])
            self.fields.append(fields)
            for token in set(fields[0]):
                self.title_index.setdefault(token,set()).add(i)
            for token in fields[1]:
                self.description_index.setdefault(token,set()).add(i)
            # Mirror every numeric branch of score(), including split aliases.
            nums={t for t in fields[0] if any(c.isdigit() for c in t)}
            nums.update(t for t in re.findall(r'[a-z0-9]+',fields[2].replace('-','')) if any(c.isdigit() for c in t))
            nums.update(m[1] for t in fields[0] if (m:=re.fullmatch(r'[a-z]+(\d+)',t)))
            for token in nums:self.numeric_index.setdefault(token,set()).add(i)
            self.known.update(t for t in fields[0] if re.fullmatch(r'[a-z]+\d+[a-z0-9]*',t))
            # Suggestions historically exclude SKU from their title.
            ts,_,_=text_fields(r['name'],r['brand'],r.get('pn',''),'',r['description'])
            self.codes.update(t for t in ts if re.fullmatch(r'[a-z]{2,12}\d+[a-z0-9]*',t))
        for entries in self.category_price.values():entries.sort()
        self.title_keys=sorted(self.title_index)
        self.description_keys=sorted(self.description_index)
        self.code_keys=sorted(self.codes)
        self.codes_by_digits={}
        for code in self.codes:
            self.codes_by_digits.setdefault(tuple(re.findall(r'\d+',code)),set()).add(code)
    @staticmethod
    def prefix_keys(keys,prefix):
        start=bisect.bisect_left(keys,prefix)
        for i in range(start,len(keys)):
            if not keys[i].startswith(prefix):break
            yield keys[i]
    def word_ids(self,word):
        if any(c.isdigit() for c in word):
            return self.numeric_index.get(word,set())
        ids=set(self.title_index.get(word,()))
        ids.update(self.description_index.get(word,()))
        if len(word)>=2:
            for t in self.prefix_keys(self.title_keys,word):ids.update(self.title_index[t])
        if len(word)>=4:
            for t in self.prefix_keys(self.description_keys,word):ids.update(self.description_index[t])
        return ids
    def normal_candidates(self,brands,cats,words):
        if not words:return self.candidates(brands,cats)
        ids=None
        # Exact numeric anchors are typically very selective.
        for word in sorted(set(words),key=lambda w:(not any(c.isdigit() for c in w),-len(w),w)):
            hits=self.word_ids(word)
            ids=set(hits) if ids is None else ids&hits
            if not ids:return []
        if brands or cats:ids.intersection_update(self.candidates(brands,cats))
        return sorted(ids)
    def contextual_candidates(self,brands,cats,words):
        # Contextual matching requires exact alphanumeric tokens in the title.
        # The numeric posting is a superset (also covers SKU and aliases).
        ids=None
        for word in words:
            if any(c.isdigit() for c in word):
                hits=self.numeric_index.get(word,set())
                ids=set(hits) if ids is None else ids&hits
                if not ids:return []
        if ids is None:return self.candidates(brands,cats)
        ids.intersection_update(self.candidates(brands,cats))
        return sorted(ids)
    def broad_price(self,cats,max_price,strict):
        """Exact count and first 24, with the original relevance tie-break."""
        count=0;top=[]
        for cat in cats:
            for priority in (2,1,0):
                entries=self.category_price.get((cat,priority),())
                if max_price is None:end=len(entries)
                else:
                    key=lambda entry:float('inf') if entry[0] else entry[1]
                    end=(bisect.bisect_left if strict else bisect.bisect_right)(entries,max_price,key=key)
                count+=end
                top.extend((-priority,*entry) for entry in entries[:min(24,end)])
        top.sort()
        return [self.rows[entry[-1]] for entry in top[:24]],count
    def code_prefix(self,prefix):
        i=bisect.bisect_left(self.code_keys,prefix)
        return i<len(self.code_keys) and self.code_keys[i].startswith(prefix)
    def matching_codes(self,token):
        matches=set(self.prefix_keys(self.code_keys,token))
        matches.update(t for t in self.codes_by_digits.get(tuple(re.findall(r'\d+',token)),()) if discovery_spell.distance(t,token)==1)
        return matches
    def brands(self,words):
        return self.aliases.intersection(words)
    def candidates(self,brands,cats):
        ids=None
        if brands:
            ids=set().union(*(self.by_brand.get(b,set()) for b in brands))
        if cats:
            cat_ids=set().union(*(self.by_category.get(c,set()) for c in cats))
            ids=cat_ids if ids is None else ids&cat_ids
        return range(len(self.rows)) if ids is None else sorted(ids)

def proven_waterproof(row):
    import hybrid_policy
    return hybrid_policy.evidence(row,'waterproof')

def model_suggestions(query,items,prepared=None):
    """Offer explicit completions; never return a guessed model as an exact hit."""
    q=norm(query)
    codes=prepared.codes if prepared is not None else {t for r in items for t in text_fields(r['name'],r['brand'],r.get('pn',''),'',r['description'])[0] if re.fullmatch(r'[a-z]{2,12}\d+[a-z0-9]*',t)}
    # Accept both joined and separated letter/digit spellings.
    q=re.sub(r'\b([a-z]{2,12})[\s-]+(\d+[a-z0-9]*)\b',lambda m:m[1]+m[2] if (prepared.code_prefix(m[1]+m[2]) if prepared is not None else any(t.startswith(m[1]+m[2]) for t in codes)) else m[0],q)
    unknown=[m for m in re.finditer(r'\b[a-z]{2,12}\d+[a-z0-9]*\b',q) if m[0] not in codes]
    if len(unknown)!=1:return []
    m=unknown[0];token=m[0]
    # Require identical digit runs for a letter-only typo; a prefix can only
    # append missing characters, never change the already typed characters.
    digit_runs=re.findall(r'\d+',token)
    matches=prepared.matching_codes(token) if prepared is not None else [t for t in codes if t.startswith(token) or (re.findall(r'\d+',t)==digit_runs and discovery_spell.distance(t,token)==1)]
    found=[]
    for code in sorted(matches,key=lambda t:(not t.startswith(token),len(t),t)):
        proposed=q[:m.start()]+code+q[m.end():]
        # Check the completed query against existing filters and catalogue,
        # without asking the search function recursively for more suggestions.
        f=intent(proposed)
        brands=prepared.brands(f['words']) if prepared is not None else brand_constraints(f['words'],items)
        words=[w for w in f['words'] if w not in brands]
        if any((not brands or matches_brand(r,brands)) and score(r,words) is not None
            and (not f['categories'] or r['category'] in f['categories'])
            and (f['max_price'] is None or r['price'] is not None and r['price']<=f['max_price'] and (not f['strict_budget'] or r['price']<f['max_price']))
            and (not f['winter'] or r['winter']) and (not f['glasses'] or r['glasses'])
            and (not f['waterproof'] or proven_waterproof(r))
            and (not f['homologation'] or f['homologation'] in r['homologation'])
            and (not f['size'] or f['size'] in r['sizes'].split(','))
            and (not f['stock'] or r['stock'] is not None and r['stock']>0) for r in (items if prepared is None else (items[i] for i in prepared.normal_candidates(brands,set(f['categories']),words)))):
            found.append(proposed)
        if len(found)==3:break
    return found

def local_advice(f,items):
    if not items:return ''
    if f['winter'] and not (set(f['categories']) & HELMETS):
        if len(f['categories'])>1:
            return 'Do chladu se hodí vrstvení: funkční spodní vrstva, ochranná bunda s izolací a zimní rukavice. Vyber kategorii nebo doplň rozpočet.'
        return 'Vybírej podle tepelné izolace a popisu. Samotná tepelná vložka nezaručuje vhodnost do každé zimní teploty.'
    if f['glasses']:return 'U přileb s přípravou pro brýle je stále důležité vyzkoušet správnou velikost a pohodlí s vlastními brýlemi.'
    if set(f['categories']) & HELMETS:return 'Výběr můžeš zúžit podle rozpočtu, typu přilby a velikosti. U helmy je nejdůležitější správné usazení.'
    return ''

def search(query,category='',budget=None,stock=False,vehicle='',use_ai=False,sort='relevance',rows=None,real_only=False,prepared=None):
    if not isinstance(query,str) or not 1<=len(query.strip())<=500:raise ValueError('Dotaz musí mít 1–500 znaků.')
    if category and category not in LABELS:raise ValueError('Neznámá kategorie.')
    if vehicle and vehicle not in BIKES:raise ValueError('Neznámý demo motocykl.')
    if budget is not None:
        if type(budget) not in (int,float) or not 0<=budget<=1000000:raise ValueError('Neplatný rozpočet.')
    t=time.perf_counter()
    if prepared is not None and rows is not None:raise ValueError('Choose rows or prepared catalogue, not both')
    if prepared is None and rows is None and prepared_enabled():
        rows,prepared=current_prepared()
    items=prepared.rows if prepared is not None else list(catalogue() if rows is None else rows)
    corrected,corrections=discovery_spell.correct_prepared(norm(query),prepared.vocab) if prepared is not None else discovery_spell.correct(norm(query),[norm(r['name']) for r in items],[norm(r['brand']) for r in items])
    # Join split model names (FF 902 -> FF902) only when that exact model token exists.
    known=prepared.known if prepared is not None else {token for r in items for token in text_fields(r['name'],r['brand'],r.get('pn',''),r['sku'],r['description'])[0] if re.fullmatch(r'[a-z]+\d+[a-z0-9]*',token)}
    corrected=re.sub(r'\b([a-z]{2,12})[\s-]+(\d+[a-z0-9]*)\b',lambda m:m[1]+m[2] if m[1]+m[2] in known else m[0],corrected)
    f=intent(corrected)
    brands=prepared.brands(f['words']) if prepared is not None else brand_constraints(f['words'],items)
    if brands:f['words']=[w for w in f['words'] if w not in brands]
    max_price=min([x for x in (budget,f['max_price']) if x is not None],default=None)
    def answer(results,message,mode='Lokální vyhledávání',total=None):
        return {'results':results,'total':len(results) if total is None else total,'filters':f|{'max_price':max_price},'message':message,'mode':mode,'elapsed_ms':round((time.perf_counter()-t)*1000),'corrections':corrections,'corrected_query':corrected if corrections else '', 'advice':local_advice(f,results),'categories':LABELS,'vehicle':BIKES.get(vehicle,'')}
    if f['part']:return answer([],'Pro tento díl nemáme ověřené vazby na motocykly. Vyber motocykl pro ukázku budoucího konfigurátoru; skutečnou kompatibilitu zatím nelze potvrdit.')
    if f['strict_weight'] or f['negative']:return answer([],'Tento přesný požadavek zatím není podporovaný v prezentačním indexu. Zkus jiné upřesnění.')
    cats=set(f['categories'])
    if category:
        selected=HELMETS if category=='helmet' else {category}
        cats=cats&selected if cats else selected
        if not cats:return answer([],'Zvolená kategorie neodpovídá dotazu.')
    # Preserve the original spelling as a second view. Global correction can
    # incorrectly expand a fragment to a different catalogue word.
    raw_query=re.sub(r'\b([a-z]{2,12})[\s-]+(\d+[a-z0-9]*)\b',lambda m:m[1]+m[2] if m[1]+m[2] in known else m[0],norm(query))
    raw_filters=intent(raw_query)
    raw_brands=prepared.brands(raw_filters['words']) if prepared is not None else brand_constraints(raw_filters['words'],items)
    raw_words=[w for w in raw_filters['words'] if w not in raw_brands]
    compatible=bool(raw_brands and raw_brands==brands and all(raw_filters[k]==f[k] for k in f if k!='words'))
    ranked=[];approximate=[]
    known_words=(prepared.known_words if prepared is not None else discovery_spell.TERMS|{w for r in items for w in re.findall(r'[a-z]+',norm(r['name']))}) if brands else set()
    allow_fuzzy=bool(brands and len(f['words'])<=6 and len(norm(query).split())<=7 and not re.search(r'\b(?:co|jak|kdyz|chci|potrebuji|hledam|mam|porad\w*)\b',norm(query)))
    def add_approximate(r):
        scores=[contextual_name_score(r,f['words'],brands,known_words)]
        if compatible:scores.append(contextual_name_score(r,raw_words,raw_brands,known_words))
        fallback=max((x for x in scores if x is not None),default=None)
        if fallback is not None:approximate.append((fallback,{'public_demo':2,'owner_upload':1,'synthetic_demo':0}[r['source_kind']],r))
    def eligible(r):
        if real_only and r['source_kind']=='synthetic_demo':return False
        if brands and not matches_brand(r,brands):return False
        if cats and r['category'] not in cats:return False
        if f['winter'] and not r['winter']:return False
        if f['glasses'] and not r['glasses']:return False
        if f['waterproof'] and not proven_waterproof(r):return False
        if max_price is not None and (r['price'] is None or r['price']>max_price):return False
        if f['strict_budget'] and r['price'] is not None and r['price']>=f['max_price']:return False
        if (stock or f['stock']) and not (r['stock'] is not None and r['stock']>0):return False
        if f['homologation'] and f['homologation'] not in r['homologation']:return False
        if f['size'] and f['size'] not in r['sizes'].split(','):return False
        return True
    # Category-only, price-bounded relevance has constant score and a known
    # ordering. Use pre-sorted price lists, exact counts, and the same top 24.
    # All additional filters, advice diversity, and cloud selection retain the
    # general path; do not make a truncated candidate list their input.
    fast_total=None
    fast_rows=None
    if prepared is not None and cats and not brands and not f['words'] and not real_only and not use_ai and sort=='relevance' and not (f['winter'] or f['glasses'] or f['waterproof'] or f['homologation'] or f['size'] or stock or f['stock']):
        fast_rows,fast_total=prepared.broad_price(cats,max_price,f['strict_budget'] and max_price==f['max_price'])
    for i in (() if fast_rows is not None else range(len(items)) if prepared is None else prepared.normal_candidates(brands,cats,f['words'])):
        r=items[i]
        if not eligible(r):continue
        points=score(r,f['words'],prepared.fields[i] if prepared is not None else None)
        if points is None:
            # Only on a failed normal match, within the SAME hard filters.
            # Exclude conversational requests, explicit negative/unknown constraints,
            # and exact words that are already valid global catalogue tokens.
            if allow_fuzzy and prepared is None:add_approximate(r)
            continue
        if not (cats or brands or f['words'] or f['glasses'] or f['waterproof'] or max_price is not None or f['homologation'] or f['size'] or stock or f['stock']):continue
        priority={'public_demo':2,'owner_upload':1,'synthetic_demo':0}[r['source_kind']]
        ranked.append((points,priority,r))
    if not ranked and prepared is not None and allow_fuzzy:
        candidates=set(prepared.contextual_candidates(brands,cats,f['words']))
        if compatible:candidates.update(prepared.contextual_candidates(raw_brands,cats,raw_words))
        for i in sorted(candidates):
            r=items[i]
            if eligible(r):add_approximate(r)
    recovered=False
    if not ranked and approximate:
        approximate.sort(key=lambda x:(-x[0],-x[1],x[2]['sku']))
        # Require a unique highest-scoring title; don't silently choose between
        # equally plausible products. Exact-model ambiguity is still possible.
        if len(approximate)==1 or approximate[0][0]>approximate[1][0]:
            ranked=[approximate[0]];recovered=True
    ranked.sort(key=lambda x:(-x[0],-x[1],x[2]['price'] is None,x[2]['price'] or 0,x[2]['sku']))
    selected=fast_rows if fast_rows is not None else [r for _,_,r in ranked]
    # Broad outfit queries: surface multiple useful categories before more of the same.
    if f['winter'] and len(cats)>1 and sort=='relevance':
        first=[];rest=[];seen=set()
        for r in selected:
            if r['category'] in seen:rest.append(r)
            else:first.append(r);seen.add(r['category'])
        selected=first+rest
    if sort=='price_asc':selected.sort(key=lambda r:(r['price'] is None,r['price'] or 0))
    if sort=='price_desc':selected.sort(key=lambda r:(r['price'] is None,-(r['price'] or 0)))
    total=fast_total if fast_total is not None else len(selected);mode='Lokální relevance + filtry'
    # Cloud sees a bounded public/synthetic shortlist only. Owner XLSX never sent.
    if use_ai and selected and sort=='relevance':
        import ai_search
        candidates=[r for r in selected if r['source_kind']!='owner_upload'][:24]
        if ai_search.configured() and candidates:
            try:
                # The shared API helper sees only the allowlisted fields.
                ids=ai_search.select_remote(corrected,candidates)
                lookup={r['sku']:r for r in candidates}
                chosen=[lookup[i] for i in dict.fromkeys(ids) if i in lookup]
                if chosen:
                    selected=chosen+[r for r in selected if r['source_kind']=='owner_upload']
                    total=len(selected);mode='OpenAI výběr z max. 24 položek + lokální import'
                else:mode='AI nepotvrdila shodu · původní lokální návrhy'
            except Exception:mode='Lokální výsledky · OpenAI nedostupné'
        else:mode='Lokální výsledky · OpenAI není nastaveno nebo není vhodný vzorek'
    out=[]
    for r in selected[:24]:
        reason=[]
        if f['winter']:reason.append('tepelná vložka nebo zimní určení')
        if f['glasses']:reason.append('popis uvádí přípravu pro brýle')
        if f['waterproof']:reason.append('popis uvádí nepromokavost')
        if max_price is not None:reason.append('v rozpočtu')
        if f['homologation']:reason.append('homologace v popisu')
        out.append({**discovery_photos.decorate(r),'description':r['description'][:650],'reason':('Přibližná shoda názvu; ověřte model' if recovered else ', '.join(reason) or 'shoda názvu, kategorie nebo parametrů')})
    message='Výsledky z prezentačního katalogu; demo ceny a sklad nejsou reálné nabídky.' if out else 'Žádná doložená shoda ve vzorku. Zkus změnit dotaz nebo filtr.'
    # Explain a pure category/upper-price data gap without relaxing the limit.
    # Do not suggest a higher budget when other requirements might be missing.
    if not out and cats and max_price is not None and not (brands or f['words'] or real_only or stock or f['stock'] or f['winter'] or f['glasses'] or f['waterproof'] or f['size'] or f['homologation'] or vehicle):
        lowest=min((r['price'] for r in items if r['category'] in cats and r['price'] is not None and r['price']>=0),default=None)
        if lowest is not None and (lowest>max_price or (f['strict_budget'] and lowest==max_price)):
            message=f'V testovacím katalogu není položka této kategorie v zadaném rozpočtu. Nejnižší známá cena ve vzorku je {lowest:g} Kč (referenční nebo fiktivní cena, nikoli živá nabídka). Cenový limit jsme nezvýšili.'
    result=answer(out,message,mode,total)
    if not out and not category and budget is None and not stock and not real_only and not vehicle:
        result['suggestions']=model_suggestions(corrected,items,prepared)
    return result
