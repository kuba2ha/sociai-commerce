"""Czech wording of typed requirements and verified facts for the customer UI."""

CATEGORY = {
    "modular": "Výklopné helmy", "integral": "Integrální helmy", "open": "Otevřené helmy",
    "offroad_helmet": "Enduro helmy", "jacket": "Bundy", "pants": "Kalhoty", "gloves": "Rukavice",
    "boots": "Boty", "base_layer": "Funkční prádlo", "neck_warmer": "Nákrčníky", "balaclava": "Kukly",
    "rainwear": "Pláštěnky", "protector": "Chrániče", "suit": "Kombinézy", "intercom": "Interkomy",
    "navigation": "Navigace", "luggage": "Brašny a kufry", "lock": "Zámky", "cover": "Plachty",
    "oil": "Oleje", "tyre": "Pneumatiky", "oil_filter": "Olejové filtry", "air_filter": "Vzduchové filtry",
    "brake_pads": "Brzdové destičky", "chain_kit": "Řetězové sady", "battery": "Baterie",
    "windscreen": "Plexi štíty", "mount": "Držáky", "cleaner": "Čističe", "tool": "Nářadí",
}
COLOR = {"black": "černá", "white": "bílá", "blue": "modrá", "grey": "šedá", "red": "červená",
         "green": "zelená", "yellow": "žlutá", "orange": "oranžová"}
MATERIAL = {"genuine_leather": "pravá kůže", "synthetic_leather": "umělá kůže", "textile": "textil",
            "neoprene": "neopren", "carbon": "karbon"}
GENDER = {"men": "pánské", "women": "dámské", "kids": "dětské", "unisex": "unisex"}
WATER = {"waterproof": "nepromokavé", "water_resistant": "voděodolné"}
SEASON = {"summer": "letní", "winter": "zimní", "mid_season": "přechodové", "all_season": "celoroční"}
FLAG = {"warmth": "zateplené nebo vyhřívané", "insulated": "zateplené", "heated": "vyhřívané",
        "breathable": "prodyšné", "pinlock": "s Pinlockem", "pinlock_ready": "příprava na Pinlock",
        "pinlock_included": "Pinlock v balení", "sun_visor": "sluneční clona",
        "glasses_ready": "pro brýle", "bluetooth": "Bluetooth", "mesh": "síťovaný materiál",
        "mesh_network": "mesh síť", "in_stock": "skladem"}


def categories(keys):
    if {"modular", "integral", "open"} <= set(keys):
        return "Helmy"
    return ", ".join(CATEGORY.get(k, k) for k in keys)


def money(value):
    return f"{value:,.0f}".replace(",", " ") + " Kč"


def requirement(r, brands=None):
    kind, value = r.kind, r.value
    no = "ne " if r.negated else ""
    if kind in ("price_max", "price_min"):
        limit, strict = value
        word = ("pod" if strict else "do") if kind == "price_max" else ("nad" if strict else "od")
        return f"{word} {money(limit)}"
    if kind == "size":
        return "velikost " + ", ".join(value)
    if kind == "color":
        # 0.6.3: a negated colour arrives as one string; never spell it letter by letter.
        values = (value,) if isinstance(value, str) else value
        return no + "barva " + " nebo ".join(COLOR.get(v, v) for v in values)
    if kind == "brand":
        return no + "značka " + " nebo ".join((brands or {}).get(v, v) for v in value)
    if kind in ("material", "shell_material"):
        name = MATERIAL.get(value, value)
        return ("skořepina: " if kind == "shell_material" else "bez: " if r.negated else "materiál: ") + name
    if kind == "gender":
        return no + GENDER.get(value, value)
    if kind == "season":
        return no + SEASON.get(value, value)
    if kind == "water":
        return "nepromokavé" if value == "waterproof" else "do deště"
    if kind in ("certification", "certification_min"):
        return ("certifikace alespoň " if kind == "certification_min" else "certifikace ") + str(value).upper()
    if kind == "fitment":
        if isinstance(value, tuple):
            make, model, year, position = value
            side = {"front": " (vpředu)", "rear": " (vzadu)"}.get(position, "")
            return "pro " + " ".join(str(v) for v in (make, model, year) if v) + side
        return "pro vozidlo " + str(value)
    if kind == "riders_min":
        return "spojení jezdce a spolujezdce" if value == 2 else f"spojení alespoň {value} jezdců"
    if kind == "riders_unknown":
        return "spojení více jezdců"
    if kind == "anti_fog":
        return "proti mlžení (Pinlock v balení)"
    if kind == "gender_choice":
        return " nebo ".join(GENDER.get(v, v) for v in value)
    if kind == "usage":
        return {"highway": "na dálnici (neověřitelné)"}.get(value, "způsob jízdy (neověřitelné)")
    if kind == "currency":
        return "cena v cizí měně"
    return ("ne " if r.negated or value is False else "") + FLAG.get(kind, kind)


def facts(product):
    """[{label, value}] of verified facts only; unknown attributes are left out."""
    known = {key: fact[0] for key, fact in product["facts"].items()}
    out = []

    def add(label, value):
        out.append({"label": label, "value": value})

    if isinstance(known.get("color"), str):
        add("Barva", known["color"])
    materials = known.get("materials")
    if materials:
        add("Materiál", ", ".join(MATERIAL.get(m, m) for m in materials)
            + ("" if known.get("material_coverage_complete") is True else " (neúplný výčet)"))
    water = known.get("water_protection")
    if water in ("waterproof", "water_resistant", "none"):
        scope = "" if water == "none" or known.get("water_protection_scope") == "whole_product" \
            else " (rozsah neuveden)"
        add("Ochrana proti vodě", {"waterproof": "nepromokavé", "water_resistant": "voděodolné",
                                   "none": "bez ochrany"}[water] + scope)
    for key, table, label in (("gender", GENDER, "Určení"), ("season", SEASON, "Sezona")):
        if known.get(key) in table:
            add(label, table[known[key]])
    if type(known.get("riders_max")) is int:
        add("Spojení jezdců", f"až {known['riders_max']}")
    for key in ("insulated", "heated", "breathable", "mesh", "mesh_network", "pinlock_ready",
                "pinlock_included", "sun_visor", "glasses_ready", "bluetooth"):
        if isinstance(known.get(key), bool):
            text = FLAG[key]
            add(text[0].upper() + text[1:], "ano" if known[key] else "ne")
    fitment = product.get("fitment") or []
    if fitment:
        add("Kompatibilita dle katalogu", "; ".join(
            f"{f['make']} {f['model']} {f['year_from']}–{f['year_to']}"
            + ("" if f["variant"] in ("*", "") else f" ({f['variant']})")
            + {"front": ", vpředu", "rear": ", vzadu"}.get(f["position"], "") for f in fitment[:3])
            + (" …" if len(fitment) > 3 else ""))
    certification = known.get("certification")
    if certification:
        add("Certifikace dle katalogu", ", ".join(certification) if isinstance(certification, list)
            else str(certification))
    return out


def why(checks, plan, brands=None, product=None):
    """Plain reasons a product is shown: each stated requirement it was verified against."""
    met = {c["requirement"] for c in checks if c["status"] == "satisfied"}
    out = []
    for r in plan.requirements:
        if r.kind in ("unread", "negation", "relation", "currency", "riders_unknown"):
            continue
        if r.label() in met:
            known = (product or {}).get("facts", {})
            gender = known.get("gender", [None])[0]
            water = known.get("water_protection", [None])[0]
            # 0.6.5: in a "pánské nebo dámské" union each product names the group it verified for, and
            # "do deště" names what the catalogue states, so water resistance never reads as waterproof.
            if r.kind == "gender_choice" and gender in GENDER:
                out.append(GENDER[gender])
            elif r.kind == "water" and water in WATER:
                out.append(WATER[water])
            else:
                out.append(requirement(r, brands))
    return list(dict.fromkeys(out))
