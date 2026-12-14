"""Compositional reading of a Czech "something on my body is cold/wet" request.

Pure language analysis: no catalogue claims, no network, no model. A request is
split into body part, problem, product head, required properties and hard
constraints. Every remaining word must be harmless context. Any unknown word
means abstain (None), so an unrecognised qualifier is never silently dropped.
"""
import re
import discovery as d
import ai_search

# Body part -> product category that covers it. Longer phrases are read first.
# "legs" is deliberately ambiguous: Czech "nohy" means feet as well as legs.
BODY=(
 ("feet",r"\b(?:prst\w*|palce)\s+(?:na|u)\s+noh\w*\b|\b(?:chodidl\w*)\b"),
 ("hands",r"\bprst\w*\s+(?:na|u)\s+(?:rukou|rukach|ruce)\b"),
 ("hands",r"\b(?:ruce|ruku|rukou|rukama|rukach|rucicky|rucky|prsty|prstu|prstech|prstum|prsticky|prstiky|dlane|dlani|dlanich)\b"),
 ("legs",r"\b(?:nohy|nohou|nohach|nozky|nozicky)\b"),
 ("neck",r"\b(?:krk|krku|krkem)\b"),
)
BODY_CATEGORY={"hands":"gloves","feet":"boots","neck":"neck"}
HEADS={
 "gloves":r"\brukavic\w*\b",
 "boots":r"\b(?:boty|botu|botach|obuv|motoboty)\b",
 "neck":r"\b(?:nakrcnik\w*|kukl\w*)\b",
 "jacket":r"\bbund\w*\b",
 "pants":r"\bkalhot\w*\b",
 "base":r"\b(?:termopradl\w*|termotr\w*|pradl\w*)\b",
}
# Complaint or goal verbs/adjectives. A leading "ne" is a goal only after "aby".
COLD_PROBLEM=re.compile(r"\b(?:ne)?(?:mrz[nl]\w*|zmrz\w*|pomrz\w*|promrz\w*|omrz\w*|namrz\w*|zeb\w*|zazeb\w*|zabl\w*|prochlad\w*|krehn\w*|zkreh\w*|prokreh\w*)\b")
COLD_CONTEXT=re.compile(r"\b(?:studen\w*|chlad\w*|mraz\w*|mrazi\w*|zima|zimu|zime|zimou|zimy)\b")
WET=re.compile(r"\b(?:nepromok\w*|vodotesn\w*|vodeodol\w*|vodoodol\w*|waterproof|promok\w*|promaca\w*|zmok\w*|dest|desti|deste|destem|prsi|prset)\b")
# Understood, but the catalogue cannot prove them.
UNSUPPORTED=(("heated",re.compile(r"\b(?:vyhriv\w*|vyhrev\w*)\b")),)
TEMPERATURE=re.compile(r"(?:\b(?:pri|do|od|v)\s+)?(?:(?:-|\bminus\s+)\s*\d+(?:\s*(?:°\s*c?|stupn\w*|c\b))?|\b\d+\s*(?:°\s*c?|stupn\w*))")
DURATION=re.compile(r"\b\d+\s*(?:hodin\w*|minut\w*|km|kilometr\w*)\b")
PRICE=re.compile(r"\b(do|pod|max|maximalne|nejvyse)\s+(\d{2,6})(?:\s*(?:kc|czk|korun))?(?![a-z0-9])")
SIZE=re.compile(r"\b(?:velikost\w*|vel\.?)\s*(xxxl|xxl|3xl|2xl|xl|xs|s|m|l|\d{2})(?![a-z0-9])")
STOCK=re.compile(r"\bskladem\b")
# "I have gloves, yet my hands freeze": another pair may not be what is wanted.
OWNED=tuple(re.compile(p) for head in HEADS.values() for p in (
 r"\b(?:mam|nosim)\s+(?:[a-z]+\s+){0,2}?"+head.removeprefix(r"\b"),
 head+r"\s+(?:uz\s+)?(?:mam|nosim)\b"))
NEGATION=re.compile(r"\b(?:bez|nechci|nikoli|nikoliv|krome|nesmi|neni|nejsou|ne)\b")
# Idioms containing "ne"/"na to" that are not exclusions.
IDIOM=re.compile(r"\bco\s+(?:s\s+tim|na\s+(?:ne|to))\b")
# Words that add no product requirement. Keep this free of colours, materials,
# genders, brands, vehicles and anything else that would narrow the choice.
CONTEXT=set("""a aby ahoj ale asi at bude budou by bych byla byly cesta cesty cestou cestach ceste chci chtel chtela chvili co casto dalnice dalnici delat delsi den dni dnech do dobry dopoledne dost doporuc doporucte fakt hlavne hledam hodine hodinu hodinach hodne hrozne i jak jare jaro jedu jezdim jezdit jizde jizdu jizdy je jsou kdyz koupit ma mam mate me mi mne moc moto motorce motorku motorky motorka motorkou na nam nejak nejake nejakou nejaky neco noci oblect obleknout po rozpocet rozpoctu podzim podzimu pocasi pomoc pomohlo pomuze poradit poradite poradte porad potrebovala potreboval potrebuju potrebuji pred pres pri prosim rana rano ranu ranni s se shanim si silne silnici silnice strasne strasna studena tak taky tim to u uplne uz v ve vecer vecera velka velke velmi venku vubec vzdy vzit za ze""".split())

def body_parts(text):
    """Return ({parts}, residual text with the body phrases removed)."""
    s=d.norm(text);found=set()
    for part,pattern in BODY:
        s,n=re.subn(pattern," ",s)
        if n:found.add(part)
    return found,s

def body_categories(text):
    """Categories for an unambiguous body part; empty when we cannot tell."""
    parts,_=body_parts(text)
    if "legs" in parts:return set()
    return {BODY_CATEGORY[p] for p in parts}

def parse(query,brands=()):
    s=ai_search.normalize(query)
    s=IDIOM.sub(" ",s)
    out={"price":None,"strict_price":False,"size":"","stock":False,"brands":set(),
         "unsupported":[],"waterproof":False,"cold":False,"ambiguous":"","conflict":False}
    if TEMPERATURE.search(s):
        out["unsupported"].append("temperature");s=TEMPERATURE.sub(" ",s)
    s=DURATION.sub(" ",s)
    prices=list(PRICE.finditer(s))
    if len(prices)>1:return None
    if prices:
        out["price"]=float(prices[0][2]);out["strict_price"]=prices[0][1]=="pod"
        s=PRICE.sub(" ",s)
    sizes={m[1].upper() for m in SIZE.finditer(s)}
    if len(sizes)>1:return None
    if sizes:
        size=next(iter(sizes));out["size"]={"XXL":"2XL","XXXL":"3XL"}.get(size,size)
        s=SIZE.sub(" ",s)
    if STOCK.search(s):out["stock"]=True;s=STOCK.sub(" ",s)
    # Exclusions are not evaluated here, so the whole request is left alone.
    if NEGATION.search(s):return None
    if COLD_PROBLEM.search(s) and any(p.search(s) for p in OWNED):
        out["ambiguous"]="owned"
        return out
    for m in COLD_PROBLEM.finditer(s):
        if m[0].startswith("ne"):
            if not re.search(r"\baby\b",s[:m.start()]):return None
        out["cold"]=True
    s=COLD_PROBLEM.sub(" ",s)
    if COLD_CONTEXT.search(s):out["cold"]=True;s=COLD_CONTEXT.sub(" ",s)
    if WET.search(s):out["waterproof"]=True;s=WET.sub(" ",s)
    for name,pattern in UNSUPPORTED:
        if pattern.search(s):out["unsupported"].append(name);s=pattern.sub(" ",s)
    parts,s=body_parts(s)
    heads=set()
    for category,pattern in HEADS.items():
        s,n=re.subn(pattern," ",s)
        if n:heads.add(category)
    for brand in sorted(brands,key=len,reverse=True):
        if not brand:continue
        s,n=re.subn(r"(?<![a-z0-9])"+re.escape(brand)+r"(?![a-z0-9])"," ",s)
        if n:out["brands"].add(brand)
    if any(w not in CONTEXT for w in re.findall(r"[a-z0-9]+",s)):return None
    # This reader only handles a cold/wet complaint tied to a body part, or a
    # named product with a complaint verb. Anything else keeps its old path.
    if not (out["cold"] or out["waterproof"]):return None
    if not parts:
        if not (heads and COLD_PROBLEM.search(d.norm(query))):return None
        # "I freeze in my jacket" may ask for a layer under it, not a new one.
        if any(re.search(r"\bve?\s+(?:[a-z]+\s+)?"+HEADS[h].removeprefix(r"\b"),d.norm(query)) for h in heads):return None
    if "legs" in parts:out["ambiguous"]="legs"
    wanted={BODY_CATEGORY[p] for p in parts if p in BODY_CATEGORY}
    if heads and wanted and not heads&wanted:out["conflict"]=True
    # A named type narrows nothing away: keep every body part that needs cover.
    out["categories"]=heads|wanted
    out["body"]=parts
    return out
