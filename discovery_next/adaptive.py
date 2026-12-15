"""Adaptive routing: cheapest safe reading first, local embeddings only when needed.

Confirmed results always come from a typed plan and the strict verifier. The
embedding model may order already verified products, propose a product type as a
question, or recognise a query outside the assortment. It never removes an unread
word, fills an attribute or substitutes an identifier.

A suggestion is never a rewritten query. The customer's follow-up sends the
original query again plus their explicit answer: the chosen product type, and
the exact conditions they agreed to drop. Everything else stays enforced.

respond() returns (public, internal). Only `public` is meant for a customer.
"""
import json
import math
import re
import threading
import time
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path

import discovery as d
import hybrid_lab
import requirement_guard
from . import VERSION, advisor, knowledge, labels, language, learning, needs, queryplan, recommend, semantic, textnorm
from . import search as search_module

SCHEMA = "adaptive-1"
CALIBRATION = Path(__file__).with_name("calibration.json")
CALIBRATION_KEYS = ("model", "model_digest", "doc_version", "corpus_digest")
BUDGET_SECONDS = 2.0
CACHE_SIZE = 256
MAX_PRODUCTS = 2000
HELMET_FAMILY = ("modular", "integral", "open")
# family -> (label in the question, words that ask the rules for it)
LABELS = {
    "helmet": ("helmu", "helma"), "modular": ("výklopnou helmu", "výklopná helma"),
    "integral": ("integrální helmu", "integrální helma"), "jacket": ("bundu", "bunda"),
    "pants": ("kalhoty", "kalhoty"), "gloves": ("rukavice", "rukavice"), "boots": ("boty", "boty"),
    "base_layer": ("funkční prádlo", "funkční prádlo"), "rainwear": ("pláštěnku", "pláštěnka"),
    "intercom": ("interkom", "interkom"), "luggage": ("brašnu nebo kufr", "brašna"),
    "brake_pads": ("brzdové destičky", "brzdové destičky"), "chain_kit": ("řetězovou sadu", "řetězová sada"),
    "oil_filter": ("olejový filtr", "olejový filtr"), "battery": ("baterii", "baterie"),
}
# Structured requirements already carry these requirement_guard labels.
GUARD_CARRIES = {"material": "materiál", "shell_material": "materiál", "gender": "určení", "gender_choice": "určení",
                 "color": "barva", "water": "ochrana proti vodě", "heated": "vlastnost",
                 "certification": "certifikace", "certification_min": "certifikace"}
# Conditions a customer may switch off by hand. Certification and vehicle are safety relevant.
REMOVABLE = frozenset((
    "price_max", "price_min", "size", "in_stock", "color", "brand", "material", "shell_material",
    "gender", "season", "water", "warmth", "insulated", "heated", "breathable", "pinlock",
    "pinlock_ready", "pinlock_included", "sun_visor", "glasses_ready", "bluetooth", "mesh", "mesh_network",
    "riders_min", "anti_fog", "usage", "gender_choice",
))
# 0.6.4: what each riding situation would need, said honestly because no catalogue fact states it.
USAGE = {"highway": ("na dálnici", "Vhodnost pro dálnici (hlučnost, aerodynamika, stabilita) katalog u výrobků neuvádí, "
                                   "proto ji nepotvrdíme ani neodhadneme z ceny či typu.")}
# Words that place a query in the motorcycle domain whatever the rest says (0.6.2).
DOMAIN = re.compile(r"\b(?:moto\w*|jezd\w*|jizd\w*|vyjizd\w*|spolujezd\w*)\b")
# Product types a rain or cold need can point to; asked when the query names none.
WEATHER_FAMILIES = ("jacket", "pants", "gloves", "boots", "rainwear")
RIDER_COUNTS = (2, 3, 4, 6)
# 0.6.5 advisor: verified groups for a weather need without a product type (title, short note).
ADVISOR_FAMILIES = {
    "rain": (("rainwear", "Pláštěnky a nepromoky", "přes výbavu, kterou už máte"),
             ("jacket", "Bundy", ""), ("pants", "Kalhoty", ""), ("gloves", "Rukavice", ""), ("boots", "Boty", "")),
    "cold": (("gloves", "Rukavice", ""), ("jacket", "Bundy", ""), ("pants", "Kalhoty", ""),
             ("base_layer", "Funkční prádlo", ""), ("boots", "Boty", "")),
}
PAGE_LIMIT = 2000
# Unread words that change the meaning of their neighbours are never dropped.
BINDING_WORDS = frozenset("""alespon aspon max min maximalne minimalne nejvyse nejmene pod nad od do jen pouze
misto namisto jine jiny jina jineho vyjma""".split()) | queryplan.UNRESOLVED_NEGATION
EXCLUSION = requirement_guard.PROPERTIES[0][1]
SORTS = ("relevance", "price_asc", "price_desc")
ATTRIBUTE_NAMES = {
    "certification": "certifikace", "certification_min": "certifikace", "fitment": "kompatibilita s vozidlem",
    "water": "ochrana proti vodě", "material": "materiál", "shell_material": "materiál skořepiny",
    "color": "barva", "gender": "určení", "season": "sezona", "size": "velikost", "price_max": "cena",
    "price_min": "cena", "in_stock": "dostupnost", "warmth": "zateplení", "breathable": "prodyšnost",
    "insulated": "zateplení", "heated": "vyhřívání", "brand": "značka", "category": "typ výrobku",
}


class Semantic:
    """Cosine similarity over one synthetic corpus, with a time budget and a small query cache."""

    def __init__(self, products, vectors, calibration, info=None, embed=None, budget=BUDGET_SECONDS):
        self.vectors = vectors
        self.family = {p["id"]: "helmet" if p["category"] in HELMET_FAMILY else p["category"] for p in products}
        self.calibration, self.info = calibration, info or {}
        self.budget, self._embed = budget, embed
        self._cache, self._lock = OrderedDict(), threading.Lock()
        self.stats = {"calls": 0, "cache_hits": 0, "failures": 0, "timeouts": 0}

    def embed(self, texts):
        if self._embed:
            return self._embed(texts)
        reply = hybrid_lab.request(hybrid_lab.OL, "/api/embed", {
            "model": hybrid_lab.MODEL, "input": texts, "keep_alive": "30m"}, timeout=self.budget)
        return reply["embeddings"]

    def similarities(self, query):
        """({product id: cosine}, {"cache_hit", "embedding_ms"}); raises semantic.Unavailable."""
        key = " ".join(query.lower().split())
        with self._lock:
            found = self._cache.get(key)
            if found is not None:
                self._cache.move_to_end(key)
                self.stats["cache_hits"] += 1
                return found, {"cache_hit": True, "embedding_ms": 0.0}
        started = time.perf_counter()
        try:
            vector = semantic.unit(self.embed([query])[0])
            scores = {pid: math.sumprod(vector, other) for pid, other in self.vectors.items()}
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            reason = getattr(error, "reason", error)
            self.stats["timeouts" if isinstance(reason, TimeoutError) else "failures"] += 1
            raise semantic.Unavailable("Lokální model neodpověděl.") from error
        elapsed = (time.perf_counter() - started) * 1000
        with self._lock:
            self.stats["calls"] += 1
            self._cache[key] = scores
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return scores, {"cache_hit": False, "embedding_ms": round(elapsed, 1)}

    def families(self, scores):
        """Product types ordered by the mean of their three closest products."""
        best = {}
        for pid, score in scores.items():
            best.setdefault(self.family[pid], []).append(score)
        means = {f: sum(sorted(v)[-3:]) / len(sorted(v)[-3:]) for f, v in best.items() if f in LABELS}
        return sorted(means.items(), key=lambda item: (-item[1], item[0]))


def load_calibration(stats, path=CALIBRATION):
    """Thresholds frozen for exactly this model and corpus, else Unavailable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if any(data[key] != stats[key] for key in CALIBRATION_KEYS):
            raise semantic.Unavailable("Kalibrace patří k jinému modelu nebo sortimentu; spusťte ji znovu.")
        return {"reject_below": float(data["reject_below"]), "single_margin": float(data["single_margin"])}
    except (OSError, KeyError, ValueError) as error:
        raise semantic.Unavailable("Kalibrace sémantiky chybí.") from error


def open_semantic(index, cache=semantic.CACHE, calibration=CALIBRATION, budget=BUDGET_SECONDS):
    """A warmed-up Semantic for a small synthetic index; raises semantic.Unavailable."""
    if index.dataset != knowledge.SYNTHETIC:
        raise semantic.Unavailable("Sémantika je povolena jen na syntetických datech.")
    if len(index.products) > MAX_PRODUCTS:
        raise semantic.Unavailable(f"Víc než {MAX_PRODUCTS} produktů se sémanticky neindexuje.")
    info = semantic.model_info()
    try:
        vectors, stats = semantic.document_vectors(index.products, info, cache)
        ranker = Semantic(index.products, vectors, load_calibration(stats, calibration), stats, budget=budget)
        hybrid_lab.embed(["zahřátí modelu"])  # Cold load happens at start, outside the query budget.
    except (OSError, ValueError) as error:
        raise semantic.Unavailable("Lokální model neodpověděl.") from error
    return ranker


def droppable(plan):
    """Unread words the customer may agree to ignore; empty when any of them binds another."""
    words = needs.unread_words(plan)
    safe = all(w.isalpha() and w not in BINDING_WORDS and not w.startswith("ne") and not EXCLUSION.fullmatch(w)
               for w in words)
    return words if safe else []


def as_typed(query, words):
    """Words to show the customer, spelled as they wrote them. A bare "si" says nothing."""
    spelled = {textnorm.norm(w): w for w in re.findall(r"\w+", query)}
    return [spelled.get(w, w) for w in words if w != "si"] or list(words)


def members(family):
    return knowledge.HELMETS if family == "helmet" else (family,)


# 0.6.3 customer intent: a described problem with an owned product is asked about first.
COMPLAINTS = {
    "fog": {"drop": "anti_fog", "answer": "chci novou helmu, ve které se plexi nemlží", "short": "chci novou, ve které se plexi nemlží",
            "label": "Hledám novou helmu, ve které se plexi nemlží",
            "message": "Popisujete mlžení plexi u helmy, kterou už máte. Výměnu helmy rovnou nenabízíme.",
            "question": "Hledáte novou helmu, nebo řešíte tu, kterou už máte? Pokud ji máte, napište značku a model.",
            "confirmation": "Ukážeme helmy, u kterých katalog uvádí Pinlock v balení. Že se plexi nikdy nezamlží, "
                            "nezaručujeme."},
    "wet_gloves": {"drop": "water", "answer": "chci nové nepromokavé rukavice", "short": "chci nové nepromokavé",
                   "label": "Hledám nové nepromokavé rukavice",
                   "message": "Popisujete, že vám rukavice, které už máte, propouštějí vodu. Výměnu rovnou nenabízíme.",
                   "question": "Hledáte nové rukavice, nebo řešíte ty, které už máte? Pokud je máte, napište značku a model.",
                   "confirmation": "Ukážeme rukavice, u kterých katalog uvádí vodotěsnost."},
    "glasses": {"drop": "glasses_ready", "answer": "chci novou helmu, do které se vejdou brýle", "short": "chci novou",
                "label": "Hledám novou helmu pro brýle",
                "message": "Popisujete tlak brýlí v helmě, kterou už máte. Výměnu helmy rovnou nenabízíme.",
                "question": "Hledáte novou helmu, nebo řešíte tu, kterou už máte? Pokud ji máte, napište značku a model.",
                "confirmation": "Ukážeme helmy, u kterých katalog uvádí přípravu pro brýle. Pohodlí závisí i na tvaru brýlí a hlavy."},
}


class Adaptive:
    # 0.6.2: the model may not refuse a query that names riding or motorcycles (DOMAIN).
    domain_guard = True

    def __init__(self, index, ranker=None):
        self.index, self.semantic = index, ranker
        self.products = {p["id"]: p for p in index.products}
        self.brand_names = {textnorm.norm(p["brand"]): p["brand"] for p in index.products if p["brand"]}
        self.fitted = {p["category"] for p in index.products if p.get("fitment")}
        # 0.6.4 opt-ins, both off by default: an explicit relation list and a frozen ranking experiment.
        self.relations, self.experiment = None, None

    @property
    def ranking(self):
        return self.experiment.version if self.experiment else recommend.RANKING_VERSION

    def complement(self, product_id):
        """A related product for display: verified facts, lowest known price, no claim of fit."""
        product = self.products.get(product_id)
        if product is None:
            return None
        prices = [v["price_czk"] for v in product["variants"] if v.get("price_czk") is not None]
        return {"id": product["id"], "sku": product["sku"], "name": product["name"], "brand": product["brand"],
                "category": product["category"], "url": product["url"], "facts": labels.facts(product)[:3],
                "price_from": min(prices) if prices else None,
                "images": list(product.get("images") or [])[:1]}

    def respond(self, query, limit=24, choose="", drop=(), filters=None, rank=True, offset=0, owned="",
                advise=True):
        """(public response, internal diagnostics). rank=False never calls the model.

        choose: product type the customer confirmed. drop: requirement keys or
        unread words they explicitly gave up. filters: extra conditions from the UI.
        owned: 0.6.5, the customer's own product (brand and model) when they describe a problem with it.
        advise: 0.6.5, add the `advisor` field; follow-ups that only count or preview pass False.
        """
        if not isinstance(owned, str) or len(owned) > advisor.MAX_OWNED:
            raise ValueError("Značka a model mohou mít nejvýše 80 znaků.")
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit musí být 1–50.")
        if type(offset) is not int or not 0 <= offset <= PAGE_LIMIT:
            raise ValueError("offset musí být 0–2000.")
        if choose and choose not in LABELS:
            raise ValueError("Neznámý typ výrobku.")
        extra, sort = self.requirements_from(filters or {})
        plan = queryplan.parse(query, self.index.vocabulary)
        internal = {"route": "rules", "service_version": VERSION, "similarity": [], "fallback": "",
                    "index": {k: self.semantic.info.get(k) for k in CALIBRATION_KEYS} if self.semantic else {}}
        corrections, read_query = [], query
        if plan.identifiers:
            internal["route"] = "exact_identifier"
        elif needs.unread_words(plan):
            corrected, changes = needs.repair(query, self.index.vocabulary, plan)
            if changes:
                repaired = queryplan.parse(corrected, self.index.vocabulary)
                if len(needs.unread_words(repaired)) < len(needs.unread_words(plan)):
                    read_query, plan, corrections = corrected, repaired, changes
                    internal["route"] = "typo"
        if choose:
            if plan.categories and not set(members(choose)) & set(plan.categories):
                raise ValueError("Zvolený typ neodpovídá dotazu.")
            plan = replace(plan, categories=plan.categories or members(choose))
        if not plan.identifiers and any(r.kind in ("negation", "relation") for r in plan.requirements):
            if drop:
                raise ValueError("Tuto podmínku nelze vypustit.")
            return self.reply("ambiguous_intent", plan, corrections,
                              "Nejsme si jistí, co chcete vyloučit nebo k čemu výrobek má být.",
                              question="Napište prosím, jaký typ výrobku hledáte, bez záporu?"), internal
        ctx = {"filters": dict(filters or {}), "owned": owned, "advise": advise}
        early = self.clarify(query, plan, corrections, ctx)
        if early:
            if drop:
                raise ValueError("Tuto podmínku nelze vypustit.")
            return early, internal
        need = None if plan.identifiers else needs.read(read_query, plan, chosen=bool(choose))
        if need:
            internal["route"] = "need"
            if need[0] == "ask":
                options = [] if choose or drop else self.options(need[2], query)
                return self.reply("ambiguous_intent", plan, corrections, need[1], question=need[1],
                                  suggestions=options), internal
            plan = need[1]
        plan, removed = self.without(plan, drop, query)
        state = {"choose": choose, "drop": list(drop), "removed": removed, "extra": extra, "sort": sort,
                 "model": rank, "offset": offset, "filters": dict(filters or {}), "advise": advise, "query": query}
        public = self.finish(query, plan, limit, corrections, internal, state, need=bool(need) and rank)
        return public, internal

    def clarify(self, query, plan, corrections, ctx=None):
        """Questions the rules can ask before searching: currency and group size."""
        ctx = ctx or {"filters": {}, "owned": "", "advise": False}
        kinds = {r.kind for r in plan.requirements}
        if "currency" in kinds:
            return self.reply("ambiguous_intent", plan, corrections,
                              "Ceny v katalogu jsou v korunách. Částku v jiné měně nepřevádíme, kurz by byl odhad.",
                              question="Jakou nejvyšší cenu v korunách máte na mysli?")
        if "complaint" in kinds:
            return self.complaint(query, plan, corrections, ctx)
        # 0.6.5: an explicit "pánské nebo dámské" is searched as the union of both groups (no question).
        if "riders_unknown" in kinds:
            options = []
            for count in RIDER_COUNTS:
                follow = f"{query.rstrip(' .?!')} – {count} {'jezdci' if count < 5 else 'jezdců'}"
                public, _internal = self.respond(follow, 1, rank=False, advise=False)
                if public["total_confirmed"]:
                    options.append({"label": f"{count} {'jezdci' if count < 5 else 'jezdců'}", "query": follow, "choose": "",
                                    "drop": [], "confirmation": "", "verified_count": public["total_confirmed"],
                                    "answer": f"Celkem {count} {'jezdci' if count < 5 else 'jezdců'}"})
            return self.reply("ambiguous_intent", plan, corrections,
                              "Interkom vybereme podle toho, kolik jezdců má spojit.",
                              question="Kolik vás pojede celkem, včetně vás?", suggestions=options)
        return None

    def complaint(self, query, plan, corrections, ctx=None):
        """A problem with a product the customer already owns. Ask; never replace it unasked.

        The one button runs the customer's own words plus an explicit purchase answer, so
        budget, colour and exclusions stay. It is offered only when that follow-up shows
        verified products. No compatibility or cure is claimed."""
        kind = next(r.value for r in plan.requirements if r.kind == "complaint")
        topic = COMPLAINTS[kind]
        # The symptom is not a wish: drop what it alone produced (glasses_ready from "brýle").
        keep = tuple(r for r in plan.requirements if r.kind != topic["drop"])
        plan = replace(plan, requirements=keep)
        # A second product noun would read as a relation between two products.
        follow = f"{query.rstrip(' .?!')}{queryplan.ANSWER}{topic['short'] if plan.categories else topic['answer']}"
        public, _internal = self.respond(follow, 1, rank=False, advise=False)
        options = []
        if public["total_confirmed"]:
            options.append({"label": topic["label"], "query": follow, "choose": "", "drop": [],
                            "confirmation": topic["confirmation"], "verified_count": public["total_confirmed"],
                            "answer": topic["label"]})
        public = self.reply("ambiguous_intent", plan, corrections, topic["message"], question=topic["question"],
                            suggestions=options)
        if ctx and ctx["advise"]:
            purchase = None
            if options:
                purchase = advisor.action(topic["label"], follow, filters=ctx["filters"],
                                          count=options[0]["verified_count"])
            public["advisor"] = advisor.owned_problem(self, query, kind, plan, ctx["filters"], ctx["owned"], purchase)
        return public

    def gender_choice(self, query, plan, corrections):
        """0.6.4 policy, kept for comparison only (no longer called): one forced question.

        Each button sends the customer's words plus their answer after queryplan.ANSWER;
        it is offered only when that exact follow-up shows verified products."""
        values = next(r.value for r in plan.requirements if r.kind == "gender_choice")
        names = [labels.GENDER.get(v, v) for v in values]
        options = []
        for value, name in zip(values, names):
            follow = f"{query.rstrip(' .?!')}{queryplan.ANSWER}{name}"
            public, _internal = self.respond(follow, 1, rank=False, advise=False)
            if public["total_confirmed"]:
                options.append({"label": name.capitalize(), "query": follow, "choose": "", "drop": [],
                                "confirmation": "", "verified_count": public["total_confirmed"],
                                "answer": name.capitalize() + " provedení"})
        return self.reply("ambiguous_intent", plan, corrections,
                          "Výrobky se liší podle určení. Obojí najednou nehledáme, aby výběr seděl.",
                          question="Hledáte " + ", nebo ".join(names) + " provedení?", suggestions=options)

    def weather(self, query, plan, corrections, state):
        """A rain or cold need without a product type: ask which garment, never guess."""
        if any(r.kind == "anti_fog" for r in plan.requirements):
            options = self.options(["helmet"], query)
            return self.reply("ambiguous_intent", plan, corrections, "V katalogu umíme ověřit jen to, zda je Pinlock součástí balení helmy. Zamlžování plexi tím za všech podmínek zaručit nelze.",
                              question="Hledáte novou helmu, ve které se plexi nemlží?" if options
                              else "Jaký typ výrobku hledáte?", suggestions=options, state=state)
        options = self.options([f for f in WEATHER_FAMILIES], query)
        names = [o["label"] for o in options]
        rain = any(r.kind == "water" for r in plan.requirements)
        topic = "do deště" if rain else "na zimu"
        question = ("Co " + topic + " hledáte – " + ", ".join(names[:-1]) + (", nebo " if len(names) > 1 else "")
                    + names[-1] + "?") if names else "Jaký typ výrobku hledáte?"
        public = self.reply("ambiguous_intent", plan, corrections, "Rádi poradíme. Upřesněte prosím typ výrobku.",
                            question=question, suggestions=options, state=state)
        if state.get("advise"):
            public["advisor"] = advisor.situation(self, query, plan, state, ADVISOR_FAMILIES["rain" if rain else "cold"],
                                                  "rain" if rain else "cold")
        return public

    def vehicle(self, query, plan, limit, corrections, internal, state):
        """Compatibility only from exact catalogue rows: make, model, year and position."""
        def reply(status, message, **more):
            return self.reply(status, plan, corrections, message, state=state, **more)

        make, model, year, position = plan.fit or ("", "", None, None)
        fitted = set(plan.categories) & self.fitted
        part = set(plan.categories) & knowledge.PART_CATEGORIES
        if not plan.categories and self.fitted:
            name = " ".join(p for p in (make, model) if p) or "motocykl"
            return reply("ambiguous_intent", f"Hledáte něco pro {name}.", question="Jaký díl nebo doplněk hledáte?")
        if not fitted:
            message = "Kompatibilitu s vozidlem neumíme ověřit, proto " + (
                "žádný díl nedoporučujeme." if part else "nic nedoporučujeme.")
            return reply("missing_attribute", message,
                         question="Máte katalogový kód dílu? Podle něj ho vyhledáme." if part
                         else "Napíšete, co přesně k motocyklu hledáte?")
        known = [v for v in self.index.vocabulary.vehicles if not make or v[0] == make]
        if not model:
            sample = ", ".join(dict.fromkeys(v[2] for v in known[:3]))
            return reply("ambiguous_intent", f"Kompatibilitu ověřujeme podle přesného modelu{' ' + make if make else ''}.",
                         question=f"Jaký model máte?{' Například ' + sample + '.' if sample else ''}")
        if year is None:
            return reply("ambiguous_intent", f"Kompatibilitu ověřujeme podle modelu a ročníku.",
                         question=f"Z jakého roku je vaše {make} {model}?")
        found = self.index.search(query, limit, plan=plan, facets=state["model"], extra=state["extra"],
                                  sort=state["sort"], offset=state["offset"])
        if found["results"]:
            return self.confirmed(plan, corrections, found, state, found.get("facets"))
        if position is None and "brake_pads" in plan.categories:
            options = []
            for word, label in (("přední", "přední"), ("zadní", "zadní")):
                follow = f"{query.rstrip(' .?!')} {word}"
                public, _internal = self.respond(follow, 1, rank=False, advise=False)
                if public["total_confirmed"]:
                    options.append({"label": label, "query": follow, "choose": "", "drop": [], "confirmation": "",
                                    "verified_count": public["total_confirmed"],
                                    "answer": label.capitalize() + " destičky"})
            if options:
                return reply("ambiguous_intent", "Destičky se liší podle nápravy.",
                             question="Hledáte přední, nebo zadní destičky?", suggestions=options)
        wanted = (make, model, year, position)
        if any(search_module.check_fitment(p.get("fitment") or [], wanted)[0] == search_module.UNKNOWN
               for p in self.index.products if p["category"] in plan.categories):
            return reply("missing_attribute",
                         f"Některé výrobky sedí jen na určitou verzi {make} {model}. Tu z dotazu nepoznáme.",
                         question="Máte katalogový kód dílu? Podle něj ho vyhledáme.", notices=found["notices"])
        return reply("no_verified_product",
                     f"Pro {make} {model} {year} nemáme v katalogu ověřený kompatibilní výrobek. Jiný nedosazujeme.",
                     question="Chcete hledat jiný typ výrobku?", notices=found["notices"])

    def requirements_from(self, filters):
        """UI filters as ordinary requirements; they can only narrow the query."""
        if set(filters) - {"price_max", "size", "color", "brand", "stock", "sort"}:
            raise ValueError("Neznámý filtr.")
        extra, sort = [], filters.get("sort") or ""
        if sort and sort not in SORTS:
            raise ValueError("Neznámé řazení.")
        price = filters.get("price_max")
        if price:
            if not re.fullmatch(r"[0-9]{1,7}", price):
                raise ValueError("Cena musí být číslo.")
            extra.append(queryplan.Requirement("price_max", (float(price), False), "filtr"))
        size = (filters.get("size") or "").upper()
        if size:
            if not re.fullmatch(r"XS|S|M|L|XL|[23]XL|[0-9]{2}", size):
                raise ValueError("Neznámá velikost.")
            extra.append(queryplan.Requirement("size", (size,), "filtr"))
        color = filters.get("color")
        if color:
            if color not in dict(queryplan.COLOR_PATTERNS):
                raise ValueError("Neznámá barva.")
            extra.append(queryplan.Requirement("color", (color,), "filtr"))
        brand = filters.get("brand")
        if brand:
            if brand not in self.index.vocabulary.brands:
                raise ValueError("Neznámá značka.")
            extra.append(queryplan.Requirement("brand", (brand,), "filtr"))
        if filters.get("stock"):
            extra.append(queryplan.Requirement("in_stock", True, "filtr"))
        return extra, sort

    def without(self, plan, drop, query):
        """The plan minus exactly what the customer gave up, and labels of what that was."""
        if not drop:
            return plan, []
        words = set(droppable(plan))
        kept, removed, left = [], [], set(drop)
        for r in plan.requirements:
            key = r.value if r.kind == "unread" else r.label()
            if key in left and (r.value in words if r.kind == "unread" else r.kind in REMOVABLE):
                label = ("„" + as_typed(query, [r.value])[0] + "“" if r.kind == "unread"
                         else labels.requirement(r, self.brand_names))
                removed.append({"key": key, "label": label})
            else:
                kept.append(r)
        if left - {item["key"] for item in removed}:
            raise ValueError("Tuto podmínku nelze vypustit.")
        return replace(plan, requirements=tuple(kept)), removed

    def options(self, families, query, drop=()):
        """Answers the customer may pick. Each is verified by running that exact follow-up."""
        out = []
        for family in families:
            public, _internal = self.respond(query, 1, choose=family, drop=drop, rank=False, advise=False)
            if not public["total_confirmed"]:
                continue  # Never a button that leads to nothing.
            words = as_typed(query, drop)
            # Said in plain words before the customer agrees: what we show and what we cannot check.
            confirmation = ("Ukážeme " + labels.categories(members(family)).lower() + "; " + ("slova" if len(words) > 1 else "slovo") + " „"
                            + ", ".join(words) + "“ u výrobků ověřit neumíme a výběr podle "
                            + ("nich" if len(words) > 1 else "něj") + " nezúžíme.") if drop else ""
            out.append({"label": LABELS[family][0], "query": query, "choose": family, "drop": list(drop),
                        "confirmation": confirmation, "verified_count": public["total_confirmed"]})
        return out

    def chips(self, plan, extra=()):
        out = []
        if plan.categories:
            out.append({"key": "category", "label": labels.categories(plan.categories), "removable": False,
                        "source": "query"})
        out += [{"key": "not_category:" + c, "label": "ne " + labels.categories((c,)), "removable": False,
                 "source": "query"} for c in plan.excluded_categories]
        for source, group in (("query", plan.requirements), ("filter", extra)):
            out += [{"key": r.label(), "label": labels.requirement(r, self.brand_names), "source": source,
                     "removable": source == "filter" or r.kind in REMOVABLE}
                    for r in group if r.kind not in ("unread", "negation", "relation", "complaint")]
        return out

    def reply(self, status, plan, corrections, message, question="", suggestions=(), results=(),
              total=0, notices=(), state=None, facets=None):
        state = state or {}
        requirements = [r for r in plan.requirements if r.kind not in ("unread", "negation", "relation", "complaint")]
        notices = list(notices) or (["Smyšlená testovací data, nikoli nabídka obchodu."]
                                    if self.index.dataset == knowledge.SYNTHETIC else [])
        return {"schema_version": SCHEMA, "dataset": self.index.dataset, "status": status,
                "message": message, "question": question, "suggestions": list(suggestions),
                "results": list(results), "total_confirmed": total,
                "choose": state.get("choose", ""), "removed": state.get("removed", []),
                "relax": state.get("relax"), "chips": self.chips(plan, state.get("extra", ())),
                "facets": facets, "sort": state.get("sort") or plan.sort, "offset": state.get("offset", 0),
                "intents": list(plan.intents),
                "understood": {
                    "categories": list(plan.categories),
                    "requirements": [{"kind": r.kind, "label": r.label(), "text": r.text} for r in requirements],
                    "preferences": [] if plan.sort == "relevance" else [plan.sort],
                    "unresolved": needs.unread_words(plan),
                    "corrections": [{"from": a, "to": b} for a, b in corrections]},
                "notices": notices}

    def finish(self, query, plan, limit, corrections, internal, state, need=False):
        """Search a typed plan, or explain why nothing can be confirmed."""
        def reply(status, message, **more):
            return self.reply(status, plan, corrections, message, state=state, **more)

        def search(scores=None):
            # Counting follow-ups (rank=False) need no filter values.
            return self.index.search(query, limit, plan=plan, scores=scores, facets=state["model"],
                                     extra=state["extra"],
                                     sort=state["sort"], offset=state.get("offset", 0))

        unread = needs.unread_words(plan)
        if plan.identifiers:
            found = search()
            if found["results"]:
                return self.confirmed(plan, corrections, found, state, found.get("facets"))
            facets = found.get("facets") if state["extra"] or state.get("offset") else None
            if facets:
                return self.filtered_out(plan, corrections, state, facets)
            if found["unconfirmed"]:
                return self.unverifiable(plan, corrections, found, state)
            return reply("no_verified_product",
                         "Výrobek s tímto kódem a podmínkami jsme nenašli. Jiný za něj nedosazujeme.",
                         question="Můžete kód zkontrolovat?", notices=found["notices"])
        if plan.vehicle and not unread:
            return self.vehicle(query, plan, limit, corrections, internal, state)
        if plan.vehicle and not (set(plan.categories) & self.fitted):
            return reply("missing_attribute",
                         "Kompatibilitu s vozidlem neumíme ověřit, proto žádný díl nedoporučujeme.",
                         question="Máte katalogový kód dílu? Podle něj ho vyhledáme.",
                         notices=["Kompatibilitu s vozidlem neumíme potvrdit; chybí ověřené vazby na přesnou variantu a rok."])
        if any(c.isdigit() for word in unread for c in word):
            return reply("no_verified_product",
                         "Číslu nebo kódu v dotazu nerozumíme. Jiný výrobek za něj nedosazujeme.",
                         question="Je to kód výrobku, cena, nebo velikost?")
        if unread:
            if plan.categories or plan.terms:
                words = droppable(plan)
                if words:
                    state["relax"] = {"drop": state["drop"] + words, "words": as_typed(query, words)}
                return reply("missing_attribute",
                             "Tuto část požadavku neumíme ověřit: " + ", ".join(as_typed(query, unread))
                             + ". Nevypustili jsme ji.",
                             question="Upřesníte ji, nebo máme hledat bez ní?" if words
                             else "Napíšete ji prosím jinak?")
            return self.suggest(query, plan, corrections, internal, state["model"])
        usage = [r for r in plan.requirements if r.kind == "usage"]
        if usage:
            # The rest of the request is searchable; the customer decides whether to drop the situation.
            words, notes = zip(*(USAGE[r.value] for r in usage))
            state["relax"] = {"drop": state["drop"] + [r.label() for r in usage], "words": list(words)}
            rest = [labels.requirement(r, self.brand_names) for r in plan.requirements
                    if r.kind not in ("usage", "unread", "negation", "relation", "complaint")]
            public = reply("missing_attribute", " ".join(notes),
                           question="Ukážeme " + (labels.categories(plan.categories).lower() if plan.categories else "výrobky")
                           + (" (" + ", ".join(rest) + ")" if rest else "")
                           + " bez tohoto ověření? Nebo napište, na čem vám záleží – např. sluneční clona, Pinlock.")
            if state.get("advise") and not state.get("offset"):
                public["advisor"] = advisor.partial(self, query, plan, state, [r.label() for r in usage], list(words))
            return public
        if not plan.anchored():
            return reply("ambiguous_intent", "Zatím nevíme, co hledáte.",
                         question="Jaký typ výrobku potřebujete?")
        if not plan.categories and not plan.terms and not plan.excluded_categories and any(
                r.kind in ("water", "warmth", "insulated", "heated", "anti_fog") for r in plan.requirements):
            return self.weather(query, plan, corrections, state)
        # The reading is already strict: similarity only orders verified products,
        # a low value never turns a verified answer into a question.
        scores = self.similar(query, internal) if need and self.semantic else None
        found = search(scores)
        if found["results"]:
            if scores is not None:
                internal["similarity"] = [{"id": item["id"], "rank": rank, "cosine": round(scores[item["id"]], 4)}
                                          for rank, item in enumerate(found["results"], 1)]
            return self.confirmed(plan, corrections, found, state, found.get("facets"))
        facets = found.get("facets") if state["extra"] or state.get("offset") else None
        if facets:
            return self.filtered_out(plan, corrections, state, facets)
        if found["unconfirmed"] or found["totals"]["hidden_parts"]:
            return self.unverifiable(plan, corrections, found, state)
        if any(c.isdigit() for term in plan.terms for c in term):
            return reply("no_verified_product",
                         "Výrobek s tímto označením jsme nenašli. Jiný za něj nedosazujeme.",
                         question="Můžete kód zkontrolovat?")
        return reply("no_verified_product",
                     "Nemáme žádný ověřený výrobek, který splní všechny podmínky. Podmínky jsme neuvolnili.",
                     question="Chcete některou podmínku změnit?", notices=found["notices"])

    def filtered_out(self, plan, corrections, state, facets):
        return self.reply("no_verified_product", plan, corrections,
                          "Vybraným filtrům neodpovídá žádný ověřený výrobek. Upravte nebo zrušte filtry.",
                          state=state, facets=facets)

    def item(self, found, plan=None):
        """A result for display: only catalogue values that count as facts."""
        product = self.products[found["id"]]
        return {k: found[k] for k in ("id", "sku", "name", "brand", "category", "url", "variant", "checks")} | {
            "facts": labels.facts(product), "provenance": product["source_type"],
            "why": labels.why(found["checks"], plan, self.brand_names, product) if plan else [],
            "images": list(product.get("images") or [])[:4],
            "variants": [{k: v.get(k) for k in ("size", "price_czk", "stock_qty", "availability")}
                         for v in product["variants"]]}

    def confirmed(self, plan, corrections, found, state, facets):
        total = found["totals"]["confirmed"]
        message = f"Ověřené shody: {total}."
        if corrections:
            message = "Hledali jsme „" + " ".join(b for _a, b in corrections) + "“. " + message
        notices = list(found["notices"])
        if state["removed"]:
            notices.insert(0, "Na váš pokyn nezohledňujeme: " + ", ".join(i["label"] for i in state["removed"]) + ".")
        items = [self.item(i, plan) for i in found["results"]]
        intent = learning.intent_of(plan)
        recommendation = None
        if not state.get("offset") and (state.get("sort") or plan.sort) == "relevance":
            if self.experiment is not None and not plan.identifiers:
                items = self.experiment.reorder(items, intent)  # same verified items, bounded moves
            recommendation = recommend.build(items, replace(plan, sort="relevance"), total, self.brand_names,
                                             self.relations, self.complement)
            if recommendation:
                recommendation["ranking"] = self.ranking
        choice = next((r.value for r in plan.requirements if r.kind == "gender_choice"), None)
        if choice:
            recommendation = None  # one pick would choose a gender for the customer; the groups show both
        public = self.reply("confirmed", plan, corrections, message, results=items,
                            total=total, notices=notices, state=state, facets=facets)
        public |= {"recommendation": recommendation, "intent": intent, "ranking": self.ranking}
        if choice and state.get("advise") and not state.get("offset"):
            public["advisor"] = advisor.groups(self, state["query"], plan, state, choice)
        return public

    def unverifiable(self, plan, corrections, found, state):
        missing = sorted({ATTRIBUTE_NAMES.get(c["requirement"].removeprefix("not_").split(":")[0], "vlastnost")
                          for item in found["unconfirmed"] for c in item["checks"] if c["status"] == "unknown"})
        if not missing:
            missing = ["kompatibilita s vozidlem"]
        return self.reply("missing_attribute", plan, corrections,
                          "U žádného výrobku neumíme ověřit: " + ", ".join(missing) + ".",
                          question="Chcete některou podmínku změnit?", notices=found["notices"], state=state)

    def similar(self, query, internal):
        try:
            scores, info = self.semantic.similarities(query)
        except semantic.Unavailable:
            internal["fallback"] = "model_unavailable"
            return None
        internal.update(info)
        return scores


    def suggest(self, query, plan, corrections, internal, model):
        """Nothing recognisable but words: the model may only ask, or reject."""
        carried = {GUARD_CARRIES[r.kind] for r in plan.requirements if r.kind in GUARD_CARRIES}
        lost = [(label, words) for label, words in requirement_guard.unverified(query, carried)
                if label not in carried and label != "nerozpoznáno"]
        if lost:
            return self.reply("missing_attribute", plan, corrections, requirement_guard.question(query),
                              question="Jaký typ výrobku hledáte?")
        if not self.semantic:
            internal["fallback"] = "semantic_off"
        scores = self.similar(query, internal) if self.semantic and model else None
        if scores is None:
            return self.reply("model_unavailable", plan, corrections,
                              "Takto popsanému dotazu teď neumíme porozumět.",
                              question="Napište prosím typ výrobku, například rukavice nebo helma.")
        internal["route"] = "semantic"
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:10]
        internal["similarity"] = [{"id": pid, "rank": rank, "cosine": round(score, 4)}
                                  for rank, (pid, score) in enumerate(ranked, 1)]
        families = self.semantic.families(scores)
        internal["families"] = [{"family": f, "cosine": round(s, 4)} for f, s in families[:3]]
        if not families or ranked[0][1] < self.semantic.calibration["reject_below"]:
            if self.domain_guard and DOMAIN.search(language.normalize(textnorm.norm(query))):
                # 0.6.2: a low similarity never tells a rider "we do not sell that"; ask instead.
                internal["fallback"] = "low_similarity_in_domain"
                return self.reply("ambiguous_intent", plan, corrections, "Nejsme si jistí, co přesně potřebujete.",
                                  question="Jaký typ výrobku hledáte? Například helmu, bundu, rukavice nebo interkom.")
            return self.reply("out_of_domain", plan, corrections,
                              "K tomuhle jsme v sortimentu nic nenašli. Nabízíme vybavení pro motorkáře.",
                              question="Hledáte něco na motorku? Napište prosím typ výrobku.")
        close = len(families) > 1 and families[0][1] - families[1][1] < self.semantic.calibration["single_margin"]
        words = droppable(plan)
        # A guessed type would leave these words unchecked, so the customer must say so.
        options = self.options([f for f, _score in families[:2 if close else 1]], query, words) if words else []
        question = ("Hledáte " + ", nebo ".join(o["label"] for o in options) + "?") if options \
            else "Jaký typ výrobku hledáte?"
        message = "Nejsme si jistí, co přesně potřebujete."
        unread = needs.unread_words(plan)
        if unread:
            message += " Část dotazu neumíme ověřit: " + ", ".join(as_typed(query, unread)) + "."
        return self.reply("ambiguous_intent", plan, corrections, message, question=question, suggestions=options)
