"""Lexical baseline plus strict product/variant constraint verification.

Every requirement is satisfied, unknown or violated. A violated product is never
shown; an unknown requirement keeps a product out of the confirmed matches.
Price, size and stock must hold together on one variant.
"""
import bisect
import re

import discovery as d
from . import knowledge, queryplan

OK, UNKNOWN, NO = "satisfied", "unknown", "violated"
VARIANT_KINDS = frozenset(("price_max", "price_min", "size", "in_stock"))
COLOR_WORDS = tuple((key, re.compile(pattern)) for key, pattern in queryplan.COLOR_PATTERNS)


def _fact(product, key):
    fact = product["facts"].get(key)
    return None if fact is None else fact[0]


def _color(value):
    text = d.norm(value)
    return next((key for key, pattern in COLOR_WORDS if pattern.fullmatch(text)), None)


def _verdict(holds, negated=False):
    return OK if holds != negated else NO


def check_product(product, r):
    """One product-level requirement: (status, attribute key used or None)."""
    kind, value, negated = r.kind, r.value, r.negated
    if kind == "brand":
        brand = d.norm(product["brand"])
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
        gender = _fact(product, "gender")
        if gender is None:
            return UNKNOWN, None
        wanted = (value,) if negated or value == "kids" else (value, "unisex")
        return _verdict(gender in wanted, negated), "gender"
    if kind == "season":
        season = _fact(product, "season")
        return (UNKNOWN, None) if season is None else (_verdict(season == value, negated), "season")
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
    if kind in ("insulated", "heated", "pinlock_ready", "sun_visor", "glasses_ready",
                "bluetooth", "mesh"):
        actual = _fact(product, kind)
        return (UNKNOWN, None) if actual is None else (_verdict(actual is value), kind)
    if kind == "certification":
        listed = _fact(product, "certification")
        if listed is None:
            return UNKNOWN, None
        wanted = queryplan.compact(value).removeprefix("ece")
        return _verdict(bool(wanted) and wanted in queryplan.compact(str(listed))), "certification"
    # Fitment needs an exact make, model, variant and year, which a free-text
    # query cannot give yet. Unread words cannot be verified at all.
    return UNKNOWN, None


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
    return UNKNOWN if stock is None else _verdict(stock > 0)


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
        own = {queryplan.compact(product[k]) for k in ("sku", "ean", "model", "id") if product[k]}
        own |= {queryplan.compact(v["sku"]) for v in product["variants"] if v["sku"]}
        for identifier in plan.identifiers:
            if record("identifier:" + identifier, _verdict(identifier in own), "sku"):
                return NO, checks, None
    if plan.terms:
        words = re.findall(r"[a-z0-9]+", d.norm(product["name"] + " " + product["brand"] + " " + product["model"]))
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
    named = [v for v in variants if v["sku"] and queryplan.compact(v["sku"]) in plan.identifiers]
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


class Index:
    """In-memory snapshot of one dataset. Rebuild after a new import."""

    def __init__(self, dataset, products):
        self.dataset = dataset
        self.products = sorted(products, key=lambda p: p["id"])
        self.by_category, self.by_word, self.by_identifier = {}, {}, {}
        brands = set()
        for i, p in enumerate(self.products):
            self.by_category.setdefault(p["category"], []).append(i)
            brand = d.norm(p["brand"])
            if brand:
                brands.add(brand)
            for word in set(re.findall(r"[a-z0-9]+", d.norm(p["name"] + " " + p["brand"] + " " + p["model"]))):
                self.by_word.setdefault(word, set()).add(i)
            codes = [p["sku"], p["ean"], p["model"], p["id"]] + [v["sku"] for v in p["variants"]]
            for code in {queryplan.compact(c) for c in codes if c}:
                if any(c.isdigit() for c in code):
                    self.by_identifier.setdefault(code, set()).add(i)
        self.words = sorted(self.by_word)
        self.vocabulary = queryplan.Vocabulary(
            frozenset(brands), frozenset(self.by_word), frozenset(self.by_identifier))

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

    def search(self, query, limit=24):
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit musí být 1–50.")
        plan = queryplan.parse(query, self.vocabulary)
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
            # Never offer a part by vehicle or bare category: fitment is unverified.
            if product["category"] in knowledge.PART_CATEGORIES and (
                    plan.vehicle or (part_query and not plan.identifiers)):
                hidden_parts += 1
                continue
            entry = (product, variant, checks)
            (confirmed if status == OK else unconfirmed).append(entry)

        def order(entry):
            product, variant, checks = entry
            price = None if variant is None else variant["price_czk"]
            unknown = sum(c["status"] == UNKNOWN for c in checks)
            ranked = 0 if price is None else -price if plan.sort == "price_desc" else price
            return unknown, price is None, ranked, product["id"]

        def item(entry):
            product, variant, checks = entry
            return {"id": product["id"], "sku": product["sku"], "name": product["name"],
                    "brand": product["brand"], "category": product["category"],
                    "url": product["url"], "source_type": product["source_type"],
                    "source_ref": product["source_ref"], "variant": variant, "checks": checks}

        confirmed.sort(key=order)
        unconfirmed.sort(key=order)
        notices = []
        if plan.vehicle or part_query:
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
        return {"schema_version": queryplan.SCHEMA_VERSION, "dataset": self.dataset,
                "plan": plan.to_dict(), "message": message, "notices": notices,
                "results": [item(e) for e in confirmed[:limit]],
                "unconfirmed": [item(e) for e in unconfirmed[:limit]],
                "totals": {"confirmed": len(confirmed), "unconfirmed": len(unconfirmed),
                           "excluded_candidates": excluded, "hidden_parts": hidden_parts},
                "excluded_by": excluded_by}
