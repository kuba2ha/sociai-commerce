"""Moto vocabulary and explicit product-head recognition.
This is a domain coverage map, NOT proof of stock, fitment or customer frequency.
Only unambiguous product heads may activate the preview guard. A feature
mentioned after a different product (helma s pinlockem) is not a new product.
"""
import re
import discovery as d
from functools import lru_cache

# id, family, existing capability, canonical equivalent (if any), aliases.
# 'missing' means no dedicated validated catalogue path yet.
TOPICS=(
 ("helmet","gear","existing","helma",("helma","prilba","blembak","skopek","helmu","prilbu","prilby","helmy")),
 ("modular","gear","existing","vyklopna helma",("vyklopna helma","vyklapecka","vyklopka","preklapecka","vyklopnou helmu","vyklapeci helmu","vyklopnou prilbu")),
 ("integral","gear","existing","integralni helma",("integralni helma","integralka","integrala","fullface","integralni helmu","integralni prilbu")),
 ("open","gear","existing","otevrena helma",("otevrena helma","otevrenka","jet helma","otevrenou helmu","otevrenou prilbu")),
 ("mx_helmet","gear","missing","",("motokrosova helma","mx helma","enduro helma","crossova prilba")),
 ("jacket","gear","existing","bunda",("moto bunda","bunda","bundicka","bundu","bundy","motobunda","motobundu")),
 ("pants","gear","existing","kalhoty",("moto kalhoty","kalhoty","motorkarske kalhoty","motokalhoty","kalhoty na motorku")),
 ("jeans","gear","missing","",("moto dziny","kevlarove rifle","motorkarske dziny","moto jeans","moto rifle","moto dzinu","moto dziny na motorku","motorkarske rifle")),
 ("gloves","gear","existing","rukavice",("rukavice","rukavky","rukavicky","rukavky na moto","mot rukavice")),
 ("boots","gear","existing","boty",("moto boty","boty","motoboty","motorkarske boty","motobot","obuv na motorku","moto obuv","motorkarskou obuv")),
 ("suit","gear","missing","",("kombineza","komboska","kombi na moto","kozena kombineza","dvoudilna kombineza","jednodilna kombineza","kombinezu","kombinezy","kombosku")),
 ("shirt","gear","missing","",("moto kosile","motorkarska kosile","kosile s chranici")),
 ("hoodie","gear","missing","",("moto mikina","mikina s chranici","motorkarska mikina")),
 ("base","gear","existing","funkcni pradlo",("funkcni pradlo","spodni vrstva","funkcni triko")),
 ("thermal","gear","existing","termopradlo",("termopradlo","termotriko","termo pradlo","termo triko")),
 ("neck","gear","existing","nakrcnik",("nakrcnik","tunel na krk","satek na krk")),
 ("balaclava","gear","existing","kukla",("kukla","podhelmovka","kukla pod helmu")),
 ("rainwear","gear","missing","",("nepromok","nepromoky","nepromokava kombineza","navleky do deste","plastenka na moto")),
 ("heated","gear","missing","",("vyhrivane obleceni","vyhrivane rukavice","vyhrivana vesta","vyhrivane ponozky")),
 ("back_protector","protection","missing","",("paterak","paterni chranic","zadovy chranic","chranic patere")),
 ("airbag","protection","missing","",("airbagova vesta","airbag na moto","moto airbag","airbag")),
 ("knee_protector","protection","missing","",("chranice kolen","kolenni chranice","kolenni ortezy","kolenni protektory")),
 ("elbow_protector","protection","missing","",("chranice loktu","loketni chranice","loketni protektory")),
 ("chest_protector","protection","missing","",("hrudni chranic","chranic hrudniku","krunyr")),
 ("protectors","protection","missing","",("chranice","protektory","ochranne vlozky")),
 ("visor","helmet_accessory","missing","",("plexi do helmy","plexi na helmu","hledi","hledi do prilby","plexi")),
 ("pinlock","helmet_accessory","missing","",("pinlock","protizamlzovaci folie","vlozka proti mlzeni","pinlok","pinlockova vlozka")),
 ("goggles","helmet_accessory","missing","",("motokrosove bryle","mx bryle","crossove bryle","enduro bryle")),
 ("liner","helmet_accessory","missing","",("vystelka do helmy","licnice","vnitrni polstrovani","interier helmy")),
 ("intercom","electronics","existing","interkom",("interkom","komunikator","intercom","handsfree na moto","interkomy","komunikatory")),
 ("navigation","electronics","missing","",("moto navigace","navigace na motorku","gps na motorku","navigace")),
 ("phone_mount","electronics","missing","",("drzak telefonu","drzak mobilu","drzak na mobil","drzak na telefon")),
 ("charger","electronics","missing","",("usb zasuvka","nabijecka telefonu","usb nabijecka","nabijeci zasuvka")),
 ("heated_grips","electronics","missing","",("vyhrivane hefty","vyhrivane rukojeti","vyhrivane gripy")),
 ("luggage","accessory","existing","",("moto kufr","kufr","brasna","tankvak","zavazadla","tankvaky","kufry","brasny")),
 ("rack","accessory","missing","",("nosic kufru","plotna pod kufr","montazni plotna","drzak kufru")),
 ("crash_protection","accessory","missing","",("padaky","padaci ram","padaci protektory","padaci ramy")),
 ("cover","accessory","existing","",("plachta na motorku","plachta","kryci plachta")),
 ("windscreen","accessory","missing","",("cestovni plexi","vetrny stit","plexi na motorku","vetrolam")),
 ("mirror","accessory","missing","",("zrcatka","zpetne zrcatko","moto zrcatko")),
 ("exhaust","accessory","missing","",("vyfuk","koncovka vyfuku","svody","ladak")),
 ("lock","accessory","missing","",("zamek na kotouc","zamek na motorku","kotoucovy zamek","zabezpeceni motorky")),
 ("stand","accessory","missing","",("montazni stojan","stojan na motorku","paddock stojan")),
 ("oil","maintenance","missing","",("motorovy olej","moto olej","olej do motorky","olej")),
 ("oil_filter","maintenance","existing","",("olejovy filtr","filtr oleje","olejovy filtr na motorku")),
 ("air_filter","maintenance","missing","",("vzduchovy filtr","filtr vzduchu","sportovni filtr","vzduchac","vzduchovy filtracni element")),
 ("spark","maintenance","missing","",("zapalovaci svicka","svicka do motorky","svicky")),
 ("battery","maintenance","missing","",("motobaterie","baterie do motorky","akumulator","baterie")),
 ("chain_care","maintenance","missing","",("mazivo na retez","sprej na retez","cistic retezu","mazani retezu")),
 ("cleaning","maintenance","missing","",("cistic motorky","cistic helmy","impregnace obleceni","cistic plexi")),
 ("chain","parts","missing","",("retezova sada","retezovka","retez na motorku","rozeta","predni kolecko","retezovku","retezovou sadu")),
 ("brakes","parts","existing","",("brzdove desticky","brzdove oblozeni","brzdove desky","desky na brzdy","brzdove desticky na motorku")),
 ("discs","parts","missing","",("brzdovy kotouc","brzdove kotouce","kotouce na motorku")),
 ("fluid","parts","missing","",("brzdova kapalina","brzdovka")),
 ("clutch","parts","missing","",("spojkove lamely","spojkova sada","spojka")),
 ("bearings","parts","missing","",("loziska kol","lozisko kola","lozisko rizeni")),
 ("suspension","parts","missing","",("gufera vidlic","pruziny vidlic","tlumice","vidlicovy olej")),
 ("tyres","parts","missing","",("pneumatiky","motopneu","pneu na motorku","gumy na moto","zadni pneu","predni pneu","pneu","pneumatika","pneumatiku","motogumy")),
 ("tubes","parts","missing","",("duse do pneu","moto duse","duse")),
 ("lever","parts","missing","",("brzdova packa","spojkova packa","packy na motorku","brzdovou packu","spojkovou packu")),
 ("bike","vehicle","missing","",("nova motorka","ojety motocykl","motorka na a2","skutr do mesta","novy motocykl")),
 ("delivery","service","missing","",("doprava","doruceni objednavky","stav zasilky","kdy dorazi","kdy mi dorazi objednavka","kdy mi prijde objednavka")),
 ("returns","service","missing","",("vraceni zbozi","reklamace","vymena velikosti","vratit objednavku")),
 ("store","service","missing","",("oteviraci doba","nejblizsi prodejna","kontakt na prodejnu","kde mate nejblizsi prodejnu","kde je nejblizsi prodejna")),
 ("mx_gear","gear","missing","",("motokrosovy dres","mx dres","crossovy dres","enduro dres","motokrosove kalhoty","mx kalhoty")),
 ("vest","gear","missing","",("moto vesta","kozena vesta","reflexni vesta","bezpecnostni vesta")),
 ("socks","gear","missing","",("moto ponozky","motorkarske ponozky","podkolenky","termo ponozky")),
 ("boot_parts","gear","missing","",("slidery na boty","prezky na boty","nahradni prezky bot")),
 ("knee_sliders","protection","missing","",("kolenni slidery","slidery na kombinezu","slidery kolen")),
 ("neck_brace","protection","missing","",("krcni chranic","chranic krku","neck brace")),
 ("kid_protection","protection","missing","",("detsky krunyr","detske chranice","detsky paterak")),
 ("earplugs","helmet_accessory","missing","",("spunt do usi","spunty do usi","ochrana sluchu","zatky do usi")),
 ("helmet_mount","helmet_accessory","missing","",("drzak kamery na helmu","drzak interkomu na helmu")),
 ("helmet_bag","helmet_accessory","missing","",("vak na helmu","taska na helmu","obal na prilbu")),
 ("helmet_spares","helmet_accessory","missing","",("mechanismus plexi","mechanika hledicka","srouby plexi","nahradni ventilace helmy")),
 ("camera","electronics","missing","",("akcni kamera","kamera na motorku","moto kamera")),
 ("communication_parts","electronics","missing","",("mikrofon k interkomu","reproduktory do helmy","sluchatka k interkomu")),
 ("tracker","electronics","missing","",("gps lokator","gps tracker","lokator motorky")),
 ("lights","electronics","missing","",("pridavna svetla","moto svetlomet","led blinkry","blinkry","zarovka do motorky")),
 ("fuses","electronics","missing","",("pojistky na motorku","moto pojistka","pojistkove pouzdro")),
 ("charging","electronics","missing","",("nabijecka motobaterie","udrzovaci nabijecka","nabijecka akumulatoru")),
 ("soft_luggage","accessory","missing","",("textilni brasny","rolovaci vak","vodotesny vak","sedlova brasna")),
 ("hard_luggage","accessory","missing","",("hlinikovy kufr","bocni kufry","horni kufr","topcase","top case")),
 ("luggage_parts","accessory","missing","",("zamek kufru","opěrka kufru","operka spolujezdce","vnitrni taska do kufru")),
 ("straps","accessory","missing","",("upinaci popruhy","gumicuk","sitka na zavazadla","kurty na motorku")),
 ("handguards","accessory","missing","",("blastry","chranice rukou na riditka","kryty pacek","handguardy")),
 ("engine_guard","accessory","missing","",("kryt motoru","kryt vany","kryt pod motor","skid plate")),
 ("radiator_guard","accessory","missing","",("kryt chladice","mrizka chladice","ochrana chladice")),
 ("seat","accessory","missing","",("sedlo","komfortni sedlo","snizene sedlo","sedacka na motorku")),
 ("pegs","accessory","missing","",("stupacky","prepakovani","stupacky spolujezdce")),
 ("handlebar","accessory","missing","",("riditka","predstavce riditek","zvyseni riditek","adapter riditek")),
 ("grips","accessory","missing","",("gripy","hefty","rukojeti riditek")),
 ("plate_holder","accessory","existing","",("drzak spz","drzak registracni znacky","kratky drzak spz")),
 ("tank_pads","accessory","missing","",("tankpad","tank pad","polep nadrze","protiskluzove polepy nadrze")),
 ("wheel_accessories","accessory","missing","",("ventilky","cepicky ventilku","zavazi na kola")),
 ("coolant","maintenance","missing","",("chladici kapalina","nemrznouci smes","antifreeze")),
 ("fork_oil","maintenance","missing","",("olej do vidlic","olej do tlumicu")),
 ("gear_oil","maintenance","missing","",("prevodovy olej","olej do prevodovky")),
 ("grease","maintenance","missing","",("vazelina","mazaci tuk","medena pasta")),
 ("tools","maintenance","missing","",("moto naradi","momentovy klic","nytovacka retezu","stahovak","sada naradi")),
 ("puncture","maintenance","missing","",("sada na opravu pneu","opravna sada pneumatik","knoty do pneu","lepeni duse")),
 ("wash","maintenance","missing","",("sampon na motorku","kartac na retez","mikrovlaknova uterka","odmastovac")),
 ("fuel_filter","maintenance","missing","",("palivovy filtr","benzinovy filtr","filtr paliva")),
 ("gasket","parts","missing","",("tesneni motoru","tesneni pod hlavu","tesneni vika","sada tesneni")),
 ("piston","parts","missing","",("pistni sada","pistni krouzky","pist","valec motoru")),
 ("cables","parts","missing","",("spojkove lanko","plynove lanko","lanko spojky","lanko plynu")),
 ("brake_hoses","parts","missing","",("brzdove hadice","pancerove hadice","brzdova hadicka")),
 ("brake_repair","parts","missing","",("opravna sada brzdice","brzdovy pistek","brzdovy trmen","brzdova pumpa")),
 ("drive_belt","parts","missing","",("variator","remen variatoru","variatorovy remen","valecky variatoru")),
 ("fuel_system","parts","missing","",("palivove cerpadlo","karburator","vstrikovac","palivovy kohout")),
 ("electrical_parts","parts","missing","",("regulator dobijeni","starter","stator","zapalovaci civka","startovaci rele")),
 ("controls","parts","missing","",("radici paka","radicka","brzdovy pedal","pedal brzdy")),
 ("fairing","parts","missing","",("kapoty","kapotaz","plast na motorku","blatnik")),
 ("sensors","parts","missing","",("lambda sonda","senzor abs","cidlo teploty","cidlo tlaku oleje")),
 ("tubeless","parts","missing","",("bezduse ventilek","bezdušová sada","tubeless kit")),
 ("mousse","parts","missing","",("mousse do pneu","mousse","bib mousse")),
 ("gift","service","missing","",("darkovy poukaz","darkovy voucher","darkova karta")),
 ("payment","service","missing","",("platba na splatky","moznosti platby","platba kartou","dobirka")),

)
BY_ID={t[0]:t for t in TOPICS}
OPENING=re.compile(r"^(?:(?:dobry den|ahoj|cau|zdar|hele|prosim|potreboval bych|potrebovala bych|chtel bych|chtela bych|shanim|koukam po|rad bych|rada bych|hledam|potrebuji|potrebuju|chci|mate|ukaz mi|ukazte mi|nejakou|nejaky|nejake|jak vybrat|jaky|jakou|jake|ktery|kterou)\b[\s,:!?]*)+")
# Exact phrases take precedence, including longer categories sharing a noun.
EXACT={}
for topic,family,state,canonical,aliases in TOPICS:
    for alias in aliases:
        key=d.norm(alias)
        if key in EXACT and EXACT[key]!=topic:raise ValueError("ambiguous alias "+key)
        EXACT[key]=topic

def variants():
    candidates={}
    for alias,topic in EXACT.items():
        # One edit within a distinctive alphabetic word, never on a number.
        for m in re.finditer(r"[a-z]{6,}",alias):
            w=m[0]
            edits={w[:i]+w[i+1:] for i in range(len(w))}
            edits.update(w[:i]+w[i+1]+w[i]+w[i+2:] for i in range(len(w)-1))
            for edit in edits:
                value=alias[:m.start()]+edit+alias[m.end():]
                if value not in EXACT:candidates.setdefault(value,set()).add(topic)
    return {k:next(iter(v)) for k,v in candidates.items() if len(v)==1}

VARIANTS=variants()
def pattern(words):
    return re.compile(r"^(?P<head>"+"|".join(re.escape(w) for w in sorted(words,key=lambda x:(-len(x),x)))+r")\b")
EXACT_HEAD=pattern(EXACT)
TYPO_HEAD=pattern(VARIANTS)

@lru_cache(maxsize=2048)
def recognize(query):
    s=d.norm(query)
    head=OPENING.sub("",s).lstrip()
    match=EXACT_HEAD.match(head)
    # A longer typo phrase can be more specific than an exact generic noun.
    typo=TYPO_HEAD.match(head)
    if typo and (not match or len(typo[0])>len(match[0])):
        return VARIANTS[typo[0]],typo[0],head[typo.end():].strip(),True
    if match:return EXACT[match[0]],match[0],head[match.end():].strip(),False
    return None

# Only truly equivalent forms are rewritten; broad synonyms and attributes
# remain as typed. The rest of the query is never removed.
EQUIVALENTS={
 "integrala":"integralni helma","fullface":"integralni helma",
 "jet helma":"otevrena helma","bundicka":"bunda",
 "motorkarske kalhoty":"kalhoty","motoboty":"boty","motorkarske boty":"boty",
 "podhelmovka":"kukla","tunel na krk":"nakrcnik",
 "intercom":"interkom","handsfree na moto":"interkom",
 "brzdove desky":"brzdove desticky","desky na brzdy":"brzdove desticky",
}
def equivalent_query(query):
    match=recognize(query)
    if not match or match[3] or match[1] not in EQUIVALENTS:return query
    return (EQUIVALENTS[match[1]]+" "+match[2]).strip()

def recovery_query(query):
    """Only a unique generated typo on an existing product head, after no hits."""
    match=recognize(query)
    if not match or not match[3]:return query
    topic,head,tail,_=match
    _,family,state,canonical,_=BY_ID[topic]
    if state!="existing" or family not in ("gear","electronics") or not canonical:return query
    return (canonical+" "+tail).strip()

def preview_action(query):
    """Only explicit unsupported product heads are intercepted.
    Do not route speculative typo-only hits to a different catalogue.
    """
    match=recognize(query)
    if not match:return None
    topic,head,tail,typo=match
    _,family,state,canonical,_=BY_ID[topic]
    if state=="missing" and not typo:return topic
    return None

def unsupported_message(topic):
    family=BY_ID[topic][1]
    if family in ("parts","maintenance","accessory","electronics","helmet_accessory"):
        return "Rozpoznali jsme typ požadovaného dílu nebo příslušenství. V tomto vzorku nemáme ověřená data pro jeho výběr; kompatibilitu ani dostupnost nelze potvrdit."
    if family=="service":
        return "Tento dotaz patří zákaznickému servisu. Demo nemá přístup k objednávkám, aktuální dopravě ani údajům prodejen."
    if family=="vehicle":
        return "V tomto prezentačním katalogu nemáme ověřené nabídky motocyklů."
    return "Rozpoznali jsme požadovaný druh výbavy, ale v prezentačním katalogu pro něj zatím nemáme samostatná ověřená produktová data."
