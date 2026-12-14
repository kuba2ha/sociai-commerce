"""Authorized catalogue imports: Heureka-style XML feed and MotoVšem BSADMIN Excel exports.

Both produce ordinary knowledge records (dataset actual_reference, source_type
"feed"), so every fact still passes knowledge.build/update validation. Nothing
here guesses: a value that is not stated in the input stays unknown, and every
skipped row or conflict is counted in the report.

    python -m discovery_next.feeds heureka --input feed.xml [--db PATH] [--full] [--report OUT]
    python -m discovery_next.feeds motovsem --cz export_CZ.xlsx [--sk export_SK.xlsx] --category integral|auto ...

Real exports stay in data/ (ignored by Git). Never commit them.
"""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from . import knowledge

SOURCE = "feed"
MAX_TEXT = 20000
# Last breadcrumb segment (normalized) -> category. Order matters: first match wins.
CATEGORY_WORDS = (
    ("vyklop", "modular"), ("flip", "modular"), ("integral", "integral"), ("otevren", "open"),
    ("otvoren", "open"), ("jet", "open"), ("enduro helm", "offroad_helmet"), ("cross helm", "offroad_helmet"),
    ("helm", "integral_or_unknown"), ("prilb", "integral_or_unknown"),
    ("bund", "jacket"), ("kalhot", "pants"), ("nohavic", "pants"), ("rukavic", "gloves"),
    ("boty", "boots"), ("obuv", "boots"), ("topank", "boots"), ("funkcni prad", "base_layer"),
    ("termopradl", "base_layer"), ("nakrcnik", "neck_warmer"), ("kukl", "balaclava"),
    ("plastenk", "rainwear"), ("nepromokav", "rainwear"), ("chranic", "protector"),
    ("kombinez", "suit"), ("interkom", "intercom"), ("komunikator", "intercom"), ("navigac", "navigation"),
    ("kufr", "luggage"), ("brasn", "luggage"), ("batoh", "luggage"), ("zamk", "lock"), ("plachta", "cover"),
    ("olejovy filtr", "oil_filter"), ("olejove filtr", "oil_filter"), ("vzduchov", "air_filter"),
    ("oleje", "oil"), ("olej", "oil"), ("pneu", "tyre"), ("brzdov", "brake_pads"),
    ("retez", "chain_kit"), ("bateri", "battery"), ("akumulator", "battery"), ("plexi", "windscreen"),
    ("drzak", "mount"), ("cistic", "cleaner"), ("naradi", "tool"),
)
COLORS = {"cerna": "černá", "bila": "bílá", "modra": "modrá", "seda": "šedá", "cervena": "červená",
          "zelena": "zelená", "zluta": "žlutá", "oranzova": "oranžová", "black": "černá", "white": "bílá"}
GENDER = {"panske": "men", "panska": "men", "pansky": "men", "muzi": "men", "damske": "women", "damska": "women",
          "damsky": "women", "zeny": "women", "detske": "kids", "detska": "kids", "unisex": "unisex"}


def norm(text):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


def plain_text(markup):
    """HTML description to plain text. No markup is ever stored or rendered."""
    text = re.sub(r"(?is)<(script|style|iframe|object)\b.*?</\1\s*>", " ", str(markup or ""))
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]*>", " ", text))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()[:MAX_TEXT]


def category_of(breadcrumb):
    """(category, reason). An unclear helmet type stays unknown; we do not guess integral."""
    last = norm(str(breadcrumb or "").replace(">", "|").split("|")[-1])
    for word, category in CATEGORY_WORDS:
        if word in last:
            return ("unknown", "helmet type not stated") if category == "integral_or_unknown" else (category, "")
    return "unknown", "category not mapped"


def claim(value, ref):
    return {"value": value, "state": "known", "source_type": SOURCE, "source_ref": ref}


def _url(value):
    value = (value or "").strip()
    return value if value.startswith(("https://", "http://")) and len(value) <= 1000 and not re.search(
        r"[\s\"'<>\\]", value) else ""


def _price(value):
    value = (value or "").strip().replace(" ", "").replace(",", ".")
    try:
        price = float(value)
    except ValueError:
        return None
    return price if 0 <= price < 10_000_000 else None


class Report(dict):
    def __init__(self):
        super().__init__(rows=0, products=0, variants=0, skipped=[], duplicates=[], ean_conflicts=[],
                         unknown_category=0, missing={"price": 0, "availability": 0, "url": 0, "images": 0})

    def skip(self, row, reason):
        if len(self["skipped"]) < 200:
            self["skipped"].append({"row": row, "reason": reason})
        self["skipped_count"] = self.get("skipped_count", 0) + 1


def _group(items, report, ref):
    """Master cards from rows that share a group id; first id wins, duplicates are reported."""
    groups, seen, eans = {}, set(), {}
    for item in items:
        if item["id"] in seen:
            report["duplicates"].append(item["id"])
            continue
        seen.add(item["id"])
        if item.get("ean"):
            owner = eans.setdefault(item["ean"], item["group"])
            if owner != item["group"]:
                report["ean_conflicts"].append({"ean": item["ean"], "groups": [owner, item["group"]]})
        groups.setdefault(item["group"], []).append(item)
    for gid, rows in groups.items():
        head = rows[0]
        category, _reason = category_of(head.get("breadcrumb"))
        if category == "unknown":
            report["unknown_category"] += 1
        attributes = {}
        colors = {r.get("color") for r in rows if r.get("color")}
        if len(colors) == 1:  # One master card can only state one colour.
            attributes["color"] = claim(colors.pop(), ref)
        if head.get("gender"):
            attributes["gender"] = claim(head["gender"], ref)
        for key in ("pinlock_included", "pinlock_ready", "sun_visor"):
            if head.get(key) is not None:
                attributes[key] = claim(head[key], ref)
        variants = []
        for r in rows:
            variant = {"id": r["id"], "sku": r.get("sku"), "ean": r.get("ean"), "mpn": r.get("mpn"),
                       "size": r.get("size"), "price_czk": r.get("price"), "stock_qty": None,
                       "availability": r.get("availability"), "delivery_days": r.get("delivery_days")}
            variants.append(variant)
            for key, value in (("price", r.get("price")), ("availability", r.get("availability"))):
                if value is None:
                    report["missing"][key] += 1
        images = list(dict.fromkeys(u for r in rows for u in r.get("images", ()) if u))[:knowledge.MAX_IMAGES]
        report["missing"]["url"] += not head.get("url")
        report["missing"]["images"] += not images
        report["products"] += 1
        report["variants"] += len(variants)
        yield {"id": str(gid), "sku": head.get("group_sku") or None, "ean": None, "mpn": head.get("mpn"),
               "name": head["name"], "name_alt": head.get("name_alt", ""), "brand": head.get("brand", ""),
               "model": head.get("model", ""), "category": category, "description": head.get("description", ""),
               "url": head.get("url", ""), "images": images, "source_type": SOURCE, "source_ref": ref,
               "attributes": attributes, "variants": variants}


# --- Heureka-style XML -------------------------------------------------------
def _safe_xml(path):
    with open(path, "rb") as handle:
        head = handle.read(8192)
    if b"<!DOCTYPE" in head.upper() or b"<!ENTITY" in head.upper():
        raise ValueError("feed with DOCTYPE or ENTITY is refused")


def heureka_items(path, report):
    _safe_xml(path)
    number = 0
    for _event, element in ET.iterparse(path, events=("end",)):
        if element.tag.rsplit("}", 1)[-1] != "SHOPITEM":
            continue
        number += 1
        report["rows"] += 1
        get = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in element}
        params = {}
        for param in element.iter():
            if param.tag.rsplit("}", 1)[-1] == "PARAM":
                fields = {c.tag.rsplit("}", 1)[-1]: (c.text or "").strip() for c in param}
                params[norm(fields.get("PARAM_NAME"))] = fields.get("VAL", "")
        images = [_url(get.get("IMGURL"))] + [_url(c.text) for c in element
                                               if c.tag.rsplit("}", 1)[-1] == "IMGURL_ALTERNATIVE"]
        element.clear()
        item_id = get.get("ITEM_ID", "")
        name = get.get("PRODUCTNAME") or get.get("PRODUCT") or ""
        if not re.fullmatch(r"[A-Za-z0-9._\-]{1,64}", item_id) or not name:
            report.skip(number, "missing or invalid ITEM_ID or PRODUCTNAME")
            continue
        delivery = get.get("DELIVERY_DATE", "")
        days = int(delivery) if delivery.isdigit() and int(delivery) <= 365 else None
        color = COLORS.get(norm(params.get("barva", "")))
        yield {"id": item_id, "group": get.get("ITEMGROUP_ID") or item_id, "name": name[:300],
               "brand": get.get("MANUFACTURER", "")[:120], "description": plain_text(get.get("DESCRIPTION")),
               "url": _url(get.get("URL")), "images": [u for u in images if u], "price": _price(get.get("PRICE_VAT")),
               "ean": get.get("EAN") if re.fullmatch(r"\d{8,14}", get.get("EAN", "")) else None,
               "mpn": get.get("PRODUCTNO") or None, "sku": item_id, "size": (params.get("velikost") or params.get(
                   "size") or None), "color": color, "gender": GENDER.get(norm(params.get("pohlavi", ""))),
               "breadcrumb": get.get("CATEGORYTEXT", ""),
               # DELIVERY_DATE 0 means in stock in the Heureka format; a number of days means on order.
               "availability": None if days is None else ("in_stock" if days == 0 else "on_order"),
               "delivery_days": days}


def heureka_records(path, report=None):
    report = report if report is not None else Report()
    return _group(heureka_items(path, report), report, f"heureka:{Path(path).name}")


# --- MotoVšem BSADMIN Excel -------------------------------------------------
HEADERS = {
    "nazev": ("nazevcz", "nazevsk", "nazovsk", "nazov", "nazev", "name"),
    "pn": ("textpncz", "textpnsk", "pn", "kod"), "ean": ("ean",),
    "vyrobce": ("vyrobce", "vyrobca", "znacka"), "idv": ("idvirtualni", "idvirtualny"), "id": ("id",),
    "model": ("model",), "html": ("htmlcz", "htmlsk", "1eshoppopiscz", "1eshoppopissk", "eshoppopis", "popis"),
    "velikost": ("velikost", "velkost", "size"), "material": ("material", "materialskorepiny"),
    "barva": ("barva", "zakladnibarva", "farba", "zakladnafarba"), "pinlock": ("pinlock",),
    "clona": ("slunecniclona", "slnecnaclona"),
}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _cell_index(ref):
    letters = re.match(r"[A-Z]+", ref)[0]
    number = 0
    for c in letters:
        number = number * 26 + ord(c) - 64
    return number - 1


def xlsx_rows(path):
    """Rows of the first worksheet as lists of strings. Standard library only."""
    with zipfile.ZipFile(path) as book:
        names = book.namelist()
        for name in names:
            info = book.getinfo(name)
            if info.file_size > 200 * 1024 * 1024:
                raise ValueError("worksheet too large")
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(book.read("xl/sharedStrings.xml")).iter(NS + "si"):
                shared.append("".join(t.text or "" for t in si.iter(NS + "t")))
        sheet = sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))[0]
        with book.open(sheet) as handle:
            for _event, row in ET.iterparse(handle):
                if row.tag != NS + "row":
                    continue
                values = {}
                for cell in row.iter(NS + "c"):
                    kind, value = cell.get("t"), cell.find(NS + "v")
                    if kind == "inlineStr":
                        text = "".join(t.text or "" for t in cell.iter(NS + "t"))
                    elif value is None:
                        text = ""
                    elif kind == "s":
                        text = shared[int(value.text)]
                    else:
                        text = value.text or ""
                    values[_cell_index(cell.get("r"))] = text
                row.clear()
                yield [values.get(i, "") for i in range(max(values) + 1)] if values else []


def _columns(header):
    keys = [re.sub(r"[^a-z0-9]", "", norm(h)) for h in header]
    out = {}
    for field, names in HEADERS.items():
        for i, key in enumerate(keys):
            if key in names and field not in out:
                out[field] = i
    return out


def _sheet(path):
    rows = xlsx_rows(path)
    header = next(rows, [])
    columns = _columns(header)
    missing = [f for f in ("nazev", "id", "idv") if f not in columns]
    if missing:
        raise ValueError("export is missing columns: " + ", ".join(missing))
    for number, row in enumerate(rows, 2):
        cell = {f: (row[i].strip() if i < len(row) else "") for f, i in columns.items()}
        if any(cell.values()):
            yield number, cell


def _pinlock(text):
    text = norm(text)
    if not text:
        return None, None
    if re.search(r"\b(?:v baleni|soucasti|included|vcetne)\b", text):
        return True, True
    if re.search(r"\b(?:ready|priprav\w*)\b", text):
        return None, True
    if text in ("ne", "nie", "no"):
        return False, None
    return None, None  # Any other wording is not understood and stays unknown.


def _yes_no(text):
    return {"ano": True, "ne": False, "nie": False, "yes": True, "no": False}.get(norm(text))


def motovsem_items(cz, sk, category, report):
    names_sk = {}
    if sk:
        for _number, cell in _sheet(sk):
            names_sk[cell["id"]] = (cell.get("nazev", ""), plain_text(cell.get("html")))
    rows = list(_sheet(cz))
    masters = {cell["id"] for _n, cell in rows if not cell["idv"]}
    for number, cell in rows:
        report["rows"] += 1
        if not re.fullmatch(r"\d{1,12}", cell["id"]) or not cell["nazev"]:
            report.skip(number, "missing Id or Název")
            continue
        group = cell["idv"] or cell["id"]
        if cell["idv"] and cell["idv"] not in masters:
            report["orphans"] = report.get("orphans", 0) + 1  # A variant without its master stays its own card.
            group = cell["id"]
        included, ready = _pinlock(cell.get("pinlock", ""))
        breadcrumb = cell["nazev"] if category == "auto" else ""
        yield {"id": "MV-" + cell["id"], "group": "MV-" + group, "name": cell["nazev"][:300],
               "name_alt": names_sk.get(cell["id"], ("", ""))[0][:300], "brand": cell.get("vyrobce", "")[:120],
               "model": cell.get("model", "")[:120], "description": plain_text(cell.get("html")),
               "ean": cell.get("ean") if re.fullmatch(r"\d{8,14}", cell.get("ean", "")) else None,
               "mpn": cell.get("pn") or None, "sku": cell.get("pn") or None, "size": cell.get("velikost") or None,
               "color": COLORS.get(norm(cell.get("barva", ""))), "pinlock_included": included,
               "pinlock_ready": ready, "sun_visor": _yes_no(cell.get("clona", "")),
               "breadcrumb": breadcrumb, "forced_category": None if category == "auto" else category,
               # The BSADMIN export carries no price, stock, URL or photo: they stay unknown.
               "price": None, "availability": None, "images": [], "url": ""}


def motovsem_records(cz, sk=None, category="auto", report=None):
    if category != "auto" and category not in knowledge.CATEGORIES:
        raise ValueError("unknown category")
    report = report if report is not None else Report()
    items = list(motovsem_items(cz, sk, category, report))
    forced = {i["group"]: i["forced_category"] for i in items}
    for record in _group(items, report, f"motovsem:{Path(cz).name}"):
        if forced.get(record["id"]):
            if record["category"] == "unknown":
                report["unknown_category"] -= 1
            record["category"] = forced[record["id"]]
        # Master cards the export gives one Id; the name language pair is kept for SK search.
        yield record


def main(argv=None):
    parser = argparse.ArgumentParser(description="Import an authorized catalogue export (actual_reference)")
    sub = parser.add_subparsers(dest="kind", required=True)
    feed = sub.add_parser("heureka")
    feed.add_argument("--input", type=Path, required=True)
    excel = sub.add_parser("motovsem")
    excel.add_argument("--cz", type=Path, required=True)
    excel.add_argument("--sk", type=Path)
    excel.add_argument("--category", default="auto", help="category key, or auto from the product name")
    for p in (feed, excel):
        p.add_argument("--db", type=Path, default=knowledge.default_db("actual-feed"))
        p.add_argument("--full", action="store_true", help="input is a full snapshot: remove missing products")
        p.add_argument("--report", type=Path, help="write the import report as JSON")
    args = parser.parse_args(argv)
    report = Report()
    if args.kind == "heureka":
        if not args.input.is_file():
            print(f"Feed nenalezen: {args.input} – nic nebylo importováno.")
            return 2
        records = heureka_records(args.input, report)
    else:
        if not args.cz.is_file():
            print(f"Export nenalezen: {args.cz} – nic nebylo importováno.")
            return 2
        records = motovsem_records(args.cz, args.sk, args.category, report)
    counts = knowledge.update(records, args.db, knowledge.ACTUAL, full=args.full)
    report |= {"import": counts, "db": str(args.db)}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
