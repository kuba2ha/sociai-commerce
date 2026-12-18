# SOCIAI Discovery Next 0.6.5 – lokální experiment

Samostatný balíček `discovery_next/`. Stávající aplikace, API a náhled se nemění.
Základ je jen standardní knihovna Pythonu 3.12. Volitelná laboratoř používá lokální Ollama
(BGE-M3) a lokální Typesense; výchozí režim je lokální. Samostatný experiment 0.6.6 s placeným GPT je vypnutý a omezený na syntetické testovací věty.
Zadání: `research/IMPLEMENTATION_0.5.1.md` až `0.5.4.md`, zadání 0.6.0 od vlastníka, `research/IMPLEMENTATION_0.6.1.md` a `0.6.2.md`.
Technické reporty pro CTO: `research/REPORT_0.6.2.md` (relevance a vektory), `research/REPORT_0.6.1.md` (výkon), `research/REPORT_0.6.0.md`; architektura: `research/ARCHITECTURE_0.6.0.md`.
Větev 0.6.3: `dev/discovery-next-0.6.3` (checkpoint commitnut a pushnut ke kontrole CTO, nemergnuto; výkon 70k na síti zbývá změřit); `research/REPORT_0.6.3.md`. Větev 0.6.2 je commitnutá (`81deb89`) a pushnutá, draft PR #10, nemergnuto. Výchozí cesta zůstává **jen pravidla**.

## 0.6.7 – plánovací checkpoint a konkurenční benchmark (2026-12-18)
Aktuální vývojová větev `dev/discovery-next-0.6.7` vychází z `e2ddb40` (0.6.6, CI 676/676 Windows i Ubuntu).
Načten původní report 27 veřejných záznamů Yasanu: [mapa zdrojů a požadavků](research/YASAN_BENCHMARK_2026-12-14.md),
aktualizovaná [roadmapa](ROADMAP.md) a [zadání 0.6.7](research/IMPLEMENTATION_0.6.7.md).
Zatím pouze dokumentace, runtime zůstává stejný. Nejprve offline opravit potvrzení bez typu výrobku, připravit novou zmrazenou konverzační sadu;
placený běh vyžaduje samostatný souhlas. GPT ani učení neaktivovat, původní A/B zachovat. Výběr designu vlastníkem otevřený.

## 0.6.6 – volitelný cloudový výklad záměru (experiment, ve výchozím stavu VYPNUTO)

Není propojen se serverem, widgetem ani variantami A/B. Ven smí jen pevné syntetické věty ze sad 0.6.6; limit USD 1.50 / 200 volání
v účetní knize mimo Git (`data\discovery-next\ai066\`). Podrobnosti a výsledky: `research/REPORT_0.6.6.md`.
Stabilizace (2026-12-16): oprava překlepů nikdy nepřidá ani neodebere zápor „ne-“, „nekožené“ (CZ/SK) = bez kůže,
protichůdné podmínky vedou na otázku, konverzační paměť drží pohlaví, rozpočet, velikost a výluky (§10 reportu).

```powershell
python -m discovery_next.eval_066 hash
python -m discovery_next.eval_066 run --split test --ai replay --failures   # zdarma, z uložených odpovědí
python -m discovery_next.eval_066 ledger
# placeně jen s výslovným souhlasem:
$env:SOCIAI_AI_EXPERIMENT = "1"; python -m discovery_next.eval_066 run --split smoke --ai cloud --cloud-ok
```

## Spuštění 0.6.5 – dvě varianty vzhledu k výběru (Windows PowerShell)

Jen smyšlená data, jen 127.0.0.1, učení a sběr událostí vypnuté. Stejné API `/next/v1/search` a stejná data pro obě varianty.

```powershell
cd C:\Users\onlyf\SOCIAI-Search
git switch dev/discovery-next-0.6.5
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --demo --db data/discovery-next/synthetic-demo-v3.sqlite3
```
- A – chytré hledání v hlavičce obchodu: http://127.0.0.1:8791/next/demo/a
- B – poradce s výrobky v odpovědi: http://127.0.0.1:8791/next/demo/b
- výchozí stránka 0.6.4 beze změny vzhledu: http://127.0.0.1:8791/next/demo

Kontroly: `python -m discovery_next.eval_065` (10 vět vlastníka + navazující kroky, stará/nová sémantika NEBO),
`python -m discovery_next.browser_065 --channel msedge` (snímky `data\discovery-next\screenshots\065\`, mimo Git).
API v1 má nový nepovinný parametr `owned` (značka a model vlastního výrobku, max. 80 znaků) a odpověď může nést pole `advisor`.
Změna politiky: „pánské nebo dámské“ = sjednocení přesně těchto skupin (dříve povinná otázka). Podrobnosti: `research/REPORT_0.6.5.md`.

## Spuštění 0.6.4 – doporučení, lokální sběr interakcí (Windows PowerShell)

Jen smyšlená data a jen 127.0.0.1. Nic se nenasazuje, nic se neposílá ven, žádný model navíc (BGE-M3 vypnutý).

```powershell
cd C:\Users\onlyf\SOCIAI-Search
git switch dev/discovery-next-0.6.4
$env:SOCIAI_NEXT = "1"
# základ: doporučení + 2 alternativy, „Zobrazit všech N výsledků“
python -m discovery_next.server --demo --db data/discovery-next/synthetic-demo-v3.sqlite3
# volitelně: lokální sběr interakcí (vypnutý, dokud ho na stránce nezaškrtnete) a smyšlené vazby pro doplňky
python -m discovery_next.recommend
python -m discovery_next.server --demo --events --relations data/discovery-next/relations-demo.json --db data/discovery-next/synthetic-demo-v3.sqlite3
```
Otevřete http://127.0.0.1:8791/next/demo. Sběr: dole na stránce „Povolit lokální sběr“ (po každém načtení stránky je znovu vypnutý),
„Smazat lokální data“ vše smaže. Události leží v `data\discovery-next\events\local-events.jsonl` (mimo Git, 7 dní, max. 5 000).
Bez `--events` stránka sběr nenabízí a server zápis odmítne (405).

Offline experiment řazení (nikdy živě, nikdy automaticky):
```powershell
python -m discovery_next.learning replay                       # simulace: základ vs. kandidát
python -m discovery_next.learning build --out data/discovery-next/experiment.json   # z lokálních událostí
python -m discovery_next.server --demo --experimental-ranking data/discovery-next/experiment.json --db data/discovery-next/synthetic-demo-v3.sqlite3
python -m discovery_next.learning clear                        # smazat lokální události
```
Návrat zpět = spustit server bez `--experimental-ranking`. Kontroly: `python -m discovery_next.eval_064` (10 vět vlastníka),
`python -m discovery_next.browser_check --channel msedge` (snímky v `data\discovery-next\screenshots\rules\`, mimo Git).
Podrobnosti: `research/REPORT_0.6.4.md`.

## Spuštění 0.6.0 (Windows PowerShell, ze složky repozitáře)

```powershell
cd C:\cesta\k\SOCIAI-Search
# 1) smyšlený katalog 600 výrobků + smyšlená tabulka kompatibility (označená jako demo)
python -m discovery_next.generate --fitment-demo --out data/discovery-next/fixture-demo
python -m discovery_next.knowledge --source fixture --input data/discovery-next/fixture-demo --db data/discovery-next/synthetic-demo-v3.sqlite3
# 2) server s ukázkovou stránkou (jen loopback 127.0.0.1)
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --demo --db data/discovery-next/synthetic-demo-v3.sqlite3
#    se sémantikou: přidejte --semantic (musí běžet Ollama s bge-m3)
```

Otevřete **http://127.0.0.1:8791/next/demo**. Ukončení Ctrl+C. Databáze má nové schéma 3 a nový
název souboru; starší `synthetic-v2.sqlite3` zůstává nedotčená. Bez `--fitment-demo` vznikne katalog
bez kompatibility (`synthetic-v3.sqlite3`, příkazy z oddílu 0.5.4 níže fungují dál).

Co je nové a jak to vyzkoušet v ukázce:

- **Záměr místo slov (CZ i SK):** „Chci si povídat se spolujezdcem“ → interkomy, které podle katalogu
  spojí alespoň 2 jezdce; „se třemi kamarády“ → alespoň 4; „s kamarády“ bez počtu → otázka „Kolik
  vás pojede?“ s tlačítky. „Helma, ve které se nemlží plexi“ → jen helmy s Pinlockem v balení
  (příprava na Pinlock nestačí). „Jezdím do práce i v dešti“ → otázka, jaký oděv. Slovenské tvary
  (prilba, nohavice, topánky, nepremokavé, veľkosť, skladom, korún, nie…) se čtou jako české.
  Cena v eurech se nepřevádí – zeptáme se na částku v korunách.
- **Kompatibilita:** jen z tabulky v katalogu: značka + přesný model + rok (+ náprava u destiček).
  Chybí-li rok nebo náprava, zeptáme se. Nic se neodhaduje. V demu je tabulka smyšlená a označená.
- **Widget:** „Rozumíme vám takto: hledáte …“, u každého výrobku „Splňuje: …“, porovnání až 3
  výrobků (jen údaje z katalogu, „neuvedeno“ = katalog hodnotu nemá), „Načíst další“ po 24,
  přirozené otázky s odpověďmi na tlačítkách, žádné interní formulace.

## Import skutečného katalogu (jen autorizovaná data, mimo Git)

```powershell
# Heureka XML feed (SHOPITEM, ITEMGROUP_ID = master/varianty, EAN, PRODUCTNO, IMGURL, PARAM, DELIVERY_DATE)
python -m discovery_next.feeds heureka --input C:\cesta\feed.xml --db data/discovery-next/actual-feed-v3.sqlite3 --report data/discovery-next/import-report.json
# MotoVšem BSADMIN export (Content Engine), CZ + SK
python -m discovery_next.feeds motovsem --cz C:\cesta\export_CZ.xlsx --sk C:\cesta\export_SK.xlsx --category auto --db data/discovery-next/actual-motovsem-v3.sqlite3
```

- Opakovaný import je **inkrementální**: nezměněný záznam (stejný otisk) se nepřepisuje, změněný se
  nahradí, nový přidá. Mazání chybějících jen s `--full` (celý snapshot); import, který by smazal
  vše, se odmítne. Chybný záznam = nic se nezmění. Server změnu databáze pozná sám (v1, do 2 s).
- Duplicitní ITEM_ID a EAN ve dvou různých výrobcích se **hlásí** v reportu, nic se neslučuje.
- Export BSADMIN nemá cenu, sklad, URL ani fotky: zůstanou neznámé, rozpočet ani „skladem“ se
  pak nepotvrdí. Kategorie `auto` jen z názvu; nejasný typ helmy zůstane `unknown` (report).
- Syntetická a skutečná data nikdy ve stejné databázi.

## API v1 a klienti (stále jen loopback)

`GET /next/v1/search?q=&limit=&offset=&choose=&drop=&price_max=&size=&color=&brand=&stock=&sort=`,
`/next/v1/suggest?q=`, `/next/v1/status`, `/next/v1/metrics` (jen s `--metrics`, bez textu dotazů).
Bez `--tenants` je jeden místní klient bez klíče (jen vývoj, loopback). S `--tenants tenants.json` má každý obchod vlastní
databázi, povinný klíč (v souboru jen SHA-256; bez něj se konfigurace nenačte), povolené originy, limit dotazů (429) – příklad formátu je
v hlavičce `discovery_next/tenancy.py`. `--workers N` = N procesů pro vyhledávání (každý drží vlastní
index v RAM), `--cache 2048` = počet hotových odpovědí v paměti.

## Hodnocení a měření

```powershell
python -m discovery_next.eval_next dev --failures            # 178 vývojových dotazů (lze ladit)
python -m discovery_next.eval_next holdout                   # 144 zmrazených dotazů (neladit!)
python -m discovery_next.loadtest --out data/discovery-next/bench/report.json [--workers 6]
python -m discovery_next.browser_check --channel msedge
# slepé hodnocení prodejcem: odpovědi dvou verzí, list bez označení verzí, vyhodnocení
python -m discovery_next.blind dump --db data/discovery-next/synthetic-demo-v3.sqlite3 --out data/discovery-next/blind/v060.json
python -m discovery_next.blind prepare --a data/discovery-next/blind/v054.json --b data/discovery-next/blind/v060.json --out data/discovery-next/blind
python -m discovery_next.blind score --sheet data/discovery-next/blind/blind-sheet.csv --key data/discovery-next/blind/blind-key.json
# 0.6.2: nové sady DEV (60, smí se ladit) a TEST (96, zmrazené – jen jeden běh na engine)
python -m discovery_next.eval_062 hash                       # otisky sad a veřejná errata štítků
python -m discovery_next.eval_062 dev --engine rules --failures
python -m discovery_next.eval_062 test --engine rules|semantic|semantic_noguard --json data/discovery-next/eval-062.json
# 0.6.2: přesný kosinus vs. nativní HNSW v Typesense (jen syntetika do 2 000 výrobků, dočasná kolekce)
$env:SOCIAI_TYPESENSE_KEY = "<klíč lokální laboratorní instance>"
python -m discovery_next.vector_eval --db data/discovery-next/synthetic-demo-v3.sqlite3 --typesense-url http://127.0.0.1:8109 --container <název kontejneru>
# 0.6.2: opakované reloady klienta (paměť, generace, gc.freeze)
python -m discovery_next.reload_audit --db data/discovery-next/synthetic-2000-v3.sqlite3 --reloads 30 --mode freeze|nofreeze|refreeze
```

Laboratorní Typesense pro `vector_eval` spouštějte jako **samostatný dočasný kontejner** (např. port 8109,
náhodný klíč, `--data-dir /tmp`), ne nad sdílenou instancí; skript vytvoří jen vlastní kolekci
`sociai_next_lab_*` a vždy ji smaže. V Git Bash přidejte `MSYS_NO_PATHCONV=1`, jinak se `/tmp` převede na cestu Windows.


### Naměřeno 0.6.2 (relevance, vektory)

Podrobně `research/REPORT_0.6.2.md`. Zmrazený TEST062 (96): pravidla 77/96 (0.6.1: 75), otázky 9/11, 0 porušení,
2 falešná potvrzení (záměr „mlžení“ u stížnosti; opraveno v 0.6.3). BGE-M3 75/96, proto zůstává vypnutý. HNSW v Typesense ≈ přesný kosinus
(recall@10 ≥ 0,989). Výkon 70k a sémantické HTTP v 0.6.2 nezměřeny (málo RAM).

### Naměřeno 0.6.1 (výkon)

2026-12-14, stejný notebook **na síti**, smyšlených 70 000 výrobků, cache odpovědí vypnutá, 1 proces. Podrobně `research/REPORT_0.6.1.md`.

- 10 souběžných: p95 223 / 211 ms (0.6.0 ve stejných párech 1 052 / 1 067 ms), 0 chyb; 25 souběžných p95 463 ms; 50/100 cíl nesplněn (985 / 1 881 ms).
- Odpovědi shodné s referenčním průchodem 0.6.0 (`Index.search_reference`), kromě schválené přesné shody pohlaví.
- RAM 775 MB (0.6.0: 588 MB), start 13–15 s.
- Testy 488/488, Edge 326/326, holdout porušení 20 → 0.

### Naměřeno 0.6.0

2026-12-14, notebook i5-13420H **na baterii**, smyšlená data. Podrobně `research/REPORT_0.6.0.md`.

- Testy 468/468; Edge 326/326 bez modelu, 329/329 s BGE-M3.
- Holdout (144, spuštěn jednou): 132/144 správných reakcí (0.5.4: 100/144), 0 neověřené kompatibility,
  0 falešných potvrzení, 20 unisex výrobků u „pánské/dámské“ (stejně jako 0.5.4, k rozhodnutí).
- 70 000 výrobků: 1 uživatel p95 409 ms; 10 souběžných p95 2,9 s (1 proces) / 1,5 s (6 procesů) –
  **cíl p95 < 500 ms při souběhu nesplněn**. 0 chyb spojení (0.5.4: 1 140 z 4 500).
- Loadtest zvyšuje limit místního klienta (`--local-rate`), jinak by všichni simulovaní uživatelé
  z jedné IP adresy dostávali 429.

## Vyhledávací widget v prohlížeči (0.5.4)

```powershell
cd C:\cesta\k\SOCIAI-Search
python -m discovery_next.generate
python -m discovery_next.knowledge --source fixture --input data/discovery-next/fixture
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --demo              # jen pravidla, bez modelu
python -m discovery_next.server --demo --semantic   # s lokálním BGE-M3 (musí běžet Ollama)
```

Otevřete **http://127.0.0.1:8791/next/demo**. Ukončení Ctrl+C. Bez `--demo` cesty `/next/demo` ani
`/next/suggest` neexistují; starý náhled a výchozí `/next/search` se nemění. Data jsou smyšlená,
obrázky jsou kreslené ilustrace kategorie, nikoli fotografie výrobků.

**Vzhled:** `discovery_next/web/brand.json` (`name`, `tagline`, `accent` `#rrggbb`, `theme`
`auto|light|dark`), jiný soubor přes `--brand SOUBOR`. Barva textu na akcentu se dopočítá kvůli
kontrastu. Widget lze vložit i samostatně: `SociaiWidget.mount(prvek, {accent, theme, stylesheet})`,
styly jsou uzavřené v shadow DOM. Stejný původ (origin) je nutný; veřejné nasazení neexistuje.

**Parametry API** (`mode=adaptive`): `choose` = typ potvrzený zákazníkem, `drop` = podmínka nebo
nepřečtené slovo, kterého se zákazník výslovně vzdal (lze opakovat), filtry `price_max`, `size`,
`color`, `brand`, `stock=1` a `sort`. Filtry podmínky jen přidávají. Certifikaci, vozidlo, kód, zápor
a vztah výrobků vypustit nelze. `/next/suggest?q=` je čistě lexikální našeptávač bez modelu:
dokončí jen rozepsané slovo a zbytek textu nemění.

**Test v prohlížeči** (volitelný, potřebuje Playwright; spustí si vlastní server):

```powershell
python -m discovery_next.browser_check --channel msedge
python -m discovery_next.browser_check --channel msedge --semantic
```

Snímky a `report.json` jsou v `data/discovery-next/screenshots/` (Git je ignoruje).

**Nezávislé hodnocení prodejcem** – prodejce napíše vlastní dotazy dřív, než uvidí naše odpovědi:

```powershell
python -m discovery_next.adaptive_eval seller-form     # prázdný formulář, existující nepřepíše
python -m discovery_next.adaptive_eval seller-score --input data/discovery-next/adaptive/seller-form.csv
```

Sloupce (středník, UTF-8): `query_id`, `query`, `expected` (`confirm` = ukázat výrobky, `ask` =
zeptat se, `refuse` = nic neukázat), `relevant_product_ids`, `forbidden_product_ids`, `comment`.

### Naměřeno 0.5.4

2026-12-14, Windows 11, Python 3.12.10, Intel i5-13420H bez GPU, 600 syntetických produktů,
Microsoft Edge 159 přes Playwright 1.66 (balený Chromium pro tuto verzi nainstalovaný není).

- Kontroly v prohlížeči: 242/242 bez modelu, 245/245 s BGE-M3; okna 1440×900, 390×844, 320×700,
  světlý i tmavý vzhled. Ověřeno: klávesnice, návrat fokusu, zastaralá odpověď, dvojí Enter,
  chyba serveru, kontrast textu, názvy prvků, cíle ≥24 px, bez vodorovného přetečení, omezený pohyb.
  Čtečka obrazovky, Firefox, Safari a skutečný telefon **neověřeny**.
- Od Enteru po vykreslení (p50 / p95): 28–36 / 37–47 ms v posledním běhu; při zatíženém stroji
  naměřeno až 50 / 102 ms. Dotazy jsou převážně pravidlové.
- První zobrazení stránky 99–211 ms (studený start prohlížeče až 794 ms); stránka, skripty a styly
  dohromady asi 52 kB bez komprese.
- API přes HTTP (44 dotazů; prázdná cache / opakování, p50 / p95 ms): adaptivní bez modelu 35 / 57 a
  42 / 57, s BGE-M3 83 / 419 a 76 / 106. Sémantická trasa poprvé 393 / 435 ms, embedding 287 / 359 ms
  (pomalejší než v 0.5.3 na stejném stroji; příčinu jsem neměřil).
- Holdout 0.5.3 (nezávislý **není**, práh se neladil): s modelem 34/44, bez modelu 27/44, potvrzení
  16/16, falešná potvrzení 0/28, porušené podmínky 0, mimo sortiment odmítnuto 5/8 (beze změny
  slabé). Správně navržený typ 2/6 (dříve 3/6): typ, po jehož potvrzení by se nic neukázalo
  (díl bez ověřené kompatibility), se už nenabízí.

**Po aktualizaci na 0.5.2 je nutné data znovu importovat** (schéma databáze 2). Výchozí soubory
mají verzi v názvu (`synthetic-v2.sqlite3`), takže staré databáze zůstávají beze změny. Starou
databázi program nečte ani nepřepíše.

## Spuštění (Windows PowerShell, ze složky repozitáře)

```powershell
python -m discovery_next.generate
python -m discovery_next.knowledge --source fixture --input data/discovery-next/fixture
python -m discovery_next.benchmark
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server
```

Server poslouchá jen na `http://127.0.0.1:8791` (`/next/status`, `/next/search?q=...&limit=24`),
pouze GET, dotazy neloguje. Ukončení Ctrl+C.

Velká sada:

```powershell
python -m discovery_next.generate --products 70000 --out data/discovery-next/fixture-70k
python -m discovery_next.knowledge --source fixture --input data/discovery-next/fixture-70k --db data/discovery-next/synthetic-70k-v2.sqlite3
python -m discovery_next.benchmark --db data/discovery-next/synthetic-70k-v2.sqlite3 --out data/discovery-next/benchmark-70k.json
```

Volitelná lokální data, pokud existují (nikam se nekopírují do Gitu):

```powershell
python -m discovery_next.knowledge --source moto-lab --input ../SOCIAI-Moto-Lab
python -m discovery_next.knowledge --source snapshot --input ../SOCIAI-MotoVsem/snapshot
```

Vše vygenerované a importované je v `data/discovery-next/` (ignorováno Gitem).

## Adaptivní služba (0.5.3)

Druhé zapnutí nad stejným endpointem; bez `&mode=adaptive` se odpovědi nemění.

```powershell
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --semantic      # pravidla + BGE-M3
python -m discovery_next.server --adaptive      # jen pravidla, bez modelu
# http://127.0.0.1:8791/next/search?q=mrznou+mi+prsty&mode=adaptive
```

`--diagnostics` (jen pro vývojáře) přidá trasu, kosinovou podobnost (vyšší = bližší), pořadí,
model, digest, verzi dokumentu a otisk sortimentu. Zákaznická odpověď nic z toho neobsahuje.

Trasy, od nejlevnější:

1. **Přesný kód** – jen přesná shoda; neznámý kód nikdy nenahradí jiný výrobek.
2. **Pravidla** – typ, název a filtry; model se nevolá.
3. **Překlep** – jen jednoznačná oprava na typ výrobku, část těla nebo potíž; oprava se zákazníkovi
   ukáže. Na podmínku („skladné“ → „skladem“) se neopravuje.
4. **Potřeba** – část těla a potíž („mrznou mi prsty“ → rukavice se zateplením nebo vyhříváním).
   Jen když slovník vysvětlí všechna nepřečtená slova. BGE-M3 ověřené položky jen řadí; od 0.5.4
   nízká podobnost správně přečtenou a ověřenou potřebu nezamítá.
5. **Sémantika** – žádné slovo nerozpoznáno: model smí jen navrhnout typ jako otázku („Hledáte
   interkom?“) nebo dotaz odmítnout. Potvrzené výsledky přijdou až po potvrzení zákazníkem.

Stavy odpovědi: `confirmed`, `ambiguous_intent`, `missing_attribute`, `no_verified_product`,
`out_of_domain`, `model_unavailable`. Hybridní RRF se nepoužívá: v 0.5.2 nepřinesl zlepšení.

Sémantika funguje jen na syntetických datech do 2 000 produktů a jen se zmraženou kalibrací
(`discovery_next/calibration.json`) pro stejný model i sortiment; jinak běží jen pravidla. Časový
limit dotazu na model je 2 s; vektory dotazů se drží jen v paměti (256). Lokální LLM pro
porozumění dotazu se nepřidával.

```powershell
python -m discovery_next.adaptive_eval calibrate                 # jen DEV
python -m discovery_next.adaptive_eval evaluate --split holdout  # --no-semantic bez modelu
python -m discovery_next.adaptive_eval latency
python -m discovery_next.adaptive_eval judgments                 # formulář pro prodejce
```

Formulář pro prodejce je `data/discovery-next/adaptive/judgments-holdout.csv` (středník, UTF-8):
řádek na zobrazený produkt nebo na odpověď bez produktu. Prodejce vyplní `relevance_0_3`
(0 nesouvisí, 1 okrajově, 2 vhodné, 3 přesně), `constraints_ok_yes_no`, `response_ok_yes_no`
(byla otázka nebo odmítnutí správně?) a `comment`.

### Naměřeno 0.5.3

2026-12-14, stejný stroj a model jako 0.5.2 (CPU, bez GPU), 600 syntetických produktů. DEV
(27 dotazů) slouží ke kalibraci, holdout (44 dotazů) byl napsán předem.

**Holdout není nezávislé hodnocení.** Obě sady psal vývojář kódu a výsledky holdoutu včetně
jednotlivých selhání byly prohlédnuty před posledními opravami. Po prvním běhu holdoutu se:

- opravil text navrženého dotazu u potřeb („zima“ → „teplé“),
- přeformulovala jedna doplňující otázka,
- z cílů opravy překlepů odebraly „skladem“, „velikost“ a slova vlastností,
- u nenalezeného označení s číslicemi začalo ptát na kód.

Prahy se neměnily a souhrnná čísla holdoutu po opravách zůstala stejná. Latence byly změřeny před
poslední z těchto oprav. Další ladění by tento holdout nemělo používat jako kontrolní sadu.

| Holdout (44) | starý režim | adaptivní bez modelu | adaptivní s BGE-M3 |
|---|---|---|---|
| Správná odpověď | neměřeno | 27/44 | 34/44 |
| Potvrzeno, kde potvrzeno být má | 8/16 | 16/16 | 15/16 |
| Falešná potvrzení | 0/28 | 0/28 | 0/28 |
| Porušené tvrdé podmínky | 0 | 0 | 0 |
| Správně navržený typ | – | 0/6 | 3/6 |
| Odmítnuto mimo sortiment | – | 0/8 | 5/8 |
| V sortimentu chybně odmítnuto | – | 0 | 2 |
| Recall@10 / nDCG@10 (16 dotazů) | neměřeno | 0,60 / 1,00 | 0,54 / 0,94 |

Recall@10 je standardní (jmenovatel jsou všechny relevantní položky, často desítky). DEV s modelem:
19/27, potvrzení 4/4, falešná 0/23, mimo sortiment 9/12.

Selhání holdoutu s modelem:

- „aby mi nemrzly prsty do 2000“: správné čtení potřeby, ale podobnost pod prahem → jen otázka.
- „kam si mám sbalit oblečení na výlet“, „když leje, co si vzít navrch“: chybně mimo sortiment.
- „boxerské pytle“, „jízdní kolo pro děti“, „prací prášek“: navržen typ výrobku místo odmítnutí.
- „potřebuju vyměnit olej i s filtrem“, „něco prodyšného na tělo pod kombinézu“, „nechci kalhoty ale
  něco podobného“: místo otázky na záměr hlášen neověřitelný požadavek.
- „bunda do 50 Kč“: hlášena neznámá cena (některé bundy ji nemají), očekávalo se „nic“.

**Kalibrace je slabá.** Na DEV se podobnosti dotazů mimo sortiment a v sortimentu překrývají
(nejvyšší mimo 0,50, nejnižší v sortimentu 0,36); první navržený typ byl správně jen 5/10.
Zvolené prahy: odmítnout pod 0,4326, jeden návrh od rozdílu 0,0122. Na šablonových popisech
nelze práh považovat za přenositelný.

Celá odpověď přes lokální HTTP (ms, p50 / p95; 44 dotazů, 1 studený a 3 opakované průchody):

| Režim | prázdná cache dotazů | opakování |
|---|---|---|
| starý | 41 / 56 | 42 / 58 |
| adaptivní bez modelu | 45 / 53 | 40 / 55 |
| adaptivní s BGE-M3 | 50 / 168 | 34 / 53 |

Embedding dotazu (17 volání): p50 106 ms, p95 175 ms; celá odpověď sémantické trasy 130 / 191 ms,
trasy potřeby 124 / 201 ms. 51 zásahů cache, 0 chyb a 0 vypršení; vynucený limit 1 ms skončil
`model_unavailable`. Studené nahrání modelu do paměti se neměřilo (model už běžel); server ho
provede při startu. Testy: 393/393 (363 původních, 30 nových), offline s náhradním embedderem.

## Laboratoř vyhledávání (0.5.2)

Tři režimy: `lexical` (BM25), `dense` (BGE-M3) a `hybrid` (RRF, k=60). Dva backendy: `exact`
(kosinová podobnost v procesu, bez Typesense) a `typesense`. Nic se samo nestahuje.

```powershell
python -m discovery_next.lab --mode hybrid --query "mrznou mi prsty"
python -m discovery_next.evaluate --modes lexical dense hybrid
```

Backend Typesense potřebuje `SOCIAI_TYPESENSE_KEY` (viz `compose.search-lab.yml`) a přepínač
`--backend typesense`. Vytvoří vlastní dočasnou kolekci `sociai_next_lab_*` a po skončení ji
smaže; jiné kolekce nemění.

- Potvrzené shody (`confirmed`) dává jen `QueryPlan` + ověřovač. `diagnostic_candidates` jsou
  kandidáti z vyhledávání se stavem ověření a nikdy se do potvrzených nepřidávají.
- Dotaz s kódem (SKU, model, EAN) vrací jen přesné shody; model se vůbec nevolá. Neznámý kód
  nevrací nic.
- Modelové experimenty jen na syntetických datech. Nad 2 000 produktů je nutný souhlas vlastníka
  (`--approved-large`).
- Embeddingy se ukládají v `data/discovery-next/lab/` podle modelu, jeho digestu, verze dokumentu
  a hashe textu.
- Popis produktu slouží k vyhledání a řazení, nikdy jako ověřená vlastnost.

### Řazení lexikálních výsledků

BM25 (k1 = 1,2; b = 0,75), váhy název 3, značka 2, model 2, popis 1; slova bez diakritiky
a koncových samohlásek. Při `relevance`: méně neznámých požadavků, přesný kód, vyšší skóre, ID.
Řazení podle ceny („nejlevnější“, „nejdražší“) je samostatné. Vyloučená hodnota („ne černé“)
se nehledá.

## Data a provenance

- Jedna databáze = jedna třída dat: `synthetic`, nebo `actual_reference`. Import je nikdy nesmíchá
  a benchmark je vykazuje odděleně.
- Atribut je fakt jen se stavem „známý“ a povoleným zdrojem. `llm_candidate` se ukládá, ale nefiltruje.
- Produkt ani varianta (cena, velikost, sklad) nesmí pocházet z `llm_candidate` ani z jiného
  nepovoleného zdroje; takový import se celý odmítne. Varianta se `state: unknown` má nabídku neznámou.
- Špatný typ známého atributu import odmítne. Slovo mimo slovník (např. `water_protection: partial`)
  zůstane uložené, ale platí jako neznámé.
- Rozporná fakta (dva zdroje, produkt proti variantě, materiály proti `genuine_leather`) platí jako neznámá.
- Cena, velikost a sklad musí platit současně na jedné variantě.
- Snapshot: jen název, kategorie z drobečkové navigace a text popisu. Cena, velikost, sklad
  a vlastnosti zůstávají neznámé.

## Pravidla dotazu

- Výsledek je `results` (vše ověřeno), `unconfirmed` (něco nelze ověřit) nebo nic. Porušující produkt se nezobrazí.
- Nepřečtené slovo se stává povinným, neověřitelným požadavkem.
- Nevyřešený zápor („bez membrány“, „ne do 3000“) nebo vztah dvou výrobků („bunda s chrániči“):
  nenabízí se nic a zpráva žádá o jiné znění.
- Díly podle vozidla nebo jen podle kategorie se nenabízejí. Přesný kód dílu najde položku
  s upozorněním, že kompatibilita ověřena není.
- Nepromokavé vyžaduje `waterproof` s rozsahem na celý výrobek; voděodolné nestačí.
- Certifikace: jen přesný zápis normy a třídy („EN 17092 AAA“ nesplní „AA“; „22.06 neověřeno“
  nedokazuje nic). Obecné „certifikovaná“ zůstává neověřené.
- „Alespoň AA“ / „AA nebo vyšší“ je jiný požadavek než „AA“: splní ho i AAA (pořadí A < AA < AAA,
  u úrovní 1 < 2). Třídy B a C ani novější předpis ECE se neřadí a zůstávají neověřené.
- „Prodyšná“, „síťovaná“ (látka) a „mesh“ u interkomu (síť) jsou tři různé vlastnosti. Samotné
  „mesh“ bez typu výrobku se nehádá.
- „S Pinlockem“ potvrdí jen přibalený Pinlock (`pinlock_included`); příprava na Pinlock nestačí.

## Naměřeno 0.5.2 – vyhledávací laboratoř

2026-12-14, Windows 11, Python 3.12.10, Intel i5-13420H (8 jader / 12 vláken), 15,7 GB RAM,
bez GPU pro model (Intel UHD, `size_vram` 0). Model `bge-m3:latest`, digest `790764642607…`,
1024 dimenzí, Ollama 0.40.22, Typesense 30.2 (dočasný kontejner na portu 8109).
Sada: 600 syntetických produktů, 41 dotazů od vývojáře (37 s relevantními položkami, 4 mimo
sortiment; z nich 3 dotazy na kód). Štítky jsou pravidla nad syntetickými daty.

| Backend / režim | Recall@10* | Precision@10 | nDCG@10 | Pokrytí@50* | p50 / p95 (ms) | Mimo sortiment s kandidáty |
|---|---|---|---|---|---|---|
| exact / lexical | 0,512 | 0,508 | 0,522 | 0,649 | 0,7 / 1,9 | 0/4 |
| exact / dense | 0,772 | 0,757 | 0,769 | 0,892 | 145 / 183 | 3/4 |
| exact / hybrid | 0,779 | 0,762 | 0,772 | 0,894 | 134 / 194 | 3/4 |
| typesense / lexical | 0,582 | 0,576 | 0,575 | 0,703 | 66 / 100 | 0/4 |
| typesense / dense | 0,772 | 0,757 | 0,769 | 0,894 | 181 / 278 | 3/4 |
| typesense / hybrid | 0,749 | 0,741 | 0,744 | 0,891 | 374 / 448 | 3/4 |

\* Jmenovatel je `min(K, počet relevantních)`, protože kategorie má desítky stejných položek.
Časy jsou jen vyhledání kandidátů včetně embeddingu dotazu, jedno vlákno, 123 volání na režim.
Mezi běhy na notebooku kolísají (hybrid/typesense p50 naměřeno 169 i 374 ms).

nDCG@10 podle skupin (exact):

| Skupina | lexical | dense | hybrid |
|---|---|---|---|
| názvy výrobků (10) | 1,00 | 1,00 | 1,00 |
| překlepy (4) | 0,00 (Typesense 1,00) | 0,96 | 0,96 (Typesense 1,00) |
| potřeba vlastními slovy (10) | 0,10 | 0,66 | 0,66 |
| vlastnost (4) | 0,75 | 0,77 | 0,75 |
| s tvrdou podmínkou (6) | 0,38 | 0,33 | 0,36 |
| přesný kód (3) | 1,00 | 1,00 | 1,00 |

Porušení podmínek na 6 dotazech s podmínkou:

- potvrzené shody: **0** ve všech režimech,
- kandidáti označení ověřovačem jako splňující: **0**,
- syrových top 10 bez ověření: 41–49 porušujících položek z 60. Vyhledávání samo podmínky nehlídá.

Indexace a paměť:

- embedding 600 dokumentů: 108 s a 124 s (dva studené běhy), z cache 0,06 s; import do Typesense 3–6 s,
- první embedding dotazu po otevření laboratoře 73–182 ms; studený start modelu v Ollama se
  samostatně neměřil,
- Python (tracemalloc, jen alokace Pythonu) 7 MiB; model v Ollama 1 244 MB RAM; kontejner
  Typesense s 600 dokumenty 166–169 MiB.

Zjištěná selhání:

- Sémantika nikdy neodmítne: na „pračka“, „dětská sedačka do auta“ a „recept na guláš“ vrací sousedy.
- „aby se mi nepotilo tělo pod kombinézou“, „kam dát věci na cestu“ a „něco přes oblečení když
  začne pršet“: 0 relevantních v top 10 ve všech režimech.
- Dense neumí zápor („ne černé“: nDCG 0,0).
- Hybrid na této sadě nepřináší proti dense měřitelné zlepšení (0,772 vs 0,769); s Typesense je horší.
- Syntetické popisy jsou šablony a neuvádějí voděodolnost, takže o relevanci na skutečném katalogu
  to neříká nic.

Odhad pro 70k (neměřeno, lineární extrapolace): indexace BGE-M3 na tomto CPU asi 3,5–4 hodiny,
vektory asi 290 MB. Kosinus v procesu by u 70k trval řádově sekundy na dotaz, takže by byl potřeba
Typesense nebo jiný ANN index. **Plné indexování čeká na souhlas vlastníka.**

### Lexikální ověřovač po změnách (bez vektorů)

| Verze (stejný stroj, běhy po sobě) | p50 / p95 (ms), první průchod | Načtení | Paměť |
|---|---|---|---|
| 0.5.1 (HEAD cfe9dba), 70k | 193 / 257 | 11,0 s | 369 MiB |
| 0.5.2, 70k | 205 / 269 | 22,4 s | 429 MiB |

0 porušení a 0 rozdílů počtů (200 dotazů, 600 i 70k). Delší načtení a vyšší paměť stojí BM25 index.
Absolutní časy jsou vyšší než v tabulce 0.5.1 níže; i starý kód běžel v tento den pomaleji.

## Naměřeno 0.5.1 (Windows 11, Python 3.12.10, seed 20261214, 200 dotazů)

| Sada | Produkty / varianty | p50 / p95 / max (ms) | Načtení | Paměť (tracemalloc) | Porušení / rozdíly počtů |
|---|---|---|---|---|---|
| synthetic (výchozí) | 600 / 1 314 | 0,9 / 1,6 / 11,6 | 0,05 s | 3 MiB | 0 / 0 |
| synthetic 70k | 70 000 / 153 867 | 85 / 121 / 470 | 6,6 s | 369 MiB | 0 / 0 |
| synthetic Moto-Lab | 70 020 / 191 388 | 48 / 73 / 412 | 6,8 s | 389 MiB | 0 / 0 |
| actual_reference (snapshot) | 3 / 0 | 0,2 / 0,4 / 0,6 | 0,01 s | <0,1 MiB | 0 / 0 |

Jedno vlákno, volání v procesu; bez HTTP, prohlížeče a souběhu. Paměť zahrnuje jen alokace Pythonu.
Kontrola porušení čte databázi vlastní logikou, ale dotazy i kontrolu psal vývojář. Měří dodržení
podmínek, ne relevanci, a neříká nic o konkurenci. U `actual_reference` je 0 potvrzených výsledků,
takže nula porušení tam nic nedokazuje.

## Omezení

- Výchozí režim: žádné sémantické hledání ani oprava překlepů. Adaptivní režim je umí jen
  v popsaných mezích; UI je jen lokální ukázka.
- Našeptávač zná ručně psaný seznam výrazů a počítá výsledky jen do 5 000 produktů.
- Widget ukazuje nejvýš 50 výrobků (limit API), stránkování chybí.
- Sémantika sama nic nepotvrzuje, takže dotazy vlastními slovy většinou skončí otázkou.
- Slovník slotů je ručně psaný a neúplný: viskozita oleje, rozměr pneumatik, hmotnost, rozsah
  „2000–3000“ nebo „za 3000“ zatím nic nepotvrdí.
- Fitment tabulka se ukládá, ale žádný dotaz ji zatím nepotvrzuje (chybí výběr přesné varianty a roku).
- Značka vozidla v dotazu (i u oblečení značky BMW, KTM…) se bere jako kompatibilita a nic nepotvrdí.
- Index je v paměti a po importu se musí znovu načíst. Ověřuje se každý kandidát, takže široké
  dotazy rostou lineárně s katalogem.
- Otevřené: reprezentativní skutečný katalog, nezávislé hodnocení relevance, spolehlivý práh pro
  odmítnutí u sémantiky, plné indexování 70k, měření pod souběhem, fotografie a odkazy ze skutečného
  katalogu, přijetí UI vlastníkem na skutečných zařízeních, PostgreSQL.
