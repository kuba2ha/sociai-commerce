"""Large generated domain recognition suite plus authored realistic query probes.
Generated tests exercise the known lexicon; they are not independent relevance.
No private catalog, live store traffic, model calls, or network calls.
"""
from collections import defaultdict
import moto_domain as domain
import discovery as d

# Whole-query probes are authored separately from alias generation. They
# deliberately include implied needs, non-leading categories and combinations.
# Expected topic means main requested product, not any word mentioned.
PROBES=[
 ("helmet","Mám obvod hlavy 52 cm a hledám přilbu."),
 ("helmet","Chci helmu která nebude hučet na dálnici"),
 ("modular","Potřeboval bych výklopnou helmu na cestování"),
 ("integral","Integrálka s přípravou na brýle do čtyř tisíc"),
 ("open","Otevřená helma na skútr s velkým plexi"),
 ("mx_helmet","Motokrosová helma s kšiltem pro dítě"),
 ("helmet","Co na hlavu když nosím dioptrické brýle?"),
 ("jacket","Bunda do deště a na léto s větráním"),
 ("jacket","Měřím 190 cm mám dlouhé ruce a chci bundu"),
 ("jacket","Dámská bunda s chrániči loktů"),
 ("pants","Kalhoty s prodlouženými nohavicemi"),
 ("jeans","Kevlarové rifle do práce na motorce"),
 ("jeans","Chci aby to vypadalo jako normální džíny ale chránilo"),
 ("gloves","Rukavice na krátké prsty velikost M"),
 ("gloves","Zebou mě ruce na dálnici, co na ně?"),
 ("boots","Moto boty na širokou nohu číslo 46"),
 ("boots","Něco na nohy v čem můžu chodit celý den"),
 ("suit","Kombinéza na okruh dvoudílná velikost 54"),
 ("suit","Kožená kombinéza s hrbem"),
 ("shirt","Moto košile do města s chrániči"),
 ("hoodie","Mikina s chrániči co vypadá civilně"),
 ("base","Funkční triko pod kombinézu"),
 ("base","Pod kombinézou jsem úplně propocený"),
 ("thermal","Termoprádlo na zimu"),
 ("neck","Tunel na krk proti větru"),
 ("balaclava","Podhelmovka která netlačí pod přilbou"),
 ("rainwear","Nepromok přes bundu a kalhoty"),
 ("heated","Vyhřívané rukavice na cestování"),
 ("back_protector","Páteřák level 2 do bundy"),
 ("airbag","Airbagová vesta pod bundu"),
 ("knee_protector","Chrániče kolen na enduro"),
 ("elbow_protector","Loketní chrániče velikost L"),
 ("chest_protector","Chránič hrudníku na krosku"),
 ("protectors","Chrániče do kapsy v bundě"),
 ("visor","Plexi do helmy LS2 FF902"),
 ("pinlock","Pinlock na Schuberth C5"),
 ("pinlock","Mlží se mi hledí v helmě, potřebuju vložku"),
 ("goggles","MX brýle přes dioptrické"),
 ("liner","Lícnice do helmy velikost M"),
 ("intercom","Interkom pro dva co funguje i s Cardem"),
 ("intercom","Jak mám mluvit se spolujezdcem za jízdy?"),
 ("navigation","Moto navigace co funguje bez signálu"),
 ("phone_mount","Držák mobilu na Yamaha MT07 2020"),
 ("charger","USB zásuvka na řídítka"),
 ("heated_grips","Vyhřívané hefty na cestovní motorku"),
 ("luggage","Tankvak na magnet do 3000"),
 ("rack","Plotna pod kufr Givi na Honda CB500F"),
 ("crash_protection","Padáky na MT-07 2020"),
 ("cover","Plachta na motorku co stojí venku"),
 ("windscreen","Cestovní plexi na dlouhé výlety"),
 ("mirror","Zrcátka do konců řídítek"),
 ("exhaust","Ladák s homologací"),
 ("lock","Zámek na kotouč s alarmem"),
 ("stand","Montážní stojan na zadní kolo"),
 ("oil","Motorový olej 10W-40 JASO MA2"),
 ("oil_filter","Olejový filtr na MT07 2020"),
 ("air_filter","Vzduchový filtr na MT07 2020"),
 ("spark","Zapalovací svíčka NGK CR8E"),
 ("battery","Motobaterie YTX9-BS"),
 ("chain_care","Mazivo na řetěz co neprská na ráfek"),
 ("cleaning","Impregnace oblečení s membránou"),
 ("chain","Řetězovka na Kawasaki Z900 2021"),
 ("brakes","Brzdové desky na MT07 2020"),
 ("discs","Brzdové kotouče na MT07 2020"),
 ("fluid","Brzdová kapalina DOT 4"),
 ("clutch","Spojkové lamely na Honda CB500F 2022"),
 ("bearings","Ložiska kol na motorku"),
 ("suspension","Gufera vidlic na Yamaha"),
 ("tyres","Motopneu 180/55 ZR17"),
 ("tyres","Jaké gumy na moto když jezdím hlavně v dešti"),
 ("tubes","Duše do pneu 21 palců"),
 ("lever","Brzdová páčka na MT07 2020"),
 ("bike","Nová motorka na řidičák A2"),
 ("delivery","Kdy mi dorazí objednávka"),
 ("returns","Reklamace rozbitého interkomu"),
 ("store","Kde máte nejbližší prodejnu?"),
 ("mx_gear","Motokrosový dres pro dítě velikost L"),
 ("vest","Reflexní vesta přes bundu"),
 ("socks","Moto ponožky na dlouhé výlety"),
 ("boot_parts","Přezky na boty Sidi"),
 ("knee_sliders","Kolenní slidery na okruh"),
 ("neck_brace","Chránič krku na motokros"),
 ("kid_protection","Dětský krunýř na krosku"),
 ("earplugs","Špunty do uší na dálnici"),
 ("helmet_mount","Držák kamery na helmu"),
 ("helmet_bag","Taška na helmu do kufru"),
 ("helmet_spares","Mechanismus plexi pro C5"),
 ("camera","Akční kamera na moto"),
 ("communication_parts","Mikrofon k interkomu Cardo"),
 ("tracker","GPS lokátor motorky"),
 ("lights","LED blinkry s homologací"),
 ("fuses","Pojistky na motorku"),
 ("charging","Udržovací nabíječka akumulátoru"),
 ("soft_luggage","Rolovací vak na sedlo 30 litrů"),
 ("hard_luggage","Hliníkový kufr na cestování"),
 ("luggage_parts","Zámek kufru Givi"),
 ("straps","Kurty na motorku do dodávky"),
 ("handguards","Blástry na enduro"),
 ("engine_guard","Kryt pod motor Yamaha MT07"),
 ("radiator_guard","Mřížka chladiče na CB500F"),
 ("seat","Snížené sedlo na motorku"),
 ("pegs","Stupačky spolujezdce"),
 ("handlebar","Zvýšení řídítek na cestování"),
 ("grips","Gripy co nekloužou"),
 ("plate_holder","Držák SPZ na MT07 2020"),
 ("tank_pads","Tankpad na nádrž"),
 ("wheel_accessories","Čepičky ventilku"),
 ("coolant","Chladicí kapalina na motorku"),
 ("fork_oil","Olej do vidlic 10W"),
 ("gear_oil","Převodový olej 75W90"),
 ("grease","Vazelína na ložiska"),
 ("tools","Momentový klíč na servis"),
 ("puncture","Sada na opravu pneu na cestu"),
 ("wash","Šampon na motorku"),
 ("fuel_filter","Palivový filtr na MT07"),
 ("gasket","Těsnění pod hlavu"),
 ("piston","Pístní sada na dvoutakt"),
 ("cables","Spojkové lanko na MT07"),
 ("brake_hoses","Pancéřové hadice na CB500F"),
 ("brake_repair","Opravná sada brzdiče"),
 ("drive_belt","Řemen variátoru na skútr"),
 ("fuel_system","Palivové čerpadlo na motorku"),
 ("electrical_parts","Regulátor dobíjení na Hondu"),
 ("controls","Řadicí páka na enduro"),
 ("fairing","Kapoty na motorku"),
 ("sensors","Senzor ABS na zadní kolo"),
 ("tubeless","Bezdušová sada na enduro"),
 ("mousse","Mousse do pneu na závody"),
 ("gift","Dárkový poukaz pro motorkáře"),
 ("payment","Platba na splátky"),
 ("jacket","Hledám textilní bundu s membránou do 7000 Kč"),
 ("boots","Mám široké chodidlo a potřebuju moto boty"),
 ("air_filter","Mám MT07 2020 a sháním vzduchový filtr"),
 ("discs","Hledám přední brzdový kotouč na MT07 2020"),
 ("lever","Potřebuju náhradní brzdovou páčku"),
 ("helmet","Měřím obvod hlavy 56 cm a chci helmu"),
 ("gloves","Na zimu hledám rukavice které nepromoknou"),
 ("pants","Dámské kalhoty velikost M bez vložky"),
 ("pinlock","Co dělat když se mi mlží plexi na semaforu"),
 ("intercom","Chci si povídat se spolujezdcem bez kabelu"),
 ("tyres","Jak vybrat pneu na mokrou silnici 120/70 ZR17"),
 ("back_protector","Chci lehký páteřák level 2"),
 ("rainwear","Potřebuji něco přes kombinézu když začne pršet"),

]
OPENINGS=("","shanim ","prosim ","mate ","chtel bych ","potrebuju ")
def generated():
    # Keep one expected label per normalized query. Ambiguous generated
    # collisions are rejected rather than silently assigned a label.
    seen={}
    for group,words in (("exact",domain.EXACT),("typo",domain.VARIANTS)):
        for alias,topic in sorted(words.items()):
            for opening in OPENINGS:
                q=opening+alias
                if q in seen and seen[q]!=topic:raise ValueError("ambiguous generated case")
                if q not in seen:
                    seen[q]=topic
                    yield group,topic,q
def evaluate(cases):
    groups=defaultdict(lambda:[0,0])
    failures=[]
    for group,expected,q in cases:
        match=domain.recognize(q)
        actual=match[0] if match else None
        ok=expected==actual
        groups[group][0]+=int(ok);groups[group][1]+=1
        if not ok:failures.append((group,expected,q,actual))
    return groups,failures
GEAR_CATS={
 "helmet":{"modular","integral","open"},"modular":{"modular"},
 "integral":{"integral"},"open":{"open"},"jacket":{"jacket"},
 "pants":{"pants"},"gloves":{"gloves"},"boots":{"boots"},"base":{"base"},
 "thermal":{"base"},"neck":{"neck"},"balaclava":{"neck"},"intercom":{"intercom"}
}
PART_CATS={"luggage":{"luggage"},"cover":{"cover"},"oil_filter":{"filter"},"brakes":{"brakes"},"plate_holder":{"mount"}}
def preview_probes():
    """Run actual assistant first pass on public/synthetic demo only.
    Outcomes separate safe abstention from candidate coverage. Category-only
    scoring never establishes that material, size, fitment or advice is correct.
    """
    import discovery_assistant as assistant
    import local_advisor as advisor
    from unittest.mock import patch
    flags={"SOCIAI_PREPARED_SEARCH":"1","SOCIAI_SMART_ROUTING":"1",
           "SOCIAI_HYBRID_PREVIEW":"0","SOCIAI_AI_ADVISOR":"1",
           "SOCIAI_SEMANTIC_SUGGESTIONS":"0","SOCIAI_STRUCTURED_ASSORTMENT":"0","SOCIAI_UNIFIED_PREVIEW":"0"}
    rows=tuple(advisor.public_rows())
    counts=defaultdict(int)
    print("\nActual first-pass assistant probes (offline public/synthetic catalogue)")
    with patch.dict("os.environ",flags),patch("discovery.catalogue",return_value=rows),patch("local_advisor.public_rows",return_value=rows),patch("hybrid_lab.request",side_effect=AssertionError("unexpected external call")) as service:
        for expected,q in PROBES:
            r=assistant.assist(q,use_ai=False)
            found={p["category"] for p in r["results"]}
            allowed=GEAR_CATS.get(expected,PART_CATS.get(expected,set()))
            if r.get("domain_topic")==expected and not found:status="recognized_data_missing"
            elif r.get("domain_candidate")==expected and not found:status="clarify_candidate"
            elif found and allowed and found<=allowed:status="category_candidates"
            elif found:status="review_wrong_or_unverified_category"
            elif r.get("question"):status="clarification"
            else:status="no_candidates"
            counts[status]+=1
            print(f"{status:38} {expected:20} {q} | {', '.join(sorted(found)) or '-'}")
        print("External service calls attempted:",service.call_count)
    print("Assistant outcome counts:",dict(sorted(counts.items())))
    print("Category candidates do NOT establish fulfillment of every query qualifier; review product evidence and data availability separately.")
    return dict(counts)

def structured_probes():
    import moto_query_plan as planner
    count=0
    print("\nStructured subject diagnostic (explicit head / modifiers / request clause)")
    for expected,q in PROBES:
        p=planner.analyze(q)
        count+=int(p["topic"]==expected)
        if p["topic"]!=expected:print("SUBJECT MISS:",q,"expected",expected,"recognized",p["topic"],"need candidates",p["needs"])
    print("Structured explicit subject matches:",count,"/",len(PROBES))
    print("Features, material, riding and specifications are extracted as signals; not verified product attributes.")

def main():
    print("Topics:",len(domain.TOPICS),"families:",len({t[1] for t in domain.TOPICS}))
    print("Exact aliases:",len(domain.EXACT),"unambiguous generated typo aliases:",len(domain.VARIANTS))
    for label,cases in [("Generated lexicon regression",list(generated())),("Authored whole-query diagnostic",[("probe",t,q) for t,q in PROBES])]:
        groups,failures=evaluate(cases)
        print("\n"+label)
        for group,(ok,total) in groups.items():print(f"{group}: {ok}/{total} ({ok/total:.1%})")
        for group,expected,q,actual in failures[:100]:print("MISS:",q,"expected",expected,"recognized",actual)
        if len(failures)>100:print("Additional misses:",len(failures)-100)
    print("\nCatalogue capability map (existing path does not mean full coverage):")
    for topic,family,state,canonical,aliases in domain.TOPICS:
        print(f"{family:18} {topic:22} {state:9} {aliases[0]}")
    structured_probes()
    preview_probes()
    print("Generated variants are built from the same vocabulary and do not measure independent Czech comprehension. Authored probes are category-only; not product relevance, fitment or advice. No traffic logs, live AI calls or browser timing.")
if __name__=="__main__":main()
