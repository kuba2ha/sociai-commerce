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

SCHEMA_VERSION = 1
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
  source_ref TEXT NOT NULL);
CREATE TABLE variants(id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id),
  sku TEXT, size TEXT, price_czk REAL, stock_qty INTEGER);
CREATE INDEX variant_product ON variants(product_id);
CREATE TABLE attributes(product_id TEXT NOT NULL REFERENCES products(id), variant_id TEXT,
  key TEXT NOT NULL, value TEXT, state TEXT NOT NULL, source_type TEXT NOT NULL,
  source_ref TEXT NOT NULL);
CREATE INDEX attribute_product ON attributes(product_id);
CREATE TABLE fitment(product_id TEXT NOT NULL REFERENCES products(id), make TEXT NOT NULL,
  model TEXT NOT NULL, variant TEXT NOT NULL, year_from INTEGER NOT NULL,
  year_to INTEGER NOT NULL, position TEXT, source_type TEXT NOT NULL,
  source_ref TEXT NOT NULL);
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


def _attributes(raw):
    """Validate {key: {value, state, source_type, source_ref}}."""
    rows = []
    for key, a in (raw or {}).items():
        if not isinstance(a, dict) or a.get("source_type") not in SOURCE_TYPES:
            raise ValueError("attribute without provenance: " + str(key))
        value = a.get("value")
        state = a.get("state", "unknown")
        if value is None:
            state = "unknown"
        rows.append((key, None if value is None else json.dumps(value, ensure_ascii=False),
                     state, a["source_type"], _required(a, "source_ref")))
    return rows


def _insert(db, record):
    pid = _required(record, "id")
    category = record.get("category")
    if category not in CATEGORIES:
        category = "unknown"
    source_type = record.get("source_type")
    db.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
        pid, _text(record.get("sku")) or None, _text(record.get("ean")) or None,
        _required(record, "name"), _text(record.get("brand")), _text(record.get("model")),
        category, _text(record.get("description")), _text(record.get("url")),
        source_type, _required(record, "source_ref")))
    db.executemany("INSERT INTO attributes VALUES (?,NULL,?,?,?,?,?)",
                   [(pid,) + a for a in _attributes(record.get("attributes"))])
    variants = record.get("variants") or []
    for v in variants:
        vid = _required(v, "id")
        db.execute("INSERT INTO variants VALUES (?,?,?,?,?,?)", (
            vid, pid, _text(v.get("sku")) or None, _text(v.get("size")) or None,
            _price(v.get("price_czk")), _stock(v.get("stock_qty"))))
        db.executemany("INSERT INTO attributes VALUES (?,?,?,?,?,?,?)",
                       [(pid, vid) + a for a in _attributes(v.get("attributes"))])
    for f in record.get("fitment") or []:
        if f.get("source_type") not in SOURCE_TYPES:
            raise ValueError("fitment without provenance")
        if type(f.get("year_from")) is not int or type(f.get("year_to")) is not int:
            raise ValueError("fitment without exact years")
        db.execute("INSERT INTO fitment VALUES (?,?,?,?,?,?,?,?,?)", (
            pid, _required(f, "make"), _required(f, "model"), _required(f, "variant"),
            f["year_from"], f["year_to"], _text(f.get("position")) or None,
            f["source_type"], _required(f, "source_ref")))
    return len(variants)


def dataset_of(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as c:
        return c.execute("SELECT value FROM meta WHERE key='dataset'").fetchone()[0]


def build(records, target, dataset):
    """Write a new database and atomically replace target only when all rows pass."""
    if dataset not in FACT_SOURCES:
        raise ValueError("unknown dataset class")
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and dataset_of(target) != dataset:
        raise ValueError("synthetic and actual-reference data must use separate databases")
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
                    kind = record.get("source_type")
                    if kind not in SOURCE_TYPES or (dataset == SYNTHETIC) != (kind == "synthetic_fixture"):
                        raise ValueError("source type does not belong to " + dataset)
                    counts["variants"] += _insert(db, record)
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


def load(path):
    """Read-only load into memory. Returns (dataset, products)."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Discovery Next database not found: {path}")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        dataset = db.execute("SELECT value FROM meta WHERE key='dataset'").fetchone()[0]
        allowed = FACT_SOURCES[dataset]
        products = {}
        for row in db.execute("SELECT id,sku,ean,name,brand,model,category,description,url,"
                              "source_type,source_ref FROM products"):
            keys = ("id", "sku", "ean", "name", "brand", "model", "category",
                    "description", "url", "source_type", "source_ref")
            products[row[0]] = dict(zip(keys, row)) | {"facts": {}, "variants": []}
        for pid, vid, sku, size, price, stock in db.execute(
                "SELECT product_id,id,sku,size,price_czk,stock_qty FROM variants ORDER BY rowid"):
            products[pid]["variants"].append(
                {"id": vid, "sku": sku, "size": size, "price_czk": price, "stock_qty": stock})
        for pid, key, value, state, source_type, source_ref in db.execute(
                "SELECT product_id,key,value,state,source_type,source_ref FROM attributes "
                "WHERE variant_id IS NULL"):
            if value is not None and state in KNOWN_STATES and source_type in allowed:
                products[pid]["facts"][key] = (json.loads(value), source_type, source_ref)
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
    "fixture": (fixture_records, SYNTHETIC, DATA / "synthetic.sqlite3"),
    "moto-lab": (moto_lab_records, SYNTHETIC, DATA / "moto-lab.sqlite3"),
    "snapshot": (snapshot_records, ACTUAL, DATA / "actual-reference.sqlite3"),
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
