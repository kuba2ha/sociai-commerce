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
import need_parser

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
 "glasses_text":r"\b(?:priprav\w*\s+pro|prostor\w*\s+pro|vhodn\w*\s+pro|pro)\s+dioptricke\s+bryle\b",
 "under_suit":r"\bpod\s+(?:kozenou\s+)?kombinezu\b",
 "textile":r"\btextiln\w*\b",
 "membrane":r"\bmembran\w*\b",
 "ventilation":r"\b(?:odvetr\w*|ventilac\w*|prodysn\w*|sitovan\w*)\b",
}
NEGATIVE=re.compile(r"\b(?:bez|neni|nejsou|nikoli|nezaruc\w*|nem[aá]|neobsahuje)\b")
def evidence(row,key):
    if key in ("winter","glasses"):return row.get(key) is True
    if key in ("rain","waterproof"):return policy.evidence(row,key)
    if key=="not_winter":return row.get("winter") is False
    if key=="heat":return policy.evidence(row,"heat")
    text=d.norm(row.get("name","")+" "+row.get("description",""))
    # Conservative local positive-text signal; ambiguous descriptions abstain.
    return bool(re.search(PATTERNS[key],text)) and not NEGATIVE.search(text)

LABELS={"gloves":"rukavice","boots":"boty","neck":"nákrčník nebo kuklu","jacket":"bundu","pants":"kalhoty","base":"funkční prádlo"}
def compose(query,baseline,rows):
    """Answer a body-part need that no exact template covers. Catalogue
    attributes decide; every stated constraint stays a hard filter."""
    brands={d.norm(r["brand"]) for r in rows}
    need=need_parser.parse(query,brands)
    if need is None:return None
    def ask(question):
        return dict(baseline,results=[],total=0,clarification=question,advice=question,engine="need_clarify",ai_available=False)
    if need["ambiguous"]=="owned":
        return ask("Píšete, že tuto výbavu už máte. Hledáte teplejší náhradu, nebo doplňkovou vrstvu? Upřesněte prosím.")
    if need["ambiguous"]:
        return ask("Myslíte chodidla (boty), nebo celé nohy (kalhoty či spodní vrstva)? Upřesněte prosím, ať nenabídneme něco jiného.")
    if need["conflict"]:
        return ask("Popisujete potíž s jinou částí těla, než pro kterou je zvolený druh zboží. Co hledáte především?")
    if need["unsupported"]:
        return ask("Teplotní rozsah ani vyhřívání v katalogu doložené nemáme, proto tuto podmínku nemůžeme potvrdit. Chcete hledat bez ní?")
    water=policy.water_kind(query)
    required=(["winter"] if need["cold"] else [])+([water] if need["waterproof"] else [])
    groups={c:[] for c in sorted(need["categories"])}
    for row in rows:
        price=row["price"]
        if row["category"] not in groups:continue
        if need["price"] is not None and (price is None or price>need["price"] or (need["strict_price"] and price==need["price"])):continue
        if need["size"] and need["size"] not in row["sizes"].split(","):continue
        if need["stock"] and not (row["stock"] is not None and row["stock"]>0):continue
        if need["brands"] and not d.matches_brand(row,need["brands"]):continue
        if not all(evidence(row,k) for k in required):continue
        groups[row["category"]].append(row)
    for group in groups.values():
        group.sort(key=lambda r:(r["source_kind"]!="public_demo",r["price"] is None,r["price"] or 0,r["sku"]))
    # Alternate categories so one body part cannot push another off the page.
    eligible=[g[i] for i in range(max(map(len,groups.values()),default=0)) for g in groups.values() if i<len(g)]
    wanted=" + ".join(([ "zimní určení"] if need["cold"] else [])+(["nepromokavost v popisu" if water=="waterproof" else "ochrana proti vodě v popisu"] if need["waterproof"] else []))
    missing=[LABELS[c] for c,g in groups.items() if not g]
    result=present(baseline,eligible)
    understood="Rozumíme, že hledáte "+", ".join(LABELS[c] for c in groups)+" ("+wanted+"). "
    if not eligible:
        result.update(advice=understood+"Ve vzorku nemáme produkt doložený pro všechny zadané podmínky; žádnou jsme nevypustili.",
            clarification="Chcete některou podmínku upravit?")
    else:
        note="Teplotní rozsah katalog neuvádí; vhodnost, cenu a sklad ověřte."
        if missing:note="Pro "+", ".join(missing)+" nemáme doloženou shodu. "+note
        if all(r["source_kind"]=="synthetic_demo" for r in eligible):note+=" Pouze fiktivní demo produkty; chybí doložené skutečné zboží."
        result.update(advice=understood+note)
    return result

def present(baseline,eligible):
    items=[]
    for row in eligible[:24]:
        item=discovery_photos.decorate(dict(row))
        item.update(cart_allowed=False,reason="Shoda podle popisu katalogu; vhodnost ověřte"+(" · fiktivní produkt" if row["source_kind"]=="synthetic_demo" else ""))
        items.append(item)
    return dict(baseline,results=items,total=len(items),engine="evidence_recovery",ai_available=False,clarification="")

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
        required=tuple(policy.water_kind(body) if k=="rain" else k for k in required)
        eligible=[]
        for row in rows:
            if row["category"] not in cats:continue
            price=row["price"]
            if limit is not None and (price is None or price>limit or (strict and price==limit)):continue
            if not all(evidence(row,k) for k in required):continue
            eligible.append(row)
        eligible.sort(key=lambda r:(r["source_kind"]!="public_demo",r["price"] is None,r["price"] or 0,r["sku"]))
        result=present(baseline,eligible)
        items=result["results"]
        msg=("Kandidáti podle dostupného katalogového popisu. Nejde o potvrzení vhodnosti, aktuální ceny ani skladovosti." if items else "Rozumíme požadavku, ale ve vzorku nemáme dostatek údajů pro potvrzení všech podmínek.")
        if items and all(r["source_kind"]=="synthetic_demo" for r in items):msg+=" Pouze fiktivní demo produkty; chybí doložené skutečné zboží."
        return dict(result,advice=msg,clarification="" if items else "Chcete upřesnit požadované vlastnosti nebo rozpočet?")
    return compose(query,baseline,rows) if preview else None
