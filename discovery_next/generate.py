"""Deterministic synthetic fixture. Every brand, model and value is invented.

No certification is ever asserted. Vehicle fitment is asserted only with
--fitment-demo, which adds invented compatibility rows for a few real vehicle
names so the compatibility path can be shown; those rows are synthetic and say
nothing about real parts.
Usage: python -m discovery_next.generate [--products 70000] [--seed N] [--out DIR] [--fitment-demo]
"""
import argparse
import hashlib
import json
import random
from pathlib import Path

from . import DATA, VERSION

SEED = 20261214
DEFAULT_PRODUCTS = 600
SOURCE = "discovery-next-fixture-" + VERSION
BRANDS = (("SYN Korvan", "KV"), ("SYN Meldik", "MD"), ("SYN Tarvo", "TV"),
          ("SYN Velnar", "VN"), ("SYN Quorix", "QX"), ("SYN Brisel", "BS"))
COLORS = ("černá", "bílá", "modrá", "šedá", "červená")
CLOTHES = ("XS", "S", "M", "L", "XL", "2XL", "3XL")
SHOES = tuple(str(n) for n in range(37, 48))
BOUNDARY_PRICES = (999, 1000, 1001, 1999, 2000, 2001, 2999, 3000, 3001, 4999, 5000, 5001)
MATERIALS = (["textile"], ["genuine_leather"], ["textile", "genuine_leather"],
             ["textile", "synthetic_leather"], ["textile", "neoprene"])
HELMET_FEATURES = ("pinlock_ready", "sun_visor", "glasses_ready")
CLOTH = ("insulated", "mesh", "water", "material", "gender", "season")
# category: (Czech title, base price, sizes, attribute groups)
KINDS = {
    "modular": ("Výklopná helma", 3490, CLOTHES[:6], HELMET_FEATURES),
    "integral": ("Integrální helma", 2790, CLOTHES[:6], HELMET_FEATURES),
    "open": ("Otevřená helma", 1490, CLOTHES[:6], HELMET_FEATURES),
    "jacket": ("Moto bunda", 2990, CLOTHES, CLOTH),
    "pants": ("Moto kalhoty", 2490, CLOTHES, CLOTH),
    "gloves": ("Moto rukavice", 890, CLOTHES, CLOTH + ("heated",)),
    "boots": ("Moto boty", 1990, SHOES, CLOTH),
    "base_layer": ("Funkční prádlo", 690, CLOTHES, ("insulated", "gender", "season")),
    "rainwear": ("Pláštěnka", 790, CLOTHES, ("water", "gender")),
    "intercom": ("Interkom", 1990, (None,), ("bluetooth",)),
    "luggage": ("Brašna", 1290, (None,), ("water",)),
    "brake_pads": ("Brzdové destičky", 490, (None,), ()),
    "chain_kit": ("Řetězová sada", 1590, (None,), ()),
    "oil_filter": ("Olejový filtr", 190, (None,), ()),
    "battery": ("Baterie", 990, (None,), ()),
}
# (make, model, production years) for the --fitment-demo rows only.
VEHICLES = (("BMW", "R 1250 GS", 2019, 2023), ("Yamaha", "MT-07", 2014, 2024), ("Honda", "CB500F", 2013, 2024),
            ("KTM", "390 Duke", 2013, 2023), ("Kawasaki", "Z900", 2017, 2024), ("Suzuki", "V-Strom 650", 2004, 2024))
FITTED = ("luggage", "brake_pads", "chain_kit", "oil_filter", "battery")
FEATURE_TEXT = {"pinlock_ready": "příprava pro Pinlock", "sun_visor": "sluneční clona",
                "glasses_ready": "příprava pro brýle", "insulated": "tepelná izolace",
                "mesh": "síťované panely", "heated": "vyhřívání", "bluetooth": "Bluetooth"}


def _attribute(value):
    return {"value": value, "state": "unknown" if value is None else "fixture_known",
            "source_type": "synthetic_fixture", "source_ref": SOURCE}


def _maybe(rng, value, unknown=0.12):
    return None if rng.random() < unknown else value


def _extra(index, seed, category, values):
    """Attributes added in 0.6.0 from a separate stream, so earlier values and descriptions stay identical."""
    rng = random.Random(f"{seed}:{index}:v060")
    if category == "intercom":
        values["riders_max"] = _maybe(rng, rng.choice((2, 2, 4, 6, 8)))
        values["mesh_network"] = None if values["riders_max"] is None else values["riders_max"] >= 6
    if category in ("modular", "integral", "open"):
        values["pinlock_included"] = _maybe(rng, rng.random() < 0.3, 0.2)
        if values["pinlock_included"] and values.get("pinlock_ready") is False:
            values["pinlock_included"] = None  # Never contradict an existing value.


def _fitment(index, seed, category):
    """Invented compatibility rows for --fitment-demo."""
    rng = random.Random(f"{seed}:{index}:fit")
    if category not in FITTED or (category == "luggage" and rng.random() < 0.5):
        return []
    make, model, start, end = VEHICLES[rng.randrange(len(VEHICLES))]
    if rng.random() < 0.5:
        start = rng.randrange(start, end + 1)
    position = rng.choice(("front", "rear")) if category == "brake_pads" else None
    variant = "*" if rng.random() < 0.85 else "ABS"
    return [{"make": make, "model": model, "variant": variant, "year_from": start, "year_to": end,
             "position": position, "source_type": "synthetic_fixture", "source_ref": SOURCE}]


def product(index, seed=SEED, fitment=False):
    """One product; depends only on (index, seed), so prefixes are stable."""
    rng = random.Random(f"{seed}:{index}")
    categories = tuple(KINDS)
    category = categories[index % len(categories)]
    title, base, sizes, groups = KINDS[category]
    brand, code = BRANDS[rng.randrange(len(BRANDS))]
    model = f"{code}-{index:06d}"
    color = COLORS[rng.randrange(len(COLORS))]
    values = {"color": _maybe(rng, color, 0.03), "certification": None}
    if category in ("brake_pads", "chain_kit", "oil_filter", "battery"):
        values["fitment"] = None
    for group in groups:
        if group == "water":
            water = _maybe(rng, rng.choice(("waterproof", "water_resistant", "none")))
            values["water_protection"] = water
            values["water_protection_scope"] = "whole_product" if water and rng.random() < 0.8 else None
        elif group == "material":
            materials = _maybe(rng, rng.choice(MATERIALS))
            complete = materials is not None and rng.random() < 0.8
            values["materials"] = materials
            values["material_coverage_complete"] = True if complete else None
        elif group == "gender":
            values["gender"] = _maybe(rng, rng.choice(("men", "women", "unisex", "kids")), 0.2)
        elif group == "season":
            values["season"] = _maybe(rng, rng.choice(("summer", "winter", "mid_season", "all_season")), 0.2)
        else:
            values[group] = _maybe(rng, rng.random() < 0.4)
    _extra(index, seed, category, values)
    # The first rounds of every category land exactly on and around price limits.
    turn = index // len(categories)
    price = (BOUNDARY_PRICES[turn] if turn < len(BOUNDARY_PRICES)
             else max(90, base + 10 * rng.randrange(-20, 300)))
    described = [text for key, text in FEATURE_TEXT.items() if values.get(key) is True]
    description = f"Smyšlená testovací položka. {title} v provedení {color}."
    if described:
        description += " Výbava: " + ", ".join(described) + "."
    description += " Certifikace a kompatibilita s vozidlem nejsou uvedeny."
    pid = f"SYN-{index:06d}"
    variants = []
    count = 1 if sizes == (None,) else rng.randrange(2, 5)
    start = rng.randrange(len(sizes) - count + 1)
    for number, size in enumerate(sizes[start:start + count], 1):
        draw = rng.random()
        stock = None if draw < 0.15 else 0 if draw < 0.40 else rng.randrange(1, 20)
        variants.append({
            "id": f"{pid}-V{number:02d}", "sku": f"{pid}-V{number:02d}", "size": size,
            # Larger sizes may cost more, so price and size must be checked together.
            "price_czk": None if rng.random() < 0.02 else price + 100 * (number - 1),
            "stock_qty": stock})
    record = {"id": pid, "sku": pid, "ean": None, "name": f"{brand} {model} – {title} {color} [DEMO]",
              "brand": brand, "model": model, "category": category, "description": description,
              "source_type": "synthetic_fixture", "source_ref": SOURCE,
              "attributes": {k: _attribute(v) for k, v in values.items()}, "variants": variants}
    rows = _fitment(index, seed, category) if fitment else []
    if rows:
        record["fitment"] = rows
    return record


def write(directory, products=DEFAULT_PRODUCTS, seed=SEED, fitment=False):
    if not 1 <= products <= 1_000_000:
        raise ValueError("products must be 1–1000000")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    manifest = {"version": SOURCE, "seed": seed, "synthetic_only": True, "fitment_demo": fitment,
                "products": products,
                "variants": 0, "unknown_stock_variants": 0, "unknown_price_variants": 0,
                "categories": {}}
    with open(directory / "products.jsonl", "wb") as handle:
        for index in range(products):
            record = product(index, seed, fitment)
            line = (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode()
            handle.write(line)
            digest.update(line)
            manifest["categories"][record["category"]] = manifest["categories"].get(record["category"], 0) + 1
            manifest["variants"] += len(record["variants"])
            manifest["unknown_stock_variants"] += sum(v["stock_qty"] is None for v in record["variants"])
            manifest["unknown_price_variants"] += sum(v["price_czk"] is None for v in record["variants"])
    manifest["sha256"] = digest.hexdigest()
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate the synthetic fixture")
    parser.add_argument("--products", type=int, default=DEFAULT_PRODUCTS)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=DATA / "fixture")
    parser.add_argument("--fitment-demo", action="store_true", help="add invented compatibility rows")
    args = parser.parse_args(argv)
    print(json.dumps(write(args.out, args.products, args.seed, args.fitment_demo), ensure_ascii=False))


if __name__ == "__main__":
    main()
