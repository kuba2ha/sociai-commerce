"""Local conversation and catalog adapters. No remote services."""
import csv, io, re, json, zipfile, xml.etree.ElementTree as ET, base64, time, uuid
import app as core

ALIASES={'sku':['sku','code','kod','item_id','itemid','product_id','productno','id'],'name':['name','nazev','productname','product','title'],'category':['category','kategorie','categorytext'],'brand':['brand','manufacturer','znacka','vyrobce'],'price':['price','cena','price_vat','pricevat','price_with_vat'],'stock':['stock','sklad','quantity','stock_quantity'],'homologation':['homologation','homologace','ece'],'sizes':['sizes','velikosti','size'],'description':['description','popis'],'url':['url','link','product_url']}
def key(s): return core.norm(s).replace(' ','_')
def category(s):
 n=core.norm(s)
 for c,aliases in core.CATEGORIES.items():
  if any(a in n for a in aliases): return c
 return s

def canonical(rows):
 if not rows: raise ValueError('Soubor neobsahuje produkty.')
 stream=io.StringIO(); w=csv.DictWriter(stream,fieldnames=core.FIELDS); w.writeheader()
 for row in rows:
  row={key(k):str(v or '').strip() if v != 0 else '0' for k,v in row.items() if k}
  out={k:next((row[a] for a in names if a in row and row[a]!=''),'') for k,names in ALIASES.items()}
  out['category']=category(out['category']); w.writerow(out)
 return stream.getvalue()

def localtag(tag): return tag.rsplit('}',1)[-1].lower()
def xml_rows(raw):
 if re.search(br'<!\s*(DOCTYPE|ENTITY)',raw,re.I) or b'\x00' in raw: raise ValueError('XML musí být UTF-8 bez DTD a entit.')
 root=ET.fromstring(raw); rows=[]
 for elem in root.iter():
  if localtag(elem.tag) not in ('shopitem','product','item','offer'): continue
  row={localtag(c.tag):''.join(c.itertext()).strip() for c in elem if not list(c)}
  row.update({localtag(k):v for k,v in elem.attrib.items() if localtag(k) not in row})
  rows.append(row)
 return rows

def xlsx_rows(raw):
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  infos=z.infolist()
  if len(infos)>1000 or sum(i.file_size for i in infos)>50_000_000: raise ValueError('XLSX překračuje limit rozbalených dat.')
  def read(n):
   b=z.read(n)
   if re.search(br'<!\s*(DOCTYPE|ENTITY)',b,re.I) or b'\x00' in b: raise ValueError('Nepodporovaný XML obsah.')
   return ET.fromstring(b)
  shared=[]
  if 'xl/sharedStrings.xml' in z.namelist():
   shared=[''.join(t.text or '' for t in s.iter() if localtag(t.tag)=='t') for s in read('xl/sharedStrings.xml')]
  # Resolve the first workbook sheet, not an arbitrary sheet number.
  wb=read('xl/workbook.xml'); sh=next((x for x in wb.iter() if localtag(x.tag)=='sheet'),None)
  if sh is None: raise ValueError('XLSX nemá list.')
  rid=next((v for k,v in sh.attrib.items() if k.endswith('}id')),None)
  rel=next((x for x in read('xl/_rels/workbook.xml.rels') if x.attrib.get('Id')==rid),None)
  if rel is None or rel.attrib.get('TargetMode')=='External': raise ValueError('Neplatný list.')
  import posixpath
  target=rel.attrib['Target']; path=posixpath.normpath(target.lstrip('/') if target.startswith('/') else 'xl/'+target)
  if not path.startswith('xl/worksheets/'): raise ValueError('Nepodporovaný list.')
  matrix=[]
  for row in read(path).iter():
   if localtag(row.tag)!='row': continue
   cells={}
   for c in row:
    if localtag(c.tag)!='c': continue
    m=re.match(r'([A-Z]+)\d+',c.attrib.get('r','')); col=m[1] if m else None
    if not col: continue
    if any(localtag(v.tag)=='f' for v in c): raise ValueError('XLSX obsahuje vzorce; uložte hodnoty bez vzorců.')
    v=next((x.text or '' for x in c if localtag(x.tag)=='v'),''); typ=c.attrib.get('t')
    if typ=='s': v=shared[int(v)]
    elif typ=='inlineStr': v=''.join(x.text or '' for x in c.iter() if localtag(x.tag)=='t')
    elif typ=='e': raise ValueError('XLSX obsahuje chybovou buňku.')
    cells[col]=v
   if any(str(v).strip() for v in cells.values()): matrix.append(cells)
  if not matrix: return []
  return [{name:r.get(col,'') for col,name in matrix[0].items() if name} for r in matrix[1:]]

def import_file(name,encoded,replace=False):
 raw=base64.b64decode(encoded,validate=True)
 if len(raw)>12_000_000: raise ValueError('Maximální velikost souboru je 12 MB.')
 ext=name.lower().rsplit('.',1)[-1]
 if ext in ('csv','txt'):
  txt=raw.decode('utf-8-sig'); dialect=csv.Sniffer().sniff(txt[:4096],delimiters=',;\t'); rows=list(csv.DictReader(io.StringIO(txt),dialect=dialect))
 elif ext=='xml': rows=xml_rows(raw)
 elif ext=='xlsx': rows=xlsx_rows(raw)
 else: raise ValueError('Podporujeme CSV, XML a XLSX.')
 return core.import_rows(canonical(rows),replace=replace)

# Conversations are local, stored by random ID. Model may rank only verified candidates.
def blank(): return {'categories':[],'helmet':False,'max_price':None,'homologation':None,'size':None,'in_stock':False,'words':[],'min_price':None}

def interpret(q,prior):
 s=core.norm(q); f=core.parse(q); old=prior or blank(); p=dict(old)
 # Category changes begin a new product search unless explicitly a refinement.
 if f['categories'] and set(f['categories'])!=set(old['categories']): p=blank()
 elif f['helmet'] and not (old['helmet'] or any('helma' in c for c in old['categories'])): p=blank()
 # Normalize common follow-ups and preserve explicitly set constraints.
 clean=re.sub(r'\b(?:a co|a ted|a jeste|a taky|radsi|radeji|pouze|jenom|jen|prosim|chtel bych|muzes|ukaz mi|zmen|zmenit|rozpocet|cena|cenou|mam|misto toho)\b',' ',s)
 clean=re.sub(r'\b(\d+(?:[.,]\d+)?)\s*(tisic|tisice|tis|k)\b',lambda m:str(int(float(m[1].replace(',','.'))*1000)),clean)
 clean=re.sub(r'\bdo\s+(\d+)\s*(?:korun|kc)?\b',r'do \1',clean)
 # Explicit stock removal / price removal / size removal, not silent relaxation.
 remove_stock=bool(re.search(r'\b(i neskladem|nemusi byt skladem|bez ohledu na sklad|vsechny dostupnosti)\b',clean))
 remove_price=bool(re.search(r'\b(bez limitu|bez cenoveho limitu|cena nerozhoduje)\b',s))
 remove_size=bool(re.search(r'\b(libovolna velikost|bez omezeni velikosti)\b',clean))
 for pattern in [r'\b(i neskladem|nemusi byt skladem|bez ohledu na sklad|vsechny dostupnosti)\b',r'\b(bez limitu|bez cenoveho limitu|nerozhoduje)\b',r'\b(libovolna velikost|bez omezeni velikosti)\b']:
  clean=re.sub(pattern,' ',clean)
 # Bare budget with currency is understood as a maximum, explicitly visible in chips.
 clean=re.sub(r'(?<!\w)(\d[\d ]*)\s*(kc|korun)\b',lambda m:m[0] if re.search(r'(?:do|max(?:imalne)?|pod|od)\s*$',clean[:m.start()]) else 'do '+m[0],clean)
 m=re.search(r'\b(?:od|nad|minimalne)\s*(\d[\d ]*)',clean); minprice=int(m[1].replace(' ','')) if m else None
 if m: clean=clean[:m.start()]+' '+clean[m.end():]
 # Standalone size follow-up, including "a velikost L" handled by base parser.
 if re.fullmatch(r'\s*(?:a\s+)?(xs|s|m|l|xl|xxl|xxxl|\d{2})\s*',clean) and prior: clean='velikost '+clean.strip().split()[-1]
 f=core.parse(clean)
 if f['categories']: p['categories']=f['categories']; p['helmet']=f['helmet']
 elif f['helmet']: p['helmet']=True
 for k in ('max_price','homologation','size'):
  if f[k] is not None: p[k]=f[k]
 if minprice is not None:p['min_price']=minprice
 if f['in_stock']:p['in_stock']=True
 if remove_stock:p['in_stock']=False
 if remove_price:p['max_price']=None;p['min_price']=None
 if remove_size:p['size']=None
 # Unknown attributes never silently disappear. New text replaces prior free text only with explicit reset.
 extras=[w for w in f['words'] if w not in ('byt','co','to','ale','tak','jeste','pouze','nejakeho','cenoveho','limit','i','nebo','pak')]
 p['words']=list(dict.fromkeys(p['words']+extras))
 return p

def active(f): return bool(f['categories'] or f['helmet'] or f['max_price'] is not None or f['min_price'] is not None or f['homologation'] or f['size'] or f['in_stock'] or f['words'])

def chat(q,session,model=''):
 try: session=str(uuid.UUID(session))
 except (ValueError,TypeError,AttributeError): raise ValueError('Neplatné ID konverzace.')
 with core.conn() as c:
  old=c.execute('SELECT filters FROM chat_sessions WHERE id=?',(session,)).fetchone()
 prior=json.loads(old[0]) if old else None
 # Comparison is deterministic and does not ask an LLM to invent specs.
 compare=bool(re.search(r'\b(porovnej|srovnej|porovnani|srovnani)\b',core.norm(q)))
 if compare and re.fullmatch(r'\s*(?:porovnej|srovnej)(?:\s+(?:je|ty|produkty|je prosim))?\s*[.!?]?\s*',core.norm(q)) and prior: f=prior
 else: f=interpret(q,prior)
 if not active(f):
  return {'results':[],'total':0,'filters':f,'mode':'Upřesnění','message':'Co hledáš? Napiš typ produktu, rozpočet, značku nebo velikost.','compare':False}
 d=core.search_filters(q,f,model)
 if d['total']:
  d['message']=f"Našel jsem {d['total']} produktů odpovídajících rozpoznaným podmínkám. "
  if f['size'] and f['in_stock']: d['message']+='Sklad je na úrovni produktu; dostupnost konkrétní velikosti není potvrzená. '
  if not f['size']: d['message']+='Pokud je velikost důležitá, můžeš ji doplnit. '
 else: d['message']='Nemám ověřenou shodu pro všechny zadané podmínky. Zkontroluj aktivní filtry; žádný jsem automaticky neuvolnil.'
 d['compare']=compare
 with core.conn() as c: c.execute('INSERT OR REPLACE INTO chat_sessions VALUES(?,?,CURRENT_TIMESTAMP)',(session,json.dumps(f,ensure_ascii=False)))
 return d

def lab():
 checks=[('Rozpočet + ECE + sklad','Výklopná helma do 8 000 Kč ECE 22.06 skladem',lambda r:r['price']<=8000 and '22.06' in (r['homologation'] or '') and (r['stock'] or 0)>0),('Nulový rozpočet','helma do 0 Kč',lambda r:r['price']==0),('Velikost M','Integrální helma velikost M',lambda r:'M' in re.split(r'[,; /]+',(r['sizes'] or '').upper())),('Neexistující text','helma zzz_neexistujici_123',lambda r:False)]
 results=[]
 for name,q,verify in checks:
  f=core.parse(q); d=core.search_filters(q,f,record=False); ok=all(verify(r) for r in d['results']);results.append({'name':name,'query':q,'passed':ok,'matches':d['total'],'detail':'Kontrola vrácených výsledků; nulová shoda není důkaz kvality vyhledávání.'})
 return results
