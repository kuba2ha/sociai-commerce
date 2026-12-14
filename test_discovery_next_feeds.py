"""Feed import, MotoVšem Excel adapter, incremental update and deduplication.

All inputs are invented in the test; no real export is read.
"""
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from discovery_next import adaptive, feeds, knowledge
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule


def item(item_id, group=None, name="SYN Bunda Test", price="2990", delivery="0", ean="", category="Moto | Bundy",
         params=(), url="https://shop.example/p/1", image="https://shop.example/i/1.jpg", description="<p>Text</p>"):
    parts = [f"<ITEM_ID>{item_id}</ITEM_ID>", f"<PRODUCTNAME>{escape(name)}</PRODUCTNAME>",
             f"<DESCRIPTION>{escape(description)}</DESCRIPTION>", f"<URL>{escape(url)}</URL>",
             f"<IMGURL>{escape(image)}</IMGURL>", f"<CATEGORYTEXT>{escape(category)}</CATEGORYTEXT>",
             "<MANUFACTURER>SYN Brand</MANUFACTURER>"]
    if group:
        parts.append(f"<ITEMGROUP_ID>{group}</ITEMGROUP_ID>")
    if price is not None:
        parts.append(f"<PRICE_VAT>{price}</PRICE_VAT>")
    if delivery is not None:
        parts.append(f"<DELIVERY_DATE>{delivery}</DELIVERY_DATE>")
    if ean:
        parts.append(f"<EAN>{ean}</EAN>")
    parts += [f"<PARAM><PARAM_NAME>{escape(k)}</PARAM_NAME><VAL>{escape(v)}</VAL></PARAM>" for k, v in params]
    return "<SHOPITEM>" + "".join(parts) + "</SHOPITEM>"


def xlsx(path, rows):
    """Minimal workbook with inline strings, as BSADMIN would export it."""
    def col(i):
        name = ""
        i += 1
        while i:
            i, rest = divmod(i - 1, 26)
            name = chr(65 + rest) + name
        return name
    body = "".join(
        f'<row r="{r + 1}">' + "".join(
            f'<c r="{col(c)}{r + 1}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>'
            for c, v in enumerate(row) if v != "") + "</row>" for r, row in enumerate(rows))
    sheet = ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/'
             f'spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("xl/worksheets/sheet1.xml", sheet)
    return path


HEADER = ["", "Název CZ", "Text (PN) CZ", "EAN", "Výrobce", "Id Virtuální", "Id", "Model", "HTML_CZ",
          "Velikost", "Barva", "Pinlock", "Sluneční clona"]


class Temporary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def feed(self, *items, prolog=""):
        path = self.dir / "feed.xml"
        path.write_text(f'<?xml version="1.0" encoding="utf-8"?>{prolog}<SHOP>{"".join(items)}</SHOP>',
                        encoding="utf-8")
        return path


class HeurekaTests(Temporary):
    def test_variants_group_into_one_master_card(self):
        report = feeds.Report()
        records = list(feeds.heureka_records(self.feed(
            item("A-S", "A", params=[("Velikost", "S"), ("Barva", "černá")], ean="8590000000011"),
            item("A-M", "A", params=[("Velikost", "M"), ("Barva", "černá")], delivery="5", price=None),
            item("B", category="Moto | Rukavice", delivery=""),
        ), report))
        self.assertEqual([r["id"] for r in records], ["A", "B"])
        jacket = records[0]
        self.assertEqual(jacket["category"], "jacket")
        self.assertEqual([v["size"] for v in jacket["variants"]], ["S", "M"])
        self.assertEqual([(v["availability"], v["delivery_days"]) for v in jacket["variants"]],
                         [("in_stock", 0), ("on_order", 5)])
        self.assertEqual(jacket["variants"][1]["price_czk"], None)  # Missing price stays unknown.
        self.assertEqual(jacket["attributes"]["color"]["value"], "černá")
        self.assertEqual(records[1]["variants"][0]["availability"], None)
        self.assertEqual(report["missing"]["price"], 1)
        self.assertEqual(report["missing"]["availability"], 1)

    def test_duplicates_and_ean_conflicts_are_reported_not_merged(self):
        report = feeds.Report()
        records = list(feeds.heureka_records(self.feed(
            item("A", ean="8590000000011"), item("A", name="SYN Jiný"), item("B", ean="8590000000011")), report))
        self.assertEqual([r["id"] for r in records], ["A", "B"])
        self.assertEqual(report["duplicates"], ["A"])
        self.assertEqual(report["ean_conflicts"], [{"ean": "8590000000011", "groups": ["A", "B"]}])

    def test_markup_and_links_are_made_safe(self):
        records = list(feeds.heureka_records(self.feed(item(
            "A", description='<p>Dobrá</p><script>alert(1)</script><img src=x onerror="x">bunda',
            url="javascript:alert(1)", image="https://ok.example/a.jpg\" onload=\"x"))))
        self.assertEqual(records[0]["description"], "Dobrá\n bunda")
        self.assertEqual((records[0]["url"], records[0]["images"]), ("", []))

    def test_entities_are_refused(self):
        path = self.feed(item("A"), prolog='<!DOCTYPE x [<!ENTITY a "b">]>')
        with self.assertRaisesRegex(ValueError, "DOCTYPE"):
            list(feeds.heureka_records(path))

    def test_unclear_helmet_type_is_not_guessed(self):
        self.assertEqual(feeds.category_of("Moto | Přilby")[0], "unknown")
        self.assertEqual(feeds.category_of("Moto | Přilby | Integrální přilby")[0], "integral")
        self.assertEqual(feeds.category_of("Zahrada | Sekačky")[0], "unknown")

    def test_availability_answers_in_stock_when_quantity_is_unknown(self):
        db = self.dir / "a.sqlite3"
        knowledge.update(feeds.heureka_records(self.feed(
            item("A"), item("B", delivery="3"), item("C", delivery=""))), db, knowledge.ACTUAL)
        engine = adaptive.Adaptive(Index.open(db))
        public = engine.respond("bunda skladem")[0]
        self.assertEqual([r["id"] for r in public["results"]], ["A"])


class UpdateTests(Temporary):
    def records(self, *names):
        return [{"id": n, "name": "SYN " + n, "category": "jacket", "source_type": "feed", "source_ref": "t",
                 "variants": [{"id": n + "-V", "size": "L", "price_czk": 1000, "stock_qty": 1}]} for n in names]

    def test_incremental_update_rewrites_only_changes(self):
        db = self.dir / "u.sqlite3"
        knowledge.update(self.records("A", "B", "C"), db, knowledge.ACTUAL)
        changed = self.records("A", "B", "C")
        changed[1]["name"] = "SYN B nové"
        counts = knowledge.update(changed, db, knowledge.ACTUAL)
        self.assertEqual((counts["added"], counts["changed"], counts["unchanged"], counts["removed"]), (0, 1, 2, 0))
        self.assertEqual({p["name"] for p in Index.open(db).products}, {"SYN A", "SYN B nové", "SYN C"})

    def test_removal_needs_a_full_snapshot(self):
        db = self.dir / "u.sqlite3"
        knowledge.update(self.records("A", "B"), db, knowledge.ACTUAL)
        self.assertEqual(knowledge.update(self.records("A"), db, knowledge.ACTUAL)["removed"], 0)
        self.assertEqual(len(Index.open(db).products), 2)
        self.assertEqual(knowledge.update(self.records("A"), db, knowledge.ACTUAL, full=True)["removed"], 1)
        self.assertEqual([p["id"] for p in Index.open(db).products], ["A"])
        with self.assertRaisesRegex(ValueError, "every product"):
            knowledge.update(self.records("Z"), db, knowledge.ACTUAL, full=True)

    def test_a_bad_record_changes_nothing(self):
        db = self.dir / "u.sqlite3"
        knowledge.update(self.records("A"), db, knowledge.ACTUAL)
        bad = self.records("B") + [{"id": "C", "category": "jacket", "source_type": "feed", "source_ref": "t"}]
        with self.assertRaises(ValueError):
            knowledge.update(bad, db, knowledge.ACTUAL)
        self.assertEqual([p["id"] for p in Index.open(db).products], ["A"])

    def test_synthetic_and_real_never_share_a_database(self):
        db = self.dir / "u.sqlite3"
        knowledge.update(self.records("A"), db, knowledge.ACTUAL)
        fake = [dict(r, source_type="synthetic_fixture") for r in self.records("B")]
        with self.assertRaisesRegex(ValueError, "separate"):
            knowledge.update(fake, db, knowledge.SYNTHETIC)


class MotoVsemTests(Temporary):
    def workbook(self, name, rows):
        return xlsx(self.dir / name, [HEADER] + rows)

    def test_masters_variants_and_slovak_names(self):
        cz = self.workbook("cz.xlsx", [
            ["", "Integrální helma SYN X1 černá", "X1", "", "SYN", "", "100", "X1", "<p>Popis</p>", "", "černá",
             "Pinlock v balení", "ano"],
            ["", "Integrální helma SYN X1 černá", "X1-S", "8590000000028", "SYN", "100", "101", "X1", "", "S", "",
             "", ""],
            ["", "Integrální helma SYN X1 černá", "X1-M", "", "SYN", "100", "102", "X1", "", "M", "", "", ""],
            ["", "Textilní bunda SYN J", "J", "", "SYN", "999", "200", "J", "", "L", "", "", ""],
        ])
        sk = self.workbook("sk.xlsx", [
            ["", "Integrálna prilba SYN X1 čierna", "X1", "", "SYN", "", "100", "X1", "", "", "", "", ""]])
        report = feeds.Report()
        records = list(feeds.motovsem_records(cz, sk, "auto", report))
        self.assertEqual([r["id"] for r in records], ["MV-100", "MV-200"])
        helmet = records[0]
        self.assertEqual((helmet["category"], helmet["name_alt"]), ("integral", "Integrálna prilba SYN X1 čierna"))
        self.assertEqual([v["size"] for v in helmet["variants"]], [None, "S", "M"])
        self.assertEqual(helmet["attributes"]["pinlock_included"]["value"], True)
        self.assertEqual(helmet["attributes"]["sun_visor"]["value"], True)
        self.assertTrue(all(v["price_czk"] is None and v["availability"] is None for v in helmet["variants"]))
        self.assertEqual(records[1]["category"], "jacket")
        self.assertEqual(report.get("orphans"), 1)
        db = self.dir / "m.sqlite3"
        knowledge.update(feeds.motovsem_records(cz, sk, "auto"), db, knowledge.ACTUAL)
        engine = adaptive.Adaptive(Index.open(db))
        found = engine.respond("integrálna prilba")[0]
        self.assertEqual([r["id"] for r in found["results"]], ["MV-100"])
        # The export has no prices: a budget can never be confirmed.
        self.assertEqual(engine.respond("integrální helma do 5000")[0]["results"], [])
        self.assertEqual([r["id"] for r in engine.respond("8590000000028")[0]["results"]], ["MV-100"])

    def test_unclear_pinlock_wording_stays_unknown(self):
        self.assertEqual(feeds._pinlock("Pinlock ready"), (None, True))
        self.assertEqual(feeds._pinlock("Pinlock 70 Max Vision"), (None, None))
        self.assertEqual(feeds._pinlock("ne"), (False, None))

    def test_missing_columns_are_refused(self):
        bad = xlsx(self.dir / "bad.xlsx", [["Název CZ", "EAN"], ["SYN", ""]])
        with self.assertRaisesRegex(ValueError, "missing columns"):
            list(feeds.motovsem_records(bad))


if __name__ == "__main__":
    unittest.main()
