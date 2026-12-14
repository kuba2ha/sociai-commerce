"""Opt-in local query guidance for the actual Discovery search bar.

The compact model proposes categories, never verified matches. Display only
controlled new-search options; the customer explicitly chooses a new search.
Do not silently rewrite the original request or expose raw vector neighbors.
"""
import os,re,time
import discovery as d
import local_advisor as advisor
import semantic_search_lab as lab
import semantic_suggestions as suggestions
import moto_query_plan as planner
import moto_domain as domain
import need_parser

LABELS={
 "modular":"Výklopná helma","integral":"Integrální helma","open":"Otevřená helma",
 "jacket":"Bunda","pants":"Moto kalhoty","gloves":"Rukavice","boots":"Moto boty",
 "base":"Funkční prádlo","neck":"Nákrčník","intercom":"Interkom"
}
HELMETS={"modular","integral","open"}
# These are suggested search phrases, not assertions about a specific product.
COLD={"gloves":"Zimní rukavice","base":"Termoprádlo","jacket":"Zimní bunda","pants":"Zimní kalhoty","boots":"Zimní boty","neck":"Teplý nákrčník"}
RAIN={"jacket":"Bunda do deště","pants":"Kalhoty do deště","gloves":"Rukavice do deště","boots":"Boty do deště"}
def enabled():
    return os.environ.get("SOCIAI_UNIFIED_PREVIEW")=="1"

def eligible(query,baseline):
    if not enabled() or baseline.get("results") or baseline.get("suggestions") or baseline.get("clarification"):
        return False
    s=d.norm(query)
    if not suggestions.question_like(s) or len(s)>240 or suggestions.OUTSIDE.search(s):
        return False
    # Hard conditions and possible exact IDs stay on the original search path.
    if suggestions.CONSTRAINT.search(s) or not advisor.safe_expansion(s,advisor.public_rows()):
        return False
    p=planner.analyze(s)
    if p["topic"] and domain.BY_ID[p["topic"]][2]=="missing":return False
    if p["specs"] or p["price_expressions"] or p["materials"] or p["comparison"] or p["has_exclusions"]:
        return False
    return True

def options(query,cats,planned_text):
    if not cats:return []
    # Preserve an explicitly recognized subject instead of suggesting another
    # type. Do not treat incidental product mentions as an explicit subject.
    topic,_=planner.explicit_subject(query)
    allowed=HELMETS if topic=="helmet" else {topic} if topic in LABELS else set(LABELS)
    original=d.norm(query)
    # A named body part bounds the model: no jacket for cold fingers.
    covering=need_parser.body_categories(original)
    if covering and not topic:allowed&=covering
    cats=[c for c in cats if c in allowed]
    # An LLM rewrite can drop or invent a requirement. Use original text for
    # feature labels; the model contributes category proposals only.
    features=planner.analyze(original)["features"]
    rain=bool(re.search(r"\b(?:promok\w*|zmok\w*|lijak\w*|dest\w*|prsi|nepromok\w*)\b",original))
    cold="warmth" in features or bool(re.search(r"\b(?:studen\w*|chlad\w*|zabl\w*|nezabl\w*)\b",original))
    glasses="glasses" in features
    out=[]
    for cat in cats:
        label=LABELS[cat]
        if glasses and cat in HELMETS:
            # General helmet choice avoids inventing a required subtype.
            label="Jakou helmu mám hledat když nosím brýle"
        elif cold and not rain and cat in COLD:label=COLD[cat]
        elif rain and not cold and cat in RAIN:label=RAIN[cat]
        elif cat=="base" and ("heat" in features or "ventilation" in features or (re.search(r"\bkombinez\w*\b",original) and re.search(r"\b(?:lete|lep\w*)\b",original))):
            label="Pod kombinézou jsem úplně propocený" if re.search(r"\bkombinez\w*\b",original) else "Funkční prádlo"
        if label not in out:out.append(label)
    return out[:3]

def resolve(query,baseline,use_ai=False):
    if not eligible(query,baseline):return None
    if not use_ai:
        return dict(baseline,ai_available=True,engine="unified_pending")
    if not advisor.LOCK.acquire(blocking=False):
        return dict(baseline,ai_available=False,ai_status="busy")
    start=time.perf_counter()
    try:
        cats,text,_=lab.plan_query(query)
        choices=options(query,cats,text)
    except Exception:
        return dict(baseline,ai_available=False,ai_status="fallback",engine="unified_fallback")
    finally:advisor.LOCK.release()
    elapsed=round((time.perf_counter()-start)*1000)
    if not choices:
        return dict(baseline,ai_available=False,ai_status="abstained",engine="unified_clarify",ai_ms=elapsed,
            clarification="Upřesněte prosím typ zboží a požadované vlastnosti.")
    advice="AI navrhla nové hledání, nikoli ověřenou shodu. Kliknutím začnete nový dotaz; původní podmínky se nepřenášejí. Můžete také upravit původní dotaz."
    features=planner.analyze(query)["features"]
    if "noise" in features:advice+=" Hlučnost konkrétní přilby tím není ověřená."
    if "wide_fit" in features:advice+=" Skutečné padnutí ani pohodlí tím nejsou ověřené."
    return dict(baseline,ai_available=False,ai_status="suggestions",engine="unified_clarify",ai_ms=elapsed,
        suggestions=choices,clarification="Chcete zkusit některé z těchto hledání?",advice=advice)
