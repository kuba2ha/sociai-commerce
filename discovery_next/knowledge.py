"""Product/variant knowledge store with provenance, and its local importers.

One database holds exactly one dataset class: "synthetic" or "actual_reference".
A value counts as a fact only when its state says it is known and its source
type is allowed for that dataset. Everything else is unknown, never false.

Usage: python -m discovery_next.knowledge --source fixture --input DIR --db FILE
"""
import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import discovery as d
from . import DATA

SCHEMA_VERSION = 3
SYNTHETIC, ACTUAL = "synthetic", "actual_reference"

CATEGORIES = (
    "modular", "integral", "open", "offroad_helmet", "jacket", "pants", "gloves",
    "boots", "base_layer", "neck_warmer", "balaclava", "rainwear", "protector",
    "suit", "intercom", "navigation", "luggage", "lock", "cover", "oil", "tyre",
    "oil_filter", "air_filter", "brake_pads", "chain_kit", "battery",
    "windscreen", "mount", "cleaner", "tool", "unknown",
)
HELMETS = ("modular", "integral", "open", "offroad_helmet")
# Choosing these without exact vehicle data can be unsafe.
PART_CATEGORIES = frozenset((
    "brake_pads", "chain_kit", "oil_filter", "air_filter", "battery",
    "windscreen", "mount", "tyre",
))
# llm_candidate is stored for review but is never a fact.
SOURCE_TYPES = ("feed", "manufacturer", "reviewed_enrichment", "synthetic_fixture",
                "public_snapshot", "llm_candidate")
FACT_SOURCES = {
    SYNTHETIC: frozenset(("synthetic_fixture",)),
    ACTUAL: frozenset(("feed", "manufacturer", "reviewed_enrichment", "public_snapshot")),
}
KNOWN_STATES = frozenset(("known", "fixture_known"))


def default_db(name):
    """Versioned file name, so a schema change never overwrites an older database."""
    return DATA / f"{name}-v{SCHEMA_VERSION}.sqlite3"


# Types of the attributes the verifier reads. Other keys are stored but never used.
BOOLEAN_KEYS = frozenset((
    "material_coverage_complete", "genuine_leather", "insulated", "heated", "pinlock_ready",
    "pinlock_included", "sun_visor", "glasses_ready", "bluetooth", "mesh", "breathable",
    "mesh_network",
))
INT_KEYS = frozenset(("riders_max",))
AVAILABILITY = frozenset(("in_stock", "out_of_stock", "on_order"))
MAX_IMAGES = 20
ENUM_KEYS = {
    "gender": frozenset(("men", "women", "unisex", "kids")),
    "season": frozenset(("summer", "winter", "mid_season", "all_season")),
    "water_protection": frozenset(("waterproof", "water_resistant", "none")),
}
TEXT_KEYS = frozenset(("color", "shell_material", "water_protection_scope"))
TEXT_LIST_KEYS = frozenset(("materials",))
# Only exact category names from a shop breadcrumb; anything else stays unknown.
BREADCRUMB_PREFIXES = (
    ("rukavice", "gloves"), ("bundy", "jacket"), ("kalhoty", "pants"),
    ("boty", "boots"), ("vyklopne", "modular"), ("integralni", "integral"),
    ("otevrene", "open"), ("kombinezy", "suit"), ("chranice", "protector"),
)

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE products(id TEXT PRIMARY KEY, sku TEXT, ean TEXT, name TEXT NOT NULL,
  brand TEXT NOT NULL, model TEXT NOT NULL, category TEXT NOT NULL,
  description TEXT NOT NULL, url TEXT NOT NULL, source_type TEXT NOT NULL,
  source_ref TEXT NOT NULL, mpn TEXT, name_alt TEXT NOT NULL DEFAULT '',
  images TEXT NOT NULL DEFAULT '[]', content_hash TEXT NOT NULL DEFAULT '');
CREATE TABLE variants(id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id),
  sku TEXT, size TEXT, price_czk REAL, stock_qty INTEGER, source_type TEXT NOT NULL,
  source_ref TEXT NOT NULL, ean TEXT, mpn TEXT, availability TEXT, delivery_days INTEGER);
CREATE INDEX variant_product ON variants(product_id);
CREATE TABLE attributes(product_id TEXT NOT NULL REFERENCES products(id), variant_id TEXT,
  key TEXT NOT NULL, value TEXT, state TEXT NOT NULL, source_type TEXT NOT NULL,
  source_ref TEXT NOT NULL);
CREATE INDEX attribute_product ON attributes(product_id);
CREATE TABLE fitment(product_id TEXT NOT NULL REFERENCES products(id), make TEXT NOT NULL,
  model TEXT NOT NULL, variant TEXT NOT NULL, year_from INTEGER NOT NULL,
  year_to INTEGER NOT NULL, position TEXT, source_type TEXT NOT NULL,
  source_ref TEXT NOT NULL);
CREATE INDEX fitment_product ON fitment(product_id);
"""


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _required(record, key):
    value = _text(record.get(key))
    if not value:
        raise ValueError("missing " + key)
    return value


def _price(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("invalid price")
    return float(value)


def _stock(value):
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError("invalid stock")
    return value


def _optional_text(value, key):
    if value is not None and not isinstance(value, str):
        raise ValueError("invalid " + key)
    return _text(value) or None


def _valid(key, value):
    if key in BOOLEAN_KEYS:
        return type(value) is bool
    # Words outside an ENUM_KEYS vocabulary are stored; the verifier treats them as unknown.
    if key in INT_KEYS:
        return type(value) is int and 1 <= value <= 1000
    if key in TEXT_KEYS or key in ENUM_KEYS:
        return bool(_text(value))
    if key in TEXT_LIST_KEYS:
        return isinstance(value, list) and bool(value) and all(_text(v) for v in value)
    if key == "certification":
        values = value if isinstance(value, list) else [value]
        return bool(values) and all(_text(v) for v in values)
    return True


def _attributes(raw, dataset):
    """Validate {key: claim or [claims]}; a claim is {value, state, source_type, source_ref}."""
    rows = []
    for key, claims in (raw or {}).items():
        for a in claims if isinstance(claims, list) else [claims]:
            if not isinstance(a, dict) or a.get("source_type") not in SOURCE_TYPES:
                raise ValueError("attribute without provenance: " + str(key))
            value = a.get("value")
            state = a.get("state", "unknown")
            if value is None:
                state = "unknown"
            # Only a value that would become a fact has to be well formed.
            elif state in KNOWN_STATES and a["source_type"] in FACT_SOURCES[dataset] and not _valid(key, value):
                raise ValueError("invalid value of attribute " + str(key))
            rows.append((key, None if value is None else json.dumps(value, ensure_ascii=False),
                         state, a["source_type"], _required(a, "source_ref")))
    return rows


def _variant(v, pid, source_type, source_ref, dataset):
    """A variant may name its own source; unknown state keeps price, size and stock unknown."""
    own = v.get("source_type", source_type)
    if own not in FACT_SOURCES[dataset]:
        raise ValueError("variant source cannot supply facts: " + str(own))
    state = v.get("state", "known")
    if state not in KNOWN_STATES | {"unknown"}:
        raise ValueError("invalid variant state")
    size, price, stock = _optional_text(v.get("size"), "size"), _price(v.get("price_czk")), _stock(v.get("stock_qty"))
    availability, days = v.get("availability"), v.get("delivery_days")
    if availability is not None and availability not in AVAILABILITY:
        raise ValueError("invalid availability")
    if days is not None and (type(days) is not int or not 0 <= days <= 365):
        raise ValueError("invalid delivery_days")
    if state == "unknown":
        size = price = stock = availability = days = None
    return (_required(v, "id"), pid, _optional_text(v.get("sku"), "sku"), size, price, stock,
            own, _text(v.get("source_ref")) or source_ref, _optional_text(v.get("ean"), "ean"),
            _optional_text(v.get("mpn"), "mpn"), availability, days)


def _images(value):
    """Only absolute http(s) links; the page never builds a URL from other text."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_IMAGES:
        raise ValueError("invalid images")
    for url in value:
        if not isinstance(url, str) or not url.startswith(("https://", "http://")) or len(url) > 1000 \
                or any(c in url for c in " \"'<>\\"):
            raise ValueError("invalid image url")
    return list(dict.fromkeys(value))


def content_hash(record):
    """Fingerprint of one input record; an unchanged record is not rewritten."""
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _insert(db, record, dataset):
    pid = _required(record, "id")
    category = record.get("category")
    if category not in CATEGORIES:
        category = "unknown"
    source_type, source_ref = record.get("source_type"), _required(record, "source_ref")
    db.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        pid, _optional_text(record.get("sku"), "sku"), _optional_text(record.get("ean"), "ean"),
        _required(record, "name"), _text(record.get("brand")), _text(record.get("model")),
        category, _text(record.get("description")), _text(record.get("url")),
        source_type, source_ref, _optional_text(record.get("mpn"), "mpn"), _text(record.get("name_alt")),
        json.dumps(_images(record.get("images"))), content_hash(record)))
    db.executemany("INSERT INTO attributes VALUES (?,NULL,?,?,?,?,?)",
                   [(pid,) + a for a in _attributes(record.get("attributes"), dataset)])
    variants = record.get("variants") or []
    for v in variants:
        row = _variant(v, pid, source_type, source_ref, dataset)
        db.execute("INSERT INTO variants VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", row)
        db.executemany("INSERT INTO attributes VALUES (?,?,?,?,?,?,?)",
                       [(pid, row[0]) + a for a in _attributes(v.get("attributes"), dataset)])
    for f in record.get("fitment") or []:
        if f.get("source_type") not in SOURCE_TYPES:
            raise ValueError("fitment without provenance")
        if type(f.get("year_from")) is not int or type(f.get("year_to")) is not int \
                or not 1900 <= f["year_from"] <= f["year_to"] <= 2100:
            raise ValueError("fitment without exact years")
        if f.get("position") not in (None, "", "front", "rear"):
            raise ValueError("invalid fitment position")
        db.execute("INSERT INTO fitment VALUES (?,?,?,?,?,?,?,?,?)", (
            pid, _required(f, "make"), _required(f, "model"), _required(f, "variant"),
            f["year_from"], f["year_to"], _text(f.get("position")) or None,
            f["source_type"], _required(f, "source_ref")))
    return len(variants)


def _meta(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as c:
        return dict(c.execute("SELECT key, value FROM meta"))


def dataset_of(path):
    return _meta(path)["dataset"]


def build(records, target, dataset):
    """Write a new database and atomically replace target only when all rows pass."""
    if dataset not in FACT_SOURCES:
        raise ValueError("unknown dataset class")
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        if dataset_of(target) != dataset:
            raise ValueError("synthetic and actual-reference data must use separate databases")
        if _meta(target).get("schema_version") != str(SCHEMA_VERSION):
            raise ValueError("existing database has another schema; keep it and choose a new file name")
    handle, temp = tempfile.mkstemp(prefix="next-", suffix=".sqlite3", dir=target.parent)
    os.close(handle)
    counts = {"products": 0, "variants": 0}
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO meta VALUES (?,?)", (
                ("dataset", dataset), ("schema_version", str(SCHEMA_VERSION))))
            for number, record in enumerate(records, 1):
                try:
                    # Core fields become facts, so only a fact source may supply a product.
                    if record.get("source_type") not in FACT_SOURCES[dataset]:
                        raise ValueError("source type does not belong to " + dataset)
                    counts["variants"] += _insert(db, record, dataset)
                    counts["products"] += 1
                except (ValueError, KeyError, TypeError, AttributeError, sqlite3.IntegrityError) as error:
                    raise ValueError(f"record {number}: {error}") from error
            if not counts["products"]:
                raise ValueError("no products")
            db.commit()
        os.replace(temp, target)
    finally:
        Path(temp).unlink(missing_ok=True)
    return counts | {"dataset": dataset}


def update(records, target, dataset, full=False):
    """Incremental import into an existing database of the same class and schema.

    Changed records are replaced, unchanged ones (same content hash) are left
    alone. With full=True the input is a complete snapshot and products missing
    from it are removed. One transaction: a bad record changes nothing.
    """
    target = Path(target)
    if not target.is_file():
        return build(records, target, dataset) | {"added": None, "mode": "new"}
    meta = _meta(target)
    if meta.get("dataset") != dataset:
        raise ValueError("synthetic and actual-reference data must use separate databases")
    if meta.get("schema_version") != str(SCHEMA_VERSION):
        raise ValueError("existing database has another schema; keep it and choose a new file name")
    counts = {"added": 0, "changed": 0, "unchanged": 0, "removed": 0, "dataset": dataset, "mode": "update"}
    with closing(sqlite3.connect(target)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        known = dict(db.execute("SELECT id, content_hash FROM products"))
        seen = set()
        try:
            for number, record in enumerate(records, 1):
                try:
                    pid = _required(record, "id")
                    if pid in seen:
                        raise ValueError("duplicate id " + pid)
                    seen.add(pid)
                    if record.get("source_type") not in FACT_SOURCES[dataset]:
                        raise ValueError("source type does not belong to " + dataset)
                    if known.get(pid) == content_hash(record):
                        counts["unchanged"] += 1
                        continue
                    if pid in known:
                        _delete(db, [pid])
                    _insert(db, record, dataset)
                    counts["changed" if pid in known else "added"] += 1
                except (ValueError, KeyError, TypeError, AttributeError, sqlite3.IntegrityError) as error:
                    raise ValueError(f"record {number}: {error}") from error
            if full:
                gone = sorted(set(known) - seen)
                if gone and len(gone) == len(known):
                    raise ValueError("snapshot would remove every product; refused")
                _delete(db, gone)
                counts["removed"] = len(gone)
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return counts


def _delete(db, ids):
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ",".join("?" * len(chunk))
        for table, column in (("attributes", "product_id"), ("fitment", "product_id"),
                              ("variants", "product_id"), ("products", "id")):
            db.execute(f"DELETE FROM {table} WHERE {column} IN ({marks})", chunk)


def _canonical(key, value):
    """Comparable form, so only real disagreements count as conflicts."""
    def one(v):
        return d.norm(v) if isinstance(v, str) else v
    if isinstance(value, list):
        value = sorted({json.dumps(one(v), sort_keys=True) for v in value})
    else:
        value = one(value)
    return json.dumps(value, sort_keys=True)


def _resolve(product, claims, variant_claims):
    """Product facts from allowed claims. Disagreement makes a fact unknown, never a guess."""
    conflicts = set()
    for key, found in claims.items():
        if len(found) == 1 and key not in variant_claims:
            product["facts"][key] = found[0]
            continue
        values = {_canonical(key, value) for value, _type, _ref in found}
        # A product-level value contradicted by any variant does not hold for the product.
        values |= {_canonical(key, value) for value in variant_claims.get(key, ())}
        if len(values) == 1:
            product["facts"][key] = found[0]
        else:
            conflicts.add(key)
    facts = product["facts"]
    materials, leather = facts.get("materials"), facts.get("genuine_leather")
    if materials and leather:
        listed = "genuine_leather" in materials[0]
        complete = facts.get("material_coverage_complete", (False,))[0] is True
        if (listed and leather[0] is False) or (not listed and complete and leather[0] is True):
            conflicts |= {"materials", "genuine_leather", "material_coverage_complete"}
    for key in conflicts:
        facts.pop(key, None)
    product["conflicts"] = sorted(conflicts)


def load(path):
    """Read-only load into memory. Returns (dataset, products)."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Discovery Next database not found: {path}")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        meta = dict(db.execute("SELECT key, value FROM meta"))
        if meta.get("schema_version") != str(SCHEMA_VERSION):
            raise ValueError(f"Database schema is not {SCHEMA_VERSION}; import the data again")
        dataset = meta["dataset"]
        allowed = FACT_SOURCES[dataset]
        products = {}
        for row in db.execute("SELECT id,sku,ean,name,brand,model,category,description,url,"
                              "source_type,source_ref,mpn,name_alt,images FROM products"):
            keys = ("id", "sku", "ean", "name", "brand", "model", "category",
                    "description", "url", "source_type", "source_ref", "mpn", "name_alt")
            if row[9] not in allowed:
                raise ValueError("product from a source that cannot supply facts: " + row[0])
            products[row[0]] = dict(zip(keys, row)) | {"images": json.loads(row[13]), "facts": {}, "variants": [],
                                                       "fitment": []}
        for pid, vid, sku, size, price, stock, ean, mpn, availability, days in db.execute(
                "SELECT product_id,id,sku,size,price_czk,stock_qty,ean,mpn,availability,delivery_days "
                "FROM variants ORDER BY rowid"):
            products[pid]["variants"].append(
                {"id": vid, "sku": sku, "size": size, "price_czk": price, "stock_qty": stock, "ean": ean,
                 "mpn": mpn, "availability": availability, "delivery_days": days})
        for pid, make, model, variant, start, end, position, source_type in db.execute(
                "SELECT product_id,make,model,variant,year_from,year_to,position,source_type FROM fitment "
                "ORDER BY rowid"):
            if source_type in allowed:  # Compatibility is a fact only from an allowed source.
                products[pid]["fitment"].append({"make": make, "model": model, "variant": variant,
                                                 "year_from": start, "year_to": end, "position": position or None})
        claims, variant_claims = {}, {}
        for pid, vid, key, value, state, source_type, source_ref in db.execute(
                "SELECT product_id,variant_id,key,value,state,source_type,source_ref FROM attributes "
                "ORDER BY rowid"):
            if value is None or state not in KNOWN_STATES or source_type not in allowed:
                continue
            if vid is None:
                claims.setdefault(pid, {}).setdefault(key, []).append(
                    (json.loads(value), source_type, source_ref))
            else:
                variant_claims.setdefault(pid, {}).setdefault(key, []).append(json.loads(value))
        for pid, product in products.items():
            _resolve(product, claims.get(pid, {}), variant_claims.get(pid, {}))
    return dataset, list(products.values())


def read_jsonl(path):
    with open(path, encoding="utf-8-sig") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def fixture_records(directory):
    """Output of discovery_next.generate."""
    return read_jsonl(Path(directory) / "products.jsonl")


def moto_lab_records(directory):
    """Optional local SOCIAI-Moto-Lab fixture (products.jsonl + variants.jsonl)."""
    directory = Path(directory)
    variants = {}
    for v in read_jsonl(directory / "variants.jsonl"):
        if v.get("source_kind") != "synthetic_fixture":
            raise ValueError("Moto-Lab variant is not marked synthetic")
        variants.setdefault(v["product_id"], []).append({
            "id": v["id"], "sku": v.get("sku"), "size": v.get("size"),
            "price_czk": v.get("price_czk"), "stock_qty": v.get("stock_qty"),
            "attributes": v.get("attributes")})
    for p in read_jsonl(directory / "products.jsonl"):
        yield {**p, "source_type": p.get("source_kind"), "url": p.get("product_url"),
               "variants": variants.pop(p["id"], [])}
    if variants:
        raise ValueError("variants without a product")


def snapshot_records(directory):
    """Optional local public snapshot / real seed: titles and categories only.

    Offers and variants in that format are unparsed, so price, size and stock
    stay unknown. Descriptions are kept as text and never become facts.
    """
    for r in read_jsonl(Path(directory) / "products.jsonl"):
        if r.get("source_kind") != "public_snapshot":
            raise ValueError("expected public_snapshot records")
        url = _required(r, "source_url")
        category = "unknown"
        for crumb in r.get("breadcrumbs") or []:
            text = d.norm(crumb)
            for prefix, key in BREADCRUMB_PREFIXES:
                if text.startswith(prefix):
                    category = key
        yield {"id": "SNAP-" + hashlib.sha256(url.encode()).hexdigest()[:16],
               "sku": r.get("sku"), "name": r.get("title"), "brand": r.get("brand"),
               "category": category, "description": r.get("description_text"),
               "url": url, "source_type": "public_snapshot",
               "source_ref": _required(r, "captured_at_utc"), "variants": []}


ADAPTERS = {
    "fixture": (fixture_records, SYNTHETIC, default_db("synthetic")),
    "moto-lab": (moto_lab_records, SYNTHETIC, default_db("moto-lab")),
    "snapshot": (snapshot_records, ACTUAL, default_db("actual-reference")),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Import local data into Discovery Next")
    parser.add_argument("--source", choices=sorted(ADAPTERS), required=True)
    parser.add_argument("--input", type=Path, required=True, help="directory with JSONL files")
    parser.add_argument("--db", type=Path)
    args = parser.parse_args(argv)
    adapter, dataset, default_db = ADAPTERS[args.source]
    if not (args.input / "products.jsonl").is_file():
        print(f"Data nenalezena: {args.input / 'products.jsonl'} – nic nebylo importováno.")
        return 2
    target = args.db or default_db
    print(json.dumps(build(adapter(args.input), target, dataset) | {"db": str(target)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # redirected Windows output is not UTF-8
    raise SystemExit(main())
