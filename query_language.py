"""Conservative Czech query-language adapter for the discovery assistant.
Normalize known expressions, not arbitrary catalogue words or numbers.
Measurements are structured locally and never sent to the model.
"""
import re
import discovery as d
import discovery_spell as spell

ALIASES={
 "blembak":"helma","blembaka":"helma","skopek":"helma","skopka":"helma",
 "helmu":"helma","prilbu":"prilba",
 "vyklapecka":"vyklopna helma","vyklapecku":"vyklopna helma",
 "vyklopka":"vyklopna helma","vyklopku":"vyklopna helma",
 "preklapecka":"vyklopna helma","preklapecku":"vyklopna helma",
 "integralka":"integralni helma","integralku":"integralni helma",
 "otevrenka":"otevrena helma","otevrenku":"otevrena helma",
 "rukavky":"rukavice","rukavicky":"rukavice",
 "termotriko":"termopradlo","termopradlo":"termopradlo",
 "komunikator":"interkom","komunikatory":"interkom",
}
def alias_variants():
    # Generate only deletion/transposition variants of distinctive slang.
    # No generic edit-distance guesses across all product names.
    variants={}
    for word,canonical in ALIASES.items():
        if not word.startswith(("blemb","skop","vykl","prekl","integral","otevren","rukavk")) or len(word)<6:continue
        edits={word[:i]+word[i+1:] for i in range(len(word))}
        edits.update(word[:i]+word[i+1]+word[i]+word[i+2:] for i in range(len(word)-1))
        for edit in edits:
            if len(edit)>=5 and edit not in ALIASES:variants.setdefault(edit,set()).add(canonical)
    return {k:next(iter(v)) for k,v in variants.items() if len(v)==1}

SLANG_TYPOS=alias_variants()
# Only phrases that preserve the stated need, not a new product property.
PHRASES=[
 (r"\b(?:je|byva) mi kosa\b","je mi zima"),
 (r"\bklepu (?:kosu|zimou)\b","mrznu"),
 (r"\b(?:tece ze me pot|ze me tece pot)\b","potim se"),
 (r"\b(?:jsem|byvam) durch mokr[ya]\b","jsem mokry"),
 (r"\b(?:lejaku|lijaku|slejvaku)\b","desti"),
 (r"\b(?:s brejlemi|s brejlema|nosim brejle)\b","nosim bryle"),
 (r"\b(?:na hlavu|na hlavicku)\s+(?=\d{2}(?:[.,]\d+)?\s*cm\b)","obvod hlavy "),
 (r"\b(?:za max|max do|nejvyse|nanejvys)\s+(?=\d)","maximalne "),
]
# Correct measurement labels only in a measurement-shaped phrase.
LABELS={
 "head":("obvod hlavy","obvodu hlavy","obvodem hlavy","hlava","hlavy","hlavu","hlavicka","hlavicky"),
 "chest":("obvod hrudniku","hrudnik","hrudniku","prsa","pres prsa"),
 "waist":("obvod pasu","pas","pasu"),
 "hand":("obvod dlane","dlan","dlane","obvod ruky"),
 "height":("vyska","merim","vysoky","vysoka"),
 "weight":("vaha","vazim","hmotnost"),
 "generic":("obvod","obvodek","obvodu","obvodem"),
}
TYPO_LABELS=("obvod","hlavy","hlava","hrudnik","hrudniku","dlane","dlan","vyska","vazim")
LABEL_PATTERN="|".join(re.escape(x) for x in sorted({x for values in LABELS.values() for x in values},key=lambda x:(-len(x),x)))
LABEL_KEY={label:key for key,labels in LABELS.items() for label in labels}
NUMBER=r"\d{2,3}(?:[.,]\d+)?"
MEASUREMENT=re.compile(r"\b(?P<label>"+LABEL_PATTERN+r")\s*(?:(?:mam|ma|je|cca|asi)\s*|[:=]\s*)*(?P<value>"+NUMBER+r")\s*(?P<unit>cm|kg|mm)?\b")
REVERSED=re.compile(r"\b(?P<value>"+NUMBER+r")\s*(?P<unit>cm|kg|mm)\s*(?P<label>"+LABEL_PATTERN+r")\b")
BODY_CONTEXT=re.compile(r"\b(?:obvod|obvodek|hlav[auy]|hrudnik\w*|prsa|pasu?|dlan\w*|vyska|vaha|vazim|merim)\b")
LIMIT=re.compile(r"\b(?:do|pod|max|maximalne|od|nad|minimalne)\s*$")
# Only remove standalone conversational openings. Do not remove modifiers,
# negatives, brand/model tokens, price terms or arbitrary unknown words.
OPENING=re.compile(r"^(?:(?:dobry den|ahoj|cau|zdar|hele|prosim|potreboval bych|potrebovala bych|chtel bych|chtela bych|shanim|koukam po|rad bych|rada bych|hledam|potrebuji|potrebuju|chci)\b[\s,:!?]*)+")

THOUSANDS={"jednoho":1,"jedne":1,"dva":2,"dve":2,"dvou":2,"tri":3,"ctyri":4,"ctyr":4,"pet":5,"peti":5,"sest":6,"sesti":6,"sedm":7,"sedmi":7,"osm":8,"osmi":8,"devet":9,"deviti":9,"deset":10,"deseti":10}
COLLOQUIAL_BUDGET=re.compile(r"\b(do|pod|max|maximalne|nejvyse|nejvic)\s+(\d{1,2}|"+ "|".join(THOUSANDS)+r")\s+(?:litru|litry|litr|tisic(?:e|u)?)\b")
REQUEST_OPENING=re.compile(r"^(?:(?:dobry den|ahoj|cau|zdar|hele|prosim|potreboval bych|potrebovala bych|chtel bych|chtela bych|shanim|koukam po|rad bych|rada bych|hledam|potrebuji|potrebuju|chci|mate|ukaz mi|ukazte mi|poradte mi|nejakou|nejaky|nejake|nejak|nejakeho)\b[\s,:!?]*)+")

def lexical_query(query):
    """Retry only a known request opening, never discard arbitrary modifiers."""
    alternative=REQUEST_OPENING.sub("",query).strip()
    if alternative and alternative!=query and d.intent(alternative)["categories"]:
        return alternative
    return query

def normalize(query):
    s=d.norm(query)
    s=re.sub(r"\bmerim\s+(?=obvod(?:em|u)?\s+hlavy\b)","",s)
    s=re.sub(r"(?<=\d)\s*(?:centimetr(?:u|y)?|centaky|centaku)\b"," cm",s)
    s=re.sub(r"(?<=\d)\s*(?:milimetr(?:u|y)?)\b"," mm",s)
    s=re.sub(r"\b[a-z]+\b",lambda m:ALIASES.get(m[0],SLANG_TYPOS.get(m[0],m[0])),s)
    for pattern,replacement in PHRASES:s=re.sub(pattern,replacement,s)
    if COLLOQUIAL_BUDGET.search(s) and d.intent(s)["categories"] and not d.intent(s)["part"]:
        def money(m):
            n=int(m[2]) if m[2].isdigit() else THOUSANDS[m[2]]
            return ("pod" if m[1]=="pod" else "do")+" "+str(n*1000)+" kc"
        s=COLLOQUIAL_BUDGET.sub(money,s)
    s=re.sub(r"\bvel\.?\s+(?=(?:xxxl|xxl|2xl|3xl|xl|xs|s|m|l)\b)","velikost ",s)
    # A finite local vocabulary for the context surrounding explicit units.
    if MEASUREMENT.search(s) or re.search(r"\b"+NUMBER+r"\s*(?:cm|kg|mm)\b",s) or re.search(r"\b(?:obvod|obovd|obvd|obvo|obvdo|ovbod)\s+(?:[a-z]+\s+)?"+NUMBER+r"\b",s):
        def label_typo(m):
            word=m[0]
            if word in TYPO_LABELS or len(word)<4:return word
            near=[x for x in TYPO_LABELS if spell.distance(word,x)==1]
            return near[0] if len(near)==1 else word
        s=re.sub(r"\b[a-z]+\b(?=\s+(?:[a-z]+\s+)?"+NUMBER+r"\b)",label_typo,s)
        # Category spell recovery is limited to the small language dictionary;
        # actual title/model corrections still happen in discovery.search.
        if not d.intent(s)["categories"]:
            forms={"helma":"helma","helmu":"helma","prilba":"prilba","prilbu":"prilba","bunda":"bunda","bundu":"bunda","rukavice":"rukavice","kalhoty":"kalhoty"}
            def category_typo(m):
                w=m[0]
                near={canonical for form,canonical in forms.items() if len(w)>=4 and spell.distance(w,form)==1}
                return next(iter(near)) if len(near)==1 else w
            s=re.sub(r"\b[a-z]+\b",category_typo,s)
    # Keep conversational forms for advice routing; strip greetings only.
    s=re.sub(r"^(?:(?:dobry den|ahoj|cau|zdar|hele|prosim)\b[\s,:!?]*)+","",s)
    return " ".join(s.split())

def category_keys(query,charts):
    keys={charts[c][0] for c in d.intent(query)["categories"] if c in charts}
    # Legacy category parser only adds generic helmets when no other category
    # matched. For measurement inference, both explicit garment types count.
    if re.search(r"\b(?:helm\w*|prilb\w*)\b",query):keys.add("head")
    return keys

def extract(query,charts,previous=""):
    """Return measurements, residual query and a clarification reason.
    Never convert a numeric product identifier, budget or product weight into
    a body measurement. Bare category+number without a unit is ambiguous.
    """
    s=query; spans=[]; values={}; issue=""
    if re.search(r"\b"+NUMBER+r"\s*[-–/]\s*"+NUMBER+r"\s*(?:cm|mm)\b",s):return {},"","range"
    keys=category_keys(s,charts)
    if not keys and previous:keys=category_keys(previous,charts)
    def store(key,value):
        nonlocal issue
        if key in values and values[key]!=value:issue="conflict"
        values[key]=value
    for pattern in (MEASUREMENT,REVERSED):
        for m in pattern.finditer(s):
            if any(m.start()<b and m.end()>a for a,b in spans):continue
            if LIMIT.search(s[:m.start()]):continue
            if re.match(r"\s*(?:kc|czk|korun|tisic\w*)\b",s[m.end():]):continue
            key=LABEL_KEY[m["label"]]
            unit=m["unit"] or ("kg" if key=="weight" else "cm")
            if key=="generic":
                if len(keys)!=1:issue="ambiguous"
                else:key=next(iter(keys))
            if key=="weight" and unit!="kg" or key!="weight" and unit=="kg":
                issue="unit"
            v=float(m["value"].replace(",","."))
            if unit=="mm":v/=10
            if not 10<=v<=250:issue="range"
            store(key,v);spans.append(m.span())
    # A unit with a specific garment identifies a likely circumference only
    # if it is not part of an explicit product dimension/limit.
    for m in re.finditer(r"\b("+NUMBER+r")\s*(cm|mm)\b",s):
        if any(m.start()<b and m.end()>a for a,b in spans):continue
        if LIMIT.search(s[:m.start()]):
            if keys:issue="limit";spans.append(m.span())
            continue
        if re.search(r"\b(?:delka|sirka|tloustka|vyska|rozmer|plexi)\s*$",s[:m.start()]):continue
        v=float(m[1].replace(",","."))
        if m[2]=="mm":v/=10
        if 130<=v<=240:store("height",v);spans.append(m.span())
        elif len(keys)==1 and 10<=v<=125:
            store(next(iter(keys)),v);spans.append(m.span())
        else:
            issue="ambiguous";spans.append(m.span())
    # Weight is recognized only for human-sized values, never helmet weight.
    for m in re.finditer(r"\b("+NUMBER+r")\s*kg\b",s):
        if any(m.start()<b and m.end()>a for a,b in spans) or LIMIT.search(s[:m.start()]):continue
        v=float(m[1].replace(",","."))
        if 25<=v<=250 and keys:store("weight",v);spans.append(m.span())
    for a,b in sorted(spans,reverse=True):s=s[:a]+" "+s[b:]
    if spans:
        s=OPENING.sub("",s.strip())
        s=re.sub(r"^a\s+(?=(?:chci|hledam|shanim|potrebuji|potrebuju)\b)","",s.strip())
        s=OPENING.sub("",s.strip())
        s=re.sub(r"\b(?:mam|ma|je|cca|asi|obvod)\b"," ",s)
        s=re.sub(r"\s+(?:a|na|pro)\s*$"," ",s)
    return values," ".join(s.split()),issue
