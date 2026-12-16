"""Typed QueryPlan read from a Czech query. No model, no network, no catalogue claims.

Recognised phrases are consumed slot by slot. A word that stays unread and is
not part of a product name becomes a mandatory requirement nobody can verify,
so it can never be dropped silently.
"""
import re
from dataclasses import asdict, dataclass

import discovery as d
import hybrid_policy
from . import language, textnorm
from .knowledge import HELMETS

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Requirement:
    kind: str
    value: object
    text: str
    negated: bool = False

    def label(self):
        value = self.value
        if self.kind in ("price_max", "price_min"):
            value = f"{value[0]:g}{'_strict' if value[1] else ''}"
        elif isinstance(value, tuple):
            value = ",".join(str(v) for v in value if v not in (None, ""))
        return f"{'not_' if self.negated else ''}{self.kind}:{value}"


@dataclass(frozen=True)
class QueryPlan:
    query: str
    categories: tuple = ()
    excluded_categories: tuple = ()
    requirements: tuple = ()
    identifiers: tuple = ()
    terms: tuple = ()
    sort: str = "relevance"
    vehicle: str = ""
    schema_version: int = SCHEMA_VERSION
    text: str = ""          # normalized reading (Slovak mapped to Czech); search words come from here
    intents: tuple = ()     # Czech labels of understood purchase intents
    fit: tuple = ()         # (make, model, year, position) when a vehicle is named

    def anchored(self):
        """Something recognised to search by; unread words alone are not enough."""
        if any(r.kind in ("negation", "relation") for r in self.requirements):
            return False  # Results could be the opposite of what was asked.
        return bool(self.categories or self.identifiers or self.terms
                    or any(r.kind not in ("unread", "fitment") for r in self.requirements))

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Vocabulary:
    """Words of one catalogue; nothing here is shared between tenants."""
    brands: frozenset = frozenset()
    names: frozenset = frozenset()
    identifiers: frozenset = frozenset()
    vehicles: tuple = ()  # ((make, model key, model, make key), ...) from verified fitment rows


def compact(text):
    """Exact identifier form: only case, diacritics and separators are ignored."""
    return re.sub(r"[^a-z0-9]", "", textnorm.norm(text))


HELMET_WORD = r"(?:helm\w*|prilb\w*)"
# Specific helmet types need no helmet word; "jet", "otevrena" and "cross" do.
HELMET_TYPES = (
    ("modular", r"(?:vyklop\w*|vyklap\w*|preklap\w*|modularn\w*|flip[ -]?up)", False),
    ("integral", r"(?:integraln\w*|full[ -]?face)", False),
    ("open", r"(?:otevren\w*|jet)", True),
    ("offroad_helmet", r"(?:cross\w*|enduro|off[ -]?road\w*)", True),
)
# Order matters: compound products before the words they contain.
CATEGORY_PATTERNS = (
    ("oil_filter", r"olejov\w* filtr\w*"),
    ("air_filter", r"vzduchov\w* filtr\w*"),
    ("brake_pads", r"(?:brzdov\w* )?destick\w*|brzdov\w* oblozen\w*"),
    ("chain_kit", r"retezov\w* sad\w*|retez\w*"),
    ("base_layer", r"termopradl\w*|termotr\w*|(?:funkcni|spodni) (?:pradl|trik)\w*"),
    ("rainwear", r"plastenk\w*|nepromoky|nepromok\w* (?:oblek|komplet)\w*"),
    ("jacket", r"bund\w*"),
    ("pants", r"kalhot\w*"),
    ("gloves", r"rukavic\w*"),
    ("boots", r"boty|botu|bot|botach|obuv|motoboty"),
    ("neck_warmer", r"nakrcnik\w*"),
    ("balaclava", r"kukl\w*"),
    ("protector", r"chranic\w*"),
    ("suit", r"kombinez\w*"),
    ("intercom", r"interkom\w*|komunikator\w*"),
    ("navigation", r"navigac\w*"),
    ("luggage", r"kufr\w*|brasn\w*|tankvak\w*"),
    ("lock", r"zamek|zamky|zamku"),
    ("cover", r"placht\w*"),
    ("tyre", r"pneumatik\w*|pneu"),
    ("battery", r"bateri\w*|akumulator\w*"),
    ("windscreen", r"plexi|vetrn\w* stit\w*"),
    ("mount", r"drzak\w*"),
    ("cleaner", r"cistic\w*"),
    ("oil", r"(?:motorov\w* )?(?:olej|oleje)"),
    ("tool", r"naradi"),
)
COLOR_PATTERNS = (
    ("black", r"cern(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("white", r"bil(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("blue", r"modr(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("grey", r"sed(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("red", r"cerven(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("green", r"zelen(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("yellow", r"zlut(?:y|a|e|ou|em|ym|ych|eho|o)"),
    ("orange", r"oranzov(?:y|a|e|ou|em|ym|ych|eho|o)"),
)
# (kind, value, pattern). Negatable targets.
TARGETS = (
    # Synthetic first: "z umělé kůže" must never be read as genuine leather (0.6.4 fix).
    ("material", "synthetic_leather", r"(?:z )?(?:kozenk\w*|umel\w* kuz\w*)"),
    ("material", "genuine_leather", r"(?:z )?(?:prav\w* )?(?:kozen(?:y|a|e|ou|em|ym|ych|eho)|kuze|kuzi)"),
    ("material", "textile", r"textil\w*"),
    ("shell_material", "carbon", r"karbon\w*|carbon\w*"),
    ("gender", "women", r"damsk\w*|pro zen[uy]"),
    ("gender", "men", r"pansk\w*|pro muz[e]?"),
    ("gender", "kids", r"detsk\w*|pro det[i]?"),
    ("gender", "unisex", r"unisex\w*"),
    ("season", "winter", r"zimni\w*|na zimu"),
    ("season", "summer", r"letni\w*|na leto"),
    ("insulated", True, r"zateplen\w*|tepl(?:y|a|e|ou)"),
    ("heated", True, r"vyhriv\w*|vyhrev\w*"),
    # Prepared for Pinlock is not the same as a Pinlock in the box.
    ("pinlock_ready", True, r"priprav\w* (?:(?:na|pro) )?pinlock\w*|pinlock[ -]ready"),
    ("pinlock_included", True, r"vcetne pinlock\w*|pinlock\w* (?:v baleni|v cene|soucasti(?: baleni)?)"),
    ("pinlock", True, r"pinlock\w*"),
    ("sun_visor", True, r"slunecni (?:clon\w*|stit\w*)"),
    ("glasses_ready", True, r"(?:na |s |pro )?(?:dioptri\w*(?: bryl\w*)?|nos(?:it|im|ime|i|ite|ivam)\w* (?:dioptrick\w* )?bryl\w*|bryl\w*)"),
    ("bluetooth", True, r"bluetooth\w*"),
    ("breathable", True, r"prodysn\w*|odvetra\w*"),
    ("mesh", True, r"sitovan\w*|sitovin\w*"),
    # Fabric or intercom network: decided by the product type.
    ("mesh_word", True, r"mesh\w*"),
)
# Product types that can be made of mesh fabric.
GARMENTS = frozenset(("jacket", "pants", "gloves", "boots", "suit", "base_layer", "balaclava",
                      "neck_warmer", "rainwear", "protector"))
NEGATOR = r"(?:bez|nechci|krome|mimo|nikoli|nikoliv|neni|nejsou|ne|zadn\w*|(?:jin\w* (?:znack\w* |barv\w* )?nez))"
# Left unread, these can reverse the meaning of what follows.
UNRESOLVED_NEGATION = frozenset("bez nechci krome mimo nikoli nikoliv neni nejsou ne nemusi nez".split())
# Riding situations whose suitability no catalogue fact states (noise, aerodynamics).
# Read so the customer gets an honest answer, never a verified claim; nothing narrows on them.
USAGE = (("highway", r"(?:na |pro |po )?dalnic\w*"),)
# Words between a negated product type and the property the negation really aims at:
# "nechci rukavice z pravé kůže" excludes leather, not gloves.
MODIFIER_GAP = re.compile(r" *(?:(?:v|ve|z|ze|s|se|barve|barvy|barvu|barva|znacka|znacky|znacku) +)*")
# Only these may join two product types into "either of them".
JOINER = re.compile(r" *(?:(?:a|i|ani|nebo) +)?")
# Words allowed between a negator and its target.
BRIDGE = r"(?:(?:v|ve|z|ze|barve|barvy|barvu|barva|znacka|znacky|znacku|zadn\w*) )*"
WATER = re.compile(r"(?:i )?(?:kdyz|az|at) (?:prsi|leje)|(?:do |proti |pred )?(?:dest[ei]?\w*)|(?:na )?prsi|prset|nepromok\w*|nepromoc\w*|nezmok\w*|"
                   r"promok\w*|promaca\w*|vodotesn\w*|vodeodol\w*|vodoodol\w*|waterproof|water[ -]?resist\w*")
ECE_EXACT = re.compile(r"(?:(?:un )?ece[ -]?(?:r[ -]?)?)?22[.,\-]0([56])")
EN_EXACT = re.compile(r"en[ -]?(17092|13594|13634|1621)(?:-(\d))?(?::\d{4})?"
                      r"(?:[ -](?:(?:trid\w*|class|level) )?(aaa|aa|a|b|c|1|2))?")


def certification_key(text):
    """(standard, part, class) of one exact certification claim, else None.

    The whole text must be the claim: "ready for", "pending" or "without" do not parse.
    """
    text = textnorm.norm(text).strip()
    if text == "ece":
        return ("ece", None, None)
    m = ECE_EXACT.fullmatch(text)
    if m:
        return ("ece", None, "220" + m[1])
    m = EN_EXACT.fullmatch(text)
    return ("en" + m[1], m[2], m[3]) if m else None


CERTIFICATION = re.compile(r"\b(?:ece[ -]?)?22[.,]0[56]\b|\bece\b|\ben ?(?:17092|13594|13634|1621)(?:-\d)?"
                           r"(?: (?:trid\w* )?(?:aaa|aa|a|b|c))?\b|\b(?:certifik\w*|homolog\w*)\b")
# "At least AA" asks for something else than "AA".
MINIMUM_BEFORE = re.compile(r"\b(?:alespon|aspon|minimalne|min|nejmene)(?: (?:s|se))? *$")
MINIMUM_AFTER = re.compile(r" *(?:(?:a|nebo) )?(?:vyssi|lepsi)\b")
MAKES = (("yamah", "Yamaha"), ("hond", "Honda"), ("kawasaki", "Kawasaki"), ("suzuki", "Suzuki"),
         ("ktm", "KTM"), ("ducati", "Ducati"), ("bmw", "BMW"), ("triumph", "Triumph"), ("aprili", "Aprilia"),
         ("harley", "Harley-Davidson"), ("husqvarn", "Husqvarna"), ("benelli", "Benelli"),
         ("cf", "CFMOTO"), ("kymco", "Kymco"), ("piaggio", "Piaggio"), ("vespa", "Vespa"), ("jawa", "Jawa"),
         ("simson", "Simson"))
# A vehicle makes part choice safety relevant; only exact fitment rows confirm anything.
VEHICLE = re.compile(r"\b(?:yamah\w*|hond[auy]|kawasaki|suzuki|ktm|ducati|bmw|triumph\w*|aprili\w*|harley\w*|"
                     r"husqvarn\w*|benelli|cf ?moto|kymco|piaggio|vespa|jawa|simson|mt[ -]?0?\d|cb[ -]?\d{3}\w*)\b")
PRICE = re.compile(r"\b(do|max|maximalne|nejvyse|pod|od|nad|alespon|minimalne) (?:za )?"
                   r"(\d{1,3}(?:[ .]\d{3})+|\d+(?:[.,]\d+)?)(?![\d])( ?(?:tisic\w*|tis|k)\b)?( ?(?:kc|czk|korun\w*)\b)?"
                   r"(?! *(?:kg|g|gramu|gram|cm|mm|km|db|l|w|ah|eur\w*|usd|dolar\w*)\b)")
SIZE = re.compile(r"\b(?:velikost\w*|vel\.?)\s*(xxxl|xxl|3xl|2xl|xl|xs|s|m|l|[34]\d|5\d|6\d)\b|\b(xxxl|xxl|3xl|2xl|xl|xs)\b")
NO_STOCK_NEEDED = re.compile(r"\b(?:i neskladem|nemusi byt skladem)\b")
STOCK = re.compile(r"\b(?:skladem|na sklade|ihned)\b")
# Sorting preferences, not constraints.
CHEAP = re.compile(r"\b(?:co )?(?:nej)?levn\w*")
EXPENSIVE = re.compile(r"\bnejdraz\w*")
# Words that add no product requirement. Never add anything that narrows a choice.
FILLER = frozenset("""a ahoj ale bude by byt cena cenu ceny chci chtel chtela co czk dobra dobre dobry
dobrou doporuc doporucte hledam i je jsem jsou kc korun ktera ktere ktery mam mate me mi mne moc moto
motorce motorku motorky motorkarskou motorkarska motorkarske motorkarsky na najdi nebo neco nejaka
nejake nejaky nejakou porad poradit poradte potrebovala potreboval potrebuju potrebuji pro prosim s se
shanim ukaz ukazte v ve z za si jezdim jezdime jezdit jedu jezdi ktera ktere ktery kterou bych byste
rad rada novou novy nove vas jake jaky jaka zajima sehnat koupit kupit den muj moji moje mou svou jako
nejlepe hledame tak chodim chodime jakakoli jakakoliv jakekoli jakekoliv jakykoli jakykoliv
jakoukoli jakoukoliv budu""".split())


# "pánská nebo dámská": a choice the customer has to make, never "both" and never "either".
GENDER_OR = re.compile(r" *,? *(?:nebo|ci) *")
# Text after " – " is the customer's answer to our question (see Adaptive.clarify).
ANSWER = " – "


def _genders(genders, text, remaining, add, answer_at=-1):
    """Adds the stated genders; returns `remaining` without the words of a read choice.

    One value: that gender. Two or more joined only by "nebo"/"či": a gender_choice the
    service asks about, unless one of them follows ANSWER (the customer's answer). Any
    other combination keeps one strict requirement per value, so nothing is relaxed."""
    if not genders:
        return remaining
    values = tuple(dict.fromkeys(g[0] for g in genders))
    if len(values) == 1:
        add("gender", values[0], " ".join(g[3] for g in genders))
        return remaining
    asked = [g for g in genders if answer_at < 0 or g[1] < answer_at]
    answer = [g for g in genders if 0 <= answer_at <= g[1]]
    options = tuple(dict.fromkeys(g[0] for g in asked))
    choice = len(options) > 1 and all(GENDER_OR.fullmatch(text[a[2]:b[1]]) for a, b in zip(asked, asked[1:]))
    if choice and len(answer) == 1 and answer[0][0] in options:
        add("gender", answer[0][0], answer[0][3])
    elif choice and not answer:
        add("gender_choice", options, " nebo ".join(g[3].strip() for g in asked))
    else:
        for value, _start, _end, source in genders:
            add("gender", value, source)
        return remaining
    for a, b in zip(asked, asked[1:]):
        remaining = _blank(remaining, a[2], b[1])  # the joining "nebo"/"či"
    return remaining


def _blank(text, start, end):
    return text[:start] + " " * (end - start) + text[end:]


def _take(text, pattern):
    """All matches of a whole-word pattern, and the text without them."""
    found = []
    for m in list(re.finditer(r"(?<![a-z0-9])(?:" + pattern + r")(?![a-z0-9])", text)):
        found.append((m.start(), m.end(), m[0]))
        text = _blank(text, m.start(), m.end())
    return found, text


def _negated_spans(text, targets):
    """Indexes of targets governed by a negator, plus negators that were used."""
    negated, used = set(), []
    for m in re.finditer(r"(?<![a-z0-9])" + NEGATOR + r" (?=(" + BRIDGE + r"))", text):
        position = m.end() + len(m[1])
        first = True
        for index, (start, end, *_rest) in enumerate(targets):
            if start < position:
                continue
            gap = text[position:start]
            if (first and gap.strip()) or (not first and not re.fullmatch(r" *(?:(?:a|ani|nebo|,) *)+" + BRIDGE, gap)):
                break
            if not first:
                used.append((position, start))  # "ani" / "nebo" belongs to the negation.
            negated.add(index)
            position, first = end, False
        if not first:
            used.append((m.start(), m.end() + len(m[1])))
    return negated, used


def _prepare(query):
    text = textnorm.norm(query).replace("€", " eur ").replace("$", " usd ")
    text = " " + re.sub(r"[^\w.,\-/°+ ]", " ", text) + " "
    text = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", " ", text)
    return " " + language.normalize(text.strip()) + " "


def parse(query, vocabulary=Vocabulary()):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
        raise ValueError("Dotaz musí mít 1–500 znaků.")
    text = _prepare(query)
    head, separator, _tail = query.rpartition(ANSWER)
    # Where the customer's answer starts in `text`; the same steps keep positions aligned.
    answer_at = len(_prepare(head)) - 1 if separator and head.strip() else -1
    read = " ".join(text.split())
    requirements, identifiers, terms = [], [], []
    sort, vehicle, fit, intent_labels, intent_category = "relevance", "", (), [], None

    def add(kind, value, source, negated=False):
        requirements.append(Requirement(kind, value, source.strip(), negated))

    # Exact identifiers first, so their digits are never read as price or size.
    tokens = list(re.finditer(r"[a-z0-9]+(?:[-./][a-z0-9]+)*", text))
    for number, m in enumerate(tokens):
        if not any(c.isdigit() for c in m[0]):
            continue
        start = m.start()
        whole = compact(m[0])
        if number and compact(tokens[number - 1][0] + m[0]) in vocabulary.identifiers:
            start, whole = tokens[number - 1].start(), compact(tokens[number - 1][0] + m[0])
        if whole in vocabulary.identifiers and not whole.isdigit() or (whole.isdigit() and len(whole) >= 8
                                                                       and whole in vocabulary.identifiers):
            identifiers.append(whole)
            text = _blank(text, start, m.end())

    found = VEHICLE.search(text)
    makes = [m for m in VEHICLE.finditer(text)]
    if makes:  # "do KTM", "na Hondu", "pro BMW": the preposition belongs to the vehicle.
        before = re.search(r"\b(?:do|na|pro|k|ke|ku)\s+(?:moji |muj |moje |svou |svoji )?$", text[:makes[0].start()])
        if before:
            text = _blank(text, before.start(), before.end())
    make = next((name for m in makes for key, name in MAKES if m[0].startswith(key)), "")
    known = [(v[1], (v[0], v[2])) for v in vocabulary.vehicles if not make or v[0] == make]
    hit = language.find_model(text, known)
    if found or hit:
        if hit:
            (make, model), start, end = hit[0], hit[1], hit[2]
            text = _blank(text, start, end)
        else:
            model = ""
        text = VEHICLE.sub(lambda m: " " * len(m[0]), text)
        if not hit and make:
            # Model words of an unknown vehicle are part of the vehicle, never a product code.
            after = makes[0].end()
            for m in re.finditer(r" +([a-z0-9-]+)", text[after:]):
                token, start = m[1], after + m.start(1)
                if text[after:start].strip() or language.YEAR.fullmatch(token) or not (
                        any(c.isdigit() for c in token) or len(token) <= 3) or token in FILLER:
                    break
                text = _blank(text, start, start + len(token))
                after = start + len(token)
        year_m = language.YEAR.search(text)
        year = int(year_m[1]) if year_m else None
        if year_m:
            text = _blank(text, year_m.start(), year_m.end())
        position = None
        for side, pattern in (("front", language.FRONT), ("rear", language.REAR)):
            if pattern.search(text):
                position = side if position is None else "both"
                text = pattern.sub(lambda m: " " * len(m[0]), text)
        vehicle = " ".join(part for part in (make, model) if part) or found[0]
        fit = (make, model, year, None if position == "both" else position)
        add("fitment", fit, vehicle + (f" {year}" if year else ""))

    for m in list(language.FOREIGN_PRICE.finditer(text)):
        add("currency", "EUR", m[0])
        text = _blank(text, m.start(), m.end())

    for m in list(CERTIFICATION.finditer(text)):
        before, after = MINIMUM_BEFORE.search(text[:m.start()]), MINIMUM_AFTER.match(text, m.end())
        add("certification_min" if before or after else "certification", m[0].replace(",", "."), m[0])
        text = _blank(text, before.start() if before else m.start(), after.end() if after else m.end())

    for m in list(PRICE.finditer(text)):
        digits = m[2]
        if re.fullmatch(r"\d{1,3}(?:[ .]\d{3})+", digits):
            digits = re.sub(r"[ .]", "", digits)  # thousands separators
        number = float(digits.replace(",", "."))
        if m[3]:
            number *= 1000
        elif number < 100 and not m[4]:
            continue  # "do 5" stays unread: the unit is ambiguous.
        word = m[1]
        kind = "price_min" if word in ("od", "nad", "alespon", "minimalne") else "price_max"
        add(kind, (number, word in ("pod", "nad")), m[0])
        text = _blank(text, m.start(), m.end())

    sizes = []
    for m in list(SIZE.finditer(text)):
        value = (m[1] or m[2]).upper()
        sizes.append({"XXL": "2XL", "XXXL": "3XL"}.get(value, value))
        text = _blank(text, m.start(), m.end())
    if sizes:
        add("size", tuple(sorted(set(sizes))), " ".join(sizes))

    text = NO_STOCK_NEEDED.sub(lambda m: " " * len(m[0]), text)
    if STOCK.search(text):
        add("in_stock", True, "skladem")
        text = STOCK.sub(lambda m: " " * len(m[0]), text)

    understood, spans = language.intents(text)
    for start, end in spans:
        text = _blank(text, start, end)
    for kind, value, label in understood:
        if kind == "intent_category":
            intent_category = value  # The fuller intent label already names the type.
        else:
            intent_labels.append(label)
            add(kind, value, label)

    for value, pattern in USAGE:
        found, text = _take(text, pattern)
        if found:
            add("usage", value, " ".join(src for _s, _e, src in found))

    # Negatable targets are collected with positions before negation is resolved.
    targets = []
    aliases = {}
    for brand in vocabulary.brands:
        aliases[brand] = brand
    for brand in vocabulary.brands:
        last = brand.split()[-1]
        if len(brand.split()) > 1 and sum(b.split()[-1] == last for b in vocabulary.brands) == 1:
            aliases.setdefault(last, brand)
    for alias in sorted(aliases, key=len, reverse=True):
        found, text_without = _take(text, re.escape(alias))
        targets += [(s, e, "brand", aliases[alias], src) for s, e, src in found]
        text = text_without
    remaining = text

    helmet_word, _ = _take(remaining, HELMET_WORD)
    for key, pattern, needs_word in HELMET_TYPES:
        if needs_word and not helmet_word:
            continue
        found, remaining = _take(remaining, pattern)
        targets += [(s, e, "category", (key,), src) for s, e, src in found]
    helmet_word, remaining = _take(remaining, HELMET_WORD)
    typed = [t for t in targets if t[2] == "category"]
    for s, e, src in helmet_word:
        if not typed:
            targets.append((s, e, "category", HELMETS, src))
    for key, pattern in CATEGORY_PATTERNS:
        found, remaining = _take(remaining, pattern)
        targets += [(s, e, "category", (key,), src) for s, e, src in found]
    for key, pattern in COLOR_PATTERNS:
        # "v černé barvě": the noun "barva" belongs to the colour it follows.
        found, remaining = _take(remaining, r"(?:barv\w* )?" + pattern + r"(?: barv\w*)?")
        targets += [(s, e, "color", key, src) for s, e, src in found]
    for kind, value, pattern in TARGETS:
        found, remaining = _take(remaining, pattern)
        targets += [(s, e, kind, value, src) for s, e, src in found]
    water, remaining = _take(remaining, WATER.pattern)
    targets += [(s, e, "water", None, src) for s, e, src in water]
    targets.sort()

    # A negator may stand before a helmet word whose type was read separately.
    visible = remaining
    for s, e, _src in helmet_word:
        if typed:
            visible = _blank(visible, s, e)
    negated, used = _negated_spans(visible, targets)
    for index in sorted(negated):
        # A chain of exactly one negated product type followed by its own property:
        # the negation belongs to the property ("nechci helmu v černé barvě").
        if (targets[index][2] == "category" and index - 1 not in negated and index + 1 < len(targets)
                and index + 1 not in negated and targets[index + 1][2] not in ("category", "water")
                and MODIFIER_GAP.fullmatch(visible[targets[index][1]:targets[index + 1][0]])):
            negated = (negated - {index}) | {index + 1}
    for start, end in used:
        remaining = _blank(remaining, start, end)

    categories, excluded = [], []
    # "helma ne integrální" still asks for a helmet.
    if typed and helmet_word and all(i in negated for i, t in enumerate(targets) if t[2] == "category" and t in typed):
        categories.extend(HELMETS)
    wanted = [t for i, t in enumerate(targets) if t[2] == "category" and i not in negated]
    for first, second in zip(wanted, wanted[1:]):
        # "bunda s chrániči" or "zámek na helmu" is not a request for either one.
        if not JOINER.fullmatch(text[first[1]:second[0]]):
            add("relation", "vztah výrobků " + first[4].strip() + " a " + second[4].strip(), "vztah")
            break
    positive, genders = {}, []
    for index, (start, end, kind, value, source) in enumerate(targets):
        no = index in negated
        if kind == "category":
            (excluded if no else categories).extend(value)
        elif kind == "water":
            if no:
                add("unread", "negace " + source.strip(), source)
        elif kind in ("color", "brand"):
            if no:
                add(kind, value, source, True)
            else:
                positive.setdefault(kind, []).append((value, start, end, source))
        elif kind == "gender" and not no:
            genders.append((value, start, end, source))
        elif kind in ("material", "shell_material", "gender", "season"):
            add(kind, value, source, no)
        elif kind == "mesh_word":
            asked = set(categories) | {c for i, t in enumerate(targets)
                                       if t[2] == "category" and i not in negated for c in t[3]}
            if asked == {"intercom"}:
                add("mesh_network", not no, source)
            elif asked and asked <= GARMENTS:
                add("mesh", not no, source)
            else:
                add("unread", "mesh (látka, nebo síť interkomu)", source)
        else:
            add(kind, not no, source)
    remaining = _genders(genders, text, remaining, add, answer_at)
    for kind, entries in positive.items():
        values = tuple(sorted({v for v, *_ in entries}))
        joined = all(re.fullmatch(r" *nebo *", text[a[2]:b[1]]) for a, b in zip(entries, entries[1:]))
        if len(values) > 1 and not joined:
            add("unread", "kombinace " + " ".join(e[3].strip() for e in entries), "kombinace")
        add(kind, values, " ".join(e[3] for e in entries))
    if any(t[2] == "water" and i not in negated for i, t in enumerate(targets)):
        add("water", hybrid_policy.water_kind(read), " ".join(t[4] for t in targets if t[2] == "water"))

    if CHEAP.search(remaining):
        sort = "price_asc"
        remaining = CHEAP.sub(lambda m: " " * len(m[0]), remaining)
    elif EXPENSIVE.search(remaining):
        sort = "price_desc"
        remaining = EXPENSIVE.sub(lambda m: " " * len(m[0]), remaining)

    # A query that is only a known numeric code asks for that exact item.
    if len(tokens) == 1 and tokens[0][0].isdigit() and tokens[0][0] in vocabulary.identifiers \
            and tokens[0][0] not in identifiers:
        identifiers.append(tokens[0][0])
        remaining = _blank(remaining, tokens[0].start(), tokens[0].end())

    for m in re.finditer(r"[a-z0-9°+]+(?:[-./,][a-z0-9°]+)*", remaining):
        word = m[0]
        if word in FILLER:
            continue
        parts = re.findall(r"[a-z0-9]+", word)
        has_digit = any(c.isdigit() for c in word)
        if parts and all(p in vocabulary.names and p not in FILLER for p in parts):
            terms.extend(parts)
        elif has_digit and any(c.isalpha() for c in word):
            # An unknown model code must never turn into a different product.
            identifiers.append(compact(word))
        else:
            add("negation" if word in UNRESOLVED_NEGATION else "unread", word, word)

    # "kožené nebo nekožené": the same value asked for and excluded. Neither reading may win.
    wanted_values = {(r.kind, v) for r in requirements if not r.negated
                     for v in (r.value if isinstance(r.value, tuple) else (r.value,))}
    for kind in dict.fromkeys(r.kind for r in requirements if r.negated and (r.kind, r.value) in wanted_values):
        add("negation", f"rozpor {kind}", f"rozpor {kind}")
    if intent_category and not categories and not excluded:
        categories.append(intent_category)
    return QueryPlan(query=query.strip(), categories=tuple(dict.fromkeys(categories)), text=read,
                     intents=tuple(dict.fromkeys(intent_labels)), fit=fit,
                     excluded_categories=tuple(dict.fromkeys(excluded)),
                     requirements=tuple(requirements), identifiers=tuple(dict.fromkeys(identifiers)),
                     terms=tuple(dict.fromkeys(terms)), sort=sort, vehicle=vehicle)
