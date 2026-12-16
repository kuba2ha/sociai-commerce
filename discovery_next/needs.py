"""Slot reading of Czech needs and conservative typo repair. No model, no catalogue claims.

A need is read only when every unread word belongs to a slot (body part,
problem) or to harmless context. Anything else stays unread and mandatory.
"""
import re
import threading
import weakref
from dataclasses import replace

import discovery as d
import discovery_spell
import hybrid_policy
import need_parser
from . import language, queryplan, textnorm

# Body part -> category. Feet come first: "prsty na nohou" are not hands.
BODY = need_parser.BODY
BODY_CATEGORY = {"hands": "gloves", "feet": "boots", "neck": "neck_warmer"}
COLD = (need_parser.COLD_PROBLEM,
        re.compile(r"\b(?:proti (?:zime|chladu|mrazu)|studi|studeji|studen\w*|chlad\w*|mraz\w*|zima|zimu|zime)\b"))
WET = re.compile(r"\b(?:ne)?(?:zmok\w*|mokr\w*|mokn\w*|promac\w*)\b")
# Covered by trousers or by a rain suit; which one is the customer's choice (0.6.2).
CROTCH = re.compile(r"\b(?:rozkrok\w*|zadek|zadku)\b")
HEAT = re.compile(r"\b(?:(?:ne)?(?:potim|poti|potit|potily|potilo|zpotim|propotim)|propocen\w*|zpocen\w*|"
                  r"horko|horku|vedro|vedru)\b")
CONTEXT = need_parser.CONTEXT | queryplan.FILLER
# "v bunde" or "pod kombinezu" names a product the customer already has or wears.
WORN = re.compile(r"\b(?:v|ve|pod) (?:\w+ )?(?=(?:bund|kalhot|rukavic|bot|helm|prilb|kombinez)\w*)")
# Words a misspelling may be repaired into: product types, body parts and complaints.
# Never a constraint such as "skladem": "skladné" must not turn into it.
LEXICON = tuple("""helma helmu helmy prilba prilbu prilby vyklopna vyklopnou integralni otevrena bunda bundu
bundy kalhoty rukavice rukavicky boty obuv motoboty plastenka interkom komunikator brasna kufr tankvak
kombineza nakrcnik kukla chranice baterie pneumatika olejovy filtr desticky brzdove retezova navigace
termopradlo prsty mrznou""".split())


def unread_words(plan):
    return [r.value for r in plan.requirements if r.kind == "unread"]


def _deletions(word, depth):
    out, layer = {word}, {word}
    for _ in range(depth):
        layer = {w[:i] + w[i + 1:] for w in layer for i in range(len(w))}
        out |= layer
    return out


class _Near:
    """Deletion index: every word within OSA distance r shares a form with at most r deletions.

    Only narrows the candidates; the exact distance still decides, so results equal a full scan.
    """

    def __init__(self, words):
        self.words = words
        self.forms = {}
        for word in words:
            for form in _deletions(word, 2 if len(word) >= 6 else 1):
                self.forms.setdefault(form, []).append(word)

    def candidates(self, word, radius):
        found = set()
        for form in _deletions(word, radius):
            found.update(self.forms.get(form, ()))
        return found


# id(vocabulary) -> (weak reference to it, its typo index). The entry goes away with its
# vocabulary, so a replaced tenant generation does not keep its index alive (0.6.2).
_NEAR = {}
_NEAR_LOCK = threading.Lock()


def _forget(key, ref):
    with _NEAR_LOCK:
        if key in _NEAR and _NEAR[key][0] is ref:
            del _NEAR[key]


def _near(vocabulary):
    key = id(vocabulary)
    cached = _NEAR.get(key)
    if cached is None or cached[0]() is not vocabulary:
        words = frozenset(LEXICON) | {w for w in vocabulary.names if w.isalpha() and len(w) >= 5} | {
            w for w in language.SLOVAK if len(w) >= 5}
        ref = weakref.ref(vocabulary, lambda ref, key=key: _forget(key, ref))
        cached = (ref, _Near(words))
        with _NEAR_LOCK:
            if len(_NEAR) > 16:
                _NEAR.clear()
            _NEAR[key] = cached
    return cached[1]


def repair(query, vocabulary, plan):
    """(corrected query, [(typed, meant)]) for words the plan could not read."""
    index = _near(vocabulary)
    words = index.words
    changes = []
    for word in unread_words(plan):
        if not word.isalpha() or len(word) < 5 or word in CONTEXT or word in words:
            continue
        radius = 2 if len(word) >= 8 else 1
        # A repair never adds or removes a negation: "nekožené" must not become "kožené".
        near = sorted((discovery_spell.distance(word, c), c) for c in index.candidates(word, radius)
                      if abs(len(c) - len(word)) <= radius and discovery_spell.keeps_polarity(word, c, radius))
        near = [(distance, c) for distance, c in near if distance <= radius]
        # Two equally close words mean we do not know which was meant.
        if near and (len(near) == 1 or near[1][0] > near[0][0]):
            changes.append((word, near[0][1]))
    if not changes:
        return query, []
    meant = dict(changes)
    corrected = re.sub(r"[^\W\d_]+", lambda m: meant.get(textnorm.norm(m[0]), m[0]), query)
    return corrected, changes


def read(query, plan, chosen=False):
    """None, ("ask", question, types to offer) or ("plan", plan with the need turned into requirements).

    chosen: the customer confirmed the product type in plan.categories."""
    text = language.normalize(textnorm.norm(query))
    unread = unread_words(plan)
    if not unread:
        return None
    parts, rest = need_parser.body_parts(text)
    if CROTCH.search(rest):
        parts, rest = set(parts) | {"crotch"}, CROTCH.sub(" ", rest)
    said = {kind: " ".join(m[0] for p in patterns for m in p.finditer(rest))
            for kind, patterns in (("cold", COLD), ("wet", (WET,)), ("heat", (HEAT,)))}
    cold, wet, heat = said["cold"], said["wet"], said["heat"]
    if not (parts or cold or wet or heat):
        return None
    if WORN.search(text) or (cold and any(p.search(text) for p in need_parser.OWNED)):
        return "ask", ("Vypadá to, že podobnou věc už máte. Hledáte teplejší náhradu, "
                       "nebo vrstvu, která se nosí pod ni?"), ()
    for pattern in COLD + (WET, HEAT):
        for m in pattern.finditer(rest):
            # "nemrznou mi ruce" states a fact; only "aby mi nemrzly" states a goal.
            if m[0].startswith("ne") and not re.search(r"\baby\b", rest[:m.start()]):
                return None
        rest = pattern.sub(" ", rest)
    left = set(re.findall(r"[a-z0-9]+", rest))
    # Only words the query plan left unread need an explanation here.
    if any(word in left and word not in CONTEXT for word in unread):
        return None
    if len(parts) > 1:
        return "ask", "Hledáte vybavení pro víc částí těla. Kterou chcete vyřešit nejdřív?", ()
    if "crotch" in parts:
        if not (chosen and plan.categories in (("pants",), ("rainwear",))):
            return "ask", "Myslíte kalhoty, nebo pláštěnku?", ("pants", "rainwear")
        parts = set()
    if "legs" in parts:
        if not (chosen and plan.categories in (("pants",), ("boots",))):
            return "ask", "Myslíte kalhoty, nebo boty?", ("pants", "boots")
        parts = set()  # The customer answered which garment covers the legs.
    wanted = tuple(BODY_CATEGORY[p] for p in parts)
    if not parts and not plan.categories:
        return "ask", "Kde to potřebujete vyřešit – na rukou, na nohou, nebo na těle?", ("gloves", "boots", "jacket")
    if wanted and plan.categories and not set(wanted) <= set(plan.categories):
        return "ask", "Nejsme si jistí, co hledáte. Jaký typ výrobku to má být?", ()
    requirements = [r for r in plan.requirements if r.kind != "unread"]
    kinds = {r.kind for r in requirements}
    if cold and not kinds & {"insulated", "heated"}:
        requirements.append(queryplan.Requirement("warmth", True, cold))
    if wet and "water" not in kinds:
        requirements.append(queryplan.Requirement("water", hybrid_policy.water_kind(query), wet))
    if heat and "breathable" not in kinds:
        requirements.append(queryplan.Requirement("breathable", True, heat))
    return "plan", replace(plan, categories=plan.categories or wanted, requirements=tuple(requirements))
