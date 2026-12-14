"""Czech regression cases for the Discovery Next QueryPlan and verifier.

All products below are invented. Developer-authored cases: not relevance proof.
"""
import unittest

from discovery_next import knowledge, queryplan
from discovery_next.search import Index
from isolated_env import setUpModule, tearDownModule

KNOWN = "synthetic_fixture"


def facts(**values):
    return {k: (v, KNOWN, "test") for k, v in values.items()}


def variant(vid, price=2000, stock=3, size="L"):
    return {"id": vid, "sku": vid, "size": size, "price_czk": price, "stock_qty": stock}


def product(pid, category, variants=None, brand="SYN Korvan", model=None, **values):
    model = model or "KV-" + pid
    return {"id": pid, "sku": pid, "ean": None, "name": f"{brand} {model} {category}", "brand": brand,
            "model": model, "category": category, "description": "", "url": "",
            "source_type": KNOWN, "source_ref": "test", "facts": facts(**values),
            "variants": variants if variants is not None else [variant(pid + "-V1")]}


PRODUCTS = [
    product("J1", "jacket", color="černá", materials=["textile"], material_coverage_complete=True,
            water_protection="waterproof", water_protection_scope="whole_product", gender="men"),
    product("J2", "jacket", color="bílá", materials=["textile", "genuine_leather"],
            material_coverage_complete=True, water_protection="water_resistant",
            water_protection_scope="whole_product", gender="women"),
    product("J3", "jacket", color="modrá", materials=["genuine_leather"], material_coverage_complete=True,
            water_protection="waterproof", gender="unisex", brand="SYN Tarvo"),
    product("J4", "jacket", variants=[variant("J4-V1", price=None, stock=None)]),
    product("J5", "jacket", color="černá",
            variants=[variant("J5-S", price=2500, stock=0, size="S"),
                      variant("J5-XL", price=3500, stock=2, size="XL")]),
    product("H1", "integral", color="černá", pinlock_ready=True, sun_visor=False),
    product("H2", "modular", color="bílá", pinlock_ready=False, sun_visor=True),
    product("B1", "brake_pads", model="BD-100"),
]


class DiscoveryNextCzechTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(knowledge.SYNTHETIC, PRODUCTS)

    def ids(self, query, key="results"):
        return sorted(r["id"] for r in self.index.search(query)[key])

    def test_price_boundaries(self):
        self.assertIn("J1", self.ids("bunda do 2000"))
        self.assertNotIn("J1", self.ids("bunda pod 2000"))
        self.assertEqual(self.ids("bunda nad 2500"), ["J5"])
        self.assertIn("J5", self.ids("bunda od 3500"))
        for text in ("bunda do 2 000 Kč", "bundu do 2 tisíc", "bunda max 2k"):
            self.assertIn(("price_max"), [r.kind for r in queryplan.parse(text).requirements], text)

    def test_price_size_and_stock_must_hold_on_one_variant(self):
        self.assertNotIn("J5", self.ids("bunda XL do 3000"))
        self.assertNotIn("J5", self.ids("bunda velikost S skladem"))
        answer = self.index.search("bunda XL skladem")
        self.assertEqual([r["variant"]["id"] for r in answer["results"]], ["J5-XL"])

    def test_unknown_is_not_confirmed(self):
        self.assertNotIn("J4", self.ids("bunda do 9000"))
        self.assertIn("J4", self.ids("bunda do 9000", "unconfirmed"))
        self.assertNotIn("J4", self.ids("bunda skladem"))
        self.assertIn("J4", self.ids("bunda"))

    def test_waterproof_is_not_water_resistant(self):
        self.assertEqual(self.ids("nepromokavá bunda"), ["J1"])
        self.assertEqual(self.ids("voděodolná bunda"), ["J1", "J2"])
        # Waterproof claim without a stated scope stays unconfirmed.
        self.assertIn("J3", self.ids("vodotěsná bunda", "unconfirmed"))
        self.assertIn("J1", self.ids("bunda do deště"))

    def test_exclusions_are_never_relaxed(self):
        self.assertEqual(self.ids("bunda ne černá"), ["J2", "J3"])
        self.assertNotIn("J4", self.ids("bunda ne černá"))
        self.assertEqual(self.ids("bunda bez kůže"), ["J1"])
        self.assertEqual(self.ids("bunda jiná značka než Tarvo"), ["J1", "J2", "J4", "J5"])
        self.assertEqual(self.ids("bunda ne černá ani bílá"), ["J3"])
        self.assertEqual(self.ids("integrální helma bez pinlocku"), [])
        self.assertEqual(self.ids("helma bez pinlocku"), ["H2"])

    def test_mixed_material_is_not_leather(self):
        self.assertEqual(self.ids("kožená bunda"), ["J3"])

    def test_negation_we_cannot_apply_blocks_confirmation(self):
        for query in ("bunda bez reflexních prvků", "bunda ne nepromokavá", "helma ne moc těžká"):
            self.assertEqual(self.ids(query), [], query)

    def test_thousands_separator_and_foreign_currency(self):
        for text in ("bunda do 3.000 Kč", "bunda do 3 000,-", "bunda do 3000 korun"):
            self.assertIn("price_max:3000", [r.label() for r in queryplan.parse(text).requirements], text)
        for query in ("bunda do 3000 €", "bunda do 3000 eur", "bunda do 3000 $"):
            self.assertEqual(self.ids(query), [], query)
            self.assertNotIn("price_max", [r.kind for r in queryplan.parse(query).requirements], query)

    def test_unresolved_negation_offers_nothing_at_all(self):
        for query in ("bunda ne do 3000", "bunda bez membrány", "bunda nemusí být nepromokavá",
                      "bunda ne však bílá", "bunda není nutné skladem", "bunda ne levnější než 3000"):
            answer = self.index.search(query)
            self.assertEqual((answer["results"], answer["unconfirmed"]), ([], []), query)
            self.assertIn("jinak", answer["message"], query)
        self.assertEqual(self.ids("bunda, která není černá"), ["J2", "J3"])

    def test_one_product_type_with_another_is_not_either_of_them(self):
        for query in ("bunda s chrániči", "zámek na helmu", "interkom do helmy"):
            answer = self.index.search(query)
            self.assertEqual((answer["results"], answer["unconfirmed"]), ([], []), query)
        for query in ("helma nebo bunda", "bunda a helma"):
            self.assertIn("J1", self.ids(query), query)
            self.assertIn("H1", self.ids(query), query)

    def test_unread_word_is_not_dropped(self):
        answer = self.index.search("tichá helma")
        self.assertEqual(answer["results"], [])
        self.assertEqual([r["id"] for r in answer["unconfirmed"]], ["H1", "H2"])
        self.assertIn("unread:ticha", [c["requirement"] for c in answer["unconfirmed"][0]["checks"]])

    def test_unverifiable_requirements(self):
        for query in ("helma ECE 22.06", "helma do 1500 g", "bunda do 5", "bunda kolem 3000",
                      "černobílá bunda", "černá bílá bunda"):
            self.assertEqual(self.ids(query), [], query)
        self.assertEqual(self.ids("černá nebo bílá bunda"), ["J1", "J2", "J5"])

    def test_nonsense_returns_nothing(self):
        for query in ("pračka", "asdf qwer", "na motorku"):
            answer = self.index.search(query)
            self.assertEqual((answer["results"], answer["unconfirmed"]), ([], []), query)

    def test_exact_identifiers(self):
        for query in ("KV-J1", "kv j1", "SYN Korvan KV-J1"):
            self.assertEqual(self.ids(query), ["J1"], query)
        for query in ("KV-J11", "bunda zx999999", "kv-j1x"):
            answer = self.index.search(query)
            self.assertEqual((answer["results"], answer["unconfirmed"]), ([], []), query)
        self.assertEqual(self.ids("KV-J1 do 1000"), [])
        self.assertEqual(self.ids("J5-XL"), ["J5"])
        self.assertEqual(self.index.search("J5-XL")["results"][0]["variant"]["id"], "J5-XL")

    def test_parts_and_vehicles_never_infer_compatibility(self):
        for query in ("brzdové destičky", "brzdové destičky na Yamaha MT-07 2020",
                      "BD-100 na Hondu", "destičky skladem"):
            answer = self.index.search(query)
            self.assertEqual((answer["results"], answer["unconfirmed"]), ([], []), query)
            self.assertIn("Kompatibilitu", answer["notices"][0])
        exact = self.index.search("BD-100")
        self.assertEqual([r["id"] for r in exact["results"]], ["B1"])
        self.assertIn("neověřuje", exact["notices"][0])

    def test_variation_of_word_forms(self):
        for query in ("výklopná helma", "vyklapěcí přilbu", "chci modulární helmu"):
            self.assertEqual(self.ids(query), ["H2"], query)
        self.assertEqual(self.ids("helma ne integrální"), ["H2"])
        # Intentional 0.6.1 gender policy (CTO): exact gender only. Up to 0.6.0 this was
        # ["J2", "J3"]: the unisex J3 was confirmed for "dámská". Now it is excluded, not unknown.
        self.assertEqual(self.ids("dámská bunda"), ["J2"])
        self.assertNotIn("J3", self.ids("dámská bunda", "unconfirmed"))

    def test_plan_is_typed_and_versioned(self):
        plan = self.index.search("černá bunda pod 3000 skladem XL")["plan"]
        self.assertEqual(plan["schema_version"], 1)
        self.assertEqual(plan["categories"], ("jacket",))
        self.assertEqual(sorted(r["kind"] for r in plan["requirements"]),
                         ["color", "in_stock", "price_max", "size"])
        for bad in ("", " ", "x" * 501, None, 5):
            with self.assertRaises(ValueError):
                self.index.search(bad)
        with self.assertRaises(ValueError):
            self.index.search("bunda", limit=51)


if __name__ == "__main__":
    unittest.main()
