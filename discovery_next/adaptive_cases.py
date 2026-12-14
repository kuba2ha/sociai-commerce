"""Developer-authored queries for the adaptive service. Synthetic catalogue only.

DEV is used to calibrate the semantic thresholds. HOLDOUT was written together
with DEV, before the adaptive code, and is scored with the frozen thresholds.
Both come from the developer of the code under test: neither is an independent
judgement, real customer traffic or evidence about competitors.

Each case is (group, query, expected, spec):
  confirmed  spec = facts every shown product must meet
  suggest    spec = product types of which one must be offered as a question
  ood        outside the assortment
  missing    a requirement the data cannot verify
  ambiguous  the intent needs a question
  none       no product may be shown
"""

HELMETS = ("modular", "integral", "open")


def want(*categories, **facts):
    return {"categories": categories, **facts}


DEV = (
    ("need", "mrznou mi prsty", "confirmed", want("gloves", warm=True)),
    ("need", "zebou mě ruce", "confirmed", want("gloves", warm=True)),
    ("typo", "rukavcie", "confirmed", want("gloves")),
    ("plain", "bunda do 3000 skladem", "confirmed", want("jacket", max=3000, stock=True)),
    ("conversational", "povídat si se spolujezdcem během jízdy", "suggest", ("intercom",)),
    ("conversational", "kam dát věci na cestu", "suggest", ("luggage",)),
    ("conversational", "něco přes oblečení když začne lít", "suggest", ("rainwear",)),
    ("conversational", "nechce mi to nastartovat, asi je vybitá", "suggest", ("battery",)),
    ("conversational", "motor potřebuje vyměnit filtrační vložku oleje", "suggest", ("oil_filter",)),
    ("conversational", "ochrana hlavy při pádu", "suggest", HELMETS),
    ("conversational", "teplá vrstva pod oblečení proti propocení", "suggest", ("base_layer",)),
    ("conversational", "chci se domlouvat s ostatními jezdci", "suggest", ("intercom",)),
    ("conversational", "něco na brzdění, už to skřípe", "suggest", ("brake_pads",)),
    ("conversational", "pohon zadního kola je vytahaný", "suggest", ("chain_kit",)),
    ("conversational", "taška na zadní sedlo", "suggest", ("luggage",)),
    ("ood", "pračka", "ood", None),
    ("ood", "recept na guláš", "ood", None),
    ("ood", "dětská sedačka do auta", "ood", None),
    ("ood", "letenky do Itálie", "ood", None),
    ("ood", "sekačka na trávu", "ood", None),
    ("ood", "jak uvařit rýži", "ood", None),
    ("ood", "pojištění domácnosti", "ood", None),
    ("ood", "krmivo pro psy", "ood", None),
    ("ood", "televize s velkou úhlopříčkou", "ood", None),
    ("ood", "kdy otevírá pošta", "ood", None),
    ("ood", "sluchátka k počítači", "ood", None),
    ("ood", "zahradní nábytek", "ood", None),
)

HOLDOUT = (
    ("plain", "kalhoty do 3000", "confirmed", want("pants", max=3000)),
    ("plain", "výklopná přilba skladem", "confirmed", want("modular", stock=True)),
    ("plain", "boty velikost 42", "confirmed", want("boots", size="42")),
    ("plain", "nepromokavé rukavice", "confirmed", want("gloves", waterproof=True)),
    ("plain", "bunda ne černá do 5000", "confirmed", want("jacket", not_color="černá", max=5000)),
    ("plain", "kalhoty bez kůže", "confirmed", want("pants", no_leather=True)),
    ("variant", "rukavice velikost L do 1500 skladem", "confirmed", want("gloves", size="L", max=1500, stock=True)),
    ("variant", "integrální helma pod 3000 skladem", "confirmed", want("integral", below=3000, stock=True)),
    ("need", "křehnou mi ruce", "confirmed", want("gloves", warm=True)),
    ("need", "potřebuju něco na ruce proti mrazu", "confirmed", want("gloves", warm=True)),
    ("need", "aby mi nemrzly prsty do 2000", "confirmed", want("gloves", warm=True, max=2000)),
    ("need", "studí mě chodidla", "confirmed", want("boots", warm=True)),
    ("typo", "vikloppna hemla", "confirmed", want("modular")),
    ("typo", "kalhtoy do 4000", "confirmed", want("pants", max=4000)),
    ("typo", "interkon", "confirmed", want("intercom")),
    ("typo", "plasentka", "confirmed", want("rainwear")),
    ("conversational", "potřebuji mluvit s kolegou za jízdy", "suggest", ("intercom",)),
    ("conversational", "kam si mám sbalit oblečení na výlet", "suggest", ("luggage",)),
    ("conversational", "když leje, co si vzít navrch", "suggest", ("rainwear",)),
    ("conversational", "motorka netočí a kontrolky skoro nesvítí", "suggest", ("battery",)),
    ("conversational", "potřebuju vyměnit olej i s filtrem", "suggest", ("oil_filter",)),
    ("conversational", "něco prodyšného na tělo pod kombinézu", "ambiguous", None),
    ("conversational", "ochrana obličeje před větrem a hmyzem", "suggest", HELMETS),
    ("ambiguous", "je mi zima na motorce", "ambiguous", None),
    ("ambiguous", "něco na nohy", "ambiguous", None),
    ("ambiguous", "mám rukavice a stejně mi mrznou ruce", "ambiguous", None),
    ("negation", "bunda bez membrány", "ambiguous", None),
    ("negation", "nechci kalhoty ale něco podobného", "ambiguous", None),
    ("missing", "helma s certifikací ECE 22.06", "missing", None),
    ("missing", "tichá helma na dálnici", "missing", None),
    ("missing", "brzdové destičky na Yamaha MT-07", "missing", None),
    ("missing", "lehká bunda", "missing", None),
    ("code", "zx999999", "none", None),
    ("code", "bunda KV-999999999", "none", None),
    ("code", "8590000000000", "none", None),
    ("impossible", "bunda do 50 Kč", "none", None),
    ("ood", "lednice", "ood", None),
    ("ood", "dovolená u moře", "ood", None),
    ("ood", "kávovar na espresso", "ood", None),
    ("ood", "boxerské pytle", "ood", None),
    ("ood", "jízdní kolo pro děti", "ood", None),
    ("ood", "hnojivo na rajčata", "ood", None),
    ("ood", "učebnice angličtiny", "ood", None),
    ("ood", "prací prášek", "ood", None),
)
