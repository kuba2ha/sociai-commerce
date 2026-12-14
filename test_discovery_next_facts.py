"""Adversarial regressions for Discovery Next 0.5.2 facts, certification, mesh and ranking.

Invented products only. Developer-authored cases: not relevance proof.
"""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from discovery_next import knowledge, queryplan, ranking
from discovery_next.search import Index, check_certification
from isolated_env import setUpModule, tearDownModule
from test_discovery_next import product, variant


def claim(value, source="manufacturer", state="known"):
    return {"value": value, "state": state, "source_type": source, "source_ref": "u"}


def record(pid="A", source="feed", variants=None, **attributes):
    return {"id": pid, "name": "SYN " + pid, "category": "jacket", "source_type": source,
            "source_ref": "unit", "attributes": attributes,
            "variants": [{"id": pid + "-V", "size": "L", "price_czk": 900, "stock_qty": 2}]
            if variants is None else variants}


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "a.sqlite3"

    def index(self, *records):
        knowledge.build(records, self.db, knowledge.ACTUAL)
        return Index.open(self.db)

    def test_llm_candidate_supplies_no_core_field_or_offer(self):
        llm_variant = [{"id": "V", "size": "L", "price_czk": 10, "stock_qty": 5,
                        "source_type": "llm_candidate"}]
        for bad in (record(source="llm_candidate"), record(variants=llm_variant),
                    record(source="synthetic_fixture")):
            with self.assertRaises(ValueError, msg=bad):
                knowledge.build([bad], self.db, knowledge.ACTUAL)
        self.assertFalse(self.db.exists())

    def test_candidate_attribute_is_kept_but_never_confirms(self):
        index = self.index(record(color=claim("černá", "llm_candidate")))
        answer = index.search("černá bunda")
        self.assertEqual((answer["totals"]["confirmed"], answer["totals"]["unconfirmed"]), (0, 1))

    def test_unknown_variant_state_keeps_offer_unknown(self):
        index = self.index(record(variants=[
            {"id": "V", "size": "L", "price_czk": 900, "stock_qty": 2, "state": "unknown"}]))
        for query in ("bunda do 1000", "bunda skladem", "bunda L"):
            totals = index.search(query)["totals"]
            self.assertEqual((totals["confirmed"], totals["unconfirmed"]), (0, 1), query)

    def test_wrong_types_are_rejected(self):
        bad = (record(insulated=claim("ano")), record(pinlock_ready=claim(1)), record(materials=claim("kůže")),
               record(materials=claim([])), record(color=claim(5)), record(certification=claim([""])),
               record(variants=[{"id": "V", "size": 43}]), record(variants=[{"id": "V", "sku": 12}]),
               record(variants=[{"id": "V", "price_czk": True}]), record(variants=[{"id": "V", "stock_qty": 1.5}]))
        for one in bad:
            with self.assertRaises(ValueError, msg=one):
                knowledge.build([one], self.db, knowledge.ACTUAL)

    def test_word_outside_vocabulary_is_unknown_not_a_match(self):
        index = self.index(record(water_protection=claim("partial"),
                                  water_protection_scope=claim("whole_product"),
                                  season=claim("jarní")))
        for query in ("bunda do deště", "nepromokavá bunda", "zimní bunda"):
            totals = index.search(query)["totals"]
            self.assertEqual((totals["confirmed"], totals["unconfirmed"]), (0, 1), query)

    def test_conflicting_claims_make_the_fact_unknown(self):
        conflicting = record(color=[claim("černá"), claim("bílá", "feed")],
                             season=[claim("winter"), claim("winter", "feed")])
        index = self.index(conflicting)
        self.assertEqual(index.products[0]["conflicts"], ["color"])
        for query in ("černá bunda", "bílá bunda", "bunda ne černá"):
            totals = index.search(query)["totals"]
            self.assertEqual((totals["confirmed"], totals["unconfirmed"]), (0, 1), query)
        self.assertEqual(index.search("zimní bunda")["totals"]["confirmed"], 1)

    def test_variant_contradicting_product_makes_the_fact_unknown(self):
        variants = [{"id": "V1", "size": "L", "attributes": {"water_protection": claim("waterproof")}},
                    {"id": "V2", "size": "XL", "attributes": {"water_protection": claim("none")}}]
        index = self.index(record(variants=variants, water_protection=claim("waterproof"),
                                  water_protection_scope=claim("whole_product")))
        self.assertEqual(index.search("nepromokavá bunda")["totals"]["confirmed"], 0)

    def test_contradicting_leather_facts(self):
        index = self.index(record(materials=claim(["genuine_leather"]), genuine_leather=claim(False),
                                  material_coverage_complete=claim(True)))
        for query in ("kožená bunda", "bunda bez kůže"):
            self.assertEqual(index.search(query)["totals"]["confirmed"], 0, query)

    def test_old_or_tampered_database_is_refused(self):
        self.index(record())
        for statement in ("UPDATE products SET source_type='llm_candidate'",
                          "UPDATE meta SET value='1' WHERE key='schema_version'"):
            with closing(sqlite3.connect(self.db)) as db:
                db.execute(statement)
                db.commit()
            with self.assertRaises(ValueError, msg=statement):
                knowledge.load(self.db)


class VersionedDatabaseTests(unittest.TestCase):
    def test_older_database_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "old.sqlite3"
            knowledge.build([record()], db, knowledge.ACTUAL)
            with closing(sqlite3.connect(db)) as connection:
                connection.execute("UPDATE meta SET value='1' WHERE key='schema_version'")
                connection.commit()
            before = db.read_bytes()
            with self.assertRaisesRegex(ValueError, "another schema"):
                knowledge.build([record()], db, knowledge.ACTUAL)
            self.assertEqual(db.read_bytes(), before)

    def test_default_names_carry_the_schema_version(self):
        for _adapter, _dataset, target in knowledge.ADAPTERS.values():
            self.assertTrue(target.stem.endswith(f"-v{knowledge.SCHEMA_VERSION}"), target)


class CertificationTests(unittest.TestCase):
    def status(self, listed, wanted):
        return check_certification(listed, wanted)[0]

    def test_exact_standard_and_class_only(self):
        self.assertEqual(self.status("ECE 22.06", "ece 22.06"), "satisfied")
        self.assertEqual(self.status(["CE", "ECE R22-06"], "22.06"), "satisfied")
        self.assertEqual(self.status("ECE 22.05", "ece 22.06"), "violated")
        self.assertEqual(self.status("EN 17092 AA", "en 17092 aa"), "satisfied")
        self.assertEqual(self.status("EN 17092-3:2020 AA", "en17092 tridy aa"), "satisfied")
        for listed, wanted in (("EN 17092 AAA", "en 17092 aa"), ("EN 17092 AA", "en 17092 a"),
                               ("EN 13594", "en 17092")):
            self.assertEqual(self.status(listed, wanted), "violated", (listed, wanted))

    def test_minimum_class_is_a_different_requirement(self):
        for query in ("bunda alespoň EN 17092 AA", "bunda minimálně EN 17092 třídy AA",
                      "bunda EN 17092 AA nebo vyšší", "bunda EN 17092 AA a lepší"):
            plan = queryplan.parse(query)
            self.assertEqual([r.kind for r in plan.requirements], ["certification_min"], query)
        self.assertEqual([r.kind for r in queryplan.parse("bunda EN 17092 AA").requirements], ["certification"])
        index = Index(knowledge.SYNTHETIC, [
            product(pid, "jacket", certification="EN 17092 " + level)
            for pid, level in (("J1", "A"), ("J2", "AA"), ("J3", "AAA"), ("J4", "B"))])
        answer = index.search("bunda alespoň EN 17092 AA")
        self.assertEqual(sorted(r["id"] for r in answer["results"]), ["J2", "J3"])
        self.assertEqual([r["id"] for r in answer["unconfirmed"]], ["J4"])
        self.assertEqual([r["id"] for r in index.search("bunda EN 17092 AA")["results"]], ["J2"])

    def test_minimum_never_orders_what_has_no_order(self):
        for listed, wanted, expected in (
                ("EN 1621-1 2", "en 1621-1 1", "satisfied"), ("EN 1621-1 1", "en 1621-1 2", "violated"),
                ("EN 1621-2 2", "en 1621-1 1", "violated"), ("EN 17092 C", "en 17092 a", "unknown"),
                ("EN 17092", "en 17092 aa", "unknown"), ("ECE 22.05", "ece 22.06", "violated"),
                ("ECE 22.06", "ece 22.05", "unknown"), ("EN 17092 AAA neověřeno", "en 17092 aa", "unknown")):
            self.assertEqual(check_certification(listed, wanted, minimum=True)[0], expected, (listed, wanted))

    def test_claims_that_prove_nothing(self):
        for listed in ("ECE 22.06 neověřeno", "bez ECE 22.06", "připraveno na ECE 22.06", "22.0600",
                       "XECE 22.06", "EN 170923"):
            for wanted in ("ece 22.06", "en 17092"):
                self.assertEqual(self.status(listed, wanted), "unknown", (listed, wanted))
        # A missing class or a bare "certified" stays unresolved.
        self.assertEqual(self.status("EN 17092", "en 17092 aa"), "unknown")
        for wanted in ("certifikovana", "homologace", "ece"):
            self.assertEqual(self.status("EN 17092 AA" if wanted != "ece" else None, wanted), "unknown", wanted)
        self.assertEqual(self.status("ECE 22.06", "ece"), "satisfied")


class MeshAndPinlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(knowledge.SYNTHETIC, [
            product("J1", "jacket", mesh=True),
            product("J2", "jacket", breathable=True, mesh=False),
            product("I1", "intercom", mesh=True),  # A fabric flag must not mean a network.
            product("I2", "intercom", mesh_network=True),
            product("I3", "intercom", mesh_network=False),
            product("H1", "integral", pinlock_ready=True),
            product("H2", "integral", pinlock_ready=True, pinlock_included=True),
            product("H3", "integral", pinlock_ready=False),
        ])

    def ids(self, query, key="results"):
        return sorted(r["id"] for r in self.index.search(query)[key])

    def test_intercom_network_is_not_garment_fabric(self):
        self.assertEqual(self.ids("interkom mesh"), ["I2"])
        self.assertEqual(self.ids("mesh komunikátor"), ["I2"])
        self.assertEqual(self.ids("interkom mesh", "unconfirmed"), ["I1"])
        self.assertEqual(self.ids("mesh bunda"), ["J1"])
        self.assertEqual(self.ids("síťovaná bunda"), ["J1"])

    def test_breathable_is_not_mesh(self):
        self.assertEqual(self.ids("prodyšná bunda"), ["J1", "J2"])
        self.assertEqual(self.ids("síťovaná bunda"), ["J1"])
        self.assertEqual(self.ids("prodyšný interkom"), [])

    def test_ambiguous_mesh_is_not_guessed(self):
        for query in ("mesh", "mesh helma", "mesh bunda a interkom"):
            self.assertEqual(self.ids(query), [], query)

    def test_readiness_is_not_inclusion(self):
        self.assertEqual(self.ids("helma s pinlockem"), ["H2"])
        self.assertEqual(self.ids("helma s pinlockem v balení"), ["H2"])
        self.assertEqual(self.ids("helma s přípravou na pinlock"), ["H1", "H2"])
        self.assertEqual(self.ids("helma příprava na pinlock"), ["H1", "H2"])
        self.assertEqual(self.ids("helma s pinlockem", "unconfirmed"), ["H1"])
        self.assertEqual(self.ids("helma bez pinlocku"), ["H3"])


class RankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        products = [product(pid, "jacket", variants=[variant(pid + "-V", price=price)])
                    for pid, price in (("A1", 3000), ("B2", 1000), ("C3", 2000), ("D4", 1500))]
        products[0]["description"] = "Cestovní bunda na cestování."
        products[1]["description"] = "Bunda do města."
        for p in products:
            p["name"] = f"SYN {p['model']} bunda"
        cls.index = Index(knowledge.SYNTHETIC, products)

    def ids(self, query):
        return [r["id"] for r in self.index.search(query)["results"]]

    def test_ties_are_ordered_by_id_not_price(self):
        # Descriptions naming the word score higher; equal C3 and D4 follow id, not price.
        self.assertEqual(self.ids("bunda"), ["B2", "A1", "C3", "D4"])
        self.assertEqual(self.ids("bunda"), self.ids("bunda"))
        scores = [r["score"] for r in self.index.search("bunda")["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(scores[2], scores[3])

    def test_price_sort_stays_separate(self):
        self.assertEqual(self.ids("nejlevnější bunda"), ["B2", "D4", "C3", "A1"])
        self.assertEqual(self.ids("nejdražší bunda"), ["A1", "C3", "D4", "B2"])

    def test_description_ranks_but_never_verifies(self):
        words = ranking.query_tokens(queryplan.parse("cestování", self.index.vocabulary))
        self.assertEqual(self.index.lexical.top(words, 5), ["A1"])
        answer = self.index.search("cestovní bunda")
        self.assertEqual(answer["results"], [])
        self.assertEqual(answer["unconfirmed"][0]["id"], "A1")

    def test_excluded_value_is_not_searched_for(self):
        plan = queryplan.parse("bunda ne černá bez kůže")
        self.assertEqual(ranking.search_words(plan), ("bunda",))

    def test_numeric_sku_alone_is_exact_but_a_price_stays_a_price(self):
        item = product("N1", "jacket", variants=[variant("N1-V", price=1500)])
        item["sku"] = "2000"
        index = Index(knowledge.SYNTHETIC, [item, product("N2", "jacket")])
        self.assertEqual([r["id"] for r in index.search("2000")["results"]], ["N1"])
        plan = queryplan.parse("bunda do 2000", index.vocabulary)
        self.assertEqual((plan.identifiers, [r.kind for r in plan.requirements]), ((), ["price_max"]))
        self.assertEqual(index.search("2001")["totals"]["confirmed"], 0)


if __name__ == "__main__":
    unittest.main()
