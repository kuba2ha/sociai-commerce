"""Fast intent routing for the local demo, ahead of optional expensive inference.
Broad advice only when the query's remaining language is understood.
Never use benchmark target IDs or silently drop additional requirements.
"""
import os,re,time
import discovery as d
import local_advisor as advisor
import hybrid_preview as hybrid

PATTERNS={
 "cold":r"\b(?:zim\w*|mrzn\w*|zmrzl\w*|zeb\w*|promrz\w*|chlad\w*|prochlad\w*|zahrat|zahral\w*)\b|\btepl(?:e|ou|a|y|ych)\s+(?:oblec\w*|bund\w*|rukavic\w*|vrstv\w*|pradl\w*|kalhot\w*)\b",
 "heat":r"\b(?:potim|potit|pocen\w*|potem|zpocen\w*|propocen\w*|prehriv\w*|hork\w*|vedr\w*|odvod\s+potu)\b|\b(?:je\s+mi|byva\s+mi|mam)\s+(?:moc\s+)?teplo\b",
 "rain":r"\b(?:dest\w*|prsi|prset|zmok\w*|mokn\w*|promok\w*|nepromok\w*|vodoodol\w*|vodeodol\w*)\b",
 "beginner":r"\b(?:zacin\w*|zacatecn\w*|zacat\w*|novacek|novack\w*|prvni\s+jizd\w*|prvni\s+motork\w*)\b",
 "glasses":r"\b(?:bryl\w*|brejl\w*|dioptrick\w*)\b",
}
# Restrict automatic expansion to understood conversational language, rather than
# a blacklist that can miss novel product requirements. Unrecognized modifiers
# stay on the original search path.
COMMON=re.compile(r"^(?:a|ale|aby|az|co|jak|jakou|jaky|jake|kdyz|kde|ktery|kterou|ktere|by|bych|bychom|byste|si|se|mi|me|mne|ja|je|jsem|mam|mel|mela|melo|mohl|mohla|chci|chtel|chtela|potrebuji|potrebuju|hledam|hledat|nevim|porad\w*|doporuc\w*|oblect|oblek\w*|vzit|vzala|vzal|koupit|poridit|nosim|nosit|oblec\w*|vybav\w*|na|v|ve|s|z|ze|pro|pri|pod|do|za|po|sebe|moto|motork\w*|motorce|motocykl\w*|jezdi\w*|jizd\w*|cestou|venku|kombinez\w*|hodne|dost|uplne|strasne|velmi|silne|cele|cely|casto|vzdy|hlavne|ted|nejak\w*|neco|hel[mm]\w*|prilb\w*|vyklop\w*|integral\w*|otevren\w*|bund\w*|rukavic\w*|kalhot\w*|bot\w*|obuv|kukl\w*|nakrcnik\w*|funkcni|pradl\w*|termopradl\w*|potu|lete|letnim|zimnim|rano|vecer|delsi|delsich|uplne|hodinu|hodine|hodinach|ruce|rukou|telo|tela|telu|vrstv\w*|pomuze|pomohlo|pomoc|poradite|prosim|potrebuval|potreboval|potrebovala|vybrat|vybirat|vyberu|hledam|vhodn\w*|hodi|vejdou|vlezu|tlaci|nosim|zacatek|sezony|ceste|cesty|cestovani|vylet\w*|cely|cele|cestach)$")

def enabled():
    return os.environ.get("SOCIAI_SMART_ROUTING","1")!="0" and (advisor.enabled() or hybrid.enabled())

def signals(query):
    s=d.norm(query)
    return [k for k,p in PATTERNS.items() if re.search(p,s)]

def broad_intent(query):
    s=d.norm(query)
    # Do not broaden numeric constraints, exclusions or multi-intent queries.
    if re.search(r"\d",s):return None
    if re.search(r"\b(?:ne|neni|nejsem|nejsou|bez|nechci|jen|pouze|nikoli|krome|nesmi|musi|nutne|skladem)\b",s):return None
    if re.search(r"\bkombinez\w*\b",s) and not re.search(r"\b(?:v|ve|pod)\s+kombinez\w*\b",s):return None
    hits=signals(s)
    if len(hits)!=1:return None
    # Remove recognized intent expressions before checking all residual tokens.
    residual=re.sub(PATTERNS[hits[0]]," ",s)
    if any(not COMMON.fullmatch(w) for w in re.findall(r"[a-z0-9]+",residual)):return None
    # These are advisory phrases, not isolated catalogue queries.
    if not advisor.question_like(s) and len(s.split())<3:return None
    if hits[0]=="glasses" and not re.search(r"\b(?:hel[m]?\w*|prilb\w*)\b",s):return None
    return hits[0]

def resolve(query,baseline,use_ai=False):
    start=time.perf_counter()
    if any(r["source_kind"]=="owner_upload" for r in baseline["results"]):
        return dict(baseline,ai_available=False,engine="rules_private")
    detected=signals(query)
    intent=broad_intent(query)
    if intent:
        source=advisor.public_rows()
        if intent=="heat":source=[r for r in source if not r["winter"]]
        # Remove the recognized overheating phrase before the old winter parser
        # sees words such as "teplo"; retain explicit category terms.
        route_query=re.sub(PATTERNS["heat"]," ",d.norm(query)) if intent=="heat" else query
        proposed=advisor.route(route_query,intent,source)
        if proposed is not None:
            rows,advice=proposed
            # Warm base layers can have breathable fabrics too, but are not
            # the default answer to a request for relief from overheating.
            if intent=="heat":rows=[r for r in rows if not r["winter"]]
            return dict(baseline,results=rows,total=len(rows),advice=advice,
                message="Návrhy z prezentačního katalogu; ověřte vhodnost, cenu a sklad.",
                suggestions=[],engine="fast_advisor",ai_available=False,ai_intent=intent,
                elapsed_ms=baseline.get("elapsed_ms",0)+round((time.perf_counter()-start)*1000))
    # Strong lexical matches are sufficient. Keep their ordering and constraints.
    # BGE remains available for explicitly recognized semantic evidence requests.
    result=baseline
    if hybrid.enabled() and not re.search(r"\b(?:ne|neni|nejsem|nejsou|bez|nechci|nikoli|krome)\b",d.norm(query)) and not baseline["filters"].get("negative") and len(detected)==1 and detected[0] in ("heat","rain","glasses") and intent is None:
        result=hybrid.search(query,baseline)
    # Never let a model answer a request after dropping part of it.
    import semantic_suggestions as semantic
    import unified_preview as unified
    if advisor.enabled() or unified.enabled() or semantic.enabled():
        import requirement_guard as guard
        held=guard.hold(query,result)
        if held is not None:return held
    # New opt-in compact model guidance after all fast evidence paths.
    planned=unified.resolve(query,result,use_ai)
    if planned is not None:return planned
    # Optional clarification: no automatic products from semantic classification.
    if semantic.enabled() and not result["results"] and not result.get("suggestions") and semantic.question_like(query):
        if not semantic.eligible(query,advisor.public_rows()):
            return dict(result,ai_available=False)
        if use_ai:return semantic.clarify(query,result)
        return dict(result,ai_available=True)
    # Ask Qwen only for unresolved requests without a clear intent, exact digits,
    # known completions or already usable results. The existing model adapter
    # further checks constraints and candidate provenance.
    needed=advisor.enabled() and not result["results"] and not result.get("suggestions") and not detected and len(query.strip())>=3 and not re.search(r"\d",query)
    if needed and use_ai:
        result=advisor.enhance(query,result)
        return dict(result,ai_available=False)
    return dict(result,ai_available=needed)
