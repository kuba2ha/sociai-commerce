"""0.6.5 shopping advisor: a short, useful answer next to the strict search reply.

The advisor never changes `status`, `results`, `total_confirmed` or the recommendation
of the strict reply. It adds one field, `advisor`, built only from:
  * follow-up searches through the same strict verifier (each item is a verified match
    of exactly the follow-up named in its action), and
  * catalogue facts of one product the customer says they already own.
Unverified suitability is named as unverified, never as a fact. General tips are marked
as general guidance, never as a guarantee or as a fact about a product.

Every action has the same shape, so a page can send it back unchanged:
  {"label", "query", "choose", "drop", "filters", "owned", "count"}
`filters` is the complete filter set to use (the customer's own filters are kept).
"""
import re

from . import labels, queryplan, textnorm

MAX_OWNED = 80
GROUP_ITEMS = 3
PARTIAL_ITEMS = 3
BUDGETS = (3000, 5000, 8000)
# Product types a customer can name as the thing they already own, per complaint.
OWNED_FAMILIES = {"fog": ("modular", "integral", "open"), "glasses": ("modular", "integral", "open"),
                  "wet_gloves": ("gloves",)}
OWNED_NOUN = {"fog": "helmy", "glasses": "helmy", "wet_gloves": "rukavic"}
# General guidance only. No product claim, no promise; shown under "Obecné rady".
TIPS = {
    "fog": ("Při pomalé jízdě a v koloně nechte plexi pootevřené nebo otevřete ventilaci helmy.",
            "Plexi udržujte čisté a bez mastnoty; čistěte jen prostředkem, který povoluje výrobce helmy.",
            "Nejspolehlivěji obvykle pomáhá vložka Pinlock – ale jen u plexi, které je na ni připravené, "
            "a ve velikosti pro přesný model helmy."),
    "glasses": ("Brýle nasazujte až po nasazení helmy, nožičkami nad výstelkou.",
                "Méně obvykle tlačí brýle s tenkými a rovnými nožičkami."),
    "wet_gloves": ("Rukávy bundy noste přes manžety rukavic, aby voda nestékala dovnitř.",
                   "Mokré rukavice sušte volně při pokojové teplotě, ne přímo na topení."),
}
TIPS_NOTE = "Obecné rady, ne údaj z katalogu ani záruka."
COMPLAINT_TEXT = {
    "fog": "Mlžení plexi u helmy, kterou už máte, se dá často zmírnit i bez nové helmy.",
    "glasses": "Tlak brýlí v helmě, kterou už máte, nemusí znamenat nákup nové helmy.",
    "wet_gloves": "Promokání rukavic, které už máte, nemusí znamenat hned nákup nových.",
}
# Said only when the catalogue really has no such product type (see owned_problem).
ACCESSORY_TYPES = {"fog": ("visor", "pinlock_insert")}
NO_ACCESSORIES = {"fog": "Samostatná plexi ani vložky Pinlock tento katalog nevede, proto je nenabízíme."}


def action(label, query, choose="", drop=(), filters=None, owned="", count=None):
    return {"label": label, "query": query, "choose": choose, "drop": list(drop),
            "filters": dict(filters or {}), "owned": owned, "count": count}


def owned_problem(service, query, kind, plan, filters, owned, purchase):
    """A complaint about a product the customer owns: tips, own-model check, and the
    explicit purchase path (`purchase`: the strict follow-up the old button runs)."""
    family = OWNED_FAMILIES[kind]
    out = {"kind": "owned_problem", "topic": kind, "text": COMPLAINT_TEXT[kind],
           "tips": list(TIPS[kind]), "tips_note": TIPS_NOTE, "notice": "",
           "ask_model": {"label": "Značka a model vaší " + OWNED_NOUN[kind],
                         "placeholder": "např. značka a model z visačky", "query": query,
                         "filters": dict(filters)},
           "owned": None, "actions": []}
    types = ACCESSORY_TYPES.get(kind)
    if types and not any(p["category"] in types for p in service.index.products):
        out["notice"] = NO_ACCESSORIES[kind]
    if owned:
        out["owned"] = lookup(service, owned, family, kind, query, filters)
    if purchase:
        out["actions"].append(purchase)
    return out


def lookup(service, text, family, kind, query, filters):
    """The customer's own product, only by an exact code or brand + model in the catalogue."""
    text = " ".join(str(text).split())[:MAX_OWNED]
    if not text:
        return {"status": "empty", "text": "Napište prosím značku a model."}
    tokens = re.findall(r"[a-z0-9]+", textnorm.norm(text))
    words = set(tokens)
    joined = queryplan.compact(text)
    # A code counts only as whole words the customer typed: "TV-123" or "KV-H10" is not
    # "TV-12" or "KV-H1" (a substring would report another helmet's facts as theirs).
    runs = {"".join(tokens[i:j]) for i in range(len(tokens)) for j in range(i + 1, len(tokens) + 1)}
    found = []
    for product in service.index.products:
        if product["category"] not in family:
            continue
        codes = {queryplan.compact(product[k]) for k in ("sku", "id", "model", "mpn", "ean") if product.get(k)}
        brand = set(re.findall(r"[a-z0-9]+", textnorm.norm(product["brand"] or "")))
        model = queryplan.compact(product.get("model") or "")
        hits = [c for c in codes if len(c) >= 4 and c in runs]
        if brand and brand <= words and len(model) >= 3 and model in runs:
            hits.append(model)
        if hits:
            found.append((max(len(h) for h in hits), product))
    # "TV-12" also contains "TV-1": only the longest matching code counts.
    longest = max((length for length, _p in found), default=0)
    found = [product for length, product in found if length == longest]
    # A choice we offered carries the exact catalogue code, however short.
    exact = [p for p in service.index.products if p["category"] in family
             and joined in {queryplan.compact(p["sku"]), queryplan.compact(p["id"])}]
    found = exact or found
    if not found:
        return {"status": "not_found", "query": text,
                "text": f"„{text}“ v katalogu nemáme, proto o něm nic neověříme. "
                        + ("Typ vložky nebo náhradního plexi potvrdí výrobce podle přesného modelu a velikosti helmy."
                           if kind == "fog" else "Údaje potvrdí výrobce podle přesného modelu.")}
    if len(found) > 1:
        return {"status": "several", "query": text, "text": "Odpovídá více výrobků. Který máte?",
                "choices": [action(p["name"], query, filters=filters, owned=p["sku"]) for p in found[:3]]}
    product = found[0]
    facts = {key: value[0] for key, value in product["facts"].items()}
    return {"status": "found", "id": product["id"], "name": product["name"],
            "facts": owned_facts(kind, facts), "text": owned_text(kind, facts)}


def _yes_no(value):
    return "ano" if value is True else "ne" if value is False else "katalog neuvádí"


def owned_facts(kind, facts):
    if kind == "fog":
        return [{"label": "Příprava na Pinlock", "value": _yes_no(facts.get("pinlock_ready"))},
                {"label": "Pinlock v balení", "value": _yes_no(facts.get("pinlock_included"))}]
    if kind == "glasses":
        return [{"label": "Příprava pro brýle", "value": _yes_no(facts.get("glasses_ready"))}]
    water = {"waterproof": "nepromokavé", "water_resistant": "voděodolné", "none": "bez ochrany"}
    return [{"label": "Ochrana proti vodě", "value": water.get(facts.get("water_protection"), "katalog neuvádí")}]


def owned_text(kind, facts):
    if kind == "fog":
        if facts.get("pinlock_included") is True:
            return "Podle katalogu je Pinlock součástí balení. Zkontrolujte, zda je vložka nasazená a po celém obvodu dosedá."
        if facts.get("pinlock_ready") is True:
            return ("Podle katalogu je plexi připravené na Pinlock, vložka ale v balení není. Vložku přesně pro tento "
                    "model v katalogu ověřenou nemáme – správný typ potvrdí výrobce helmy.")
        if facts.get("pinlock_ready") is False:
            return "Podle katalogu tato helma přípravu na Pinlock nemá. Zkuste obecné rady výše."
        return "Katalog u této helmy přípravu na Pinlock neuvádí, proto ji nepotvrdíme ani nevyloučíme."
    if kind == "glasses":
        if facts.get("glasses_ready") is True:
            return "Podle katalogu je helma připravená pro brýle. Tlak může působit i tvar brýlí nebo velikost helmy."
        if facts.get("glasses_ready") is False:
            return "Podle katalogu tato helma přípravu pro brýle nemá."
        return "Katalog u této helmy přípravu pro brýle neuvádí."
    protection = facts.get("water_protection")
    if protection == "waterproof":
        return "Podle katalogu jsou rukavice nepromokavé. Voda může zatéct i manžetou – viz obecné rady výše."
    if protection == "water_resistant":
        return "Podle katalogu jsou rukavice voděodolné, ne nepromokavé. Při delším dešti mohou propustit vodu."
    if protection == "none":
        return "Podle katalogu tyto rukavice ochranu proti vodě nemají."
    return "Katalog ochranu proti vodě u těchto rukavic neuvádí."


def partial(service, query, plan, state, usage_drop, words):
    """Products that meet every stated condition except an unverifiable riding situation.

    Shown apart from confirmed results, each marked as not verified for that situation.
    Only `usage` is ever set aside here; nothing else is relaxed."""
    filters, drop = state["filters"], state["drop"] + usage_drop
    follow = service.respond(query, PARTIAL_ITEMS, choose=state["choose"], drop=drop, filters=filters,
                             rank=False, advise=False)[0]
    total = follow["total_confirmed"]
    verified = [labels.requirement(r, service.brand_names) for r in plan.requirements
                if r.kind not in ("usage", "unread", "negation", "relation", "complaint")]
    verified += [labels.requirement(r, service.brand_names) for r in state["extra"]]
    items = [item | {"unverified": list(words)} for item in follow["results"][:PARTIAL_ITEMS]]
    out = {"kind": "partial", "verified": list(dict.fromkeys(verified)), "unverified": list(words),
           "total": total, "items": items,
           "text": ("Vhodnost " + " a ".join(words) + " katalog neuvádí, proto ji nepotvrdíme. "
                    + ("Ostatní požadavky ověříme." if verified else "")).strip(),
           "items_note": "Splňují vše ostatní; " + " a ".join(words) + " neověřeno.",
           "actions": [], "budget": []}
    if total:
        noun = labels.categories(plan.categories).lower() if plan.categories else "výrobky"
        out["actions"].append(action(f"Zobrazit všech {total} ({noun}) bez ověření „{', '.join(words)}“",
                                     query, state["choose"], drop, filters, count=total))
    priced = any(r.kind == "price_max" for r in list(plan.requirements) + list(state["extra"]))
    if total > PARTIAL_ITEMS and not priced:
        for limit in BUDGETS:
            narrowed = filters | {"price_max": str(limit)}
            count = service.respond(query, 1, choose=state["choose"], drop=drop, filters=narrowed,
                                    rank=False, advise=False)[0]["total_confirmed"]
            if 0 < count < total:
                out["budget"].append(action("do " + labels.money(limit), query, state["choose"], state["drop"],
                                            narrowed, count=count))
    return out


def situation(service, query, plan, state, families, topic):
    """Rain or cold without a product type: a small verified selection per type, no questionnaire.

    Each group is the strict follow-up with that type chosen; nothing claims a complete
    protective set, and water resistance is never presented as waterproofness."""
    filters, groups = state["filters"], []
    for family, title, note in families:
        follow = service.respond(query, 2, choose=family, drop=state["drop"], filters=filters,
                                 rank=False, advise=False)[0]
        if not follow["total_confirmed"]:
            continue
        groups.append({"key": family, "title": title, "note": note, "total": follow["total_confirmed"],
                       "items": follow["results"][:2],
                       "action": action(f"Všechny {title.lower()} ({follow['total_confirmed']})", query, family,
                                        state["drop"], filters, count=follow["total_confirmed"])})
    water = next((r.value for r in plan.requirements if r.kind == "water"), None)
    if topic == "rain":
        text = ("Do deště vybíráme jen výrobky, u kterých katalog uvádí ochranu proti vodě. "
                + ("Ukazujeme jen nepromokavé." if water == "waterproof" else
                   "Voděodolné není nepromokavé – u každého výrobku vidíte, co katalog uvádí."))
    else:
        text = "Na chladno vybíráme jen výrobky, u kterých katalog uvádí zateplení nebo vyhřívání."
    out = {"kind": "situation", "topic": topic, "text": text, "groups": groups, "actions": [],
           "notice": "Ucelenou ochranu celé výbavy z jednotlivých výrobků nepotvrzujeme."}
    if topic == "rain" and water != "waterproof":
        follow_query = f"{query.rstrip(' .?!')}{queryplan.ANSWER}nepromokavé"
        # Offered only when it leads somewhere; stops at the first type with a verified match.
        if any(service.respond(follow_query, 1, choose=f, drop=state["drop"], filters=filters, rank=False,
                               advise=False)[0]["total_confirmed"] for f, _t, _n in families):
            out["actions"].append(action("Jen nepromokavé", follow_query, "", state["drop"], filters))
    return out


def groups(service, query, plan, state, values):
    """Explicit "pánské nebo dámské": the union is the confirmed result; these are its parts.

    Each part is the strict follow-up with one answer, so counts add up to the union
    (a product has one gender) and filters, sort and exclusions stay the same."""
    out, parts = [], []
    for value in values:
        name = labels.GENDER.get(value, value)
        follow = f"{query.rstrip(' .?!')}{queryplan.ANSWER}{name}"
        reply = service.respond(follow, GROUP_ITEMS, choose=state["choose"], drop=state["drop"],
                                filters=state["filters"], rank=False, advise=False)[0]
        total = reply["total_confirmed"]
        parts.append(f"{name} {total}")
        out.append({"key": value, "title": name.capitalize(), "note": "", "total": total,
                    "items": reply["results"][:GROUP_ITEMS],
                    "action": action(f"Jen {name} ({total})", follow, state["choose"], state["drop"],
                                     state["filters"], count=total)})
    names = " i ".join(labels.GENDER.get(v, v) for v in values)
    return {"kind": "groups", "groups": out, "actions": [],
            "text": f"Ukazujeme {names} zvlášť: " + ", ".join(parts) + ". Unisex jste nezmínili, proto ho nepřidáváme."}
