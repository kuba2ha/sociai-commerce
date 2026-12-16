"""Slovak forms, number words, purchase intents and vehicles. No model, no catalogue claims.

Everything works on normalized text (lower case, no diacritics). Intents turn a
described purchase ("povídat si se spolujezdcem") into a product type plus
requirements the verifier checks against catalogue facts. A phrase is consumed
only when the whole phrase is understood; anything else stays unread.
"""
import re

# Slovak word -> Czech word the rules know. Only words that are not Czech words.
SLOVAK = {
    "prilba": "helma", "prilbu": "helmu", "prilby": "helmy", "prilbe": "helme", "prilbou": "helmou",
    "prilbaa": "helma", "nohavice": "kalhoty", "nohavic": "kalhot", "nohaviciach": "kalhotach",
    "topanky": "boty", "topanok": "bot", "topankach": "botach", "obuv": "obuv",
    "cierna": "cerna", "cierne": "cerne", "cierny": "cerny", "ciernu": "cernou", "ciernej": "cerne",
    "biela": "bila", "biele": "bile", "biely": "bily", "bielu": "bilou", "siva": "seda", "sive": "sede",
    "sivy": "sedy", "zlta": "zluta", "zlte": "zlute", "cervene": "cervene",
    "nepremokava": "nepromokava", "nepremokave": "nepromokave", "nepremokavy": "nepromokavy",
    "nepremokavu": "nepromokavou", "zimne": "zimni", "zimna": "zimni", "zimny": "zimni", "zimnu": "zimni",
    "letna": "letni", "letne": "letni", "letny": "letni", "letnu": "letni",
    "damska": "damska", "damske": "damske", "detske": "detske", "detska": "detska",
    "velkost": "velikost", "velkosti": "velikosti", "skladom": "skladem",
    "lacna": "levna", "lacne": "levne", "lacny": "levny", "lacnu": "levnou",
    "najlacnejsia": "nejlevnejsi", "najlacnejsie": "nejlevnejsi", "najlacnejsi": "nejlevnejsi",
    "najdrahsia": "nejdrazsi", "najdrahsie": "nejdrazsi",
    "dazd": "dest", "dazda": "deste", "dazdi": "desti", "dazdom": "destem", "prsi": "prsi",
    "mrznu": "mrznou", "ruky": "ruce", "hladam": "hledam", "potrebujem": "potrebuju",
    "chcem": "chci", "chcel": "chtel", "chcela": "chtela", "nieco": "neco", "nejake": "nejake",
    "nejaku": "nejakou", "novu": "novou", "ktora": "ktera", "ktory": "ktery", "ktore": "ktere",
    "ktoru": "kterou", "ktorej": "ktere", "kupit": "koupit", "spolujazdcom": "spolujezdcem",
    "spolujazdkynou": "spolujezdkyni", "kamaratom": "kamaradem", "kamaratmi": "kamarady",
    "rozpravat": "povidat", "hovorit": "mluvit", "komunikaciu": "komunikaci", "dosticky": "desticky",
    "filter": "filtr", "kufre": "kufry", "kufor": "kufr", "bateria": "baterie", "batériu": "baterii",
    "retazova": "retezova", "predne": "predni", "predna": "predni", "zadne": "zadni", "zadna": "zadni",
    "nie": "ne", "aj": "i", "ked": "kdyz", "motorke": "motorce", "motorkach": "motorkach",
    "textilne": "textilni", "textilna": "textilni", "kozene": "kozene", "integralna": "integralni",
    "integralnu": "integralni", "vyklopnu": "vyklopnou", "otvorena": "otevrena", "otvorenu": "otevrenou",
    "funkcne": "funkcni", "deny": "den", "aka": "jaka", "aky": "jaky", "ake": "jake", "teple": "teple",
    "farba": "barva", "farby": "barvy", "panske": "panske", "zateplene": "zateplene", "vyhrievane": "vyhrivane",
    "doplnky": "doplnky", "skladu": "skladu", "rukaviciach": "rukavicich", "pohodlne": "pohodlne",
    "dobry": "dobry", "som": "jsem", "mam": "mam", "mate": "mate", "korun": "korun",
    # 0.6.2: connective, "during the ride" and the dative of rain.
    "alebo": "nebo", "pocas": "behem", "jazdy": "jizdy", "dazdu": "desti", "sa": "se",
    # 0.6.6: Slovak "koža" (leather): "bez kože", "z kože", "s kožou". "koza" and "kozi" stay
    # unread: in Czech they are a goat and "kozí" (goatskin) names no material on its own.
    "koze": "kuze", "kozu": "kuzi", "kozou": "kuzi",
}
NUMBERS = {"jeden": 1, "jedna": 1, "jednoho": 1, "dva": 2, "dve": 2, "dvou": 2, "dvema": 2, "dvoch": 2,
           "dvoma": 2, "tri": 3, "trech": 3, "tremi": 3, "troch": 3, "troma": 3, "ctyri": 4, "ctyr": 4,
           "ctyrmi": 4, "styri": 4, "styroch": 4, "styrmi": 4, "pet": 5, "peti": 5, "pat": 5, "piatich": 5,
           "piatimi": 5, "sest": 6, "sesti": 6, "siestich": 6, "sedm": 7, "sedmi": 7, "osm": 8, "osmi": 8,
           "devet": 9, "deset": 10}
NUMBER = r"(?:\d{1,2}|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + ")"
THOUSANDS = re.compile(r"\b(" + "|".join(NUMBERS) + r") (tisic\w*|tis)\b")


def number(word):
    return int(word) if word.isdigit() else NUMBERS.get(word)


# "nekožené", "nekoženkové", "netextilní": a material adjective negated by its "ne" prefix,
# read as "ne kožené" so the negation reaches the material and is never lost (0.6.6).
NEGATED_MATERIAL = re.compile(r"\bne(?=(?:kozen|textiln)[a-z]*\b)")


def normalize(text):
    """Slovak words to Czech ones and "dvou tisíc" to "2 tisíc"; word positions may shift."""
    text = re.sub(r"[a-z]+", lambda m: SLOVAK.get(m[0], m[0]), text)
    text = NEGATED_MATERIAL.sub("ne ", text)
    return THOUSANDS.sub(lambda m: f"{NUMBERS[m[1]]} {m[2]}", text)


# Prices in another currency are not converted: the rate would be a guess.
FOREIGN_PRICE = re.compile(r"\b(?:do|max|maximalne|nejvyse|pod|od|nad|za|kolem|okolo) (\d+(?:[.,]\d+)?) *"
                           r"(?:eur\w*|usd|dolar\w*)\b")

# --- intents ---------------------------------------------------------------
TALK = (r"(?:povid\w*|mluv\w*|bavit|bavim|bavime|pobavit|komunik(?!ator)\w*|hovor\w*|kecat|kecani|rozprav\w*|"
        r"spojeni|spojit|spojeny|propojit|propojeni|slyset)")
ONE = (r"(?:spolujezdcem|partakem|partackou|spolujezdkyni|spolujezdkou|kamaradem|kamaradkou|kamosem|kolegou|kolegyni|manzelkou|"
       r"manzelem|pritelkyni|pritelem|partnerem|partnerkou|zenou|muzem)")
MANY = r"(?:kamarad[yi]\w*|kamos\w*|kolegy|ostatnimi|ostatnima|motorkari|jezdci|partou|parta|skupinou|lidmi)"
WHO = (r"(?:jezdc\w*|motorkar\w*|motork[ayu]|motorek|lid[ie]|osob[ya]?|kamarad\w*|kamos\w*|helm[ay]|"
       r"spolujezdc\w*|clenu|cleny)")
FILL = r"(?:(?:si|se|mi|s|se|so|za|pri|na|po|v|ve|a|i|i s|dalsimi|dalsima|ostatnimi|moji|mym|mymi|svym|svymi) )*"
TALK_RE = re.compile(r"\b" + TALK + r"\b")
INTERCOM_WORD = re.compile(r"\b(?:interkom\w*|komunikator\w*|intercom\w*)\b")
RIDE = re.compile(r"\b(?:za jizdy|pri jizde|na motorce|na motorkach|na motorce|behem jizdy|v jizde)\b")
# (pattern, riders) – the customer plus the people named.
COUNTS = (
    (re.compile(r"\b(?:se|s|so) (?:(?:svym|svou|moji|mym) )?" + ONE + r"\b"), lambda m: 2),
    (re.compile(r"\b(?:se|s|so) (" + NUMBER + r") (?:dalsimi |ostatnimi |dalsima )?" + WHO + r"\b"),
     lambda m: number(m[1]) + 1),
    (re.compile(r"\b(?:pro|na|mezi|pro skupinu|skupin\w*|parta|partu) (" + NUMBER + r") " + WHO + r"\b"),
     lambda m: number(m[1])),
    (re.compile(r"\bskupin\w* (" + NUMBER + r") " + WHO + r"\b"), lambda m: number(m[1])),
    (re.compile(r"\b(" + NUMBER + r") (?:motorek|motorky|jezdcu|jezdce|jezdci|motorkaru|motorkari)\b"),
     lambda m: number(m[1])),
    (re.compile(r"\bve (dvou|trech|ctyrech|peti)\b"),
     lambda m: {"dvou": 2, "trech": 3, "ctyrech": 4, "peti": 5}[m[1]]),
)
BARE_COUNT = re.compile(r"\bpro (" + NUMBER + r")\b(?! *(?:\d{3}|tisic\w*|tis|kc|korun\w*|eur\w*|[.,]\d))")
GROUP = re.compile(r"\b(?:(?:se|s|so) (?:(?:svymi|mymi|moji) )?" + MANY + r"|(?:cel\w* )?(?:parta|partou|partu|parte)|skupin\w*)\b")
FOG = re.compile(r"\b(?:ne)?(?:za)?(?:mlz\w*|rosi\w*|hmli\w*)\b|\bproti (?:mlzeni|mlze|zamlzeni)\b|"
                 r"\banti ?fog\w*")
# 0.6.3: a symptom of something the customer already owns is not a request to buy.
# "mlzi se mi plexi", "moje helma se mlzi", "promokaji mi rukavice" describe a problem;
# the wished forms ("nemlzi", "aby se nemlzilo", "chci nepromokave") describe a need.
_FOGW = r"(?:za)?(?:mlz\w*|rosi\w*|hmli\w*)"
_WETW = r"(?:promok|propoust|prosak|mokn|nasak)\w*"
_OWNER = r"(?:moje|moji|mou|mojej|nase|nasi|stara|starou|stare|puvodni|soucasna|soucasnou|stavajici)"
COMPLAINT_PATTERNS = (
    ("fog", re.compile(r"\b(?:" + _FOGW + r" (?:se )?(?:mi|nam|me)\b|(?:se) (?:mi|nam) " + _FOGW + r"|"
                       + _OWNER + r" \w+ (?:se )?" + _FOGW + r"|(?:mam|mame) \w+ +(?:ktera|ktery|ktere|co) (?:se )?" + _FOGW + r")")),
    ("wet_gloves", re.compile(r"\b(?:(?P<v>" + _WETW + r") (?:se )?(?:mi|nam|me)(?: \w+)? rukavic\w*|"
                              r"rukavic\w* (?:(?:ktere|co) )?(?:mi|nam|me) (?P<w>" + _WETW + r")|"
                              r"(?:" + _OWNER + r"|mam|mame) (?:\w+ )?rukavic\w* (?:\w+ )?(?:se )?(?P<x>" + _WETW + r"))")),
    ("glasses", re.compile(r"\b(?:(?P<v>tlac\w*|zatlac\w*|skripe\w*) (?:mi|me|nam|nas)(?: \w+)? bryl\w*|"
                           r"bryl\w* (?:mi|me|nam|nas) (?P<w>tlac\w*|skripe\w*)|"
                           r"(?:helm\w*) (?:mi|nam) (?P<x>tlac\w*) (?:na|do) bryl\w*)")),
)
# An explicit wish to buy or to find something wins over a described problem.
PURCHASE = re.compile(r"\b(?:chci|chceme|chtel\w*|chtela|hledam|hledame|hledal\w*|shanim|shaneme|potrebuju|potrebujeme|"
                      r"potrebuji|koupit|koupim|koupil\w*|poridit|porizovat|objednat|vymenit|vymenim|"
                      r"nahradit|doporuc\w*|poradte|nabidnete|ukaz\w*|pinlock\w*|vlozk\w*|aby se (?:mi )?ne\w+|"
                      r"aby \w+ (?:se )?ne\w+|co se ne\w+|ktera se ne\w+|ve ktere se ne\w+|ne(?:za)?mlz\w*|nerosi\w*|"
                      r"nehmli\w*|nepromok\w*|bryle do helmy|pro bryle)\b")


def complaint(text):
    """(kind, symptom spans, wants_to_buy) when a problem with an owned product is described.

    Without an explicit wish to buy the shop must ask before it recommends anything. With one
    ("chci novou helmu") the symptom words are still understood, so they never stay unread."""
    for kind, pattern in COMPLAINT_PATTERNS:
        m = pattern.search(text)
        if m:
            parts = [m.span(g) for g in ("v", "w", "x") if g in pattern.groupindex and m.group(g)]
            return kind, parts or [m.span()], bool(PURCHASE.search(text))
    return None


# Words that only lead into the fogging phrase ("ve které se mi nebude mlžit").
FOG_LEAD = frozenset("proti ve v ktera kterou ktere kterem aby abych se mi nebude nebudou nebylo nemel nemela".split())
VISOR = re.compile(r"\b(?:plexi|stit\w*|hledi|visor\w*|sklicko|sklo)\b")
CONTEXT = re.compile(r"\b(?:(?:cestou |cesta |kazdy den |denne )?do (?:prace|skoly|mesta|zamestnani)|"
                     r"dojizd\w*|kazd\w* den|denne|po meste|mestem|na dojizdeni|kompatibiln\w*|"
                     r"(?:co|ktere?\w*|ktery) (?:me|mne|mi|by me) (?:ochrani|chrani|ochranil\w*)(?: pred| proti)?|"
                     r"(?:ochrana|ochranu) (?:pred|proti)|ideal\w*|(?:z )?roku|rocnik\w*|r\.? ?v\.?)\b")


def intents(text):
    """[(start, end, kind, value, label)] for understood purchase intents, plus spans to blank."""
    found, spans = [], []
    talk = TALK_RE.search(text)
    word = INTERCOM_WORD.search(text)
    if talk or word:
        riders = None
        for pattern, count in COUNTS:
            m = pattern.search(text)
            if m and count(m):
                riders = count(m)
                spans.append((m.start(), m.end()))
                break
        if riders is None and word:
            # "interkom pro dva": a bare count belongs to the intercom only when it is named (0.6.2).
            m = BARE_COUNT.search(text)
            if m and number(m[1]):
                riders = number(m[1])
                spans.append((m.start(), m.end()))
        group = GROUP.search(text)
        ride = RIDE.search(text)
        # Talking alone is not an intercom; talking to someone on the bike is.
        if word or (talk and (riders or group or ride)):
            if talk:
                spans.append((talk.start(), talk.end()))
            if ride:
                spans.append((ride.start(), ride.end()))
            if group and riders is not None:
                spans.append((group.start(), group.end()))
            if riders is None and group:
                spans.append((group.start(), group.end()))
                found.append(("riders_unknown", True, "interkom pro komunikaci ve skupině"))
            elif riders is not None:
                passenger = riders == 2 and re.search(r"spolujezd", text)
                label = ("interkom pro komunikaci mezi jezdcem a spolujezdcem" if passenger
                         else "interkom pro komunikaci dvou jezdců" if riders == 2
                         else f"interkom pro komunikaci {riders} jezdců")
                found.append(("riders_min", riders, label))
            if not word:
                found.append(("intent_category", "intercom", "interkom"))
    seen = complaint(text)
    own = seen if seen and not seen[2] else None
    if own:
        found.append(("complaint", own[0], {"fog": "mlžení plexi na vlastní helmě",
                                            "wet_gloves": "promokavé rukavice, které už máte",
                                            "glasses": "tlak brýlí v helmě, kterou už máte"}[own[0]]))
    fogs = list(FOG.finditer(text))
    if fogs:
        for fog in fogs:
            start = fog.start()
            while True:
                m = re.search(r"([a-z]+) +$", text[:start])
                if not m or m[1] not in FOG_LEAD:
                    break
                start = m.start(1)
            spans.append((start, fog.end()))
        for m in VISOR.finditer(text):
            spans.append((m.start(), m.end()))
        if not own or own[0] != "fog":
            found.append(("anti_fog", True, "helmu, ve které se nemlží plexi"))
    if seen and seen[0] != "fog":
        spans.extend(seen[1])
    for m in CONTEXT.finditer(text):
        spans.append((m.start(), m.end()))
    return found, spans


# --- vehicles --------------------------------------------------------------
YEAR = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
FRONT = re.compile(r"\b(?:predni\w*|predn\w*|vpredu|front)\b")
REAR = re.compile(r"\b(?:zadni\w*|zadn\w*|vzadu|rear)\b")


def compact(text):
    return re.sub(r"[^a-z0-9]", "", text)


def find_model(text, models):
    """(model display, start, end) of the longest known model written in text, else None."""
    best = None
    for key, display in models:
        if len(key) < 3:
            continue
        pattern = r"(?<![a-z0-9])" + r"[ -]?".join(re.escape(c) for c in key) + r"(?![a-z0-9])"
        m = re.search(pattern, text)
        if m and (best is None or len(key) > len(best[3])):
            best = (display, m.start(), m.end(), key)
    return best[:3] if best else None
