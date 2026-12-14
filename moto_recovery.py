"""Evidence-gated recovery for a bounded set of natural-language requests.

Full-match templates prevent silently deleting arbitrary qualifiers. Only
catalogue evidence is used, not generated attributes. No network or AI calls.
This is a demo recovery path, not certification or a general intent parser.
"""
import re, os
import discovery as d
import discovery_photos
import hybrid_policy as policy
import ai_search

OPENING=re.compile(r"^(?:(?:hledam|shanim|chci|chtel bych|chtela bych|potrebuji|potrebuju|potreboval bych|potrebovala bych)\s+)+")
BUDGET=re.compile(r"\s+(do|pod|max|maximalne)\s+(\d+(?:[.,]\d+)?)\s*(?:kc|czk|korun)$")
RULES=(
 (r"funkcni trik[oa]\s+pod\s+kombinezu",{"base"},("shirt","under_suit")),
 (r"(?:textilni bunda|textilni bundu)\s+s\s+membranou",{"jacket"},("textile","membrane")),
 (r"bunda\s+(?:do deste a na leto|na leto a do deste)\s+s\s+vetranim",{"jacket"},("rain","ventilation")),
 (r"(?:na zimu hledam rukavice ktere nepromoknou|zimni rukavice do deste|zimni nepromokave rukavice)",{"gloves"},("winter","rain")),
 (r"(?:zebou me ruce na dalnici,? co na ne|mrznou mi ruce pri jizde|zebou me prsty na motorce)",{"gloves"},("winter",)),
 (r"integralni helma\s+s\s+pripravou\s+na\s+bryle",{"integral"},("glasses",)),
)
CLARIFY=(
 (r"(?:co delat kdyz se mi mlzi plexi na semaforu|mlzi se mi hledi v helme,? potrebuju vlozku|mlzi se mi plexi v helme)", "Jaký přesný model přilby máte? Proti mlžení existují různé možnosti; kompatibilitu vložky musíme ověřit."),
 (r"(?:jak mam mluvit se spolujezdcem za jizdy|chci si povidat se spolujezdcem bez kabelu)", "Hledáte interkom pro dvě přilby? Jaké modely přileb nebo interkomů už máte?"),
 (r"(?:co na hlavu kdyz nosim dioptricke bryle|jakou helmu na dioptricke bryle)", "Hledáte integrální, výklopnou nebo otevřenou přilbu? Prostor pro brýle musí být uveden u konkrétního modelu."),
 (r"(?:potrebuji neco pres kombinezu kdyz zacne prset|co pres kombinezu do deste)", "Hledáte jednodílný nebo dvoudílný nepromok přes stávající výbavu?"),
 (r"(?:chci aby to vypadalo jako normalni dziny ale chranilo)", "Hledáte ochranné moto džíny pro běžné nošení? Upřesněte velikost a rozpočet."),
)

# Opt-in acceptance fixes: narrowly recognized needs must match actual
# attributes in the source catalogue, regardless of what the LLM proposes.
# Do not treat unknown residual modifiers as permission to broaden a search.
PREVIEW_RULES=(
 (r"(?:v lete se mi lepi kombineza na telo(?:,? co si dat pod ni)?|v lete se mi lepi kombineza na telo co si mam vzit pod ni)",{"base"},("under_suit","heat","not_winter")),
 (r"(?:co si vzit na ruce,? aby mi za studeneho rana nezably prsty|co na ruce kdyz mi pri jizde zebou prsty)",{"gloves"},("winter",)),
 (r"v prilbe me tlaci obroucky dioptrickych bryli",{"modular","integral","open"},("glasses","glasses_text")),
 (r"kdyz jedu v (?:desti|lijaku),? promoknou mi kalhoty",{"pants"},("waterproof",)),
)
PREVIEW_CLARIFY=(
 (r"chci komunikovat se spolujezdcem bez kabelu","Hledáte bezdrátový interkom pro dvě přilby? Jaké přilby nebo interkomy už máte? Ve vzorku nemáme doložené parametry bezdrátového spojení pro konkrétní produkt."),
 (r"chci (?:prilbu|prilba|helmu|helma),? ktera nebude hucet na dalnici","Jaký typ přilby a rozpočet preferujete? Ve vzorku chybí údaje o hlučnosti. Tichost konkrétní přilby nelze potvrdit jen podle typu nebo ceny."),
)

PATTERNS={
 "shirt":r"\btrik[oa]\b",
 "waterproof":r"\b(?:nepromokav\w*|waterproof|vodotesn\w*)\b",
 "glasses_text":r"\b(?:priprav\w*\s+pro|prostor\w*\s+pro|vhodn\w*\s+pro|pro)\s+dioptricke\s+bryle\b",
 "under_suit":r"\bpod\s+(?:kozenou\s+)?kombinezu\b",
 "textile":r"\btextiln\w*\b",
 "membrane":r"\bmembran\w*\b",
 "ventilation":r"\b(?:odvetr\w*|ventilac\w*|prodysn\w*|sitovan\w*)\b",
}
NEGATIVE=re.compile(r"\b(?:bez|neni|nejsou|nikoli|nezaruc\w*|nem[aá]|neobsahuje)\b")
def evidence(row,key):
    if key in ("winter","glasses"):return row.get(key) is True
    if key=="rain":return policy.evidence(row,"rain")
    if key=="not_winter":return row.get("winter") is False
    if key=="heat":return policy.evidence(row,"heat")
    text=d.norm(row.get("name","")+" "+row.get("description",""))
    # Conservative local positive-text signal; ambiguous descriptions abstain.
    return bool(re.search(PATTERNS[key],text)) and not NEGATIVE.search(text)

def recover(query,baseline,rows):
    if baseline["results"] or baseline.get("suggestions"):return None
    s=d.norm(query).rstrip(" .?!")
    preview=os.environ.get('SOCIAI_UNIFIED_PREVIEW')=='1'
    for pattern,question in (CLARIFY+PREVIEW_CLARIFY if preview else CLARIFY):
        if re.fullmatch(pattern,s):
            return dict(baseline,clarification=question,advice="Původní požadavek nebyl nahrazen jiným výrobkem.",engine="need_clarify",ai_available=False)
    normalized=ai_search.normalize(s)
    budget=BUDGET.search(normalized)
    limit=float(budget[2].replace(",",".")) if budget else None
    strict=bool(budget and budget[1]=="pod")
    body=normalized[:budget.start()] if budget else normalized
    body=OPENING.sub("",body)
    for pattern,cats,required in (RULES+PREVIEW_RULES if preview else RULES):
        if not re.fullmatch(pattern,body):continue
        eligible=[]
        for row in rows:
            if row["category"] not in cats:continue
            price=row["price"]
            if limit is not None and (price is None or price>limit or (strict and price==limit)):continue
            if not all(evidence(row,k) for k in required):continue
            eligible.append(row)
        eligible.sort(key=lambda r:(r["source_kind"]!="public_demo",r["price"] is None,r["price"] or 0,r["sku"]))
        items=[]
        for row in eligible[:24]:
            item=discovery_photos.decorate(dict(row))
            item.update(cart_allowed=False,reason="Shoda podle popisu katalogu; vhodnost ověřte"+(" · fiktivní produkt" if row["source_kind"]=="synthetic_demo" else ""))
            items.append(item)
        msg=("Kandidáti podle dostupného katalogového popisu. Nejde o potvrzení vhodnosti, aktuální ceny ani skladovosti." if items else "Rozumíme požadavku, ale ve vzorku nemáme dostatek údajů pro potvrzení všech podmínek.")
        if items and all(r["source_kind"]=="synthetic_demo" for r in items):msg+=" Pouze fiktivní demo produkty; chybí doložené skutečné zboží."
        return dict(baseline,results=items,total=len(items),advice=msg,engine="evidence_recovery",ai_available=False,
                    clarification="" if items else "Chcete upřesnit požadované vlastnosti nebo rozpočet?")
    return None
