# SOCIAI Discovery Next 0.6.1 – Performance Engine (report pro CTO)

Datum: 2026-12-14. Autor: Claude Code (Opus 5.5). Větev `dev/discovery-next-0.6.1` nad `bd1910e`
(= implementace 0.6.0 `014c9fa` + zadání `research/IMPLEMENTATION_0.6.1.md`). Commit a push jen do
`dev/discovery-next-0.6.1` se souhlasem CTO k nezávislé kontrole; **nemergnuto**, nic nenasazeno. Žádné stažení modelu, žádné vektory, žádná placená služba, žádná nová
závislost, žádná skutečná data. Všechna měření jsou na smyšleném katalogu.

## 1. Shrnutí

1. Cíl **70 000 výrobků, 10 souběžných, plné HTTP p95 ≤ 500 ms, cache odpovědí vypnutá** je na tomto
   notebooku (na síti) v konečném kódu splněn: p95 **223 ms a 211 ms** ve dvou párových bězích;
   0.6.0 ve stejných párech 1 052 a 1 067 ms. Propustnost 60–64 dotazů/s místo 17,6. 0 chyb.
2. Odpovědi jsou shodné s referenčním plným průchodem 0.6.0 (kromě schválené změny pohlaví):
   rozdílové testy porovnávají celou odpověď bajt po bajtu (výsledky, pořadí, počty, fasety, stránky,
   upozornění, `excluded_by` včetně pořadí klíčů). 0 rozdílů v 36 000 porovnáních na 30 generovaných
   katalozích a v 1 068 porovnáních na 70 000 výrobcích; 0 záložních přepnutí.
3. Pohlaví: výslovné „pánské/dámské/dětské“ (CZ i SK) jen přesná shoda; unisex se tiše nepotvrzuje.
   Zápor beze změny. Holdout: porušení 20 → 0 (holdout byl dříve prohlédnut, není nezávislý důkaz).
4. Klienti (tenants): jedna neměnná „generace“ na požadavek (odpověď, klíč cache a našeptávač z téhož
   katalogu), klíč povinný (chybějící/neplatný → konfigurace odmítnuta), meze konfigurace a štítků
   metrik. Místní vývojový režim bez klíče zůstává oddělený.
5. Náklady: RAM po startu 775 MB místo 588 MB (+187 MB, +32 %), start 13–15 s místo 8–11 s.
6. Testy: 488/488 (468 stávajících + 20 nových); jedna stávající aserce změněna kvůli schválené
   politice pohlaví (oddíl 5). JS syntaxe OK, Edge 326/326.

## 2. Co bylo pomalé (měřeno, ne odhadnuto)

Profil 0.6.0 na 70 000 (178 dev dotazů v procesu, `cProfile`): >90 % času v `Index.search` →
`verify()`; 798 051 volání `verify` na 178 dotazů (~4 500 výrobků na dotaz, u helem 14 000), každé
staví slovníky kontrol i pro výrobky, které se nikdy nezobrazí. Druhý nález: **plný úklid paměti
Pythonu** (generace 2) prochází miliony trvalých objektů katalogu – jedno volání trvalo ~1 s místo
27 ms. To vysvětluje i p99 ~600 ms u jednoho uživatele v 0.6.0.

## 3. Co se změnilo (jen výkon a přesnost)

`discovery_next/search.py`
- `Index.search_reference` = nezměněný plný průchod 0.6.0 (reference pro testy a záloha).
- `Index.search` = indexované prověření se stejným výsledkem:
  - kandidáti stejní jako v 0.6.0 (`candidates()`), ale bez kopírování velkých množin;
  - kontroly na úrovni výrobku po skupinách: výrobky se stejnými vstupy kontroly (např. stejné
    `gender`, nebo `water_protection` + `water_protection_scope`) mají stejný verdikt; rozhoduje
    původní `check_product()` na jednom zástupci skupiny. Klíč skupiny rozlišuje typ i hodnotu
    (`1`, `1.0`, `True` jsou různé skupiny). Druhy kontrol bez skupiny a hodnoty, ze kterých nejde
    skupina sestavit, se kontrolují výrobek po výrobku jako dřív;
  - kompatibilita: index (značka, model) → výrobky s řádky; přesný `check_fitment()` jen na nich;
    výrobek bez řádků je dál „neznámé“, nikdy „ano“;
  - varianty: cena, velikost a sklad se dál vyhodnocují **na jedné variantě** (předpočítané hodnoty
    variant, stejné porovnání jako `check_variant()`); při selhání se zapíší stejné důvody včetně
    `same_variant`;
  - pořadí `excluded_by` se rekonstruuje z indexu prvního vyřazeného výrobku → shodné s 0.6.0;
  - `verify()` se volá jen pro zobrazené výrobky (stránka a ukázka neověřitelných). Pokud se jeho
    verdikt, varianta nebo počet neznámých liší od prověření, celý dotaz se odpoví referenčním
    průchodem (`engine_stats["fallbacks"]`). Na měřených datech 0×.
  - žádné umělé omezení top-K: počty, fasety a stránkování jsou z celé množiny.
- Fasety z předpočítaných řádků (stejné hodnoty jako dříve na výrobku).
- Řazení: index výrobku místo id jako poslední klíč (výrobky jsou seřazené podle id, pořadí je stejné).

`discovery_next/ranking.py`: BM25 podíl slova na výrobek se ukládá (index se nemění; stejný výraz a
stejné pořadí sčítání → bitově stejné skóre). Paměť omezena na 1 000 000 dvojic (slovo, výrobek).
Pro jednoslovné dotazy i zaokrouhlený klíč řazení.

`discovery_next/tenancy.py` + `server.py`: `settle_memory()` = `gc.collect(); gc.freeze()` po načtení
indexu (server, pracovní procesy, nová generace klienta). Načtený katalog pak neprochází cyklický
úklid paměti; běžné počítání odkazů ho dál uvolní (index nemá cykly – ověřeno čtením kódu, ne
měřením opakovaných reloadů).

Technika: množiny Pythonu (`set`/`frozenset`) a skupiny, vybrané podle profilu (po změně tvoří
množinové operace jen malou část času; zbytek je práce na přeživších výrobcích). Bitová pole (int)
jsem **neměřil** – přeživší výrobky je potřeba projít jednotlivě a čistý Python nemá rychlý průchod
bity; bez měření to není důkaz, že by byla pomalejší.

Neměněno: widget, legacy aplikace, API, schéma databáze, data, `verify()` (kromě pohlaví),
`adaptive.py` (jeho dotazy na doplňující tlačítka zrychlily samy, protože volají `Index.search`).

## 4. Měření

### 4.1 Stroj a postup

Notebook Windows 11, i5-13420H (8 jader/12 vláken), 15,7 GB RAM, Python 3.12.10, **napájení ze sítě
(BatteryStatus 2) ve všech bězích**, takt hlášený 2 100 MHz, nabití 51–99 %. Klient i server na
stejném stroji, loopback. Katalog `bench-70000-v3.sqlite3` (70 000 výrobků, seed 20261214, SHA-256
`8260fa871719dca5288b74d20c04297bb1da8fbadf43160246657a65729b7ec3`). 178 dev dotazů v náhodném pořadí
(seed = počet uživatelů), 300 požadavků na úroveň, `/next/v1/search?limit=24`, cache odpovědí 0,
`--local-rate 100000` (všichni simulovaní uživatelé mají jednu IP). Proces zahřátý jedním průchodem.
Baseline = strom `bd1910e` exportovaný do dočasné složky, spuštěný stejným `loadtest.py`. Latence
zahrnují všechny pokusy; neúspěšné nebyly žádné (všechny stavy 200). Výsledky:
`data/discovery-next/bench/report-0.6.1-*.json` (mimo Git).

### 4.2 70 000 výrobků, 1 proces, cache vypnutá (ms: p50 / p95 / p99 / max; dotazů/s)

| Běh | Verze | 1 uživatel | 10 uživatelů | CPU serveru | RAM |
|---|---|---|---|---|---|
| A | 0.6.0 | 61 / 123 / 677 / 724 · 14,6 | 580 / **1 191** / 1 342 / 1 441 · 15,8 | 100 % | 625 MB |
| A | mezikód¹ | 34 / 62 / 84 / 117 · 29,2 | 248 / **340** / 381 / 412 · 40,3 | 102 % | 790 MB |
| B | 0.6.0 | 61 / 116 / 624 / 728 · 14,6 | 551 / **1 122** / 1 346 / 1 435 · 16,2 | 99 % | 627 MB |
| B | mezikód¹ | 37 / 70 / 107 / 131 · 27,1 | 437 / **649** / 755 / 795 · 22,8 | 89 % | 793 MB |
| C | 0.6.0 | 51 / 101 / 589 / 646 · 17,5 | 517 / **1 052** / 1 197 / 1 229 · 17,6 | 100 % | 623 MB |
| C | **0.6.1** | 24 / 47 / 55 / 56 · 39,8 | 169 / **223** / 259 / 277 · 60,3 | 99 % | 796 MB |
| D | 0.6.0 | 51 / 94 / 582 / 658 · 17,5 | 508 / **1 067** / 1 303 / 1 317 · 17,7 | 100 % | 626 MB |
| D | **0.6.1** | 15 / 42 / 54 / 55 · 57,3 | 159 / **211** / 237 / 248 · 64,0 | 101 % | 796 MB |

¹ Mezikód = první verze prověřování + `gc.freeze`, před zrychlením řazení, faset a BM25. Běh B
**cíl nesplnil** (p95 649 ms): stejný kód dal v A 40 dotazů/s, v B 23 dotazů/s při CPU 89 %. Příčinu
(teplota, jiný proces, plánovač) jsem neprokázal. Proto jsem kód dál zrychlil (v procesu 17 → 10 ms
na dotaz) a měřil znovu (C, D). Kolísání stroje ~2× propustnosti je reálné; rezerva 0.6.1 (p95
~220 ms) ho pokrývá v obou bězích, ale dva běhy nejsou statistika.

Start serveru (načtení indexu): 0.6.0 8,3–11,0 s, 0.6.1 13,3–14,6 s. RAM po startu 588 → 775 MB.

### 4.3 Zátěž 25/50/100 uživatelů (samostatné scénáře, 1 proces, cache vypnutá; p50 / p95 / p99)

| Uživatelé | 0.6.0 | 0.6.1 |
|---|---|---|
| 25 | 1 477 / 1 957 / 2 083 · 16,5/s | 396 / **463** / 480 · 64,7/s |
| 50 | 3 064 / 4 031 / 4 578 · 16,0/s | 888 / 985 / 1 002 · 55,5/s |
| 100 | 5 635 / 6 409 / 6 677 · 17,1/s | 1 749 / 1 881 / 1 913 · 56,3/s |

0 chyb všude. Od 50 uživatelů je jeden proces Pythonu (jedno jádro) nasycený; latence roste lineárně
s frontou.

### 4.4 Další konfigurace (stejná data a dotazy, jen pro informaci)

- **Cache odpovědí zapnutá** (2048), jeden běh pro každou verzi (p50 / p95 / p99):

  | Uživatelé | 0.6.0 (`base-cache`) | 0.6.1 konečný kód (`opt-cache2`) |
  |---|---|---|
  | 1 | 9,2 / 16,3 / 17,8 · 113/s | 1,8 / 16,2 / 22,0 · 201/s |
  | 10 | 9,3 / 18,7 / 23,7 · 938/s | 4,3 / 15,0 / 29,4 · 1 712/s |

  Mezikód (`opt-cache`, stejný postup): 1 uživatel 9,7 / 19,1 / 25,5; 10 uživatelů 5,6 / 16,6 / 23,9.
  Opakuje se 178 dotazů, takže to měří hlavně cache, ne vyhledávání; RAM pod zátěží 10 uživatelů
  měřič nezachytil (běh příliš krátký).
- **`--workers 2`** (0.6.1): 10 uživatelů p95 88 ms (189/s), 25 → 155 ms, 50 → 313 ms; RAM 2,36 GB
  (hlavní proces + 2 pracovní, každý drží vlastní index). Volitelné nasazení, cíl splněn i bez něj.

### 4.5 V procesu (bez HTTP), 178 dev dotazů, `respond()` + JSON

0.6.0 průměr 50 ms (nejpomalejší 600 ms); 0.6.1 průměr 10,4 ms. Nejpomalejší jsou dotazy, které
nabízejí více tlačítek (déšť bez typu oděvu → 5 ověřovacích hledání), 30–60 ms. Na notebooku kolísá
stejný dotaz 1,5–2× mezi opakováními.

## 5. Pohlaví (schválená změna politiky)

`check_product`, druh `gender`: dřív kladný požadavek přijal `(hodnota, "unisex")`, nyní jen
`hodnota`. Zápor („ne pánská“, „kromě dámské“, „nie pánska“) dál vylučuje jen svou hodnotu.
Neznámá nebo neplatná hodnota a konflikt zdrojů = „neověřeno“, nikdy potvrzeno. Unisex jako výslovně
označená alternativa **není** implementována (bez nových funkcí UI); tichá shoda nevzniká.

Změněný stávající test: `test_discovery_next.py::test_variation_of_word_forms` – „dámská bunda“
dřív `["J2", "J3"]` (J3 unisex), nyní `["J2"]`; doplněno, že J3 není ani mezi neověřenými. Původní
očekávání je v komentáři. Nic jiného ve stávajících testech změněno nebylo. Referenční průchod
používá stejnou `check_product`, takže rozdílové testy porovnávají obě cesty se stejnou novou politikou.

Vedlejší důsledek (zaznamenáno, neopraveno – mimo rozsah): „pánská bunda nebo dámská“ parser čte jako
dva povinné požadavky (A zároveň B). Dřív je oba splnil unisex výrobek, nyní nic nepotvrdí. Je to
konzervativní (žádné falešné potvrzení), ale „nebo“ mezi pohlavími by měl parser řešit otázkou.

| Holdout (144, spuštěn jednou, neladěno) | 0.6.0 | 0.6.1 |
|---|---|---|
| Správná reakce | 132/144 | 132/144 |
| Porušení podmínek | 20 (unisex) | **0** |
| Neověřená kompatibilita / falešná potvrzení | 0 / 0 | 0 / 0 |
| Dodržení podmínek | 668/688 | 682/682 |
| P@5 / NDCG@10 | 0,977 / 0,965 | 1,000 / 0,985 |

Dev (178): beze změny (176/178, 0 porušení, 1 080/1 080).

## 6. Klienti, reload a cache (nálezy CTO)

- **Generace:** dřív handler četl `tenant.service` a později `tenant.generation` zvlášť; reload mezi
  nimi uložil odpověď starého katalogu pod číslo nové generace (trvale zastaralá cache) a našeptávač
  se mohl postavit nad jiným katalogem, než jaké číslo nesl. Nyní `Tenant.current` je neměnný objekt
  `Generation(number, service)` vyměněný jedním přiřazením; požadavek ho přečte jednou a z něj bere
  odpověď, klíč cache, `/status` i našeptávač (vázaný na generaci, vytvořený líně pod zámkem).
  Globální slovník našeptávačů (přepisoval se mezi klienty) odstraněn. Regresní test simuluje reload
  uprostřed odpovědi.
- **Klíč:** klient z `tenants.json` bez platného `key_sha256` (chybí, prázdný, `null`, velká písmena)
  → konfigurace se nenačte; `accepts()` při prázdném otisku vrací `False`. Režim bez klíče existuje
  jen jako `server.Local` (`--db` bez `--tenants`, loopback).
- **Meze konfigurace:** `rate_per_minute` 1–100 000, `burst` 1–10 000 (celé číslo), konečná čísla,
  nejvýš 20 originů a 1 000 klientů, typy položek; `--cache` 0–100 000.
- **Metriky:** stavové kódy jen z uzavřené množiny (jinak `other`), nejvýš 16 tras.
- **Data:** actual-reference dál odmítá zdroje mimo povolené; řádek kompatibility pro konkrétní variantu
  (např. „ABS“) se nepotvrdí – nové regresní testy.

## 7. Testy

| Sada | Výsledek |
|---|---|
| `python -m unittest discover` | **488/488 OK** (468 stávajících + 20 nových v `test_discovery_next_engine.py`); baseline před změnou 468/468 |
| Rozdílové testy (v sadě) | 3 generované katalogy × 70 dotazů × 8 variant filtrů/řazení/stránek, dev dotazy nad importovaným fixture, identifikátory bez číslic a kódy variant, katalog bez kategorie, záložní přepnutí |
| Rozšířené rozdílové porovnání (mimo sadu) | 36 000 porovnání, 30 katalogů, 0 rozdílů; 70 000 výrobků 1 068 porovnání, 0 rozdílů |
| `node --check` (SDK + widget) | OK |
| `browser_check --channel msedge` | 326/326, 71 snímků (jako 0.6.0) |

Rozdílový test během vývoje odhalil jednu skutečnou chybu nového kódu (zkratka pro důvod vyřazení
při dotazu na kód konkrétní varianty) – opraveno před měřením C/D.

## 8. Omezení a otevřené body

- Měřeno na jednom notebooku, klient na stejném stroji, dva párové běhy konečného kódu; stroj kolísá
  až ~2× (běh B). Číslo serveru to není.
- Smyšlený katalog a dev dotazy; reprezentativní autorizovaný katalog, nezávislé hodnocení prodejcem,
  relevance vektorů, produkční bezpečnost a hostovaná infrastruktura zůstávají otevřené.
- +187 MB RAM a +4–5 s start za předpočítané struktury.
- `gc.freeze`: chování při mnoha opakovaných reloadech klienta (paměť) neměřeno.
- `adaptive.vehicle()` stále prochází všechny výrobky kategorie kvůli rozhodnutí „některé sedí jen na
  verzi“ (měřeno: neprojevilo se jako úzké hrdlo).
- Unisex jako označená alternativa – budoucí funkce, neimplementováno.
- Žádné tvrzení o komerční připravenosti ani srovnání s konkurencí.

## 9. Soubory

Změněné: `discovery_next/{search,ranking,tenancy,server,__init__}.py`, `test_discovery_next.py`
(1 aserce), `CHANGELOG.md`, `ROADMAP.md`, `DISCOVERY_NEXT.md`. Nové: `test_discovery_next_engine.py`,
tento report. Mimo Git: `data/discovery-next/bench/report-0.6.1-*.json`, `log-061-*.txt`,
`data/discovery-next/eval-{dev,holdout}-061.json`.
