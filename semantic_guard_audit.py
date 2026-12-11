"""Guarded semantic intent diagnostic, not integrated into the storefront.

Thresholds selected from the previous 25 measured examples, NOT probabilities.
Frozen new diagnostic examples have not been evaluated before this experiment.
No private inputs, no index writes, no external services beyond local Ollama.
"""
import re
import statistics
import time
import discovery as d
import hybrid_lab as lab
import intent_audit as original
import local_advisor as advisor
import relevance_audit as relevance
from performance_audit import percentile95

MIN_SIMILARITY=0.63
MIN_MARGIN=0.05

# These cases were authored after seeing the initial audit, but not used to
# select prototypes or thresholds. They are a small developer holdout, not
# an independent sample of customer traffic.
FRESH=[
 ("cold","Po hodině v sedle začínám klepat kosu, jaké vrstvy pomůžou?"),
 ("cold","Při ranní cestě mě studený vítr úplně profoukne."),
 ("cold","Jak zabránit tomu, aby mi cestou prochladlo tělo?"),
 ("heat","Pod závodním oblečením se v létě vařím, co dát na tělo?"),
 ("heat","Jakou spodní vrstvu zvolit, aby se na mě výstroj nelepila potem?"),
 ("heat","Během jízdy se přehřívám, poradíte co na sebe?"),
 ("rain","Čeká mě cesta za lijáku, jaké oblečení zvolit?"),
 ("rain","Na výletě často zmoknu, co by mě ochránilo před vodou?"),
 ("rain","Jak se vybavit na cestování v deštivých dnech?"),
 ("beginner","Teprve si dělám řidičák na motorku, jakou výstroj pořídit?"),
 ("beginner","Nikdy jsem nejezdil a potřebuji základní ochranné oblečení."),
 ("beginner","Jak se vybavit od hlavy k patě před začátkem motocyklové sezony jako nováček?"),
 ("glasses","Při nasazování přilby mě tlačí stranice dioptrických brýlí, co hledat?"),
 ("glasses","Jak vybrat přilbu, když musím za jízdy nosit brýle na dálku?"),
 ("glasses","Potřebuji přilbu s místem pro obroučky svých brýlí."),
 ("other","Kde máte nejbližší prodejnu?"),
 ("other","Jak se pere podšívka helmy?"),
 ("other","Potřebuju poradit s výměnou olejového filtru."),
 ("other","Kolik času trvá dobít interkom?"),
 ("other","Hledám výklopnou helmu na cestování."),
 ("other","Můžu vrátit objednávku z e-shopu?"),
 ("other","Chci bundu bez tepelné vložky."),
 ("other","Jak se připravit na technickou kontrolu motorky?"),
 ("other","Schuberth C5 matná černá"),
 ("other","Jakou přilbu mám koupit do 3000 korun?"),
 ("other","Hledám voděodolné rukavice od značky RST."),
 ("other","Potřebuji nepromokavou bundu velikost XL."),
 ("other","Po jízdě mám úplně mokré oblečení."),
 ("other","Na cestě je mi zima i horko, co dělat?"),
 ("other","Potřebuji helmu s brýlemi, ale nechci výklopnou.")
]
# "other" includes constrained or ambiguous requests that this broad-advice
# experiment deliberately leaves to the existing search/clarification path.

CONSTRAINT=re.compile(r"\d|\b(?:bez|ne|nechci|nikoli|krome|neni|nejsem|nejsou|jen|pouze|nesmi|musi|nutne|skladem|ihned|velikost\w*|xs|xl|xxl|damsk\w*|pansk\w*|detsk\w*|cern\w*|bil\w*|sed\w*|cerven\w*|modr\w*|karbon\w*|pinlock|homolog\w*|ece|levn\w*|drah\w*|rozpocet|cena|cenou|cenov\w*)\b")
QUESTION=re.compile(r"\b(?:co|jak|jakou|jaky|ktera|kterou|porad\w*|potrebu\w*|mam|jsem|mi|me|chci|hledam|zacin\w*|teprve)\b")
OUTSIDE=re.compile(r"\b(?:objednav\w*|zasilk\w*|prodejn\w*|reklamac\w*|vratit|doraz\w*|cistit|vycist\w*|prani|pere|dobit|nabij\w*|olej\w*|servis\w*|technick\w*\s+kontrol\w*)\b")

def gate(query,rows):
    s=d.norm(query)
    if len(s.split())<4 or not QUESTION.search(s):return "not_broad_question"
    if CONSTRAINT.search(s) or OUTSIDE.search(s):return "explicit_or_other"
    f=d.intent(s)
    if any(f[k] for k in ("part","negative","strict_weight","stock","size","homologation")) or f["max_price"] is not None:return "parsed_constraint"
    words=set(re.findall(r"[a-z0-9]+",s))
    brands={d.norm(r["brand"]) for r in rows}
    if any(b in words or (len(b)>3 and any(len(w)>=3 and b.startswith(w) for w in words)) for b in brands):return "brand"
    # Conflicting needs are not collapsed to one label.
    import smart_search
    if len(smart_search.signals(s))>1:return "multiple_needs"
    return ""

def accept(query,prediction,rows):
    reason=gate(query,rows)
    if reason:return None,reason
    label,similarity,margin,_=prediction
    if label=="other":return None,"other_label"
    if similarity<MIN_SIMILARITY:return None,"low_similarity"
    if margin<MIN_MARGIN:return None,"ambiguous"
    return label,"accepted"

def recommendations(query,label,rows):
    # The classifier alone never sets product facts. Route preserves parsed
    # categories, winter and glasses requirements and checks catalogue evidence.
    # Heat must never recommend winter items.
    source=[r for r in rows if not r["winter"]] if label=="heat" else rows
    return advisor.route(query,label,source)

def evaluate(cases,grouped,rows,group):
    records=[]
    print("\nSET:",group,flush=True)
    for expected,q in cases:
        t=time.perf_counter()
        reason=gate(q,rows)
        label=None
        prediction=None
        products=[]
        if not reason:
            prediction=original.classify(lab.embed([q])[0],grouped)
            label,reason=accept(q,prediction,rows)
        if label:
            rec=recommendations(q,label,rows)
            if rec is not None:products=rec[0]
        ms=(time.perf_counter()-t)*1000
        correct=(label==expected) if expected!="other" else label is None
        product_ok=False
        if expected!="other" and label==expected:
            product_ok=relevance.strict_score((expected,q,None),{"results":products})
        records.append(dict(expected=expected,label=label,correct=correct,product_ok=product_ok,ms=ms))
        diag="" if prediction is None else f" | raw {prediction[0]} cosine {prediction[1]:.3f} margin {prediction[2]:.3f}"
        print(f"{'OK' if correct else 'REVIEW'} | {q} | expected {expected} | accepted {label or 'ABSTAIN'} ({reason}){diag} | {ms:.1f} ms",flush=True)
        if label:print("  products:", " ; ".join(r["name"] for r in products[:3]) or "(none)",flush=True)
    advice=[r for r in records if r["expected"]!="other"]
    other=[r for r in records if r["expected"]=="other"]
    accepted=[r for r in records if r["label"] is not None]
    print(f"SUMMARY {group}: correct advice labels {sum(r['correct'] for r in advice)}/{len(advice)}; evidence-checked product passes {sum(r['product_ok'] for r in advice)}/{len(advice)}; other abstentions {sum(r['correct'] for r in other)}/{len(other)}; wrong accepted {sum(not r['correct'] for r in accepted)}/{len(accepted)}; abstained advice {sum(r['label'] is None for r in advice)}/{len(advice)}")
    print(f"Median {statistics.median(r['ms'] for r in records):.1f} ms; p95 {percentile95([r['ms'] for r in records]):.1f} ms",flush=True)

def main():
    grouped=original.build()
    rows=advisor.public_rows()
    print("Fixed thresholds:",MIN_SIMILARITY,MIN_MARGIN,flush=True)
    evaluate([(kind,q) for kind,q,_ in relevance.ADVICE]+original.CONTRAST,grouped,rows,"calibration_replay")
    evaluate(FRESH,grouped,rows,"new_diagnostic")
    print("Abstention is not successful advice. No browser timing or real store suitability. No change to customer search.")
if __name__=="__main__":main()
