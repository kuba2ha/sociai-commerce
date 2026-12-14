"""Local experiment query planning: constraints from query, never benchmark labels.
Only an in-memory eligibility pass for the small public/synthetic lab corpus.
No compatibility, sizing, waterproofing or other real-product guarantees.
"""
import re
import discovery as d
import discovery_spell as spell
import ai_search

HELMETS={'modular','integral','open'}
RAIN_CATS={'jacket','pants','gloves','boots'}
RAIN=re.compile(r'\b(?:dest\w*|prsi|prset|nepromok\w*|vodotesn\w*|waterproof|vodoodol\w*|vodeodol\w*)\b')
HEAT=re.compile(r'\b(?:potim|potit|poceni|potu|propoc\w*|odvod\s+potu|hork\w*|prody[sš]\w*|odvetr\w*)\b')
# An explicit positive term is only a catalogue evidence signal, not certification.
DRY_EVIDENCE=re.compile(r'\b(?:nepromokav\w*|vodotesn\w*|waterproof|vodoodoln\w*|vodeodoln\w*)\b')
HEAT_EVIDENCE=re.compile(r'\b(?:odvetr\w*|prodysn\w*|odvod\s+potu|odvadi\s+pot|odvod\w*\s+(?:pot\w*|vlhkost\w*)|odvadi\s+vlhkost|ventil\w*|sitov\w*|sito\w*|sitovin\w*)\b')
# Water resistance is not waterproofness. Adjective forms only: a noun such as
# "nepromokavost neuvedena" proves nothing.
WATERPROOF_EVIDENCE=re.compile(r'\b(?:nepromokav(?:y|a|e|ou|ym|ych|ymi|eho|emu|em)|vodotesn(?:y|a|e|ou|ym|ych|ymi|eho|emu|em)|waterproof)\b')
WATERPROOF_REQUEST=re.compile(r'\b(?:nepromok\w*|nepromoc\w*|nezmok\w*|promok\w*|promaca\w*|vodotesn\w*|waterproof)\b')
def water_kind(query):
    """'waterproof' when the customer asks for it, else general rain protection."""
    return 'waterproof' if WATERPROOF_REQUEST.search(d.norm(query)) else 'rain'
NEGATIVE_EVIDENCE=re.compile(r'\b(?:neni|nejsou|bez|nikoli|nezaruc\w*)\b')
def evidence(row,kind):
    text=d.norm(row.get('name','')+' '+row.get('description',''))
    pattern={'rain':DRY_EVIDENCE,'waterproof':WATERPROOF_EVIDENCE}.get(kind,HEAT_EVIDENCE)
    # Reject nearby negations, and never infer from mere category.
    for m in pattern.finditer(text):
        before=text[max(0,m.start()-38):m.start()]
        denied=kind!='heat' and re.match(r'\s*(?:\w+\s+)?(?:neni|nejsou)\b',text[m.end():])
        if not NEGATIVE_EVIDENCE.search(before) and not denied:return True
    return False

def plan(query,rows):
    s=d.norm(query)
    corrected,changes=spell.correct(s,[d.norm(r['name']) for r in rows],[d.norm(r['brand']) for r in rows])
    # Explicit model tokens are exact; unknown suffixes must not become another model.
    known={t for r in rows for t in re.findall(r'\b[a-z]+\d+[a-z0-9]*\b',d.norm(r['name']))}
    prefixes={re.match(r'[a-z]+',t)[0] for t in known}
    corrected=re.sub(r'\b([a-z]{2,8})[\s-]+(\d{2,5}[a-z0-9]*)\b',lambda m:m[1]+m[2] if m[1] in prefixes else m[0],corrected)
    corrected=re.sub(r'\btermo\s+pradl\w*\b','termopradlo',corrected)
    f=d.intent(corrected)
    cats=set(f['categories'])
    # Do not silently drop unsupported hard constraints or vehicle requests.
    blocked=f['part'] or f['negative'] or f['strict_weight'] or f['stock'] or bool(f['size'] or f['homologation'])
    blocked=blocked or bool(re.search(r'\b(?:od|nad|minimalne|alespon)\s*\d|\b(?:yamaha|kawasaki|honda|suzuki|ktm|ducati|bmw|triumph|aprilia)\b',corrected))
    brands=d.brand_constraints(f['words'],rows)
    # LS2 is a brand, not a model code.
    ids={t for t in re.findall(r'\b[a-z]+\d+[a-z0-9]*\b',corrected) if t not in brands}
    # Standalone numeric terms outside known budgets and model codes need clarification.
    text=ai_search.normalize(corrected)
    text=re.sub(r'\b(?:do|pod|max|maximalne)\s*\d+(?:[.,]\d+)?(?:\s*(?:kc|czk|tisic\w*|korun\w*))?',' ',text)
    blocked=blocked or bool(re.search(r'\b\d+\b',text))
    # Category and evidence are conjunctive; don't override explicit item types.
    use=''
    if RAIN.search(corrected):use='rain';cats=cats or RAIN_CATS.copy()
    if HEAT.search(corrected):
        if use:blocked=True
        use='heat';cats=cats or {'base'}
    if re.search(r'\bdalnic\w*\b',corrected) and (cats&HELMETS or f['glasses']):
        cats=(cats or HELMETS)&{'modular','integral'}
        if not cats:blocked=True
    # Unqualified thermowear may be summer or winter; explicit cold still matters.
    winter=f['winter']
    if cats=={'base'} and not re.search(r'\b(?:zim\w*|chlad\w*|zateplen\w*|mraz\w*|tepl\w*)\b',corrected):winter=False
    lexical=' '.join(text.split())
    if not (cats or brands or ids or use or f['max_price'] is not None or f['glasses']):
        # No known constraint: don't use unconstrained dense retrieval in this lab.
        blocked=True
    return dict(corrected=corrected,corrections=changes,categories=cats,brands=brands,model_tokens=ids,price=f['max_price'],strict_price=f['strict_budget'],winter=winter,glasses=f['glasses'],use=use,blocked=bool(blocked),text=lexical or '*',water=water_kind(s))

def eligible(row,p):
    if p['blocked']:return False
    if p['categories'] and row['category'] not in p['categories']:return False
    if p['brands'] and not d.matches_brand(row,p['brands']):return False
    price=row.get('price')
    if p['price'] is not None:
        if price is None or price<0 or price>p['price'] or (p['strict_price'] and price==p['price']):return False
    if p['winter'] and not row.get('winter'):return False
    if p['glasses'] and not row.get('glasses'):return False
    tokens=set(re.findall(r'\b[a-z]+\d+[a-z0-9]*\b',d.norm(row['name'])))
    if not p['model_tokens'].issubset(tokens):return False
    if p['use'] and not evidence(row,p['water'] if p['use']=='rain' else p['use']):return False
    return True

def candidates(rows,p):
    return [r for r in rows if eligible(r,p)]

def rank_hits(hits,allowed):
    # Backend results must still match the locally validated source records.
    lookup={r['id']:r for r in allowed}
    out=[];seen=set()
    for hit in hits:
        i=hit.get('id')
        if i in lookup and i not in seen:out.append(lookup[i]);seen.add(i)
    # For equal hard eligibility in this tiny lab prefer actual public products.
    out.sort(key=lambda r:r.get('source_kind')!='public_demo')
    return out[:5]
