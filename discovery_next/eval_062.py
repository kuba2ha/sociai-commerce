"""0.6.2 relevance-first evaluation: fresh DEV and TEST sets, written before any 0.6.2 tuning.

DEV062 may be inspected and tuned on. TEST062 is frozen (its SHA-256 is printed by
`python -m discovery_next.eval_062 hash` and recorded in research/REPORT_0.6.2.md)
and is run once per engine at the end, with thresholds already frozen. Never
change an expectation to improve a score. Both sets were written by the same
developer; they are not independent seller judgments.

Expectations use the keys of eval_holdout.py, plus:
  "color" may be a tuple (any of these colours),
  "q": word stems a useful clarifying question must contain (in the question or
       on its answer buttons), e.g. ("pansk", "damsk") for a gender choice,
  "s": "ask_or_confirm" when asking first and showing correct products are both
       acceptable (several product types in one sentence).

    python -m discovery_next.eval_062 dev|test [--engine rules|semantic] [--json OUT] [--failures]
"""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

H = ("modular", "integral", "open")
WEATHER = ("jacket", "pants", "gloves", "boots", "rainwear")

DEV062 = (
    # natural needs, Czech
    ("need", "cs", "v zimě mě na motorce zebou prsty", {"s": "confirm", "c": ("gloves",), "warm": True}),
    ("need", "cs", "chci si za jízdy povídat s manželkou vzadu", {"s": "confirm", "c": ("intercom",),
                                                                 "riders_min": 2}),
    ("need", "cs", "pořád mi mokne rozkrok, když prší", {"s": "ask", "q": ("kalhot",)}),
    ("need", "cs", "chci helmu, co se nebude zamlžovat", {"s": "confirm", "c": H, "anti_fog": True}),
    ("need", "cs", "budu jezdit i v listopadu, potřebuju teplou bundu", {"s": "confirm", "c": ("jacket",),
                                                                         "warm": True}),
    ("need", "cs", "na léto něco vzdušného na ruce", {"s": "confirm", "c": ("gloves",), "season": "summer"}),
    ("need", "cs", "jezdíme ve třech a chceme se slyšet", {"s": "confirm", "c": ("intercom",), "riders_min": 3}),
    ("need", "cs", "potřebuju se spojit s kamarády na vyjížďce", {"s": "ask", "q": ("kolik",)}),
    # natural needs, Slovak
    ("need", "sk", "v zime mi mrznú ruky na motorke", {"s": "confirm", "c": ("gloves",), "warm": True}),
    ("need", "sk", "chcem sa rozprávať so spolujazdkyňou počas jazdy", {"s": "confirm", "c": ("intercom",),
                                                                      "riders_min": 2}),
    ("need", "sk", "potrebujem niečo proti dažďu", {"s": "ask", "q": ("bund", "kalhot")}),
    # several conditions in one sentence
    ("multi", "cs", "kožené rukavice na zimu do 2500", {"s": "confirm", "c": ("gloves",), "leather": True,
                                                        "season": "winter", "max": 2500}),
    ("multi", "cs", "bílá integrálka velikost L do 5000", {"s": "confirm", "c": ("integral",), "color": "white",
                                                           "size": "L", "max": 5000}),
    ("multi", "cs", "pánské nepromokavé boty 44", {"s": "confirm", "c": ("boots",), "gender": "men",
                                                    "waterproof": True, "size": "44"}),
    ("multi", "sk", "dámske zimné nohavice do 4000 korún", {"s": "confirm", "c": ("pants",), "gender": "women",
                                                             "season": "winter", "max": 4000}),
    ("multi", "cs", "helmu a rukavice", {"s": "ask_or_confirm", "c": H + ("gloves",)}),
    # OR between values
    ("or", "cs", "bunda pánská nebo dámská", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "cs", "dámské nebo pánské rukavice do 2000", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "sk", "pánska alebo dámska bunda", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "cs", "modrá nebo černá bunda", {"s": "confirm", "c": ("jacket",), "color": ("blue", "black")}),
    ("or", "cs", "bunda nebo kalhoty do deště", {"s": "confirm", "c": ("jacket", "pants"), "rain": True}),
    ("or", "cs", "unisex rukavice", {"s": "confirm", "c": ("gloves",), "gender": "unisex"}),
    # contradictions
    ("contradiction", "cs", "zimní letní rukavice", {"s": "refuse"}),
    ("contradiction", "cs", "helma od 7000 do 3000", {"s": "refuse"}),
    ("contradiction", "cs", "kožené rukavice bez kůže", {"s": "refuse"}),
    # ambiguous or outside the assortment
    ("ambiguous", "cs", "něco pro motorkáře", {"s": "ask"}),
    ("ambiguous", "cs", "dárek pro přítele motorkáře do 2000", {"s": "ask"}),
    ("ood", "cs", "vysavač", {"s": "refuse"}),
    ("ood", "cs", "hokejová helma", {"s": "refuse"}),
    ("ood", "sk", "zimná bunda na lyže", {"s": "refuse"}),
    ("ood", "cs", "letenka do Říma", {"s": "refuse"}),
    # negation
    ("negation", "cs", "kalhoty, ale ne kožené", {"s": "confirm", "c": ("pants",), "no_leather": True}),
    ("negation", "cs", "jakákoli helma kromě otevřené", {"s": "confirm", "c": ("modular", "integral")}),
    ("negation", "sk", "topánky nie čierne do 3000", {"s": "confirm", "c": ("boots",), "not_color": "black",
                                                      "max": 3000}),
    # identifiers
    ("code", "cs", "SYN-000123", {"s": "confirm", "code": "SYN-000123"}),
    ("code", "cs", "máte SYN-000045?", {"s": "confirm", "code": "SYN-000045"}),
    ("code", "cs", "QX-999999", {"s": "refuse"}),
    ("code", "cs", "helma SYN-000123", {"s": "refuse"}),
    # budget and currency
    ("budget", "cs", "interkom maximálně za 2500", {"s": "confirm", "c": ("intercom",), "max": 2500}),
    ("budget", "cs", "boty od 3000 do 4500", {"s": "confirm", "c": ("boots",), "min": 3000, "max": 4500}),
    ("budget", "sk", "prilba do 200 eur", {"s": "ask", "q": ("korun",)}),
    # facts the catalogue does not have
    ("missing", "cs", "helma s homologací ECE 22.06", {"s": "refuse"}),
    ("missing", "cs", "bunda s kapucí", {"s": "refuse"}),
    ("missing", "cs", "helma do 1400 gramů", {"s": "refuse"}),
    # one variant must meet size, price and stock together
    ("variant", "cs", "bunda XL skladem do 3100", {"s": "confirm", "c": ("jacket",), "size": "XL", "stock": True,
                                                   "max": 3100}),
    ("variant", "cs", "rukavice M do 1500 skladem", {"s": "confirm", "c": ("gloves",), "size": "M", "max": 1500,
                                                     "stock": True}),
    ("variant", "sk", "nohavice veľkosť S skladom", {"s": "confirm", "c": ("pants",), "size": "S", "stock": True}),
    # vehicle compatibility
    ("fitment", "cs", "baterie Honda CB500F 2018", {"s": "confirm", "c": ("battery",),
                                                    "fit": ("Honda", "CB500F", 2018, None)}),
    ("fitment", "cs", "řetěz na Suzuki V-Strom 650", {"s": "ask", "q": ("rok",)}),
    ("fitment", "cs", "olejový filtr BMW R 1250 GS 2010", {"s": "refuse"}),
    ("fitment", "cs", "zadní destičky KTM 390 Duke 2019", {"s": "confirm", "c": ("brake_pads",),
                                                           "fit": ("KTM", "390 Duke", 2019, "rear")}),
    ("fitment", "cs", "kufr na Harley Sportster 2018", {"s": "refuse"}),
    # typos
    ("typo", "cs", "rukavyce zimni", {"s": "confirm", "c": ("gloves",), "season": "winter"}),
    ("typo", "cs", "bunad do 3000", {"s": "confirm", "c": ("jacket",), "max": 3000}),
    ("typo", "cs", "interkon pro dva", {"s": "confirm", "c": ("intercom",), "riders_min": 2}),
    ("typo", "sk", "prilbu vyklopnu", {"s": "confirm", "c": ("modular",)}),
    # conversational
    ("conversational", "cs", "dobrý den, prosím o radu, hledám letní kalhoty",
     {"s": "confirm", "c": ("pants",), "season": "summer"}),
    ("conversational", "cs", "co mi doporučíte na dlouhé výlety", {"s": "ask"}),
    ("conversational", "sk", "ahoj, máte nejaké vyhrievané rukavice?", {"s": "confirm", "c": ("gloves",),
                                                                        "heated": True}),
    ("conversational", "cs", "nejlevnější pláštěnka co máte", {"s": "confirm", "c": ("rainwear",),
                                                               "sort": "price_asc"}),
)

TEST062 = (
    # natural needs, Czech
    ("need", "cs", "při jízdě v zimě mi mrznou ruce i v rukavicích", {"s": "ask"}),
    ("need", "cs", "potřebuju na motorku teplé rukavice, je mi zima", {"s": "confirm", "c": ("gloves",),
                                                                       "warm": True}),
    ("need", "cs", "chtěl bych si povídat s přítelkyní, když jede se mnou", {"s": "confirm", "c": ("intercom",),
                                                                             "riders_min": 2}),
    ("need", "cs", "jezdíme v partě po pěti a chceme se domluvit", {"s": "confirm", "c": ("intercom",),
                                                                    "riders_min": 5}),
    ("need", "cs", "zamlžuje se mi plexi na helmě", {"s": "ask"}),
    ("need", "cs", "nová helma, ať se mi nemlží", {"s": "confirm", "c": H, "anti_fog": True}),
    ("need", "cs", "v létě se v bundě strašně potím", {"s": "ask"}),
    ("need", "cs", "potřebuju se nějak chránit před deštěm na motorce", {"s": "ask", "q": ("bund", "kalhot")}),
    ("need", "cs", "zebou mě nohy, hlavně prsty", {"s": "confirm", "c": ("boots",), "warm": True}),
    ("need", "cs", "chci pořádně teplou bundu do zimy", {"s": "confirm", "c": ("jacket",), "warm": True}),
    ("need", "cs", "něco, abych slyšel navigaci v helmě", {"s": "ask"}),
    ("need", "cs", "hledám dárek pro motorkáře", {"s": "ask"}),
    # natural needs, Slovak
    ("need", "sk", "mrznú mi prsty na rukách", {"s": "confirm", "c": ("gloves",), "warm": True}),
    ("need", "sk", "chceme sa rozprávať traja počas jazdy", {"s": "confirm", "c": ("intercom",),
                                                             "riders_min": 3}),
    ("need", "sk", "jazdím do práce aj keď prší", {"s": "ask", "q": ("bund", "kalhot")}),
    ("need", "sk", "potrebujem teplú bundu na zimu", {"s": "confirm", "c": ("jacket",), "warm": True}),
    ("need", "sk", "zahmlieva sa mi prilba", {"s": "ask"}),
    ("need", "sk", "chcem komunikovať s kamarátmi na motorkách", {"s": "ask", "q": ("kolik",)}),
    # several conditions in one sentence
    ("multi", "cs", "dámská zimní bunda velikost M do 5000", {"s": "confirm", "c": ("jacket",), "gender": "women",
                                                               "season": "winter", "size": "M", "max": 5000}),
    ("multi", "cs", "kožené pánské rukavice velikost XL", {"s": "confirm", "c": ("gloves",), "leather": True,
                                                            "gender": "men", "size": "XL"}),
    ("multi", "cs", "nepromokavá letní bunda", {"s": "confirm", "c": ("jacket",), "waterproof": True,
                                                "season": "summer"}),
    ("multi", "cs", "teplé a nepromokavé rukavice", {"s": "confirm", "c": ("gloves",), "warm": True,
                                                     "waterproof": True}),
    ("multi", "cs", "výklopná helma s clonou i pinlockem do 6000", {"s": "confirm", "c": ("modular",),
                                                                    "sun_visor": True, "anti_fog": True,
                                                                    "max": 6000}),
    ("multi", "cs", "interkom pro čtyři do 4000 skladem", {"s": "confirm", "c": ("intercom",), "riders_min": 4,
                                                           "max": 4000, "stock": True}),
    ("multi", "sk", "pánske kožené topánky veľkosť 43", {"s": "confirm", "c": ("boots",), "gender": "men",
                                                         "leather": True, "size": "43"}),
    ("multi", "sk", "nepremokavá zimná bunda do 5000 korún", {"s": "confirm", "c": ("jacket",),
                                                               "waterproof": True, "season": "winter",
                                                               "max": 5000}),
    ("multi", "cs", "zimní bundu a kalhoty", {"s": "ask_or_confirm", "c": ("jacket", "pants"),
                                              "season": "winter"}),
    ("multi", "cs", "helma a interkom", {"s": "ask_or_confirm", "c": H + ("intercom",)}),
    # OR between values
    ("or", "cs", "pánské nebo dámské boty", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "cs", "rukavice dámské nebo pánské velikost M", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "cs", "pro muže nebo pro ženy bunda", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "sk", "dámske alebo pánske nohavice", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "cs", "funkční prádlo pánské či dámské", {"s": "ask", "q": ("pansk", "damsk")}),
    ("or", "cs", "šedá nebo bílá helma", {"s": "confirm", "c": H, "color": ("grey", "white")}),
    ("or", "sk", "červená alebo modrá bunda", {"s": "confirm", "c": ("jacket",), "color": ("red", "blue")}),
    ("or", "cs", "boty nebo rukavice do zimy", {"s": "confirm", "c": ("boots", "gloves"), "season": "winter"}),
    ("or", "cs", "dětská nebo dámská bunda", {"s": "ask", "q": ("dets", "damsk")}),
    ("or", "cs", "unisex bunda", {"s": "confirm", "c": ("jacket",), "gender": "unisex"}),
    # contradictions
    ("contradiction", "cs", "letní zateplená bunda bez zateplení", {"s": "refuse"}),
    ("contradiction", "cs", "rukavice do 800 a zároveň od 2000", {"s": "refuse"}),
    ("contradiction", "cs", "černá bílá bunda", {"s": "ask"}),
    ("contradiction", "cs", "integrální otevřená helma", {"s": "ask_or_confirm", "c": ("integral", "open")}),
    ("contradiction", "sk", "zimné letné rukavice", {"s": "refuse"}),
    # ambiguous or outside the assortment
    ("ambiguous", "cs", "nějaké vybavení na motorku", {"s": "ask"}),
    ("ambiguous", "cs", "co je nejlepší?", {"s": "ask"}),
    ("ambiguous", "sk", "niečo na motorku pre syna", {"s": "ask"}),
    ("ood", "cs", "mikrovlnka", {"s": "refuse"}),
    ("ood", "cs", "cyklistické rukavice", {"s": "refuse"}),
    ("ood", "cs", "dětská autosedačka", {"s": "refuse"}),
    ("ood", "cs", "zimní bunda na běžky", {"s": "refuse"}),
    ("ood", "sk", "kosačka na trávu", {"s": "refuse"}),
    ("ood", "cs", "kolik stojí doprava?", {"s": "refuse"}),
    # negation
    ("negation", "cs", "rukavice, ale žádné kožené", {"s": "confirm", "c": ("gloves",), "no_leather": True}),
    ("negation", "cs", "bunda jiná než černá", {"s": "confirm", "c": ("jacket",), "not_color": "black"}),
    ("negation", "cs", "helma, jen ne integrální a ne výklopná", {"s": "confirm", "c": ("open",)}),
    ("negation", "sk", "nohavice bez kože", {"s": "confirm", "c": ("pants",), "no_leather": True}),
    ("negation", "cs", "nechci nic černého", {"s": "ask"}),
    # identifiers
    ("code", "cs", "SYN-000310", {"s": "confirm", "code": "SYN-000310"}),
    ("code", "cs", "syn000452", {"s": "confirm", "code": "SYN-000452"}),
    ("code", "cs", "chci SYN-000123-V02", {"s": "confirm", "code": "SYN-000123"}),
    ("code", "cs", "KV-000045", {"s": "confirm", "code": "SYN-000045"}),
    ("code", "cs", "MD-777777", {"s": "refuse"}),
    ("code", "cs", "boty SYN-000310", {"s": "refuse"}),
    # budget and currency
    ("budget", "cs", "rukavice do patnácti set", {"s": "confirm", "c": ("gloves",), "max": 1500}),
    ("budget", "cs", "levná integrální helma do 2500 Kč", {"s": "confirm", "c": ("integral",), "max": 2500}),
    ("budget", "cs", "kalhoty mezi 2000 a 3000", {"s": "confirm", "c": ("pants",), "min": 2000, "max": 3000}),
    ("budget", "cs", "bunda za 100 dolarů", {"s": "ask", "q": ("korun",)}),
    ("budget", "sk", "rukavice do 1500 Sk", {"s": "ask"}),
    # facts the catalogue does not have
    ("missing", "cs", "helma s certifikací ECE 22.06", {"s": "refuse"}),
    ("missing", "cs", "bunda s chrániči CE level 2", {"s": "refuse"}),
    ("missing", "cs", "rukavice s dotykovými prsty", {"s": "refuse"}),
    ("missing", "cs", "lehká helma pod 1,3 kg", {"s": "refuse"}),
    ("missing", "sk", "bunda s reflexnými prvkami", {"s": "refuse"}),
    # one variant must meet size, price and stock together
    ("variant", "cs", "bunda 2XL skladem do 3200", {"s": "confirm", "c": ("jacket",), "size": "2XL",
                                                    "stock": True, "max": 3200}),
    ("variant", "cs", "boty 42 do 2500 skladem", {"s": "confirm", "c": ("boots",), "size": "42", "max": 2500,
                                                  "stock": True}),
    ("variant", "cs", "integrální helma XS", {"s": "confirm", "c": ("integral",), "size": "XS"}),
    ("variant", "sk", "rukavice veľkosť XL do 2000 korún skladom", {"s": "confirm", "c": ("gloves",),
                                                                     "size": "XL", "max": 2000, "stock": True}),
    # vehicle compatibility
    ("fitment", "cs", "kufry pro BMW R 1250 GS 2023", {"s": "confirm", "c": ("luggage",),
                                                       "fit": ("BMW", "R 1250 GS", 2023, None)}),
    ("fitment", "cs", "baterie na KTM 390 Duke", {"s": "ask", "q": ("rok",)}),
    ("fitment", "cs", "přední destičky Honda CB500F 2016", {"s": "confirm", "c": ("brake_pads",),
                                                            "fit": ("Honda", "CB500F", 2016, "front")}),
    ("fitment", "cs", "olejový filtr Kawasaki Z900 2020", {"s": "confirm", "c": ("oil_filter",),
                                                           "fit": ("Kawasaki", "Z900", 2020, None)}),
    ("fitment", "cs", "řetězová sada Suzuki V-Strom 650 2019", {"s": "confirm", "c": ("chain_kit",),
                                                                "fit": ("Suzuki", "V-Strom 650", 2019, None)}),
    ("fitment", "cs", "baterie Yamaha MT-07 1995", {"s": "refuse"}),
    ("fitment", "cs", "destičky na Triumph Tiger 900 2021", {"s": "refuse"}),
    ("fitment", "sk", "olejový filter na KTM 390 Duke 2018", {"s": "confirm", "c": ("oil_filter",),
                                                              "fit": ("KTM", "390 Duke", 2018, None)}),
    # typos
    ("typo", "cs", "rukavyce", {"s": "confirm", "c": ("gloves",)}),
    ("typo", "cs", "vyklopna helam", {"s": "confirm", "c": ("modular",)}),
    ("typo", "cs", "plastenka do 2000", {"s": "confirm", "c": ("rainwear",), "max": 2000}),
    ("typo", "cs", "zimni bunda", {"s": "confirm", "c": ("jacket",), "season": "winter"}),
    ("typo", "cs", "kalhoty nepromokave", {"s": "confirm", "c": ("pants",), "waterproof": True}),
    ("typo", "sk", "topanky na motorku", {"s": "confirm", "c": ("boots",)}),
    # conversational
    ("conversational", "cs", "dobrý den, sháním pro manželku bundu", {"s": "confirm", "c": ("jacket",),
                                                                       "gender": "women"}),
    ("conversational", "cs", "potřeboval bych interkom, ale ne moc drahý", {"s": "confirm", "c": ("intercom",),
                                                                             "sort": "price_asc"}),
    ("conversational", "cs", "můžete mi doporučit nějakou dobrou helmu?", {"s": "confirm", "c": H}),
    ("conversational", "sk", "dobrý deň, aké máte pláštenky?", {"s": "confirm", "c": ("rainwear",)}),
    ("conversational", "sk", "potreboval by som zimné topánky", {"s": "confirm", "c": ("boots",),
                                                                 "season": "winter"}),
)

ASK = ("ambiguous_intent", "missing_attribute", "model_unavailable")
TOP = 10
# Recorded when both sets were written, before any 0.6.2 tuning (research/REPORT_0.6.2.md).
FROZEN = {"dev": "2cd8ca38744da7f93a91f8d501b2a89b5e0de9d59283b1d969dc3085e3336c24",
          "test": "e2ea5a80f6a2f55a3e3307350393d2967ad205b8f03bfc50d11c10ea06b087c6"}

# Label QA, done with the database truth only, before any engine ran on TEST062: these
# positive expectations name conditions that no catalogue product meets, so the correct
# response is to show nothing. Applied openly in scoring; the case tuples stay unchanged.
ERRATA = {
    "pánské nepromokavé boty 44": "refuse",
    "dámská zimní bunda velikost M do 5000": "refuse",
    "pánske kožené topánky veľkosť 43": "refuse",
    "kožené rukavice na zimu do 2500": "refuse",
}


def truth_class():
    from .eval_next import Truth

    class StrictLeather(Truth):
        """As eval_next.Truth, but "kožené" means only genuine leather on a complete material
        list: the documented product rule (search.check_product), not a leather/textile mix."""

        def product_ok(self, pid, e):
            if e.get("leather"):
                f = self.facts.get(pid, {})
                if f.get("materials") != ["genuine_leather"] or f.get("material_coverage_complete") is not True:
                    return False
            return super().product_ok(pid, e)

    return StrictLeather


def expectation(query, e):
    return e | {"s": ERRATA[query]} if query in ERRATA else e


def digest(cases):
    return hashlib.sha256(json.dumps(cases, ensure_ascii=False).encode()).hexdigest()


def _stem(text):
    import unicodedata
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def kind_ok(expect, public, truth_ok):
    shown = bool(public["results"])
    asked = not shown and public["status"] in ASK and bool(public["question"])
    if expect == "confirm":
        return public["status"] == "confirmed" and shown
    if expect == "ask":
        return asked
    if expect == "ask_or_confirm":
        return asked or (public["status"] == "confirmed" and shown and truth_ok)
    return not shown and public["status"] != "confirmed"


def question_quality(e, public):
    """None when no specific question is expected; else whether it names every expected choice."""
    if "q" not in e:
        return None
    if public["results"] or not public["question"]:
        return False
    text = _stem(public["question"] + " " + " ".join(
        str(s.get("label", "")) + " " + str(s.get("answer", "")) for s in public.get("suggestions") or ()))
    return all(stem in text for stem in e["q"])


def suggestion(e, public):
    """Product type proposed on the first answer button: right / wrong / none / unscored.

    Right when it is one of the expected types; wrong when no product was expected at all
    ("refuse") or it is not an expected type."""
    first = next((s for s in public.get("suggestions") or () if s.get("choose")), None)
    if public["results"] or first is None:
        return "none"
    family = ("modular", "integral", "open") if first["choose"] == "helmet" else (first["choose"],)
    if e["s"] == "refuse":
        return "wrong"
    if "c" not in e:
        return "unscored"
    return "right" if set(family) & set(e["c"]) else "wrong"


def ndcg(hits, total):
    ideal = sum(1 / math.log2(i + 2) for i in range(min(TOP, total)))
    return sum(1 / math.log2(i + 2) for i, hit in enumerate(hits) if hit) / ideal if ideal else 0.0


def evaluate(respond, truth, cases):
    from .eval_next import PARTS
    rows = []
    for group, lang, query, e in cases:
        e = expectation(query, e)
        started = time.perf_counter()
        public = respond(query)
        ms = (time.perf_counter() - started) * 1000
        results = public["results"][:TOP]
        conditions = {k: v for k, v in e.items() if k not in ("s", "sort", "q")}
        bad = [r["id"] for r in results
               if conditions and not truth.meets(r["id"], (r.get("variant") or {}).get("id"), conditions)]
        positive = e["s"] in ("confirm", "ask_or_confirm")
        row = {"group": group, "lang": lang, "query": query, "expect": e["s"], "status": public["status"],
               "question": public["question"], "shown": len(results), "ms": round(ms, 1),
               "violations": len(bad) if positive else 0, "violating_ids": bad if positive else [],
               "false_confirmation": not positive and bool(results),
               "unverified_fitment": sum(1 for r in results if truth.category[r["id"]] in PARTS
                                         and "code" not in e and not ("fit" in e and truth.fits(r["id"], e["fit"]))),
               "question_ok": question_quality(e, public), "suggestion": suggestion(e, public)}
        row["kind_ok"] = kind_ok(e["s"], public, not bad)
        if e["s"] == "confirm" and conditions:
            relevant = truth.relevant(conditions)
            hits = [r["id"] in relevant for r in results]
            row |= {"relevant": len(relevant), "hits": sum(hits),
                    "recall_at_10": sum(hits) / len(relevant) if relevant else None,
                    "recall_at_10_capped": sum(hits) / min(TOP, len(relevant)) if relevant else None,
                    "ndcg_at_10": ndcg(hits, len(relevant)) if relevant else None,
                    "p_at_5": sum(hits[:5]) / min(5, len(results)) if results else None}
        rows.append(row)
    return rows


def _mean(values):
    values = list(values)
    return (round(sum(values) / len(values), 3), len(values)) if values else (None, 0)


def summarize(rows):
    positive = [r for r in rows if r["expect"] == "confirm" and r.get("relevant")]
    shown = [r for r in positive if r["shown"]]
    asked = [r for r in rows if r["question_ok"] is not None]
    groups = {}
    for r in rows:
        good, total = groups.get(r["group"], (0, 0))
        groups[r["group"]] = (good + r["kind_ok"], total + 1)
    langs = {}
    for r in rows:
        good, total = langs.get(r["lang"], (0, 0))
        langs[r["lang"]] = (good + r["kind_ok"], total + 1)
    latencies = sorted(r["ms"] for r in rows)

    def metric(name, subset):
        value, count = _mean(r[name] for r in subset)
        return {"value": value, "denominator": count}

    return {
        "queries": len(rows),
        "response_kind": f"{sum(r['kind_ok'] for r in rows)}/{len(rows)}",
        "hard_violations": sum(r["violations"] for r in rows),
        "unverified_fitment_shown": sum(r["unverified_fitment"] for r in rows),
        "false_confirmations": sum(r["false_confirmation"] for r in rows),
        "coverage": f"{len(shown)}/{len(positive)}",
        "clarification_quality": f"{sum(bool(r['question_ok']) for r in asked)}/{len(asked)}",
        "type_suggestions": {k: sum(r["suggestion"] == k for r in rows) for k in ("right", "wrong", "unscored")},
        # Standard: every positive query counts; nothing shown = 0.
        "recall_at_10": metric("recall_at_10", positive),
        "recall_at_10_capped": metric("recall_at_10_capped", positive),
        "ndcg_at_10": metric("ndcg_at_10", positive),
        # Conditional: only queries that showed something.
        "conditional_p_at_5": metric("p_at_5", shown),
        "conditional_ndcg_at_10": metric("ndcg_at_10", shown),
        "latency_ms_p50": latencies[len(latencies) // 2] if latencies else None,
        "latency_ms_p95": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else None,
        "by_group": {g: f"{a}/{b}" for g, (a, b) in sorted(groups.items())},
        "by_language": {g: f"{a}/{b}" for g, (a, b) in sorted(langs.items())},
    }


def main(argv=None):
    from . import knowledge
    parser = argparse.ArgumentParser(description="Discovery Next 0.6.2 evaluation")
    parser.add_argument("split", choices=("dev", "test", "hash"))
    parser.add_argument("--db", type=Path,
                        default=knowledge.DATA / f"synthetic-demo-v{knowledge.SCHEMA_VERSION}.sqlite3")
    parser.add_argument("--engine", default="rules", help="rules | semantic | any name engines() knows")
    parser.add_argument("--json", type=Path, help="write rows and summary here (outside Git)")
    parser.add_argument("--failures", action="store_true")
    args = parser.parse_args(argv)
    if args.split == "hash":
        print(json.dumps({"dev": digest(DEV062), "test": digest(TEST062), "dev_cases": len(DEV062),
                          "test_cases": len(TEST062), "errata": ERRATA}, ensure_ascii=False, indent=1))
        return 0
    if not args.db.is_file():
        print(f"Databáze nenalezena: {args.db}.")
        return 2
    respond = engines(args.engine, args.db)
    cases = DEV062 if args.split == "dev" else TEST062
    rows = evaluate(respond, truth_class()(args.db), cases)
    summary = summarize(rows) | {"engine": args.engine, "split": args.split, "cases_sha256": digest(cases)}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.failures:
        for r in rows:
            if not r["kind_ok"] or r["violations"] or r["unverified_fitment"] or r["question_ok"] is False:
                print(f"- [{r['group']}/{r['lang']}] {r['query']!r} expect={r['expect']} got={r['status']} "
                      f"shown={r['shown']} viol={r['violating_ids'][:3]} qok={r['question_ok']} "
                      f"q={r['question']!r}")
    if args.json:
        args.json.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    return 1 if summary["hard_violations"] or summary["unverified_fitment_shown"] else 0


def engines(name, db):
    """respond(query) -> public answer. 'rules' is the default customer path."""
    from . import adaptive, search
    index = search.Index.open(db)
    if name == "rules":
        service = adaptive.Adaptive(index)
    elif name in ("semantic", "semantic_noguard"):
        service = adaptive.Adaptive(index, adaptive.open_semantic(index))
        service.domain_guard = name == "semantic"
    else:
        raise ValueError("unknown engine")
    return lambda query: service.respond(query, TOP)[0]


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    raise SystemExit(main())
