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
    print("Generated variants are built from the same vocabulary and do not measure independent Czech comprehension. Authored probes are category-only; not product relevance, fitment or advice. No actual product search, traffic logs, AI calls or browser timing.")
if __name__=="__main__":main()
