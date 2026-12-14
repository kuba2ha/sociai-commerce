"""Development queries for 0.6.0: free to tune on. Format as in eval_holdout.py.

Handwritten cases (including the owner's seven examples) plus seeded template
variations. Phrasings differ from the holdout on purpose.
"""
import random

H = ("modular", "integral", "open")

OWNER = (
    ("owner", "cs", "Chci si povídat se spolujezdcem.", {"s": "confirm", "c": ("intercom",), "riders_min": 2}),
    ("owner", "cs", "Potřebuji helmu, ve které se mi nebude mlžit plexi.", {"s": "confirm", "c": H, "anti_fog": True}),
    ("owner", "cs", "Jezdím každý den do práce i v dešti.", {"s": "ask", "c": ("rainwear", "jacket", "pants")}),
    ("owner", "cs", "Chci něco na motorku, aby mi v zimě nemrzly ruce.", {"s": "confirm", "c": ("gloves",),
                                                                          "warm": True}),
    ("owner", "cs", "Potřebuji bundu na léto do 4 000 Kč.", {"s": "confirm", "c": ("jacket",), "season": "summer",
                                                             "max": 4000}),
    ("owner", "cs", "Mám BMW R 1250 GS a hledám kompatibilní kufry.", {"s": "ask", "c": ("luggage",)}),
    ("owner", "cs", "Chci komunikovat se třemi kamarády na motorce.", {"s": "confirm", "c": ("intercom",),
                                                                       "riders_min": 4}),
)

HAND = (
    ("need", "cs", "mrznou mi prsty", {"s": "confirm", "c": ("gloves",), "warm": True}),
    ("need", "cs", "je mi zima na ruce", {"s": "confirm", "c": ("gloves",), "warm": True}),
    ("need", "cs", "mrznou mi nohy", {"s": "ask", "c": ("pants", "boots")}),
    ("need", "cs", "zebou mě prsty na nohou", {"s": "confirm", "c": ("boots",), "warm": True}),
    ("need", "cs", "mám rukavice a stejně mi mrznou ruce", {"s": "ask"}),
    ("need", "cs", "chci mluvit se spolujezdcem", {"s": "confirm", "c": ("intercom",), "riders_min": 2}),
    ("need", "cs", "bavit se s kámošem na motorce", {"s": "confirm", "c": ("intercom",), "riders_min": 2}),
    ("need", "cs", "spojení se dvěma dalšími motorkáři", {"s": "confirm", "c": ("intercom",), "riders_min": 3}),
    ("need", "cs", "komunikátor pro šest motorek", {"s": "confirm", "c": ("intercom",), "riders_min": 6}),
    ("need", "cs", "interkom pro celou partu", {"s": "ask", "c": ("intercom",)}),
    ("need", "sk", "chcem hovoriť so spolujazdkyňou", {"s": "confirm", "c": ("intercom",), "riders_min": 2}),
    ("need", "cs", "aby se mi nemlžil štít", {"s": "confirm", "c": H, "anti_fog": True}),
    ("need", "cs", "helma proti mlžení", {"s": "confirm", "c": H, "anti_fog": True}),
    ("need", "cs", "zamlžuje se mi hledí", {"s": "ask"}),
    ("need", "cs", "výklopná helma co se nemlží do 5000", {"s": "confirm", "c": ("modular",), "anti_fog": True,
                                                           "max": 5000}),
    ("need", "cs", "jezdím i když prší", {"s": "ask", "c": ("rainwear", "jacket", "pants")}),
    ("need", "cs", "do práce jezdím i za deště, potřebuju bundu", {"s": "confirm", "c": ("jacket",), "rain": True}),
    ("need", "cs", "nechci zmoknout", {"s": "ask", "c": ("rainwear", "jacket", "pants")}),
    ("need", "cs", "na dojíždění do práce", {"s": "ask"}),
    ("need", "sk", "chodím do práce na motorke aj v daždi", {"s": "ask", "c": ("rainwear", "jacket", "pants")}),
    ("need", "sk", "mrznú mi prsty", {"s": "confirm", "c": ("gloves",), "warm": True}),
    ("need", "cs", "aby mi nebylo horko v bundě", {"s": "ask"}),
    ("need", "cs", "prodyšná bunda na léto", {"s": "confirm", "c": ("jacket",), "breathable": True,
                                               "season": "summer"}),
    ("fitment", "cs", "kufry BMW R 1250 GS 2022", {"s": "confirm", "c": ("luggage",),
                                                   "fit": ("BMW", "R 1250 GS", 2022, None)}),
    ("fitment", "cs", "Mám BMW R 1250 GS z roku 2020 a hledám kufry", {"s": "confirm", "c": ("luggage",),
                                                                       "fit": ("BMW", "R 1250 GS", 2020, None)}),
    ("fitment", "cs", "zadní destičky na Yamahu MT-07 2021", {"s": "confirm", "c": ("brake_pads",),
                                                              "fit": ("Yamaha", "MT-07", 2021, "rear")}),
    ("fitment", "cs", "destičky Yamaha MT-07 2021", {"s": "ask", "c": ("brake_pads",)}),
    ("fitment", "cs", "baterie KTM 390 Duke", {"s": "ask", "c": ("battery",)}),
    ("fitment", "cs", "olejový filtr na Hondu CB500F 2019", {"s": "confirm", "c": ("oil_filter",),
                                                             "fit": ("Honda", "CB500F", 2019, None)}),
    ("fitment", "cs", "řetězová sada Kawasaki Z900", {"s": "ask", "c": ("chain_kit",)}),
    ("fitment", "cs", "kufry na Ducati Monster 2015", {"s": "refuse"}),
    ("fitment", "cs", "něco na Hondu", {"s": "ask"}),
    ("fitment", "sk", "olejový filter Honda CB500F 2021", {"s": "confirm", "c": ("oil_filter",),
                                                           "fit": ("Honda", "CB500F", 2021, None)}),
    ("contradiction", "cs", "bunda pod 1000 nad 5000", {"s": "refuse"}),
    ("contradiction", "cs", "helma do 5 eur", {"s": "ask"}),
    ("contradiction", "cs", "rukavice do 50 €", {"s": "ask"}),
    ("contradiction", "cs", "bunda certifikovaná AA", {"s": "refuse"}),
    ("ood", "cs", "televize", {"s": "refuse"}),
    ("ood", "cs", "kuchařka", {"s": "refuse"}),
    ("ood", "cs", "golfové rukavice", {"s": "refuse"}),
    ("ood", "cs", "cyklistická helma", {"s": "refuse"}),
    ("ood", "cs", "pneumatika na kolo", {"s": "refuse"}),
    ("ood", "sk", "práčka", {"s": "refuse"}),
    ("ood", "cs", "dárek pro tátu", {"s": "ask"}),
    ("code", "cs", "SYN-000005", {"s": "confirm", "code": "SYN-000005"}),
    ("code", "cs", "syn-000050-v01", {"s": "confirm", "code": "SYN-000050"}),
    ("code", "cs", "KV-123456", {"s": "refuse"}),
    ("conversational", "cs", "ahoj, máte nějaký levný interkom?", {"s": "confirm", "c": ("intercom",),
                                                                   "sort": "price_asc"}),
    ("conversational", "cs", "prosím vás, jaké máte zimní boty?", {"s": "confirm", "c": ("boots",),
                                                                   "season": "winter"}),
    ("conversational", "cs", "sháním pořádné rukavice na zimu do dvou tisíc",
     {"s": "confirm", "c": ("gloves",), "season": "winter", "max": 2000}),
    ("conversational", "sk", "dobrý deň, potrebujem nohavice do dažďa", {"s": "confirm", "c": ("pants",),
                                                                        "rain": True}),
    ("conversational", "sk", "máte nejaké lacné rukavice?", {"s": "confirm", "c": ("gloves",), "sort": "price_asc"}),
    ("negation", "cs", "boty, ale ne kožené", {"s": "confirm", "c": ("boots",), "no_leather": True}),
    ("negation", "cs", "helma kromě integrální", {"s": "confirm", "c": ("modular", "open")}),
    ("negation", "sk", "bunda nie čierna do 3000", {"s": "confirm", "c": ("jacket",), "not_color": "black",
                                                    "max": 3000}),
    ("negation", "cs", "nechci výklopnou", {"s": "ask"}),
)

WORDS = {
    "gloves": ("rukavice", "rukavice"), "jacket": ("bunda", "bunda"), "pants": ("kalhoty", "nohavice"),
    "boots": ("boty", "topánky"), "modular": ("výklopná helma", "výklopná prilba"),
    "integral": ("integrální helma", "integrálna prilba"), "base_layer": ("funkční prádlo", "funkčné prádlo"),
}
COLORS = {"black": ("černá", "čierna"), "white": ("bílá", "biela"), "blue": ("modrá", "modrá")}
SIZES = {"boots": ("41", "43", "45")}


def generated(seed=6060, count=150):
    """Seeded template variations, Czech and Slovak."""
    rng = random.Random(seed)
    out = []
    for number in range(count):
        category = rng.choice(tuple(WORDS))
        sk = number % 4 == 3
        word = WORDS[category][sk]
        money = rng.choice((1500, 2500, 3500, 4500, 6000))
        currency = " korún" if sk else rng.choice(("", " Kč", ",-"))
        size = rng.choice(SIZES.get(category, ("S", "M", "L", "XL")))
        color = rng.choice(tuple(COLORS))
        kind = number % 9
        if kind == 0:
            out.append(("gen", "sk" if sk else "cs", f"{word} do {money}{currency}",
                        {"s": "confirm", "c": (category,), "max": money}))
        elif kind == 1:
            size_word = "veľkosť" if sk else rng.choice(("velikost", "vel."))
            out.append(("gen", "sk" if sk else "cs", f"{word} {size_word} {size} skladem" if not sk
                        else f"{word} {size_word} {size} skladom",
                        {"s": "confirm", "c": (category,), "size": size, "stock": True}))
        elif kind == 2:
            out.append(("gen", "sk" if sk else "cs", f"{COLORS[color][sk]} {word}",
                        {"s": "confirm", "c": (category,), "color": color}))
        elif kind == 3:
            no = "nie" if sk else "ne"
            out.append(("gen", "sk" if sk else "cs", f"{word} {no} {COLORS[color][sk]} do {money}",
                        {"s": "confirm", "c": (category,), "not_color": color, "max": money}))
        elif kind == 4:
            adjective = "nepremokavé" if sk else "nepromokavé"
            if category in ("base_layer", "modular", "integral"):
                out.append(("gen", "sk" if sk else "cs", f"{word} {adjective}", {"s": "refuse"}))
            else:
                out.append(("gen", "sk" if sk else "cs", f"{word} {adjective}",
                            {"s": "confirm", "c": (category,), "waterproof": True}))
        elif kind == 5:
            out.append(("gen", "sk" if sk else "cs", f"{word} pod {money} veľkosť {size}" if sk
                        else f"{word} pod {money} vel {size}",
                        {"s": "confirm", "c": (category,), "below": money, "size": size}))
        elif kind == 6:
            noise = rng.choice(("tichá", "lehoučká", "superodolná", "hodně stylová"))
            out.append(("gen", "cs", f"{word} {noise}", {"s": "ask"}))
        elif kind == 7:
            typo = word.replace("i", "y", 1) if "i" in word else word[:-1] + word[-1] * 2
            out.append(("gen", "sk" if sk else "cs", typo, {"s": "confirm", "c": (category,)}))
        else:
            out.append(("gen", "sk" if sk else "cs", f"{'najlacnejšie' if sk else 'nejlevnější'} {word}",
                        {"s": "confirm", "c": (category,), "sort": "price_asc"}))
    return tuple(out)


def _unique(entries):
    seen, out = set(), []
    for entry in entries:
        key = entry[2].lower()
        if key not in seen:
            seen.add(key)
            out.append(entry)
    return tuple(out)


DEV = _unique(OWNER + HAND + generated())
