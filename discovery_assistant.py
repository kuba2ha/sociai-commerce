"""Stateful local presentation advisor. Synthetic fitments and sizing only.
No remote shop writes, no customer profiles, no cloud calls from this endpoint.
"""
import re
import discovery as d
import discovery_spell as spell
import supplier_catalog
import query_language as language
import moto_domain as domain

MODELS={
 'mt07':{'label':'Yamaha MT-07','years':[2018,2019,2020,2021,2022,2023,2024]},
 'cb500f':{'label':'Honda CB500F','years':[2019,2020,2021,2022,2023]},
}
MODEL_RE={'mt07':r'\b(?:yamaha\s+)?mt[\s-]*0?7\b','cb500f':r'\b(?:honda\s+)?cb[\s-]*500[\s-]*f\b'}
PARTS={'accessories':'Příslušenství','brakes':'Brzdové destičky','filter':'Olejový filtr','luggage':'Zavazadla','cover':'Plachty','mount':'Držáky','plate_holder':'Držáky SPZ'}
PART_RE={'brakes':r'\b(?:brzdov\w*\s+)?(?:destick\w*|oblozen\w*)\b','filter':r'\b(?:olejov\w*\s+)?filtr\w*\b','luggage':r'\b(?:kufr\w*|brasn\w*|zavazadl\w*|tankvak\w*)\b','cover':r'\bplacht\w*\b','mount':r'\b(?:drzak\w*|padak\w*)\b','accessories':r'\b(?:prislusenstv\w*|doplnk\w*|dil\w*)\b'}
# Explicit invented records with exact model/year fixture relations. No real part number.
FIXTURES=[
 ('mt07',2020,'brakes','Přední brzdové destičky – testovací položka',890),
 ('mt07',2020,'brakes','Zadní brzdové destičky – testovací položka',690),
 ('mt07',2020,'filter','Olejový filtr – testovací položka',299),
 ('mt07',2020,'luggage','Zadní zavazadlo – testovací položka',2490),
 ('mt07',2020,'cover','Ochranná plachta – testovací položka',790),
 ('mt07',2020,'mount','Držák zavazadla – testovací položka',1490),
 ('mt07',2021,'brakes','Brzdové destičky – testovací položka 2021',990),
 ('mt07',2021,'luggage','Zavazadlo – testovací položka 2021',2690),
 ('cb500f',2022,'brakes','Brzdové destičky – testovací položka CB500F',790),
 ('cb500f',2022,'cover','Ochranná plachta – testovací položka CB500F',690),
]
# Artificial ranges only; these do not describe any real manufacturer's product.
DEMO_CHARTS={
 'modular':('head',{'S':(55,56),'M':(57,58),'L':(59,60),'XL':(61,62)}),
 'integral':('head',{'S':(55,56),'M':(57,58),'L':(59,60),'XL':(61,62)}),
 'open':('head',{'S':(55,56),'M':(57,58),'L':(59,60),'XL':(61,62)}),
 'jacket':('chest',{'S':(88,95),'M':(96,103),'L':(104,111),'XL':(112,119)}),
 'base':('chest',{'S':(88,95),'M':(96,103),'L':(104,111),'XL':(112,119)}),
 'pants':('waist',{'S':(76,83),'M':(84,91),'L':(92,99),'XL':(100,107)}),
 'gloves':('hand',{'S':(18,19),'M':(20,21),'L':(22,23),'XL':(24,25)}),
}
MEASUREMENTS={'head':r'(?:obvod\s+hlavy|hlav[auy])','chest':r'(?:obvod\s+hrudniku|hrudnik|prsa|pres\s+prsa)','waist':r'(?:obvod\s+pasu|pas)','hand':r'(?:obvod\s+dlane|dlan|obvod\s+ruky)','height':r'(?:vyska|merim|vysok[ya])','weight':r'(?:vaha|vazim|hmotnost)'}
def clean_state(state):
    if not isinstance(state,dict):state={}
    m=state.get('model','')
    y=state.get('year')
    if not isinstance(m,str) or m not in MODELS:m='';y=None
    if type(y)!=int or not 1900<=y<=2100:y=None
    pending=state.get('pending','')
    if not isinstance(pending,str) or pending not in ('year','model','measurement',''):pending=''
    part=state.get('part','')
    if not isinstance(part,str) or part not in PARTS:part=''
    item=state.get('item','')
    if not isinstance(item,str):item=''
    if pending=='measurement' and not item:pending=''
    budget=state.get('part_budget')
    if type(budget) not in (int,float) or not 0<=budget<=1000000:budget=None
    return {'model':m,'year':y,'pending':pending,'part':part,'item':item[:200],'part_budget':budget,'part_strict':state.get('part_strict') is True}

def response(state,results=(),message='',question='',options=(),**extra):
    results=list(results)
    label=MODELS[state['model']]['label']+((' '+str(state['year'])) if state['year'] else '') if state['model'] else ''
    return {'results':results,'total':len(results),'message':message,'question':question,'options':list(options),'context':state,'vehicle_label':label,**extra}

def extract_measurements(s):
    out={};spans=[]
    for key,pattern in MEASUREMENTS.items():
        unit='kg' if key=='weight' else 'cm'
        m=re.search(r'\b'+pattern+r'\s*(?:mam|je|cca|asi|:)?\s*(\d{2,3}(?:[.,]\d+)?)\s*'+unit+r'\b',s)
        if m:
            v=float(m[1].replace(',','.'))
            if 10<=v<=250:out[key]=v;spans.append(m.span())
    for a,b in sorted(spans,reverse=True):s=s[:a]+' '+s[b:]
    return out,' '.join(s.split())

def fixtures(model,year,part,query,budget=None,strict=False):
    f=d.intent(query)
    if f['negative'] or f['strict_weight']:return []
    if f['max_price'] is not None:budget=f['max_price'];strict=f['strict_budget']
    rows=[]
    for i,(m,y,c,name,price) in enumerate(FIXTURES):
        if (m,y)!=(model,year) or (part!='accessories' and part!=c):continue
        if budget is not None and (price>budget or (strict and price==budget)):continue
        r=d.product('FIT-DEMO-'+str(i),name,'SOCIAI DEMO',c,price,3,'Fiktivní položka a vazba pro prezentaci. Nejde o skutečný kompatibilní díl.',category_label=PARTS[c])
        rows.append(dict(r,reason='Pouze syntetická vazba model/rok',image_kind='missing',fitment_kind='synthetic_demo',cart_allowed=False))
    return rows

def assist(query,state=None,clear_vehicle=False,use_ai=False):
    if not isinstance(query,str) or len(query)>500:raise ValueError('Dotaz musí mít nejvýše 500 znaků.')
    s=language.normalize(query);state=clean_state(state)
    if clear_vehicle:state=clean_state({})
    if not s:return response(state,message='')
    if s in ('zmenit motorku','vybrat motorku','moje motorka'):
        state.update(pending='model',model='',year=None,part='',item='')
        return response(state,question='Jakou máte motorku?',options=[x['label'] for x in MODELS.values()],message='V prezentaci jsou dostupné dva testovací modely.')
    recognized=domain.recognize(query)
    if recognized and recognized[3] and domain.BY_ID[recognized[0]][2]=='missing':
        # A likely misspelled unsupported product is a clarification, not
        # permission to return a different part via legacy generic fitment.
        state.update(pending='',item='',part='',part_budget=None,part_strict=False)
        return response(state,question='Myslíte '+domain.BY_ID[recognized[0]][4][0]+'? Upřesněte původní dotaz.',message='Typ zboží není jednoznačný; bez ověření nenabídneme náhradní díl.',domain_candidate=recognized[0],ai_available=False,engine='domain_clarify')
    topic=domain.preview_action(query)
    subject=recognized[0] if recognized else None
    if not recognized:
        # A leading modifier or an explicit shopping clause can identify a
        # missing product type without confusing incidental product mentions.
        import moto_query_plan as planner
        subject,method=planner.explicit_subject(query)
        if subject and method in ('modified_head','request_clause') and domain.BY_ID[subject][2]=='missing':
            topic=subject
    if topic:
        state.update(pending='',item='',part='',part_budget=None,part_strict=False)
        import structured_assortment as assortment
        if assortment.enabled():
            try:matches=assortment.preview(topic,s)
            except (OSError,ValueError):
                return response(state,message='Rozšířený lokální katalog nelze načíst. Zkontrolujte import.',ai_available=False,engine='structured_error')
            if matches is not None:
                return response(state,matches,message='Výsledky z rozšířeného testovacího nebo lokálního katalogu. Kompatibilita, velikostní vhodnost ani živá dostupnost nejsou potvrzeny.' if matches else 'V rozšířeném katalogu není shoda se všemi zadanými parametry.',domain_topic=topic,ai_available=False,engine='structured_catalogue')
        return response(state,message=domain.unsupported_message(topic),domain_topic=topic,ai_available=False,engine='domain_missing')
    # Preserve the remaining qualifiers and numeric tokens when an explicit
    # product-head synonym has a known canonical equivalent.
    s=domain.equivalent_query(s)
    # Refuse unsupported additional hard constraints instead of returning misleading fixtures.
    previous=state['item'] if state['pending']=='measurement' else ''
    measured,text,measurement_issue=language.extract(s,DEMO_CHARTS,previous)
    if measurement_issue:
        state.update(pending='',item='')
        return response(state,question='Upřesněte prosím jeden rozměr a jeho jednotku.',message='Například helma, obvod hlavy 52 cm. Velikost bez údajů výrobce nebudeme hádat.',sizing=True,ai_available=False)
    if not measured and previous and re.fullmatch(r'\d{2,3}(?:[.,]\d+)?',s):
        keys=language.category_keys(previous,DEMO_CHARTS)
        if len(keys)==1:
            v=float(s.replace(',','.'))
            if 10<=v<=250:measured[next(iter(keys))]=v;text=previous
    if not measured:
        bare=re.fullmatch(r'((?:vyklopna |integralni |otevrena )?(?:helma|prilba))\s+(\d{2})',s)
        if bare:
            state.update(pending='',item=bare[1])
            return response(state,question='Myslíte obvod hlavy v centimetrech, nebo označení modelu?',options=[bare[1]+' obvod hlavy '+bare[2]+' cm'],sizing=True,ai_available=False)
    matched=[m for m,p in MODEL_RE.items() if re.search(p,s)]
    # Exclude currency amounts before model-year resolution.
    year_text=re.sub(r'\b(?:do|pod|max|maximalne|od|nad)\s*\d+(?:[.,]\d+)?(?:\s*(?:kc|czk|tisic\w*|k))?',' ',s)
    year_text=re.sub(r'\b\d+(?:[.,]\d+)?\s*(?:kc|czk|kg|cm|mm)\b',' ',year_text)
    years={int(v) for v in re.findall(r'\b(?:19\d{2}|20\d{2}|2100)\b',year_text)}
    if len(matched)>1:return response(state,question='Vyberte jeden model motorky.',options=[MODELS[m]['label'] for m in matched])
    explicit=matched[0] if matched else ''
    corrected,_=spell.correct(s,(),())
    part=next((k for k,p in PART_RE.items() if re.search(p,corrected)), '')
    if subject=='plate_holder':part='plate_holder'
    # Do not silently interpret an unsupported motorcycle as the remembered one.
    unknown_brand=bool(re.search(r'\b(?:yamaha|honda|kawasaki|suzuki|ktm|bmw|ducati|triumph|aprilia|husqvarna)\b',s)) and not explicit
    unknown_code=any(not (prefix in {'rok','roku','do','pod','max','od','nad'} or (1900<=int(num)<=2100 and sep.isspace())) for prefix,sep,num in re.findall(r'\b([a-z]{1,5})([\s-]*)(\d{2,4})[a-z]?\b',year_text))
    gear_request=bool(subject and domain.BY_ID[subject][1]=='gear')
    if not gear_request and (unknown_brand or (part and unknown_code and not explicit)):
        # Do not keep an unrelated remembered bike after an explicit unsupported model.
        state.update(model='',year=None,pending='model',part=part,item='',part_budget=None,part_strict=False)
        return response(state,question='Pro zadanou motorku zatím nemáme ověřená katalogová data. Vyberte jiný model nebo upřesněte požadavek.',options=[x['label'] for x in MODELS.values()])
    year_reply=state['pending']=='year' and bool(re.fullmatch(r'(?:rok\s+)?(?:19\d{2}|20\d{2}|2100)',s))
    if not gear_request and (explicit or part or year_reply):
        if explicit and explicit!=state['model']:
            state.update(model=explicit,year=None)
        if explicit and not part:part=state['part'] if state['pending'] in ('model','year') else 'accessories'
        if part:
            if state['pending'] not in ('model','year'):state.update(part_budget=None,part_strict=False)
            state['part']=part
        constraint=d.intent(s)
        if constraint['max_price'] is not None:state.update(part_budget=constraint['max_price'],part_strict=constraint['strict_budget'])
        if not state['part']:state['part']='accessories'
        if years and (explicit or year_reply or part):
            # Only use a year when clearly separated from a budget, or explicitly marked.
            if len(years)>1:return response(state,question='Upřesněte jeden rok výroby.')
            yr=next(iter(years))
            if not re.search(r'\b(?:do|pod|max|maximalne)\s*'+str(yr)+r'\b',s):state['year']=yr
        if not state['model']:
            state['pending']='model'
            return response(state,question='Na jakou motorku díl hledáte?',options=[x['label'] for x in MODELS.values()])
        if state['year'] is None:
            state['pending']='year'
            return response(state,question='Jaký rok výroby má vaše '+MODELS[state['model']]['label']+'?',options=[str(y) for y in MODELS[state['model']]['years']])
        state['pending']=''
        # Strip year/vehicle for budget interpretation, but keep explicit budget.
        fixture_query=s
        for pattern in MODEL_RE.values():fixture_query=re.sub(pattern,' ',fixture_query)
        rows=fixtures(state['model'],state['year'],state['part'],fixture_query,state['part_budget'],state['part_strict'])
        if not constraint['negative'] and not constraint['strict_weight']:
            rows=supplier_catalog.public_fitment(state['model'],state['year'],'mount' if state['part']=='plate_holder' else state['part'],state['part_budget'],state['part_strict'])+rows
        if state['part']=='plate_holder':rows=[r for r in rows if r.get('fitment_kind')=='supplier_reference']
        return response(state,rows,message=('Veřejný dodavatelský údaj a oddělené syntetické vazby. Před nákupem ověřte variantu; nejde o nabídku MotoVšem.' if any(r.get('fitment_kind')=='supplier_reference' for r in rows) else 'Pouze fiktivní testovací vazby. Skutečná kompatibilita není potvrzena.') if rows else 'Pro tuto kombinaci není ve vzorku testovací vazba. Skutečné díly nelze doporučit.',options=['Brzdové destičky','Příslušenství','Olejový filtr','Zavazadla'],demo_fitment=True)
    # Product sizing: no body data is sent to OpenAI or stored in the returned context.
    item_query=text
    item_query=' '.join(item_query.split())
    if measured and (not item_query or item_query in ('mam','ja','a','moje rozmery','rozmery')):item_query=previous
    if measured and not item_query:
        state.update(pending='',item='')
        return response(state,question='Na jaký typ výbavy chcete poradit velikost?',options=['Helma','Bunda','Rukavice'],message='Uveďte typ výbavy společně s obvodem v cm.',sizing=True,ai_available=False)
    if not item_query:return response(state,question='Co hledáte?')
    result=d.search(item_query)
    if not result['results'] and not result.get('suggestions') and not measured:
        alternative=language.lexical_query(item_query)
        if alternative!=item_query:
            candidate=d.search(alternative)
            if candidate['results']:result=candidate
    if not result['results'] and not result.get('suggestions') and not measured:
        alternative=domain.recovery_query(item_query)
        if alternative!=item_query:
            candidate=d.search(alternative)
            if candidate['results']:result=candidate
    if not measured:
        import local_advisor
        import moto_recovery
        recovered=moto_recovery.recover(item_query,result,d.catalogue()) if not result['results'] and not result.get('suggestions') else None
        if recovered is not None:result=recovered
    if not measured and recovered is None:
        import hybrid_preview
        import local_advisor, smart_search
        if smart_search.enabled():result=smart_search.resolve(item_query,result,use_ai)
        else:
            if hybrid_preview.enabled():result=hybrid_preview.search(item_query,result)
            held=None
            if local_advisor.enabled():
                import requirement_guard
                held=requirement_guard.hold(item_query,result)
            if held is not None:result=held
            elif use_ai and local_advisor.enabled():result=local_advisor.enhance(item_query,result)
    if result.get('held'):
        # Quote the customer's own spelling.
        import requirement_guard
        result=dict(result,clarification=requirement_guard.question(query) or result['clarification'])
    state['pending']='';state['item']=item_query[:200]
    items=result['results']
    if measured:
        # Private XLSX rows must not crowd out the explicitly synthetic chart demonstrations.
        synthetic=d.search(item_query,rows=d.synthetic())['results']
        seen={r['sku'] for r in items}
        items=items+[r for r in synthetic if r['sku'] not in seen]
        for r in items:
            r['cart_allowed']=False
            chart=DEMO_CHARTS.get(r['category'])
            if chart and r['source_kind']=='synthetic_demo' and chart[0] in measured:
                sizes=[sz for sz,(lo,hi) in chart[1].items() if lo<=measured[chart[0]]<=hi and sz in r['sizes'].split(',')]
                if sizes:
                    r['suggested_size']=sizes[0];r['size_kind']='synthetic_demo';r['cart_allowed']=True
                    r['reason']='Modelová velikost '+sizes[0]+' – testovací tabulka, nikoli výrobce'
                else:r['reason']='Mimo rozsah testovací tabulky'
            else:r['reason']='Chybí konkrétní tabulka výrobce; velikost nelze potvrdit'
        cats=set(result['filters']['categories'])
        needed={DEMO_CHARTS[c][0] for c in cats if c in DEMO_CHARTS}
        missing=needed-set(measured)
        if missing and not needed.intersection(measured):
            prompts={'head':'Jaký máte obvod hlavy v cm?','chest':'Jaký máte obvod hrudníku v cm?','waist':'Jaký máte obvod pasu v cm?','hand':'Jaký máte obvod dlaně v cm?'}
            state['pending']='measurement'
            question=prompts[next(iter(sorted(missing)))]
            return response(state,question=question,message='Výška a váha samy nestačí pro přesný výběr velikosti.')
        # Put synthetic size demonstrations first, clearly separated from real products.
        items.sort(key=lambda r:not bool(r.get('suggested_size')))
        confirmed_demo=any(r.get('suggested_size') for r in items)
        msg=('Ukázka velikostí podle fiktivní tabulky. Pro skutečný nákup potřebujeme tabulku konkrétního výrobce a správné vyzkoušení.' if confirmed_demo else 'Rozměr jsme rozpoznali. Zobrazené produkty odpovídají ostatním podmínkám, ale pro uvedený obvod nemáme ověřenou velikost. Před nákupem ověřte tabulku konkrétního výrobce a vyzkoušení.')
        if not items:msg='Rozměr jsme rozpoznali, ale ve vzorku nemáme produkt odpovídající ostatním podmínkám. Velikost nelze potvrdit.'
        return response(state,items[:24],message=msg,sizing=True,ai_available=False,**{k:result[k] for k in ('corrections','corrected_query','elapsed_ms')})
    for r in items:r['cart_allowed']=r.get('cart_allowed',True) and r['price'] is not None and (r['stock'] is None or r['stock']>0)
    options=result.get('suggestions',[]) if not items else []
    if items and set(result['filters']['categories'])&d.HELMETS:options=['Výklopná helma','Integrální helma','Otevřená helma']
    if items and result['filters']['winter']:options=['Zimní bunda','Termoprádlo','Zimní rukavice']
    return response(state,items,message=result.get('advice') or result['message'],question=(result.get('clarification') or ('Myslíte některý z těchto názvů?' if options else '')) if not items else '',options=options,engine=result.get('engine','rules'),ai_available=result.get('ai_available',local_advisor.enabled()),ai_status=result.get('ai_status',''),ai_intent=result.get('ai_intent',''),ai_ms=result.get('ai_ms'),**{k:result[k] for k in ('corrections','corrected_query','elapsed_ms')})
