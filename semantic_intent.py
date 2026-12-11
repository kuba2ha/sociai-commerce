"""Shared semantic exemplars and cosine scoring; no service calls."""
import math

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

