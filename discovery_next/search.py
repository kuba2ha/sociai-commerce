"""Lexical baseline plus strict product/variant constraint verification.

Every requirement is satisfied, unknown or violated. A violated product is never
shown; an unknown requirement keeps a product out of the confirmed matches.
Price, size and stock must hold together on one variant.
"""
import bisect
import functools
import heapq
import itertools
import operator
import re
import threading
from dataclasses import replace

import discovery as d
from . import knowledge, queryplan, ranking, textnorm

OK, UNKNOWN, NO = "satisfied", "unknown", "violated"
VARIANT_KINDS = frozenset(("price_max", "price_min", "size", "in_stock"))
COLOR_WORDS = tuple((key, re.compile(pattern)) for key, pattern in queryplan.COLOR_PATTERNS)


def _fact(product, key):
    fact = product["facts"].get(key)
    if fact is None:
        return None
    known = knowledge.ENUM_KEYS.get(key)
    return None if known and fact[0] not in known else fact[0]


@functools.lru_cache(maxsize=4096)
def _brand_key(value):
    return textnorm.norm(value)


@functools.lru_cache(maxsize=4096)
def _color(value):
    text = textnorm.norm(value)
    return next((key for key, pattern in COLOR_WORDS if pattern.fullmatch(text)), None)


def _verdict(holds, negated=False):
    return OK if holds != negated else NO


# Protection classes with a defined order. EN 17092 B and C are kinds, not steps.
CLASS_ORDER = {"en17092": ("a", "aa", "aaa"), "en13594": ("1", "2"), "en13634": ("1", "2"),
               "en1621": ("1", "2")}


def _at_least(wanted, claim):
    """True, False, or None when the two cannot be ordered."""
    standard, part, level = wanted
    if part is not None and claim[1] != part:
        return None if claim[1] is None else False
    if level is None or claim[2] == level:
        return True
    if claim[2] is None:
        return None
    if standard == "ece":  # A newer regulation is not a higher class of the old one.
        return False if claim[2] < level else None
    order = CLASS_ORDER[standard]
    if level not in order or claim[2] not in order:
        return None
    return order.index(claim[2]) > order.index(level)


def check_certification(listed, value, minimum=False):
    """Exact standard and class, or an explicitly asked minimum class.

    A claim that does not parse proves nothing.
    """
    wanted = queryplan.certification_key(value)
    if listed is None or wanted is None:  # "certified" alone names no standard.
        return UNKNOWN, None
    listed = listed if isinstance(listed, list) else [listed]
    claims = [queryplan.certification_key(str(item)) for item in listed]
    incomplete = False
    for claim in claims:
        if claim is None:
            incomplete = True
        elif claim[0] == wanted[0] and minimum:
            holds = _at_least(wanted, claim)
            if holds:
                return OK, "certification"
            incomplete |= holds is None
        elif claim[0] == wanted[0]:
            pairs = [(w, c) for w, c in zip(wanted[1:], claim[1:]) if w is not None]
            if all(w == c for w, c in pairs):
                return OK, "certification"
            incomplete |= any(c is None for _w, c in pairs)
    return (UNKNOWN, None) if incomplete else (NO, "certification")


def check_product(product, r):
    """One product-level requirement: (status, attribute key used or None)."""
    kind, value, negated = r.kind, r.value, r.negated
    if kind == "brand":
        brand = textnorm.norm(product["brand"])
        return (_verdict(brand in ((value,) if negated else value), negated), "brand") if brand else (UNKNOWN, None)
    if kind == "color":
        color = _color(_fact(product, "color") or "")
        if color is None:
            return UNKNOWN, None
        return _verdict(color in ((value,) if negated else value), negated), "color"
    if kind == "material":
        materials = _fact(product, "materials")
        complete = _fact(product, "material_coverage_complete") is True
        leather = _fact(product, "genuine_leather")
        if materials is not None and value in materials:
            if negated:
                return NO, "materials"
            # "kožená" is not met by a mix; an incomplete list cannot prove purity.
            if len(materials) > 1:
                return NO, "materials"
            return (OK if complete else UNKNOWN), "materials"
        if value == "genuine_leather" and leather is True and negated:
            return NO, "genuine_leather"
        if materials is None or not complete:
            return UNKNOWN, None
        return (OK if negated else NO), "materials"
    if kind == "shell_material":
        shell = _fact(product, "shell_material")
        return (UNKNOWN, None) if shell is None else (_verdict(shell == value, negated), "shell_material")
    if kind == "gender":
        # 0.6.1 policy (CTO): an explicit gender matches only that gender. Unisex is not
        # silently confirmed for "pánské" or "dámské"; a negation still excludes only its value.
        gender = _fact(product, "gender")
        if gender is None:
            return UNKNOWN, None
        return _verdict(gender == value, negated), "gender"
    if kind == "gender_choice":
        # 0.6.5 policy (CTO): an explicit "pánské nebo dámské" is the union of exactly those
        # groups. Unisex or unknown is never silently added; there is no negated form.
        gender = _fact(product, "gender")
        if gender is None:
            return UNKNOWN, None
        return _verdict(gender in value, False), "gender"
    if kind == "season":
        season = _fact(product, "season")
        return (UNKNOWN, None) if season is None else (_verdict(season == value, negated), "season")
    if kind == "warmth":  # A described cold problem: insulation or heating.
        flags = (_fact(product, "insulated"), _fact(product, "heated"))
        if True in flags:
            return OK, "insulated" if flags[0] else "heated"
        return (NO, "insulated") if flags == (False, False) else (UNKNOWN, None)
    if kind == "water":
        protection = _fact(product, "water_protection")
        if protection is None:
            return UNKNOWN, None
        if protection == "none" or (value == "waterproof" and protection != "waterproof"):
            return NO, "water_protection"
        # A waterproof claim must cover the whole product, not only a membrane part.
        if _fact(product, "water_protection_scope") != "whole_product":
            return UNKNOWN, None
        return OK, "water_protection"
    if kind == "pinlock":
        included, ready = _fact(product, "pinlock_included"), _fact(product, "pinlock_ready")
        if not value:
            if included is True:
                return NO, "pinlock_included"
            return (UNKNOWN, None) if ready is None else (_verdict(ready, True), "pinlock_ready")
        # "With Pinlock" is confirmed only by inclusion; readiness alone does not prove it.
        if included is True:
            return OK, "pinlock_included"
        return (NO, "pinlock_ready") if ready is False else (UNKNOWN, None)
    if kind == "breathable":
        actual = _fact(product, "breathable")
        if actual is not None:
            return _verdict(actual is value), "breathable"
        # Mesh panels show breathability; their absence does not disprove it.
        fabric = product["category"] != "intercom" and _fact(product, "mesh") is True
        return (_verdict(value), "mesh") if fabric else (UNKNOWN, None)
    if kind in ("insulated", "heated", "pinlock_ready", "pinlock_included", "sun_visor",
                "glasses_ready", "bluetooth", "mesh", "mesh_network"):
        # A fabric flag says nothing about an intercom, and the other way round.
        if kind == "mesh" and product["category"] == "intercom":
            return UNKNOWN, None
        actual = _fact(product, kind)
        return (UNKNOWN, None) if actual is None else (_verdict(actual is value), kind)
    if kind in ("certification", "certification_min"):
        return check_certification(_fact(product, "certification"), value, kind == "certification_min")
    if kind == "riders_min":  # How many riders one intercom unit can connect.
        riders = _fact(product, "riders_max")
        if type(riders) is not int or product["category"] != "intercom":
            return UNKNOWN, None
        return _verdict(riders >= value), "riders_max"
    if kind == "anti_fog":
        # Verified only when the catalogue says a Pinlock is in the box; readiness means it is sold separately.
        included = _fact(product, "pinlock_included")
        return (OK, "pinlock_included") if included is True else (UNKNOWN, None)
    if kind == "fitment":
        return check_fitment(product.get("fitment") or [], value)
    # Fitment needs an exact make, model, variant and year, which a free-text
    # query cannot give yet. Unread words cannot be verified at all.
    return UNKNOWN, None


def check_fitment(rows, wanted):
    """Exact make, model and year, and the position when the row names one."""
    make, model, year, position = wanted
    if not model or year is None or not rows:
        return UNKNOWN, None
    key = queryplan.compact(model)
    same = [r for r in rows if textnorm.norm(r["make"]) == textnorm.norm(make) and queryplan.compact(r["model"]) == key
            and r["year_from"] <= year <= r["year_to"]]
    unknown = False
    for row in same:
        if row["variant"] not in ("*", ""):
            unknown = True  # A variant the query does not name.
        elif row["position"] and position != row["position"]:
            unknown |= position is None
        else:
            return OK, "fitment"
    return (UNKNOWN, None) if unknown else (NO, "fitment")


def check_variant(variant, r):
    if variant is None:
        return UNKNOWN
    if r.kind in ("price_max", "price_min"):
        price, (limit, strict) = variant["price_czk"], r.value
        if price is None:
            return UNKNOWN
        if r.kind == "price_max":
            return _verdict(price < limit if strict else price <= limit)
        return _verdict(price > limit if strict else price >= limit)
    if r.kind == "size":
        if variant["size"] is None:
            return UNKNOWN
        return _verdict(variant["size"].upper() in r.value)
    stock = variant["stock_qty"]
    if stock is None:
        availability = variant.get("availability")
        return UNKNOWN if availability is None else _verdict(availability == "in_stock")
    return _verdict(stock > 0)


def name_words(product):
    return re.findall(r"[a-z0-9]+", textnorm.norm(" ".join((product["name"], product["brand"], product["model"],
                                                    product.get("name_alt") or ""))))


def verify(product, plan):
    """(overall status, checks, variant) for one product."""
    checks = []

    def record(label, status, source=None):
        checks.append({"requirement": label, "status": status, "source": source})
        return status == NO

    if plan.categories:
        known = product["category"] != "unknown"
        status = UNKNOWN if not known else _verdict(product["category"] in plan.categories)
        if record("category:" + ",".join(plan.categories), status, "category" if known else None):
            return NO, checks, None
    for category in plan.excluded_categories:
        status = UNKNOWN if product["category"] == "unknown" else _verdict(product["category"] == category, True)
        if record("not_category:" + category, status, None if status == UNKNOWN else "category"):
            return NO, checks, None
    if plan.identifiers:
        own = {queryplan.compact(product[k]) for k in ("sku", "ean", "model", "id", "mpn") if product.get(k)}
        own |= {queryplan.compact(v[k]) for v in product["variants"] for k in ("sku", "ean", "mpn") if v.get(k)}
        for identifier in plan.identifiers:
            if record("identifier:" + identifier, _verdict(identifier in own), "sku"):
                return NO, checks, None
    if plan.terms:
        words = product.get("_words")
        if words is None:  # Indexes build this once; a bare product dict computes it here.
            words = name_words(product)
        for term in plan.terms:
            hit = term in words or (len(term) >= 4 and term.isalpha() and any(w.startswith(term) for w in words))
            if record("name:" + term, _verdict(hit), "name"):
                return NO, checks, None
    variant_requirements = []
    for r in plan.requirements:
        if r.kind in VARIANT_KINDS:
            variant_requirements.append(r)
            continue
        status, source = check_product(product, r)
        if record(r.label(), status, source):
            return NO, checks, None

    # A requested variant SKU restricts the choice to that variant.
    variants = product["variants"]
    named = [v for v in variants if any(v.get(k) and queryplan.compact(v[k]) in plan.identifiers
                                        for k in ("sku", "ean", "mpn"))] if plan.identifiers else []
    best = None
    for variant in named or variants or [None]:
        statuses = [check_variant(variant, r) for r in variant_requirements]
        if NO in statuses:
            continue
        price = None if variant is None else variant["price_czk"]
        price_order = 0 if price is None else -price if plan.sort == "price_desc" else price
        key = (statuses.count(UNKNOWN), price is None, price_order)
        if best is None or key < best[0]:
            best = key, variant, statuses
    if best is None:
        for r in variant_requirements:
            results = {check_variant(v, r) for v in variants}
            record(r.label(), NO if results <= {NO} else UNKNOWN)
        # Each requirement may hold somewhere, but never on the same variant.
        record("same_variant", NO)
        return NO, checks, None
    _key, variant, statuses = best
    for r, status in zip(variant_requirements, statuses):
        record(r.label(), status, None if status == UNKNOWN else "variant")
    overall = UNKNOWN if any(c["status"] == UNKNOWN for c in checks) else OK
    return overall, checks, variant


SIZE_ORDER = ("XS", "S", "M", "L", "XL", "2XL", "3XL")


def _size_order(size):
    if size in SIZE_ORDER:
        return 0, SIZE_ORDER.index(size), ""
    return 1, int(size) if size.isdigit() else 0, size


def _facets(confirmed):
    """Filter values that exist among the confirmed matches; unknown values are not offered."""
    colors, brands, sizes, low, high, stocked = set(), {}, set(), None, None, False
    for entry in confirmed:
        product = entry[0]
        own = product.get("_facet")
        if own is None:  # Computed once per product; the index is read-only.
            own = product["_facet"] = _product_facet(product)
        color, brand, own_sizes, own_low, own_high, own_stock = own
        colors.add(color)
        if brand:
            brands[brand[0]] = brand[1]
        sizes.update(own_sizes)
        if own_low is not None:
            low = own_low if low is None else min(low, own_low)
            high = own_high if high is None else max(high, own_high)
        stocked |= own_stock
    return {"colors": sorted(colors - {None}), "brands": [{"value": k, "label": brands[k]} for k in sorted(brands)],
            "sizes": sorted(sizes, key=_size_order), "price_min": low, "price_max": high, "in_stock": stocked}


def _product_facet(product):
    prices = [v["price_czk"] for v in product["variants"] if v["price_czk"] is not None]
    return (_color(_fact(product, "color") or ""),
            (_brand_key(product["brand"]), product["brand"]) if product["brand"] else None,
            frozenset(v["size"].upper() for v in product["variants"] if v["size"]),
            min(prices, default=None), max(prices, default=None),
            any((v["stock_qty"] or 0) > 0 or v.get("availability") == "in_stock" for v in product["variants"]))


# What each product-level check reads ("@brand": normalized brand, "@intercom": category
# is intercom, else a fact through _fact). Kinds not listed are decided product by product.
_FLAG = ("insulated", "heated", "pinlock_ready", "pinlock_included", "sun_visor", "glasses_ready",
         "bluetooth", "mesh_network")
CHECK_INPUTS = {
    "brand": ("@brand",), "color": ("color",),
    "material": ("materials", "material_coverage_complete", "genuine_leather"),
    "shell_material": ("shell_material",), "gender": ("gender",), "gender_choice": ("gender",), "season": ("season",),
    "warmth": ("insulated", "heated"), "water": ("water_protection", "water_protection_scope"),
    "pinlock": ("pinlock_included", "pinlock_ready"), "breathable": ("breathable", "mesh", "@intercom"),
    "mesh": ("mesh", "@intercom"), "certification": ("certification",), "certification_min": ("certification",),
    "riders_min": ("riders_max", "@intercom"), "anti_fog": ("pinlock_included",),
} | {kind: (kind,) for kind in _FLAG}


def _check_input(product, name):
    if name == "@brand":
        return textnorm.norm(product["brand"])
    if name == "@intercom":
        return product["category"] == "intercom"
    return _fact(product, name)


def _hashable(value):
    """Equal only when type and value are equal, so a group never mixes 1, 1.0 and True."""
    if isinstance(value, (list, tuple)):
        return type(value).__name__, tuple(_hashable(v) for v in value)
    if isinstance(value, dict):
        return "dict", tuple(sorted((k, _hashable(v)) for k, v in value.items()))
    return type(value).__name__, value


_STATUS_CODE = {OK: 0, UNKNOWN: 1, NO: 2}
_FIRST, _SECOND = operator.itemgetter(0), operator.itemgetter(1)
_FACET_BRAND, _FACET_SIZES, _FACET_LOW, _FACET_HIGH, _FACET_STOCK = (operator.itemgetter(k) for k in (1, 2, 3, 4, 5))
_IN_STOCK = queryplan.Requirement("in_stock", True, "")
_VARIANT_CODES = {"price_max": 0, "price_min": 1, "size": 2, "in_stock": 3}


def _compile_variant(r):
    """(code, a, b) of a variant requirement for the inlined check_variant()."""
    code = _VARIANT_CODES[r.kind]
    if code <= 1:
        return code, r.value[0], r.value[1]
    return code, r.value if code == 2 else None, None


def _variant_status(row, code, a, b):
    """check_variant() on a precomputed row: 0 holds, 1 unknown, 2 violated."""
    _variant, price, size, stock = row
    if code == 3:
        return stock
    if code == 2:
        return 1 if size is None else 0 if size in a else 2
    if price is None:
        return 1
    if code == 0:
        return 0 if (price < a if b else price <= a) else 2
    return 0 if (price > a if b else price >= a) else 2


class _Disagreement(Exception):
    """The indexed screening and verify() differ for a shown product; the reference answers instead."""


class Index:
    """In-memory snapshot of one dataset. Rebuild after a new import."""

    def __init__(self, dataset, products):
        self.dataset = dataset
        self.products = sorted(products, key=lambda p: p["id"])
        self.by_category, self.by_word, self.by_identifier = {}, {}, {}
        brands, vehicles = set(), set()
        for i, p in enumerate(self.products):
            for row in p.get("fitment") or ():
                vehicles.add((row["make"], queryplan.compact(row["model"]), row["model"], textnorm.norm(row["make"])))
            self.by_category.setdefault(p["category"], []).append(i)
            brand = textnorm.norm(p["brand"])
            if brand:
                brands.add(brand)
            p["_words"] = name_words(p)
            for word in set(p["_words"]):
                self.by_word.setdefault(word, set()).add(i)
            codes = [p["sku"], p["ean"], p["model"], p["id"], p.get("mpn")] + [
                v.get(k) for v in p["variants"] for k in ("sku", "ean", "mpn")]
            for code in {queryplan.compact(c) for c in codes if c}:
                if any(c.isdigit() for c in code):
                    self.by_identifier.setdefault(code, set()).add(i)
        self.words = sorted(self.by_word)
        # Descriptions rank and retrieve; they never enter the vocabulary or verification.
        self.lexical = ranking.BM25(self.products)
        self.vocabulary = queryplan.Vocabulary(
            frozenset(brands), frozenset(self.by_word), frozenset(self.by_identifier), tuple(sorted(vehicles)))
        self._build_engine()

    # --- indexed engine (0.6.1) ----------------------------------------------------
    # search() screens candidates with precomputed sets and groups, and runs the strict
    # verify() only for the products it shows. Every decision equals verify(); a shown
    # product whose verify() disagrees makes the whole query fall back to search_reference().

    def _build_engine(self):
        n = len(self.products)
        self.all_ids = frozenset(range(n))
        self.category_ids = {c: frozenset(ids) for c, ids in self.by_category.items()}
        self.unknown_category = self.category_ids.get("unknown", frozenset())
        # Every compact code of a product and its variants, digits or not (verify() compares all).
        self.by_code = {}
        for i, p in enumerate(self.products):
            codes = [p.get(k) for k in ("sku", "ean", "model", "id", "mpn")] + [
                v.get(k) for v in p["variants"] for k in ("sku", "ean", "mpn")]
            for code in {queryplan.compact(c) for c in codes if c}:
                self.by_code.setdefault(code, set()).add(i)
        # Products with equal inputs of one check get one verdict: group id per product
        # and one representative per group.
        self.groups = {}
        for inputs in set(CHECK_INPUTS.values()):
            ids, keys, reps = [], {}, []
            try:
                for p in self.products:
                    key = tuple(_hashable(_check_input(p, name)) for name in inputs)
                    group = keys.get(key)
                    if group is None:
                        group = keys[key] = len(reps)
                        reps.append(p)
                    ids.append(group)
            except (TypeError, AttributeError, KeyError):
                continue  # An unusual value: such checks run product by product, like verify().
            self.groups[inputs] = (ids, reps)
        # Fitment rows by exact make and model key; a product without rows is always unknown.
        self.fitment_ids, self.fitted_any = {}, set()
        for i, p in enumerate(self.products):
            for row in p.get("fitment") or ():
                self.fitted_any.add(i)
                key = (textnorm.norm(row["make"]), queryplan.compact(row["model"]))
                self.fitment_ids.setdefault(key, set()).add(i)
        # Variant values in the form the variant stage compares: (variant, price, SIZE, stock status).
        self.variant_rows = [tuple((v, v["price_czk"], None if v["size"] is None else v["size"].upper(),
                                    _STATUS_CODE[check_variant(v, _IN_STOCK)]) for v in p["variants"])
                             or ((None, None, None, 1),) for p in self.products]
        # The variant verify() picks when there are no variant requirements and no named variant.
        self.default_variant = {"price_desc": [], "other": []}
        for p in self.products:
            for sort, chosen in self.default_variant.items():
                best = None
                for variant in p["variants"] or [None]:
                    price = None if variant is None else variant["price_czk"]
                    order = 0 if price is None else -price if sort == "price_desc" else price
                    key = (price is None, order)
                    if best is None or key < best[0]:
                        best = key, variant
                chosen.append(best[1])
        # Facet values per product, the same tuples _facets() caches on each product.
        self.facet_rows = []
        for p in self.products:
            if p.get("_facet") is None:
                p["_facet"] = _product_facet(p)
            self.facet_rows.append(p["_facet"])
        # Product-level codes that make an identifier match "exact" in relevance order.
        self.exact_codes = [frozenset(queryplan.compact(p[k]) for k in ("sku", "ean", "model", "id") if p[k])
                            for p in self.products]
        self.part_ids = frozenset().union(*(self.category_ids.get(c, ()) for c in knowledge.PART_CATEGORIES))
        self.pids = [p["id"] for p in self.products]
        self.engine_stats = {"searches": 0, "fallbacks": 0}
        self._stats_lock = threading.Lock()

    def _candidate_ids(self, plan, word_ids):
        """Exactly the set candidates() returns, without copying the large sets."""
        sets = [self.by_identifier.get(code, set()) for code in plan.identifiers]
        sets += [word_ids(term) for term in plan.terms]
        if plan.categories:
            cats = [self.category_ids.get(c, frozenset()) for c in plan.categories + ("unknown",)]
            sets.append(cats[0].union(*cats[1:]))
        if not sets:
            return set(self.all_ids)
        sets.sort(key=len)
        return set(sets[0]).intersection(*sets[1:])

    def _product_stage(self, r, alive):
        """(violated ids, unknown ids, satisfied ids or None) of one product requirement among alive."""
        if r.kind == "fitment":
            make, model, year, _position = r.value
            if not model or year is None:
                return set(), set(alive), set()
            unknown = alive - self.fitted_any
            rows = alive & self.fitment_ids.get((textnorm.norm(make), queryplan.compact(model)), set())
            no = alive - unknown - rows
            ok = set()
            for i in rows:
                status = check_fitment(self.products[i]["fitment"], r.value)[0]
                (ok if status == OK else unknown if status == UNKNOWN else no).add(i)
            return no, unknown, ok
        grouped = self.groups.get(CHECK_INPUTS.get(r.kind))
        if grouped is None:  # Not grouped: decide product by product.
            no, unknown = set(), set()
            for i in alive:
                status = check_product(self.products[i], r)[0]
                if status != OK:
                    (no if status == NO else unknown).add(i)
            return no, unknown, None
        ids, reps = grouped
        verdicts = [check_product(rep, r)[0] for rep in reps]
        no = {i for i in alive if verdicts[ids[i]] == NO} if NO in verdicts else set()
        unknown = {i for i in alive if verdicts[ids[i]] == UNKNOWN} if UNKNOWN in verdicts else set()
        return no, unknown, None

    def _screen(self, plan, candidates, word_ids):
        """verify() for every candidate, by sets.

        Returns (violated count, first violations, survivors, unknown counts, variants, fitted).
        first violations: (product index, order within the product, label, count) of every check
        that verify() would record as violated, so excluded_by keeps its counts and key order.
        survivors: indexes of products that are not violated, ascending (= product id order).
        unknown counts: {index: number of unknown checks}, only for products with any.
        variants: index -> the variant verify() picks (a list or a dict).
        """
        alive = set(candidates)
        events, unknown_counts, fitted = [], {}, set()

        def stage(label, no, unknown):
            nonlocal alive
            if no:
                events.append((min(no), 0, label, len(no)))
                alive -= no
            for i in unknown:
                unknown_counts[i] = unknown_counts.get(i, 0) + 1

        if plan.categories:
            inside = self.unknown_category.union(*(self.category_ids.get(c, ()) for c in plan.categories))
            stage("category:" + ",".join(plan.categories), alive - inside, alive & self.unknown_category)
        for category in plan.excluded_categories:
            # verify() reads an unknown category as unknown before comparing it.
            stage("not_category:" + category,
                  alive & (self.category_ids.get(category, frozenset()) - self.unknown_category),
                  alive & self.unknown_category)
        if plan.identifiers:
            for identifier in plan.identifiers:
                stage("identifier:" + identifier, alive - self.by_code.get(identifier, set()), ())
        for term in plan.terms:
            stage("name:" + term, alive - word_ids(term), ())
        variant_requirements = []
        for r in plan.requirements:
            if r.kind in VARIANT_KINDS:
                variant_requirements.append(r)
                continue
            no, unknown, ok = self._product_stage(r, alive)
            stage(r.label(), no, unknown)
            if r.kind == "fitment" and not r.negated:
                fitted |= ok
        failed = len(candidates) - len(alive)
        default = self.default_variant["price_desc" if plan.sort == "price_desc" else "other"]
        ordered = sorted(alive)
        if not variant_requirements and not plan.identifiers:
            return failed, events, ordered, unknown_counts, default, fitted
        compiled = [_compile_variant(r) for r in variant_requirements]
        labels = [r.label() for r in variant_requirements]
        descending = plan.sort == "price_desc"
        survivors, chosen = [], {}
        for i in ordered:
            rows = self.variant_rows[i]
            if plan.identifiers:
                named = [row for row in rows if row[0] is not None and any(
                    row[0].get(k) and queryplan.compact(row[0][k]) in plan.identifiers for k in ("sku", "ean", "mpn"))]
                if not compiled and not named:
                    survivors.append(i)
                    chosen[i] = default[i]
                    continue
                rows = named or rows
            best = best_key = None
            for row in rows:
                variant, price, size, stock = row
                unknown = 0
                for code, a, b in compiled:  # check_variant(), inlined: 0 holds, 1 unknown, 2 violated.
                    if code == 3:
                        status = stock
                    elif code == 2:
                        status = 1 if size is None else 0 if size in a else 2
                    elif price is None:
                        status = 1
                    elif code == 0:
                        status = 0 if (price < a if b else price <= a) else 2
                    else:
                        status = 0 if (price > a if b else price >= a) else 2
                    if status == 2:
                        break
                    unknown += status
                else:
                    key = (unknown, price is None, 0 if price is None else -price if descending else price)
                    if best_key is None or key < best_key:
                        best_key, best = key, variant
            if best_key is None:
                failed += 1
                order = 0
                for (code, a, b), label in zip(compiled, labels):
                    # verify() names a requirement when no variant of the product can meet it.
                    # With one requirement and every variant tried, that is already known; a named
                    # variant is only part of them.
                    if (len(compiled) == 1 and rows is self.variant_rows[i]) or all(_variant_status(row, code, a, b) == 2
                                                 for row in self.variant_rows[i] if row[0] is not None):
                        events.append((i, order, label, 1))
                        order += 1
                events.append((i, order, "same_variant", 1))
                continue
            survivors.append(i)
            chosen[i] = best
            if best_key[0]:
                unknown_counts[i] = unknown_counts.get(i, 0) + best_key[0]
        return failed, events, survivors, unknown_counts, chosen, fitted

    def _relevance(self, ids, scores, ranked):
        """-round(score, 6) of each index, as search_reference() orders; a missing score is 0."""
        pids = self.pids
        if ranked is not None:
            get = ranked.get
            return [get(pids[i], 0.0) for i in ids]
        get = scores.get
        return [-round(get(pids[i], 0.0), 6) for i in ids]

    def _top(self, ids, n, plan, scores, ranked, variants):
        """The n first confirmed indexes in the order of search_reference(). Every confirmed
        product has no unknown check; the index breaks ties exactly like the product id."""
        if not ids or n <= 0:
            return []
        if plan.sort == "relevance":
            values = self._relevance(ids, scores, ranked)
            if plan.identifiers:
                exact, identifiers = self.exact_codes, plan.identifiers
                keys = [(exact[i].isdisjoint(identifiers), v, i) for i, v in zip(ids, values)]
            else:
                keys = list(zip(values, ids))
        else:
            descending = plan.sort == "price_desc"
            keys = []
            for i in ids:
                variant = variants[i]
                price = None if variant is None else variant["price_czk"]
                keys.append((price is None, 0 if price is None else -price if descending else price, i))
        return [k[-1] for k in heapq.nsmallest(n, keys)]

    def _top_unconfirmed(self, entries, n, plan, scores, ranked):
        """The n first unconfirmed entries: fewest unknown checks first, then as _top()."""
        if not entries or n <= 0:
            return []
        ids = [e[1] for e in entries]
        if plan.sort == "relevance":
            values = self._relevance(ids, scores, ranked)
            exact, identifiers = self.exact_codes, plan.identifiers
            keys = [(e[0], exact[e[1]].isdisjoint(identifiers) if identifiers else True, v, e[1], n_)
                    for n_, (e, v) in enumerate(zip(entries, values))]
        else:
            descending = plan.sort == "price_desc"
            keys = []
            for n_, e in enumerate(entries):
                price = None if e[2] is None else e[2]["price_czk"]
                keys.append((e[0], price is None, 0 if price is None else -price if descending else price, e[1], n_))
        return [entries[k[-1]] for k in heapq.nsmallest(n, keys)]

    def _facets(self, ids):
        """_facets() of the products with these indexes, from the precomputed facet rows."""
        rows = list(map(self.facet_rows.__getitem__, ids))
        lows = [x for x in map(_FACET_LOW, rows) if x is not None]
        highs = [x for x in map(_FACET_HIGH, rows) if x is not None]
        brands = dict(filter(None, map(_FACET_BRAND, rows)))  # The last label of a brand wins, as before.
        return {"colors": sorted(set(map(_FIRST, rows)) - {None}),
                "brands": [{"value": k, "label": brands[k]} for k in sorted(brands)],
                "sizes": sorted(set().union(*map(_FACET_SIZES, rows)), key=_size_order),
                "price_min": min(lows) if lows else None, "price_max": max(highs) if highs else None,
                "in_stock": any(map(_FACET_STOCK, rows))}

    def search(self, query, limit=24, plan=None, scores=None, facets=False, extra=(), offset=0, sort=""):
        """Same answer as search_reference(), from indexed screening; verify() explains the shown page.

        plan and scores let the adaptive service pass its own reading and ordering. extra:
        further requirements (UI filters) checked only on products that already meet the plan;
        facets describe the plan without them, so a filter can always be switched to another value."""
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit musí být 1–50.")
        if type(offset) is not int or not 0 <= offset <= 2000:
            raise ValueError("offset musí být 0–2000.")
        plan = plan or queryplan.parse(query, self.vocabulary)
        with self._stats_lock:
            self.engine_stats["searches"] += 1
        try:
            return self._search(query, limit, plan, scores, facets, extra, offset, sort)
        except _Disagreement:
            with self._stats_lock:
                self.engine_stats["fallbacks"] += 1
            return self.search_reference(query, limit, plan, scores, facets, extra, offset, sort)

    def _search(self, query, limit, plan, scores, facets, extra, offset, sort):
        words = {}

        def word_ids(term):
            if term not in words:
                words[term] = self._word_ids(term)
            return words[term]

        # Confirmed: product indexes, all verified with `plan` (the final one). Unconfirmed:
        # (unknown count, index, variant, plan verify() must find unknown with).
        confirmed, unconfirmed, excluded_by, variants = [], [], {}, ()
        excluded = hidden_parts = 0
        part_query = bool(plan.categories) and set(plan.categories) <= knowledge.PART_CATEGORIES
        if plan.anchored():
            excluded, events, survivors, counts, variants, fitted = self._screen(
                plan, self._candidate_ids(plan, word_ids), word_ids)
            for _i, _order, label, count in sorted(events):
                excluded_by[label] = excluded_by.get(label, 0) + count
            if (plan.vehicle or not plan.identifiers) and not self.part_ids.isdisjoint(survivors):
                # A part is offered only by its exact code or by a verified fitment row.
                hidden = {i for i in self.part_ids.intersection(survivors) if i not in fitted}
                hidden_parts = len(hidden)
                survivors = [i for i in survivors if i not in hidden]
            confirmed = list(itertools.filterfalse(counts.__contains__, survivors))
            unconfirmed = [(counts[i], i, variants[i], plan) for i in survivors if i in counts]
        base = confirmed
        if extra or sort:
            plan = replace(plan, requirements=plan.requirements + tuple(extra), sort=sort or plan.sort)
            _failed, _events, survivors, counts, variants, _fitted = self._screen(plan, confirmed, word_ids)
            confirmed = list(itertools.filterfalse(counts.__contains__, survivors))
            unconfirmed += [(counts[i], i, variants[i], plan) for i in survivors if i in counts]

        ranked = None
        if scores is None:
            tokens = ranking.query_tokens(plan)
            if len(tokens) == 1:
                # One word: its shares are the scores (0.0 + share == share), read only.
                scores, ranked = self.lexical.contributions(tokens[0]), self.lexical.ranked(tokens[0])
            else:
                # Ids outside the entries may be scored too; only entries are ever read.
                pids = self.pids
                entries = len(confirmed) + len(unconfirmed)
                scores = self.lexical.scores(tokens, None if entries > 2000 else
                                             {pids[i] for i in confirmed} | {pids[e[1]] for e in unconfirmed})

        def score(product):
            return round(scores.get(product["id"], 0.0), 6)

        def item(entry):
            unknown, i, variant, used = entry
            product = self.products[i]
            # The strict verifier is authoritative for everything shown.
            status, checks, checked = verify(product, used)
            expected = UNKNOWN if unknown else OK
            if (status != expected or checked is not variant
                    or sum(c["status"] == UNKNOWN for c in checks) != unknown):
                raise _Disagreement(product["id"])
            return {"score": score(product), "id": product["id"], "sku": product["sku"], "name": product["name"],
                    "brand": product["brand"], "category": product["category"],
                    "url": product["url"], "source_type": product["source_type"],
                    "source_ref": product["source_ref"], "variant": variant, "checks": checks}

        # Only the shown page needs an order. Keys end with the unique product id, so
        # nsmallest over (key, position) equals sorted(..., key=order)[:n].
        page = [(0, i, variants[i], plan) for i in self._top(confirmed, offset + limit, plan, scores, ranked, variants)]
        shown_unconfirmed = self._top_unconfirmed(unconfirmed, limit, plan, scores, ranked)
        notices = []
        if confirmed and any(r.kind == "fitment" and not r.negated for r in plan.requirements):
            # Every check of a confirmed product holds, its fitment row included.
            make, model, year, _position = plan.fit
            notices.append(f"Kompatibilita ověřena podle tabulky v katalogu: {make} {model}, rok {year}.")
            if self.dataset == knowledge.SYNTHETIC:
                notices.append("Tabulka kompatibility je smyšlená (demo); o skutečných dílech nic neříká.")
        elif plan.vehicle or part_query:
            notices.append("Kompatibilitu s vozidlem neumíme potvrdit; chybí ověřené vazby na přesnou variantu a rok.")
        elif not (self.part_ids.isdisjoint(confirmed) and self.part_ids.isdisjoint(map(_SECOND, unconfirmed))):
            notices.append("Shoda identifikuje díl, neověřuje jeho kompatibilitu s vozidlem.")
        if self.dataset == knowledge.SYNTHETIC:
            notices.append("Smyšlená testovací data, nikoli nabídka obchodu.")
        if any(r.kind in ("negation", "relation") for r in plan.requirements):
            message = "Zápor nebo vztah mezi výrobky neumíme spolehlivě použít. Napište dotaz prosím jinak."
        elif not plan.anchored():
            message = "Dotazu nerozumíme natolik, abychom něco nabídli. Upřesněte typ produktu."
        elif confirmed:
            message = f"Ověřené shody: {len(confirmed)}."
        elif unconfirmed:
            message = "Žádná ověřená shoda. Níže jsou položky, u kterých některý požadavek nelze ověřit."
        else:
            message = "Žádná ověřená shoda. Podmínky jsme neuvolnili."
        described = {"facets": self._facets(base) if base else None} if facets else {}
        return described | {"schema_version": queryplan.SCHEMA_VERSION, "dataset": self.dataset,
                "plan": plan.to_dict(), "message": message, "notices": notices,
                "results": [item(e) for e in page[offset:offset + limit]], "offset": offset,
                "unconfirmed": [item(e) for e in shown_unconfirmed],
                "totals": {"confirmed": len(confirmed), "unconfirmed": len(unconfirmed),
                           "excluded_candidates": excluded, "hidden_parts": hidden_parts},
                "excluded_by": excluded_by}

    @classmethod
    def open(cls, path):
        return cls(*knowledge.load(path))

    def variant_count(self):
        return sum(len(p["variants"]) for p in self.products)

    def _word_ids(self, term):
        ids = set(self.by_word.get(term, ()))
        if len(term) >= 4 and term.isalpha():
            for word in self.words[bisect.bisect_left(self.words, term):]:
                if not word.startswith(term):
                    break
                ids |= self.by_word[word]
        return ids

    def candidates(self, plan):
        """A superset of possible matches; verify() makes every decision."""
        sets = [self.by_identifier.get(code, set()) for code in plan.identifiers]
        sets += [self._word_ids(term) for term in plan.terms]
        if plan.categories:
            sets.append({i for c in plan.categories + ("unknown",) for i in self.by_category.get(c, ())})
        if not sets:
            return range(len(self.products))
        return sorted(set.intersection(*(set(s) for s in sets)))

    def search_reference(self, query, limit=24, plan=None, scores=None, facets=False, extra=(), offset=0, sort=""):
        """The 0.6.0 full scan, kept unchanged as the reference for differential tests and as
        the fallback of search(). plan and scores let the adaptive service pass its own reading and ordering;
        every product is still verified here. extra: further requirements (UI filters)
        checked only on products that already meet the plan; facets describe the plan
        without them, so a filter can always be switched to another value."""
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit musí být 1–50.")
        if type(offset) is not int or not 0 <= offset <= 2000:
            raise ValueError("offset musí být 0–2000.")
        plan = plan or queryplan.parse(query, self.vocabulary)
        confirmed, unconfirmed, excluded_by = [], [], {}
        excluded = hidden_parts = 0
        part_query = bool(plan.categories) and set(plan.categories) <= knowledge.PART_CATEGORIES
        for i in (self.candidates(plan) if plan.anchored() else ()):
            product = self.products[i]
            status, checks, variant = verify(product, plan)
            if status == NO:
                excluded += 1
                for c in checks:
                    if c["status"] == NO:
                        excluded_by[c["requirement"]] = excluded_by.get(c["requirement"], 0) + 1
                continue
            # A part is offered only by its exact code or by a verified fitment row.
            fitted = any(c["requirement"].startswith("fitment:") and c["status"] == OK for c in checks)
            if product["category"] in knowledge.PART_CATEGORIES and not fitted and (
                    plan.vehicle or not plan.identifiers):
                hidden_parts += 1
                continue
            entry = (product, variant, checks)
            (confirmed if status == OK else unconfirmed).append(entry)
        base = confirmed
        if extra or sort:
            plan = replace(plan, requirements=plan.requirements + tuple(extra), sort=sort or plan.sort)
            narrowed, confirmed = confirmed, []
            for product, _variant, _checks in narrowed:
                status, checks, variant = verify(product, plan)
                if status == OK:
                    confirmed.append((product, variant, checks))
                elif status == UNKNOWN:
                    unconfirmed.append((product, variant, checks))

        if scores is None:
            scores = self.lexical.scores(ranking.query_tokens(plan),
                                         {e[0]["id"] for e in confirmed + unconfirmed})

        def score(product):
            return round(scores.get(product["id"], 0.0), 6)

        def order(entry):
            product, variant, checks = entry
            unknown = sum(c["status"] == UNKNOWN for c in checks)
            if plan.sort == "relevance":
                # Exact product-level identifier, then BM25, then id.
                exact = bool(plan.identifiers) and any(
                    queryplan.compact(product[k]) in plan.identifiers
                    for k in ("sku", "ean", "model", "id") if product[k])
                return unknown, not exact, -score(product), product["id"]
            price = None if variant is None else variant["price_czk"]
            ranked = 0 if price is None else -price if plan.sort == "price_desc" else price
            return unknown, price is None, ranked, product["id"]

        def item(entry):
            product, variant, checks = entry
            return {"score": score(product), "id": product["id"], "sku": product["sku"], "name": product["name"],
                    "brand": product["brand"], "category": product["category"],
                    "url": product["url"], "source_type": product["source_type"],
                    "source_ref": product["source_ref"], "variant": variant, "checks": checks}

        # Only the shown page needs an order; nsmallest equals sorted(...)[:n], ties included.
        page = heapq.nsmallest(offset + limit, confirmed, key=order)
        unconfirmed = heapq.nsmallest(limit, unconfirmed, key=order) + unconfirmed[limit:] \
            if len(unconfirmed) > limit else sorted(unconfirmed, key=order)
        notices = []
        fitted = [e for e in confirmed if any(c["requirement"].startswith("fitment:") and c["status"] == OK
                                              for c in e[2])]
        if fitted:
            make, model, year, _position = plan.fit
            notices.append(f"Kompatibilita ověřena podle tabulky v katalogu: {make} {model}, rok {year}.")
            if self.dataset == knowledge.SYNTHETIC:
                notices.append("Tabulka kompatibility je smyšlená (demo); o skutečných dílech nic neříká.")
        elif plan.vehicle or part_query:
            notices.append("Kompatibilitu s vozidlem neumíme potvrdit; chybí ověřené vazby na přesnou variantu a rok.")
        elif any(e[0]["category"] in knowledge.PART_CATEGORIES for e in confirmed + unconfirmed):
            notices.append("Shoda identifikuje díl, neověřuje jeho kompatibilitu s vozidlem.")
        if self.dataset == knowledge.SYNTHETIC:
            notices.append("Smyšlená testovací data, nikoli nabídka obchodu.")
        if any(r.kind in ("negation", "relation") for r in plan.requirements):
            message = "Zápor nebo vztah mezi výrobky neumíme spolehlivě použít. Napište dotaz prosím jinak."
        elif not plan.anchored():
            message = "Dotazu nerozumíme natolik, abychom něco nabídli. Upřesněte typ produktu."
        elif confirmed:
            message = f"Ověřené shody: {len(confirmed)}."
        elif unconfirmed:
            message = "Žádná ověřená shoda. Níže jsou položky, u kterých některý požadavek nelze ověřit."
        else:
            message = "Žádná ověřená shoda. Podmínky jsme neuvolnili."
        described = {"facets": _facets(base) if base else None} if facets else {}
        return described | {"schema_version": queryplan.SCHEMA_VERSION, "dataset": self.dataset,
                "plan": plan.to_dict(), "message": message, "notices": notices,
                "results": [item(e) for e in page[offset:offset + limit]], "offset": offset,
                "unconfirmed": [item(e) for e in unconfirmed[:limit]],
                "totals": {"confirmed": len(confirmed), "unconfirmed": len(unconfirmed),
                           "excluded_candidates": excluded, "hidden_parts": hidden_parts},
                "excluded_by": excluded_by}
