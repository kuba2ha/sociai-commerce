"""Lexical baseline plus strict product/variant constraint verification.

Every requirement is satisfied, unknown or violated. A violated product is never
shown; an unknown requirement keeps a product out of the confirmed matches.
Price, size and stock must hold together on one variant.
"""
import bisect
import functools
import heapq
import re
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
        gender = _fact(product, "gender")
        if gender is None:
            return UNKNOWN, None
        wanted = (value,) if negated or value == "kids" else (value, "unisex")
        return _verdict(gender in wanted, negated), "gender"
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
        # Only a Pinlock in the box stops fogging; readiness means buying it separately.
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
    for product, _variant, _checks in confirmed:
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

    def search(self, query, limit=24, plan=None, scores=None, facets=False, extra=(), offset=0, sort=""):
        """plan and scores let the adaptive service pass its own reading and ordering;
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
