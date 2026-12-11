"""Read-only local semantic intent experiment, separate from product retrieval.
No shop integration, no catalogue or customer inputs, no index modifications.
Prototypes are authored examples; the diagnostic queries are already seen.
A future untouched evaluation set and calibrated abstention are required.
"""
import math
import statistics
import time
from collections import defaultdict
import hybrid_lab as lab
import relevance_audit as audit
from performance_audit import percentile95

PROTOTYPES={
 "cold":("Zimní jízda a ochrana před chladem, tepelná izolace, zateplení.",
         "Na motorce mě zebou ruce a potřebuji teplejší vrstvy.",
         "Jak se udržet v teple při nízké venkovní teplotě?"),
 "heat":("Letní horko, přehřátí, pocení, prodyšnost a odvod vlhkosti.",
         "Chci lehké spodní oblečení, aby se pot odváděl od těla.",
         "Pod ochranným oděvem mi je příliš horko a potřebuji větrání."),
 "rain":("Jízda za mokra, déšť a ochrana před vodou, nepromokavost.",
         "Nechci aby voda pronikala do motocyklového oblečení.",
         "Co obléknout při deštivé předpovědi?"),
 "beginner":("Základní kompletní ochranná výbava pro nového motorkáře.",
             "Jsem nový jezdec a potřebuji vybavit od hlavy až k patě.",
             "Jak vybrat první ochrannou výstroj pro jízdu?"),
 "glasses":("Přilba vhodná pro člověka s dioptrickými brýlemi, prostor pro stranice.",
            "Pohodlné nasazení helmy přes dioptrické brýle.",
            "Potřebuji přilbu kompatibilní s brýlemi."),
 "other":("Název konkrétního výrobku, značka nebo číslo modelu.",
          "Dostupnost, cena, velikost, barva nebo náhradní díly.",
          "Dotaz mimo motocyklovou výbavu, počasí, doprava nebo objednávka.",
          "Vyber integrální přilbu nebo textilní bundu podle ceny.")
}
CONTRAST=[
 ("other","Schuberth C5"),
 ("other","LS2 ff 902"),
 ("other","Chci karbonovou helmu do 7000 Kč"),
 ("other","Brzdové destičky na MT-07"),
 ("other","Jak zjistím stav objednávky?"),
 ("other","Jak vyčistit plexi přilby?"),
 ("other","Černá bunda velikost L"),
 ("other","Jakou motorku si mám koupit?"),
 ("other","Kdy mi dorazí zásilka?"),
 ("other","Kolik stojí výměna oleje?")
]

def unit(vector):
    n=math.sqrt(sum(x*x for x in vector))
    if n<=0 or not math.isfinite(n):raise ValueError("Invalid vector norm")
    return [x/n for x in vector]

def classify(vector,prototypes):
    v=unit(vector)
    scores={}
    for label,vectors in prototypes.items():
        if not vectors:raise ValueError("Empty prototypes")
        if any(len(x)!=len(v) for x in vectors):raise ValueError("Mismatched vector dimensions")
        # Nearest exemplar, not an asserted probability.
        scores[label]=max(sum(x*y for x,y in zip(v,unit(p))) for p in vectors)
    ranked=sorted(scores.items(),key=lambda x:(-x[1],x[0]))
    if len(ranked)<2:raise ValueError("Need at least two labels")
    return ranked[0][0],ranked[0][1],ranked[0][1]-ranked[1][1],ranked[1][0]

def build():
    labels=[label for label,examples in PROTOTYPES.items() for _ in examples]
    texts=[x for examples in PROTOTYPES.values() for x in examples]
    start=time.perf_counter()
    vs=lab.embed(texts)
    print("Prototype embedding ms:",round((time.perf_counter()-start)*1000,1),flush=True)
    grouped=defaultdict(list)
    for label,v in zip(labels,vs):grouped[label].append(v)
    return grouped

def main():
    grouped=build()
    cases=[(kind,q) for kind,q,_ in audit.ADVICE]+CONTRAST
    results=[]
    for target,q in cases:
        t=time.perf_counter()
        v=lab.embed([q])[0]
        label,similarity,margin,runnerup=classify(v,grouped)
        ms=(time.perf_counter()-t)*1000
        results.append((target,label,ms,margin))
        print(f"{'OK' if target==label else 'FAIL'} | {q} | expected {target} | predicted {label} | next {runnerup} | cosine {similarity:.3f} | margin {margin:.3f} | {ms:.1f} ms",flush=True)
    print("\nSUMMARY — semantic intent only, not product relevance")
    for group in ("cold","heat","rain","beginner","glasses","other"):
        sub=[r for r in results if r[0]==group]
        print(f"{group}: {sum(r[0]==r[1] for r in sub)}/{len(sub)}")
    advice=[r for r in results if r[0]!="other"]
    other=[r for r in results if r[0]=="other"]
    print(f"Advice label accuracy: {sum(r[0]==r[1] for r in advice)}/{len(advice)}")
    print(f"Other label accuracy: {sum(r[0]==r[1] for r in other)}/{len(other)}")
    ms=[r[2] for r in results]
    print(f"Median {statistics.median(ms):.1f} ms; p95 {percentile95(ms):.1f} ms")
    print("No thresholds calibrated. Known evaluation queries; no product filters or actual recommendations tested. Never treat cosine as confidence probability.")
if __name__=="__main__":main()
