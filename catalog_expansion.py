"""Public reference snapshots and clearly fictitious catalogue expansion.

No live price/stock claims, no fabricated model identifiers for real brands.
"""
def public():
    import discovery as d
    # Public MotoVsem product pages, price snapshots incl. VAT. URLs of photos
    # are from their product/category pages; browser delivery is not guaranteed.
    data=[
      ('1376235','SIXS BT TS1L V2 light – funkční triko','SIXS',1625,'Letní spodní triko s krátkým rukávem pod koženou kombinézu, prodyšný úplet, odvod potu a tepla.','sixs-bt-ts1l-v2-light-triko-p1376235/','https://www.motovsem.cz/images/0/3bba691bf49c5381/1/sixs-bt-ts1l-v2-light-triko.png?hash=-896979280','XS/S,M/L,XL/2XL,3XL/4XL'),
      ('1375306','SIXS BT TS2L V2 light – funkční triko s dlouhým rukávem','SIXS',1924,'Lehká prodyšná první vrstva pod kombinézu pro vysoké teploty; odvod potu a vlhkosti.','sixs-bt-ts2l-v2-light-triko-s-dl-rukavem-p1375306/?cid=442','https://www.motovsem.cz/images/0/f333782de188df58/0/sixs-bt-ts2l-v2-light-triko-s-dl-rukavem.png?hash=273483996','XS/S,M/L,XL/2XL,3XL/4XL'),
      ('1377036','SIXS BT STXL R V2 light – spodní kombinéza','SIXS',3199,'Lehká letní spodní kombinéza z prodyšné řady LIGHT BT V2 pro nošení pod koženou kombinézou.','sixs-bt-stxl-r-v2-light-spodni-pradlo-pod-kombinezu-p1377036/?cid=490','https://www.motovsem.cz/images/0/f580f063e1289f88/0/sixs-bt-stxl-r-v2-light-spodni-pradlo-pod-kombinezu.png?hash=273483996','XS/S,M/L,XL/2XL,3XL/4XL'),
      ('880123','Alpinestars RIDE TECH SUMMER – triko černá/červená','Alpinestars',1919,'Letní funkční triko s dlouhými rukávy, síťovanými plochami a odvodem potu pod kombinézu.','termopradlo-s-dlouhym-rukavem-ride-tech-summer-alpinestars-cerna-cervena-p880123/','https://www.motovsem.cz/images/0/760386a5841b47a2/1/termopradlo-s-dlouhym-rukavem-ride-tech-summer-alpinestars-cerna-cervena.jpg?hash=-896979280','XS/S,M/L,XL/2XL'),
      ('851209','RST 100219 TECH X COOLMAX – triko s dlouhým rukávem','RST',1350,'Funkční spodní triko s odvodem potu; regulace teploty v horku, vhodné pod další vrstvy.','rst-100219-tech-x-coolmax-mens-long-sleeve-top-p851209/','https://www.motovsem.cz/images/0/7d05389cb0abea90/3/rst-100219-tech-x-coolmax-mens-long-sleeve-top.png?hash=268791498','S/M,M/L,L/XL'),
    ]
    return [d.product('MV-'+i,name,brand,'base',price,None,desc,'public_demo',url='https://www.motovsem.cz/'+url,image_url=image,sizes=sizes) for i,name,brand,price,desc,url,image,sizes in data]

def synthetic():
    import discovery as d
    # Fictional collection names and fictional brand, deliberately not replicas of
    # real brand model names. Deterministic fixtures with varied intended use.
    rows=[]
    styles=[
      ('base','AirMesh','Letní funkční triko krátký rukáv',890,'Prodyšná síťovina, odvod potu, pod koženou kombinézu, rychleschnoucí.',False),
      ('base','RaceDry','Funkční triko dlouhý rukáv',1190,'Odvod potu, odvětrání a rychlé schnutí při jízdě v horku.',False),
      ('base','TrackSkin','Jednodílná spodní kombinéza',1790,'Prodyšná základní vrstva pod koženou kombinézu, odvod potu.',False),
      ('base','FlowLeg','Letní funkční spodky',790,'Prodyšné funkční kalhoty pod kombinézu, odvod potu.',False),
      ('base','MerinoCold','Zimní funkční triko',1390,'Modelová tepelná izolace pro zimu a chlad.',True),
      ('base','ThermoLeg','Zimní funkční spodky',990,'Modelová tepelná izolace pro chladné počasí.',True),
      ('jacket','StormTour','Cestovní bunda do deště',4290,'Modelová nepromokavá membrána; fiktivní vlastnost testovacího produktu.',False),
      ('pants','StormLeg','Nepromokavé moto kalhoty',2790,'Modelová nepromokavá membrána; fiktivní vlastnost.',False),
      ('gloves','StormGrip','Rukavice do deště',1290,'Modelová nepromokavá membrána; fiktivní vlastnost.',False),
      ('boots','StormRide','Cestovní moto boty',2890,'Modelová voděodolná membrána; fiktivní vlastnost.',False),
      ('jacket','VentTour','Letní síťovaná bunda',2990,'Modelové odvětrání a prodyšná síťovina.',False),
      ('gloves','VentGrip','Letní prodyšné rukavice',690,'Modelové odvětrání pro teplé počasí.',False),
    ]
    for j,(cat,line,title,price,desc,winter) in enumerate(styles):
        for k,color in enumerate(('černá','šedá','černo-červená','černo-modrá')):
            for edition in ('Core','Pro'):
                sku=f'DEMO-X-{j:02}-{k}-{edition}'
                rows.append(d.product(sku,f'SOCIAI LAB {line} {edition} – {title}, {color} (DEMO)','SOCIAI LAB',cat,price+100*k+(350 if edition=='Pro' else 0),2+k,'Fiktivní testovací produkt. '+desc,winter=winter,sizes='S,M,L,XL,2XL',group=f'DEMO-X-{j:02}-{edition}'))
    return rows

def featured():
    import discovery as d
    import discovery_photos
    rows={r['sku']:r for r in d.public_sample()}
    ids=['MV-1376235','MV-1375306','MV-1377036','MV-880123','MV-851209','MV-1274659','MV-392978','MV-1280563','MV-1180972','MV-1197190','MV-1256711','MV-376533']
    return [discovery_photos.decorate(rows[i]) for i in ids if i in rows]


def top_up(existing,minimum=50):
    """Fill each main category to a minimum of 50 synthetic SKU records.
    New items have distinct fictional names and no real manufacturer attribution."""
    import discovery as d
    templates={
      'modular':('Výklopná helma',3490,['TourFlip','CityFlip','RoadFlip','AirFlip','LongTrip'], 'Modelová cestovní přilba s výklopnou bradovou částí.'),
      'integral':('Integrální helma',2490,['RoadShell','TrackShell','CityShell','SportShell','AirShell'],'Modelová integrální silniční přilba.'),
      'open':('Otevřená helma',1390,['CityJet','UrbanJet','MetroJet','RetroJet','CoastJet'],'Modelová otevřená městská přilba.'),
      'jacket':('Moto bunda',2990,['VentTour','UrbanRide','StormTour','RoadMesh','ColdTour'],'Modelová textilní bunda.'),
      'base':('Funkční prádlo',690,['AirDry','TrackDry','FlowSkin','RaceLayer','ThermoLayer'],'Modelová spodní vrstva.'),
      'gloves':('Moto rukavice',690,['AirGrip','CityGrip','StormGrip','RoadGrip','ColdGrip'],'Modelové motocyklové rukavice.'),
      'pants':('Moto kalhoty',1990,['RoadLeg','UrbanLeg','StormLeg','MeshLeg','ColdLeg'],'Modelové motocyklové kalhoty.'),
      'boots':('Moto boty',1990,['RoadStep','CityStep','StormStep','AirStep','TourStep'],'Modelová motocyklová obuv.'),
      'neck':('Kukla a nákrčník',290,['AirHood','CityHood','StormHood','RoadHood','ColdHood'],'Modelová spodní vrstva pro hlavu a krk.'),
      'intercom':('Interkom',1790,['RideTalk','CityTalk','TourTalk','DuoTalk','RoadTalk'],'Modelový komunikátor bez potvrzených technických parametrů.')
    }
    out=[]
    for cat,(title,base,lines,desc) in templates.items():
        missing=max(0,minimum-sum(r['category']==cat for r in existing))
        for i in range(missing):
            line=lines[i%len(lines)]
            edition=i//len(lines)+1
            color=('černá','šedá','černo-červená','bílá','černo-modrá')[edition%5]
            sku=f'DEMO-Z-{cat}-{i+1:03}'
            winter=cat in d.WARM and line.startswith('Cold')
            extra=' Modelová tepelná izolace pro chlad.' if winter else ' Modelové odvětrání a prodyšnost.' if line.startswith(('Vent','Air','Mesh','RoadMesh')) else ''
            if line.startswith('Storm') and cat in ('jacket','pants','gloves','boots'):extra=' Modelová voděodolná membrána.'
            sizes='40,41,42,43,44,45,46' if cat=='boots' else '' if cat=='intercom' else 'XS,S,M,L,XL,2XL'
            out.append(d.product(sku,f'SOCIAI LAB {line} Edition {edition} – {title} {color} (DEMO)','SOCIAI LAB',cat,base+edition*120+(i%5)*170,1+i%9,'Fiktivní testovací produkt. '+desc+extra,winter=winter,sizes=sizes,group=sku,glasses=cat=='modular' and i%3==0))
    return out

def showcase():
    """Only public and synthetic rows; no private owner/supplier exports."""
    import discovery as d
    import discovery_photos
    import supplier_catalog
    rows=d.public_sample()+supplier_catalog.load(supplier_catalog.SAMPLE,public=True)+d.synthetic()
    groups=[]
    for cat,label in d.LABELS.items():
        if cat=='helmet':continue
        matched=[r for r in rows if r['category']==cat]
        # Actual public products first, then diverse fictional product families.
        selected=[];rest=[];seen=set()
        for r in matched:
            group=r.get('group',r['sku'])
            if group in seen:rest.append(r)
            else:selected.append(r);seen.add(group)
        groups.append({'category':cat,'label':label,'total':len(matched),'products':[discovery_photos.decorate(r) for r in (selected+rest)[:50]]})
    return groups
