"""Structured motorcycle query analysis (diagnostic, not product claims).

Keep original request and exact identifiers. Attributes are stated preferences,
not inferred product properties. Never send this plan to a model automatically.
"""
import re
import moto_domain as domain
import discovery as d

# Explicit descriptive modifiers before the product head. Do not remove them
# from retrieval. Used only to recognize the subject in a diagnostic plan.
PREFIX=re.compile(r"^(?:(?:levn\w*|kvalitn\w*|nejleps\w*|damsk\w*|pansk\w*|detsk\w*|unisex|letn\w*|zimn\w*|celorocn\w*|cestovn\w*|sportovn\w*|textiln\w*|kozen\w*|karbonov\w*|lehkou|lehka|lehke|lehky|tichou|ticha|tiche|tichy|nepromokav\w*|vodoodoln\w*|cerne|cerna|cernou|bile|bila|bilou|predni|zadni|nahradni|originalni|univerzalni|novou|nove|novy)\s+)+")
FEATURES={
 "waterproof":r"\b(?:nepromok\w*|vodotesn\w*|vodoodol\w*|vodeodol\w*|gore[\s-]?tex|membran\w*)\b",
 "ventilation":r"\b(?:vetran\w*|odvetr\w*|prodysn\w*|sitovan\w*|mesh|ventilac\w*)\b",
 "warmth":r"\b(?:zatepl\w*|tepeln\w*|zimn\w*|termopradl\w*|mrzn\w*|zeb\w*|kosa)\b",
 "heat":r"\b(?:potim|zpocen\w*|propocen\w*|potu|prehriv\w*|hork\w*|vedr\w*)\b",
 "noise":r"\b(?:tich\w*|hlucn\w*|huc\w*|hluk|svisti|aerodynam\w*)\b",
 "glasses":r"\b(?:dioptrick\w*|bryl\w*|brejl\w*)\b",
 "fogging":r"\b(?:mlzi\w*|zamlz\w*|pinlock|pinlok|protizamlz\w*)\b",
 "sun":r"\b(?:slunecn\w*\s+clon\w*|slunecn\w*\s+stit\w*|tonovan\w*|tmav\w*\s+plexi)\b",
 "weight":r"\b(?:lehk\w*|hmotnost\w*|vaz\w*|tezka|tezky)\b",
 "wide_fit":r"\b(?:sirok\w*|uzk\w*|tlaci\w*|voln\w*|tesn\w*)\b",
 "long_fit":r"\b(?:dlouh\w*\s+(?:ruk\w*|nohavic\w*|nohy)|prodlouzen\w*)\b",
 "short_fit":r"\b(?:kratk\w*\s+(?:prst\w*|rukav\w*|nohavic\w*)|zkracen\w*)\b",
 "walkability":r"\b(?:chodit|chozeni|pohodln\w*\s+chuz\w*)\b",
 "civil_style":r"\b(?:civiln\w*|normalni\s+dziny|do\s+prace|nenapadn\w*)\b",
 "removable":r"\b(?:vyjimateln\w*|odepinateln\w*|odnimateln\w*)\b",
 "heating":r"\b(?:vyhriv\w*|vyhrev\w*)\b",
 "protection":r"\b(?:chranic\w*|protektor\w*|ochran\w*|zesilen\w*)\b",
 "bluetooth":r"\b(?:bluetooth|mesh|spolujezdc\w*|komunikac\w*)\b",
 "stock":r"\b(?:skladem|ihned|dostupn\w*)\b",
 "alarm":r"\b(?:alarm\w*)\b",
}
MATERIALS={
 "leather":r"\b(?:kozen\w*|kuze|kuzi)\b",
 "textile":r"\b(?:textil\w*|latkov\w*)\b",
 "carbon":r"\b(?:karbon\w*|carbon\w*)\b",
 "aramid":r"\b(?:kevlar\w*|aramid\w*)\b",
 "fiberglass":r"\b(?:sklolaminat\w*|fiberglass|sklenen\w*\s+vlak\w*)\b",
 "merino":r"\bmerino\b",
}
RIDING={
 "city":r"\b(?:mesto|meste|mestsk\w*|skutr\w*)\b",
 "touring":r"\b(?:cestovn\w*|cestovani|alpy|alpach|vylet\w*|dovolena)\b",
 "highway":r"\b(?:dalnic\w*|dalnici)\b",
 "track":r"\b(?:okruh\w*|zavod\w*|trackday)\b",
 "offroad":r"\b(?:enduro|off[\s-]?road|teren\w*|motokros\w*|mx)\b",
 "commuting":r"\b(?:do\s+prace|dojizd\w*)\b",
 "beginner":r"\b(?:zacatecn\w*|zacin\w*|novacek|autoskola|autoskole|prvni\s+motork\w*)\b",
}
SPECIFICATIONS={
 "tyre_size":r"(?<!\d)\d{2,3}\s*/\s*\d{2,3}\s*(?:zr|r|b|-)?\s*\d{2}(?!\d)",
 "viscosity":r"\b\d{1,2}\s*w\s*[- ]?\s*\d{2}\b",
 "oil_standard":r"\b(?:jaso\s*m[ab]2?|api\s*s[a-z])\b",
 "brake_fluid":r"\bdot\s*5[.,]1\b|\bdot\s*[345]\b",
 "helmet_standard":r"\b(?:ece\s*)?22[., ]?0[56]\b",
 "protection_standard":r"\ben\s*1621\s*[-–]\s*[1-4]\b|\ben\s*17092\b",
 "protection_level":r"\b(?:level|uroven|trida)\s*[12]\b",
 "garment_class":r"\b(?:trida|certifikace)\s*(?:aaa|aa|a|b|c)\b",
 "chain_pitch":r"\b(?:520|525|530)\b",
 "battery_code":r"\b(?:ytx|ytz|ybs|yb|yih)[a-z0-9-]+\b",
 "vehicle_year":r"\b(?:19\d{2}|20\d{2})\b",
 "size":r"\b(?:velikost|vel\.?|cislo)\s*(?:xxxs|xxs|xs|s|m|l|xl|xxl|xxxl|2xl|3xl|\d{2})\b",
 "measurement":r"(?<![a-z0-9])\d+(?:[.,]\d+)?\s*(?:cm|mm|kg|g)\b",
 "model_code":r"\b[a-z]{1,6}[- ]?\d{2,5}[a-z0-9-]*\b",
}
NEEDS=(
 ("fogging",r"\b(?:mlzi|zamlzuje|zamlzi)\w*\b",("pinlock","visor")),
 ("communication",r"\b(?:mluvit|kecat|domluvit|slyset)\b.*\b(?:spolujezdc\w*|za jizdy)\b",("intercom",)),
 ("cold_hands",r"\b(?:zeb\w*|mrzn\w*|zmrzl\w*)\b.*\b(?:ruce|prsty)\b",("gloves","heated")),
 ("full_gear",r"\b(?:komplet\w*|od hlavy az k pate|vesker\w*|vsechn\w*)\b.*\b(?:vybav\w*|vystroj\w*|oblec\w*)\b",("helmet","jacket","pants","gloves","boots")),
 ("chain_spray",r"\b(?:retez\w*)\b.*\b(?:rafek|rafky|prska|odlet\w*)\b",("chain_care",)),
 ("rain",r"\b(?:promok\w*|zmok\w*|lijak\w*|dest\w*)\b",("rainwear","jacket","pants","gloves","boots")),
 ("overheating",r"\b(?:potim|propocen\w*|zpocen\w*|prehriv\w*)\b",("base","jacket")),
)
MENTIONS=re.compile(r"\b(?:"+"|".join(re.escape(w) for w in sorted(domain.EXACT,key=lambda x:(-len(x),x)))+r")\b")
REQUEST_CLAUSE=re.compile(r"\b(?:hledam|shanim|potrebuji|potrebuju|chci|chtel bych|chtela bych)\s+")

def explicit_subject(query):
    """Recognize leading product or a single explicit request clause.
    A non-leading mention alone is NOT the primary product.
    """
    s=d.norm(query)
    first=domain.recognize(s)
    if first:return first[0],"head"
    opening=domain.OPENING.sub("",s).strip()
    modified=PREFIX.sub("",opening)
    if modified!=opening:
        match=domain.recognize(modified)
        if match and not match[3]:return match[0],"modified_head"
    clauses=[]
    for m in REQUEST_CLAUSE.finditer(s):
        suffix=PREFIX.sub("",s[m.end():])
        hit=domain.recognize(suffix)
        if hit and not hit[3]:clauses.append(hit[0])
    if len(set(clauses))==1:return clauses[0],"request_clause"
    return None,"unresolved"

def analyze(query):
    s=d.norm(query)
    topic,method=explicit_subject(s)
    mentions=list(dict.fromkeys(domain.EXACT[m[0]] for m in MENTIONS.finditer(s)))
    features=[name for name,pattern in FEATURES.items() if re.search(pattern,s)]
    materials=[name for name,pattern in MATERIALS.items() if re.search(pattern,s)]
    riding=[name for name,pattern in RIDING.items() if re.search(pattern,s)]
    specs={name:[m[0] for m in re.finditer(pattern,s)] for name,pattern in SPECIFICATIONS.items()}
    specs={k:v for k,v in specs.items() if v}
    # Ambiguous number patterns remain candidates, not authoritative fields.
    if topic!="chain":specs.pop("chain_pitch",None)
    if topic not in ("tyres","tubes"):specs.pop("tyre_size",None)
    needs=[(name,list(topics)) for name,pattern,topics in NEEDS if re.search(pattern,s)]
    # Price candidates are diagnostic, not authorization to filter or broaden.
    # Retain exact spans; no reinterpretation of numeric codes as prices.
    money=[m[0] for m in re.finditer(r"\b(?:do|pod|max|maximalne|nejvyse|od|nad)\s+\d+(?:[.,]\d+)?\s*(?:kc|czk|tisic\w*|tis|litru|litry|k)\b",s)]
    exclusions=bool(re.search(r"\b(?:bez|nechci|nikoli|krome|nesmi|ne)\b",s))
    return {"topic":topic,"method":method,"mentions":mentions,"features":features,
            "materials":materials,"riding":riding,"specs":specs,"needs":needs,
            "price_expressions":money,"has_exclusions":exclusions,
            "comparison":bool(re.search(r"\b(?:porovnej|rozdil|versus|vs|lepsi nez)\b",s)),
            "multiple_mentions":len(mentions)>1}
