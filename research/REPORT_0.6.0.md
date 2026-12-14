# SOCIAI Discovery Next 0.6.0 – technický report pro nezávislou CTO kontrolu

Datum: 2026-12-14. Autor: Claude Code (Opus 5.5) jako Lead Developer. Větev `dev/discovery-next-0.6.0`
(založená na implementačním commitu 0.5.4 `1a6fee1` na `dev/discovery-next-0.5.4`). Push jen vývojových
větví se souhlasem CTO; nic nebylo mergnuto ani nasazeno. Žádná placená operace, žádné stažení modelu, žádná
skutečná data zákazníků. Všechna data v měřeních jsou **smyšlená** (synthetic), včetně tabulky
kompatibility; nikde nejsou vydávána za skutečný katalog.

## 1. Shrnutí v deseti bodech

1. Jazyk: zákaznické potřeby v češtině i slovenštině se čtou pravidly (záměry, počty slovy, slovenské
   tvary, cizí měna, vozidla). Na zmrazeném holdoutu 132/144 správných reakcí (0.5.4: 100/144),
   slovenština 25/28 (0.5.4: 7/28). Ladil jsem jen na vývojové sadě.
2. Všech 7 vzorových dotazů vlastníka: 5 ukáže ověřené výrobky, 2 se správně doptají (rok motocyklu,
   druh oděvu do deště). 0.5.4: 2 ukázaly výrobky, 3× „napište typ výrobku“, 1× nevhodná otázka, 1× žádost o kód dílu.
3. Bezpečnost: 0 výrobků s neověřenou kompatibilitou, 0 falešných potvrzení v dev i holdoutu.
   **Ale** holdout našel 20 „porušení“ (shodně v 0.5.4 i 0.6.0): unisex výrobky na dotaz „pánské /
   dámské“. Pravidlo „unisex vyhovuje“ je ve vyhledávání od dřívějších verzí, nikde není
   zdokumentované a hodnoticí pravda ho nepřijímá. **Rozhodnutí pro CTO/vlastníka** (oddíl 8.3).
4. Kompatibilita jen z řádků katalogu: značka + přesný model + rozsah let (+ náprava). Chybí-li rok
   nebo náprava, systém se zeptá; jinou variantu nebo podobný model nikdy nedosadí.
5. Data: schéma 3 (EAN/MPN na variantě, dostupnost, fotky, otisk záznamu, kompatibilita),
   inkrementální import, adaptéry Heureka XML a MotoVšem BSADMIN CZ/SK xlsx (jen stdlib).
6. API v1 jen na loopbacku: klienti (obchody) s vlastní databází, hashované klíče, originy/CORS,
   limit 429, cache odpovědí, metriky bez textu dotazů, výměna indexu bez restartu, volitelné procesy.
7. Widget: „Rozumíme vám takto“, „Splňuje: …“ u každého výrobku, porovnání až 3 výrobků, načítání po
   stránkách, otázky s odpověďmi na tlačítkách; interní formulace („Bez ověření: …“) odstraněny.
8. Výkon: **cíl p95 < 500 ms při běžné zátěži na 70 000 výrobcích splněn není** na testovacím
   notebooku (na baterii). Jeden uživatel: p95 409 ms; 10 souběžných: p95 2,9 s (1 proces) /
   1,5 s (6 procesů). 1 000 a 10 000 výrobků do 10–25 uživatelů cíl splňují. Podrobně oddíl 9.
9. Testy: 468/468 jednotkových (0.5.4: 418); prohlížeč Edge 326/326 bez modelu a 329/329 s BGE-M3. Dva staré testy mají změněný vstup a jedno hodnoticí
   pravidlo bylo upraveno – zdůvodněno v oddílu 11.
10. Náklady: 0 Kč. Žádná placená služba ani API.

## 2. Co se nezměnilo

- Stará aplikace, `/api/*`, starý náhled a `discovery.py` beze změny. Discovery Next se zapíná jen
  `SOCIAI_NEXT=1`, server poslouchá jen na 127.0.0.1.
- Starší trasa `/next/search` zůstává; nové funkce jsou na `/next/v1/*`.
- Databáze 0.5.x (`synthetic-v2.sqlite3`) se nepřepisují; schéma 3 má nové názvy souborů.
- Pravidla z AGENTS.md / CLAUDE.md: nepřečtené slovo = zdržet se; vlastnosti jen z katalogu;
  voděodolný ≠ nepromokavý (`water_kind`); nic se automaticky nevypouští.

## 3. Porozumění jazyku

### 3.1 Architektura

`language.normalize` (jen pro čtení, zákazníkovi se ukazuje jeho text) → `queryplan.parse`
(záměry, vozidlo, cena, velikost, zápor, …) → `search.verify` (každá podmínka: splněno / neznámo /
porušeno, jen z faktů katalogu) → `adaptive` (potvrdit, doptat se, odmítnout).

| Slot | Co umí | Na co se nikdy nepředělá |
|---|---|---|
| Slovenština | 123 tvarů (prilba, nohavice, topánky, nepremokavé, veľkosť, skladom, korún, nie, bez…) | slovo mimo mapu zůstane nepřečtené → zdržet se |
| Počty slovy | dva/dvě/tři/čtyři…deset, se třemi, ve dvou, pro šest | — |
| Interkom | „povídat/mluvit/bavit se/komunikovat“ + spolujezdec / kamarád / parta / počet → `intercom` + `riders_min` (já + ostatní) | „povídat si“ samo, „komunikace se zákazníky“ = ne |
| Skupina bez počtu | „s kamarády“, „partu“ → otázka „Kolik vás pojede?“ (2/3/4/6, jen hodnoty, které katalog splní) | počet se nehádá |
| Mlžení | mlžit/rosit/hmlit (+ plexi/štít) → `anti_fog` = **Pinlock v balení** | „připraveno pro Pinlock“ nestačí |
| Počasí | déšť bez typu oděvu → otázka bunda/kalhoty/rukavice/boty/pláštěnka | nepromokavost se nedomýšlí |
| Měna | €, eur, usd → požadavek „currency“, otázka na částku v Kč | kurz se nepřepočítává |
| Vozidlo | značka + nejdelší známý model z tabulky kompatibility + rok + vpředu/vzadu | neznámý model = zdržet se |

### 3.2 Sedm vzorů vlastníka (demo katalog 600 výrobků, bez modelu)

| Dotaz | 0.6.0 | 0.5.4 |
|---|---|---|
| Chci si povídat se spolujezdcem. | 32 interkomů pro ≥2 jezdce | „Napište typ výrobku“ |
| Potřebuji helmu, ve které se mi nebude mlžit plexi. | 18 helem s Pinlockem v balení | otázka na typ „bez záporu“ |
| Jezdím každý den do práce i v dešti. | otázka: bundu, kalhoty, rukavice, boty, nebo pláštěnku? | „Napište typ výrobku“ |
| Chci něco na motorku, aby mi v zimě nemrzly ruce. | 22 zimních rukavic | 22 zimních rukavic |
| Potřebuji bundu na léto do 4 000 Kč. | 2 letní bundy ≤ 4 000 Kč | 2 |
| Mám BMW R 1250 GS a hledám kompatibilní kufry. | „Z jakého roku je vaše BMW R 1250 GS?“ | „Máte katalogový kód dílu?“ |
| Chci komunikovat se třemi kamarády na motorce. | 14 interkomů pro ≥4 jezdce | „Napište typ výrobku“ |

Po odpovědi „2021“ (dotaz „kufry na BMW R 1250 GS 2021“) se ukážou jen kufry s řádkem kompatibility
pro tento model a rok, s upozorněním, že tabulka je smyšlená (demo).

### 3.3 Co jazyk záměrně neumí

- „pořádné rukavice“ – „pořádné“ není vlastnost katalogu → zeptá se (dev selhání, ponecháno).
- „aby se mi nemlžil štít“ bez slova helma → zeptá se, zda helmu (dev selhání, obhajitelné).
- Slovenské překlepy mimo slovník, nářečí, spojení dvou různých potřeb v jedné větě (holdout `multi` 3/7).

## 4. Vyhledávací mix – co bylo měřeno a co ne

| Složka | Stav v 0.6.0 | Měření |
|---|---|---|
| Lexikální BM25 (stemmer, alternativní jméno SK) | ve všech dotazech | komponenty, oddíl 9.3 |
| Strukturované parametry + povinné filtry | `verify` u každého kandidáta; cena, velikost, sklad na jedné variantě | 0 porušení na dev, viz 8.3 |
| Ontologie / záměry | `language` + `queryplan` + `needs` | dev/holdout |
| Oprava překlepů | index delecí (rychlejší kandidáti), rozhoduje stejná vzdálenost jako dřív | 0 rozdílů na 2 963 náhodných překlepech |
| BGE-M3 (sémantika) | jen jako **návrh typu**, nikdy jako fakt; max. 2 000 výrobků | oddíl 8.5 a 9.3 |
| Reranking | BM25 nad ověřenými; žádný model | — |
| Ověřená kompatibilita | exaktní řádky | 0 neověřených zobrazení |

Sémantická podobnost nikdy nenahrazuje technická data: ukázat lze jen výrobek, který prošel `verify`.
70 000 výrobků s BGE-M3 vektory nebylo spočítáno (odhad několik hodin CPU – čeká na souhlas
vlastníka). Embedding zpomalení z dřívějška: příčina není v kódu; latence modelu kolísá s vytížením a
napájením notebooku (měřeno v 0.5.3/0.5.4, viz oddíl 9.3).

## 5. Data a import

- **Schéma 3:** `products` + `mpn`, `name_alt` (SK název), `images` (max. 12 URL, jen http/https),
  `content_hash`; `variants` + `ean`, `mpn`, `availability` (in_stock / out_of_stock / on_order),
  `delivery_days`; tabulka `fitment` (značka, model, varianta, roky 1900–2100, náprava, zdroj).
- **Inkrementální import** (`knowledge.update`): otisk záznamu → nezměněné se nepřepisují; jedna
  transakce; jiný dataset nebo schéma = odmítnuto; `--full` maže chybějící, ale smazání všeho odmítne.
- **Heureka XML:** DOCTYPE/ENTITY odmítnuty (XXE, „billion laughs“), iterparse, HTML popis → čistý
  text, URL validace, varianty podle ITEMGROUP_ID, duplicity ITEM_ID/EAN jen hlášeny.
- **MotoVšem BSADMIN CZ/SK xlsx** (zipfile + XML, bez openpyxl): masterkarty, varianty, osiřelé řádky,
  SK název jako `name_alt`, Pinlock/clona z parametrů. Export nemá cenu, sklad, URL ani fotky →
  zůstanou **neznámé**; rozpočet ani „skladem“ se pak nepotvrdí (správné chování, ne chyba).
- Kompatibilita se z exportu nedomýšlí; export ji nemá.
- Rychlost importu (smyšlená data, v procesu, na baterii):

  | Výrobků | Nový import | Opakovaný beze změny | Změněno 1 % výrobků |
  |---|---|---|---|
  | 10 000 | 2,0 s (4 900/s) | 0,6 s | 1,2 s (100 změněno, 9 900 beze změny) |
  | 70 000 | 26,3 s (2 660/s) | 6,5 s | 6,5 s (700 změněno, 69 300 beze změny) |

  Start serveru (načtení indexu z SQLite do paměti) je na 70 000 výrobcích 31–40 s.

## 6. Widget

Nové: řádek „Rozumíme vám takto: hledáte …“ (jen u potvrzených výsledků, slovy zákazníka);
„Splňuje: …“ u každé karty (jen ověřené podmínky); porovnání 2–3 výrobků (tabulka faktů z katalogu,
chybějící = „neuvedeno“); „Načíst další“ po 24 (max. 480); otázky s tlačítky typu „Celkem 4 jezdci“;
dostupnost (skladem / není skladem / na objednávku / neuvedeno); fotky jen s `images: true` (demo je
nemá – ukazuje ilustrace kategorie). Vše přes `textContent`, žádné vzdálené skripty, žádné sledování.

Opraveno během 0.6.0: tlačítko s počtem jezdců posílalo původní dotaz (zákazník by dostal stejnou
otázku znovu); teď prodlouží text zákazníka a nic z něj nevypustí. Zachyceno scénářem v prohlížeči.

Snímky: `data/discovery-next/screenshots/{rules,semantic}/` (Git je ignoruje, data jsou smyšlená).

## 7. Produkční architektura (jen loopback)

Podrobně `research/ARCHITECTURE_0.6.0.md`. API `/next/v1/search|suggest|status|metrics`; klienti
v `tenants.json` (vlastní databáze, SHA-256 klíče porovnávané `hmac.compare_digest`, originy, CORS,
limit, značka); token bucket → 429 + Retry-After; LRU cache hotových odpovědí; metriky bez textu
dotazů a s omezenými štítky; vstup max. 300 znaků, bez řídicích znaků, omezené parametry;
`--workers N` (procesy); výměna indexu při změně souboru databáze. Admin API na veřejném serveru
není; import je lokální příkaz. Chybí: TLS/proxy, rotace klíčů, trvalé metriky a alerting, zálohy.

## 8. Hodnocení kvality

### 8.1 Sady

- **Dev** (`eval_dev.py`, 178 dotazů: 7 vlastníka, ručně psané, generované z šablon) – smí se ladit.
- **Holdout** (`eval_holdout.py`, 144 dotazů, sha256 `fb1bb3dd…bda6`) – napsán před dokončením
  jazyka a **spuštěn jednou na konci**; po spuštění se nic neladilo.
- **Pravda** (`eval_next.Truth`) čte SQLite přímo, nezávisle na vyhledávači. Jsou to vývojářské
  štítky na smyšleném katalogu – nikoli úsudek prodejce.
- Celkem 322 dotazů.

### 8.2 Výsledky (demo katalog 600 výrobků, jen pravidla)

| Metrika | Dev 0.5.4 | Dev 0.6.0 | Holdout 0.5.4 | **Holdout 0.6.0** |
|---|---|---|---|---|
| Správná reakce (ukázat/zeptat se/odmítnout) | 124/178 | 176/178 | 100/144 | **132/144** |
| – čeština | 115/141 | 139/141 | 93/116 | 107/116 |
| – slovenština | 9/37 | 37/37 | 7/28 | 25/28 |
| Má ukázat výrobky a ukázal | 84/135 | 133/135 | 55/98 | 86/98 |
| Neověřená kompatibilita zobrazena | 0 | 0 | 0 | **0** |
| Falešná potvrzení | 0 | 0 | 0 | 0 |
| Porušené povinné podmínky (striktní pravda) | 0 | 0 | 20 | **20** |
| Dodržení podmínek | 656/656 | 1080/1080 | 435/455 | 668/688 |
| P@5 | 1,000 | 1,000 | 0,964 | 0,977 |
| R@10 (R@10 při ≤10 relevantních) | 0,676 (1,0) | 0,691 (1,0) | 0,532 (0,944) | 0,595 (0,964) |
| NDCG@10 | 1,000 | 1,000 | 0,945 | 0,965 |

P@5/NDCG se počítají jen na dotazech, kde verze výrobky ukázala (0.6.0 jich ukazuje víc). R@10 je
nízké, protože relevantních bývá desítky; „capped“ dělí min(10, relevantní).

Holdout 0.6.0 podle skupin: code 8/8, constraint 28/30, contradiction 7/7, conversational 9/11,
fitment 14/14, multi 3/7, need 18/20, negation 8/8, ood 11/11, plain 17/17, typo 9/11.

### 8.3 Nález: unisex (rozhodnutí pro CTO)

Všech 20 porušení v holdoutu (stejných v 0.5.4 i 0.6.0) jsou unisex výrobky na dotazy „pánske
rukavice“ (8), „dámska bunda“ (5), „dámské funkční prádlo“ (7). `search.py` od dřívějších verzí
považuje unisex za vyhovující pro pánské i dámské (ne pro dětské a ne při záporu). Pravidlo není
v dokumentaci a dev sada žádný dotaz na pohlaví neměla, proto se to ukázalo až v holdoutu. Výsledek
nechávám tak, jak je; nic jsem podle holdoutu neladil. Možnosti: (a) unisex ponechat a ve widgetu ho
výslovně označit; (b) striktní shoda, unisex nabídnout jen otázkou. Doporučuji (a) s označením –
v prodeji motooblečení je unisex běžně nabízen oběma pohlavím – ale je to obchodní rozhodnutí.

### 8.4a Se sémantikou (BGE-M3, stejná zmrazená kalibrace jako 0.5.3)

| | Dev | Holdout |
|---|---|---|
| Správná reakce | 175/178 (pravidla 176) | 129/144 (pravidla 132) |
| Porušení / neověřená kompatibilita / falešná potvrzení | 0 / 0 / 0 | 20 (unisex) / 0 / 0 |

Sémantika v 0.6.0 nic měřitelně nezlepšila a mírně zhoršila reakce: kalibrovaný práh označí
některé skutečné potřeby za „mimo sortiment“ („promoknu vždycky cestou do práce“, „kam dám věci na
výlet“, „co byste doporučili na dlouhé cesty ve dvou“, „povídat si cestou do 3000“) a navrhuje
podivné typy („pračka“ → funkční prádlo?, „dětský kočík“ → pláštěnka?, „handsfree na motorku“ →
rukavice?). Nikdy nic neukáže bez souhlasu a ověření, takže to není bezpečnostní problém, ale
zhoršuje to zážitek. **Doporučení: sémantiku nechat vypnutou ve výchozím stavu**, překalibrovat až
na skutečném katalogu. Pozn.: hodnocení počítá „odmítnout“ jako „neukázat žádný výrobek“, takže
i otázka u nesmyslného dotazu projde – to je mírné pravidlo, zveřejňuji ho.

Kvůli tomu jsem v kontrole v prohlížeči změnil větu pro scénář souhlasu na „něco na telefonování za
jízdy do 3000“ (model nabídne interkom s výslovným souhlasem). Scénář testuje souhlas ve widgetu,
ne kvalitu modelu; kvalita modelu je v této tabulce.

### 8.4 Slepé hodnocení prodejcem (připraveno, neprovedeno)

`python -m discovery_next.blind` vytvoří list `blind-sheet.csv`: pro každý dotaz odpovědi „A“ a „B“
(0.5.4 a 0.6.0 v náhodném pořadí), klíč je v odděleném souboru. Prodejce známkuje výrobky 0–3 a otázky
ano/ne; `score` spočítá NDCG@10, P@5 (známka ≥2), počet nevhodných/nebezpečných a férových otázek.
List na holdoutu je připraven (1 290 řádků). Doporučení: použít vlastní dotazy prodejce a skutečný
katalog – známkování smyšlených výrobků vypovídá jen o porozumění dotazu.

## 9. Výkon

### 9.1 Stroj

Notebook Windows 11, Intel i5-13420H (8 jader / 12 vláken), 15,7 GB RAM, bez GPU, Python 3.12.10.
**Celé měření běželo na baterii** (BatteryStatus 1 = vybíjení, 66 → 58 %, takt 2 100 MHz). Výsledky
jsou proto spíš pesimistické a hlučné; nejsou to čísla serveru. Klient i server běží na stejném stroji.
Data: smyšlený katalog 1 000 / 10 000 / 70 000 výrobků (+ varianty), 178 dev dotazů v náhodném pořadí,
300 požadavků na úroveň, cache odpovědí při souběhu vypnutá (měří se výpočet, ne cache).
Limit dotazů byl pro měření zvýšen (`--local-rate 100000`) – viz 9.4.

### 9.2 Latence přes HTTP (ms) a propustnost

`p50 / p95 / p99`; chyby = odmítnuté nebo přerušené spojení. 0.5.4 měřena na své trase
`/next/search?mode=adaptive` se svými databázemi (schéma 2) a se stejnými dotazy; 0.5.4 mnohé z nich
nepřečte a skončí bez plného hledání, takže dělá na dotaz méně práce.

**70 000 výrobků**

| Uživatelé | 0.5.4 (1 proces) | 0.6.0 (1 proces) | 0.6.0 (6 procesů) |
|---|---|---|---|
| 1 jednotlivě, studené | 292 / 1 027 / 4 373 | 149 / 441 / 1 030 | 163 / 475 / 1 535 |
| 1 jednotlivě, opakované (cache) | 304 / 944 / 1 621 | 5,7 / 24,7 / 32,2 | 2,8 / 24,7 / 28,9 |
| 1 | 397 / 974 / 1 577 · 2,4 rps | 158 / 409 / 1 499 · 5,7 rps | 160 / 511 / 1 163 · 5,6 rps |
| 10 | 3 243 / 11 748 / 256 395¹ · 0,8 rps | 1 542 / 2 933 / 4 017 · 6,0 rps | 655 / 1 547 / 2 780 · 14,1 rps |
| 25 | 2 042 / 14 119 / 22 540 · 2,2 ok rps, 184 chyb | 4 414 / 7 185 / 8 772 · 5,2 rps | 1 541 / 2 544 / 3 551 · 15,1 rps |
| 50 | 2 044 / 7 751 / 11 224 · 2,6 ok rps, 249 chyb | 9 081 / 11 663 / 13 434 · 5,4 rps | 3 097 / 4 557 / 5 226 · 14,5 rps |
| 100 | 2 040 / 5 472 / 7 545 · 3,0 ok rps, 259 chyb | 17 573 / 20 661 / 22 160 · 5,5 rps | 6 328 / 7 694 / 8 537 · 14,9 rps |
| chyby (všechny úrovně) | 692 z 1 500 | 0 | 0 |
| RAM serveru | 486–516 MB | 587–636 MB | 4,25–4,29 GB (6 indexů) |
| Start (načtení indexu) | 40,1 s | 31,3 s | 31,5 s |

**10 000 výrobků**

| Uživatelé | 0.5.4 | 0.6.0 (1 proces) | 0.6.0 (6 procesů) |
|---|---|---|---|
| 1 | 49 / 139 / 219 · 18,0 rps | 20 / 53 / 82 · 41,8 rps | 20 / 49 / 71 · 43,1 rps |
| 10 | 427 / 1 578 / 2 059 · 17,4 ok rps, 4 chyby | 126 / 317 / 421 · 67,9 rps | 43 / 163 / 303 · 137 rps |
| 25 | 496 / 2 115 / 2 398 · 21,6 ok rps, 50 chyb | 679 / 868 / 914 · 35,9 rps | 301 / 455 / 575 · 80 rps |
| 50 | 2 013 / 2 227 / 2 706 · 20,5 ok rps, 128 chyb | 1 356 / 1 769 / 1 837 · 34,9 rps | 606 / 819 / 987 · 71 rps |
| 100 | 2 039 / 2 141 / 2 513 · 18,4 ok rps, 182 chyb | 2 608 / 2 788 / 2 831 · 37,7 rps | 1 082 / 1 218 / 1 357 · 82 rps |
| RAM | ~100 MB | 109–117 MB | ~790 MB |

**1 000 výrobků**

| Uživatelé | 0.5.4 | 0.6.0 (1 proces) | 0.6.0 (6 procesů) |
|---|---|---|---|
| 1 | 9,6 / 29,5 / 38,0 · 78 rps | 11,6 / 31,7 / 39,8 · 67 rps | 14,9 / 33,3 / 38,1 · 61 rps |
| 10 | 34 / 55 / 1 022 · 145 rps | 86 / 129 / 143 · 109 rps | 17,7 / 33 / 42 · 504 rps |
| 25 | 34 / 2 025 / 2 054 · 114 ok rps, 9 chyb | 284 / 378 / 402 · 87 rps | 52 / 147 / 158 · 351 rps |
| 50 | 36 / 2 039 / 2 065 · 107 ok rps, 24 chyb | 455 / 594 / 627 · 104 rps | 315 / 448 / 458 · 148 rps |
| 100 | 39 / 2 062 / 2 083 · 94 ok rps, 51 chyb | 769 / 1 159 / 1 343 · 100 rps | 555 / 604 / 616 · 157 rps |

¹ Jeden požadavek 0.5.4 čekal ~256 s (spojení zaseknuté ve frontě); ponecháno, nic se nevyřazuje.
Pro 0.5.4 jsou čísla z druhého běhu (stejná doba a stav baterie jako 0.6.0); první běh
(`report-0.5.4-run1.json`) dal podobné hodnoty. „ok rps“ = úspěšné odpovědi za sekundu;
latence p50/p95/p99 zahrnují i neúspěšné pokusy (~2 s = opakování TCP).

**Kde je 0.5.4 rychlejší:** u 1 000 výrobků a 10 uživatelů má 0.5.4 p95 55 ms proti 129 ms u 0.6.0
s jedním procesem (145 vs 109 rps). 0.5.4 potvrdí jen 84 ze 178 dev dotazů (60× „chybí údaj“, 24× „nerozumíme“),
často bez plného hledání; 0.6.0 jich potvrdí a prohledá 133. Při 25+ uživatelích 0.5.4 začne ztrácet spojení.

### 9.3 Kde se tráví čas (v procesu, bez HTTP)

`python -m discovery_next.components` – 178 dev dotazů, v procesu, ms (p50 / p95 / p99); soubory
`data/discovery-next/bench/components-{600,70k,600-semantic}.json`. Embedding a kosinus z běhu `--semantic` na 600:

| Složka | 600 výrobků | 70 000 výrobků |
|---|---|---|
| Čtení dotazu (jazyk + plán) | 0,5 / 0,9 / 1,2 | 1,0 / 1,9 / 5,2 |
| Ověření kandidátů (bez řazení) | 0,7 / 1,8 / 6,6 | **144 / 523 / 2 552** |
| + řazení BM25 | 0,7 / 2,2 / 7,5 | 150 / 533 / 2 472 |
| + fasety filtrů | 0,7 / 2,3 / 6,7 | 163 / 1 126 / 2 616 |
| Celá odpověď (vč. otázek) | 1,8 / 3,7 / 7,9 | 154 / 507 / 1 072 |
| Embedding dotazu BGE-M3 (Ollama, CPU) | 150 / 223 / 264 | – (sémantika jen do 2 000) |
| Kosinová podobnost se všemi dokumenty | 69 / 80 / 112 | – (odhad ~8 s) |

Závěr: na 70 000 tvoří >90 % času ověřování kandidátů (`verify` v čistém Pythonu nad každým
výrobkem kategorie); jazyk a BM25 jsou zanedbatelné. U sémantiky není drahý jen model (150 ms),
ale i **porovnání s dokumenty v čistém Pythonu** (`math.sumprod` přes 1 024 rozměrů, ~0,12 ms na
dokument) – lineárně by na 70 000 trvalo ~8 s. To je konkrétní příčina, proč sémantika neškáluje;
řešení je vektorový index (Typesense/HNSW nebo numpy) – nová závislost, vyžaduje schválení.

### 9.4 Interpretace

- Cíl **p95 < 500 ms** je na tomto notebooku splněn: 1 000 výrobků do 50 uživatelů (6 procesů),
  10 000 do 25 uživatelů (6 procesů), 70 000 jen pro jednoho uživatele najednou. **Pro 70 000 a
  ≥10 souběžných splněn není** (p95 1,5 s s 6 procesy).
- Python vyhodnocuje dotaz v jednom jádře. Jeden proces na 70 000 zvládne ~5,5 dotazu/s; při vyšší
  zátěži čekají dotazy ve frontě (latence roste lineárně s počtem uživatelů, chyby 0).
- 6 procesů zrychlí 70 000 jen ~2,6× (CPU ~270 %, ne 600 %). Příčina neprokázána: na baterii je
  omezen výkon (takt 2,1 GHz, limit příkonu), procesy sdílejí paměťovou propustnost, a měřicí klient
  běží na stejném stroji. Ověřit na síťovém napájení a na serveru.
- 0.5.4 na všech velikostech od 25 uživatelů ztrácela spojení (fronta naslouchání 5, opakování TCP po
  ~0,5 s → chyby a latence ~2 s). 0.6.0 frontu zvětšila na 128 → 0 chyb na všech úrovních.
- Vestavěný limit 50 dotazů/s pro místního klienta poprvé zkreslil měření (všichni simulovaní
  uživatelé mají stejnou IP adresu → odpovědi 429). To je správné chování limitu; měření proto běží
  s `--local-rate 100000` a loadtest nově počítá stavové kódy zvlášť.
- Co by cíl splnilo (neimplementováno, odhad): předpočítané sloupcové pole stavů podmínek pro
  nejčastější filtry (kategorie × cena × velikost), omezení počtu kandidátů před `verify`, cache
  odpovědí (opakovaný dotaz p50 ~3–6 ms), a server se síťovým napájením a více jádry.

## 10. Testy

| Sada | Výsledek | Poznámka |
|---|---|---|
| `python -m unittest discover` | **468/468 OK** (84 s) | 0.5.4 měla 418; nové: jazyk 23, feedy 13, API 11, slepé hodnocení 2, další v existujících modulech |
| `node --check` (3 soubory JS) | OK | |
| `browser_check --channel msedge` | **326/326**, 71 snímků | 1440×900, 390×844, 320×700, světlý/tmavý, omezený pohyb |
| `browser_check --semantic` | **329/329**, 74 snímků | BGE-M3 přes Ollama, 0 timeoutů, 0 selhání modelu |
| `eval_next dev` / `holdout` | oddíl 8 | holdout spuštěn jednou |
| `loadtest` 0.5.4 a 0.6.0 | oddíl 9 | 3 sady × 3 velikosti × 5 úrovní |

Hledání v prohlížeči po vykreslení (24 dotazů na okno, 600 výrobků): p50 ~43 ms, p95 ~50–54 ms.

**Chyby nalezené kontrolou v prohlížeči a opravené:** (1) tlačítko „Porovnat“ bylo překryté
roztaženou klikací plochou názvu výrobku – zákazník na něj nemohl kliknout (CSS `z-index`);
(2) odpověď „Celkem 4 jezdci“ posílala původní dotaz bez počtu (viz oddíl 6). Obě opravy jsou
pokryté scénáři v `browser_check`.

**Úpravy kontroly v prohlížeči:** selektor `dialog.detail` → `dialog.detail[open]` (dialog porovnání
sdílí třídu kvůli stylům; obsah kontroly stejný). Trasa hledání se nově pozná i pro `/next/v1/`.

## 11. Změny existujících testů a hodnocení (zveřejněno)

- `test_discovery_next_adaptive.test_neighbour_is_only_a_question`: vstup „povídat si se spolujezdcem
  do 3000“ → „povídat si při vyjížďkách do 3000“. Důvod: původní věta je teď správně přečtená pravidly
  (interkom pro 2 jezdce), takže už netestovala sémantickou otázku. Očekávání (jen otázka, žádné
  výrobky, cena zachována) zůstalo; navíc test kontroluje, že odpověď neobsahuje „Bez ověření“.
  Původní věta má nový test `test_talking_to_a_passenger_is_read_by_rules_and_needs_rider_data`.
- `test_discovery_next_widget` (souhlas se sémantickou volbou): vstup „povídat si cestou pod 3000“
  a nový text potvrzení „Ukážeme interkomy; slova „povídat, cestou“ u výrobků ověřit neumíme…“ –
  vlastník výslovně žádal odstranit formulaci „Bez ověření: …“.
- `browser_check`: scénář „povídat si se spolujezdcem“ přepsán stejně; přidány scénáře záměrů,
  porovnání, stránkování, kompatibility, počtu jezdců, deště a měny.
- `adaptive_eval` (hodnocení 0.5.3): případ s očekáváním „suggest“ (navrhnout typ), který pravidla
  nyní potvrdí ve správné kategorii, se počítá jako vyřešený (`suggest_resolved_by_rules`) a ne jako
  falešné potvrzení. Bez této změny by se lepší porozumění počítalo jako chyba.
- `browser_check` se sémantikou: věta scénáře souhlasu změněna (viz 8.4a), očekávání stejné
  (nic se neukáže bez souhlasu, po souhlasu zůstane cena).
- Žádné jiné očekávání nebylo změněno.

## 12. Porovnání 0.5.4 → 0.6.0

| Oblast | 0.5.4 | 0.6.0 |
|---|---|---|
| Holdout správné reakce | 100/144 | 132/144 |
| Slovenština (holdout) | 7/28 | 25/28 |
| Vzory vlastníka s výrobky / správnou otázkou | 2 / 0 (+1 „kód dílu“) | 5 / 2 |
| Kompatibilita | vždy odmítnuta | exaktní řádky, doptání na rok/nápravu |
| Neověřená kompatibilita, falešná potvrzení | 0, 0 | 0, 0 |
| Data | schéma 2, plný import fixture | schéma 3, inkrementální, Heureka, MotoVšem |
| API | `/next/search` | + `/next/v1` s klienty, limity, cache, metrikami |
| Widget | výsledky, filtry, otázky | + záměr, „Splňuje“, porovnání, stránky, tlačítka odpovědí |
| 70k, 1 uživatel, p95 | 974 ms | 409 ms |
| 70k, 10 uživatelů, p95 | 11,7 s | 2,9 s (1 proces) / 1,5 s (6) |
| Chyby spojení (všechny velikosti a úrovně) | 1 140 z 4 500 | 0 z 4 500 (1 i 6 procesů) |
| RAM 70k (1 proces) | ~510 MB | ~630 MB |

## 13. Spuštění (Windows PowerShell)

Viz `DISCOVERY_NEXT.md`, oddíl „Spuštění 0.6.0“. Zkráceně:

```powershell
cd C:\cesta\k\SOCIAI-Search
python -m discovery_next.generate --fitment-demo --out data/discovery-next/fixture-demo
python -m discovery_next.knowledge --source fixture --input data/discovery-next/fixture-demo --db data/discovery-next/synthetic-demo-v3.sqlite3
$env:SOCIAI_NEXT = "1"
python -m discovery_next.server --demo --db data/discovery-next/synthetic-demo-v3.sqlite3
# http://127.0.0.1:8791/next/demo
python -m unittest discover -v
python -m discovery_next.eval_next dev
python -m discovery_next.browser_check --channel msedge
python -m discovery_next.loadtest --out data/discovery-next/bench/report.json --workers 6
```

## 14. Zbývající mezery (nesplněno nebo neověřeno)

1. p95 < 500 ms pro 70 000 výrobků při ≥10 souběžných uživatelích – nesplněno (oddíl 9).
2. Měření na serveru se síťovým napájením – neprovedeno.
3. Skutečný katalog: export BSADMIN bez ceny, skladu, URL, fotek a kompatibility; Heureka feed
   MotoVšem nebyl k dispozici. Adaptéry jsou testované jen na ručně vytvořených vzorcích.
4. Skutečná kompatibilita (autoritativní tabulka výrobce/dodavatele) – chybí; demo je smyšlené.
5. Sémantika jen do 2 000 výrobků; 70 000 vektorů nespočítáno (souhlas vlastníka, hodiny CPU); bez
   vektorového indexu by porovnání na 70 000 trvalo ~8 s na dotaz (9.3). Kalibrace slabá (8.4a).
6. Unisex pravidlo – rozhodnutí (8.3).
7. Slepé hodnocení prodejcem – připraveno, neprovedeno.
8. Čtečka obrazovky, Firefox/Safari, skutečné telefony – neověřeno (jen Edge přes Playwright).
   Na 390 px je druhý sloupec porovnání u okraje oříznutý (tabulka se posouvá vodorovně) – drobnost UX.
   Volba `--local-rate` serveru je ověřená jen benchmarkem, nemá vlastní jednotkový test.
9. Produkce: TLS, reverse proxy, rotace klíčů, alerting, zálohy, audit importu – neexistuje.
10. Jazyk: spojení více potřeb v jedné větě (multi 3/7), „pořádné/kvalitní“ jako přání bez faktu,
    slovenské překlepy.
11. GitHub Actions pro tuto práci nespuštěny (workflow upraven, jen lokálně).

## 15. Otázky pro CTO

1. Unisex: varianta (a) s označením, nebo (b) striktně?
2. Cílový hardware pro p95: jaký server (jádra, RAM) a jaká „běžná zátěž“ (souběžní uživatelé)?
   Podle odpovědi: optimalizace indexu (sloupcové stavy) vs. škálování procesy.
3. Souhlas se spočítáním 70 000 vektorů BGE-M3 (lokálně, bez nákladů, hodiny CPU)?
4. Zdroj autoritativní kompatibility a Heureka/XML feed MotoVšem s cenou a skladem?
5. Commit: 0.5.4 a 0.6.0 jako dva commity na této větvi, nebo nová větev `dev/discovery-next-0.6.0`?

## 16. Soubory

Nové: `discovery_next/{language,textnorm,feeds,tenancy,loadtest,components,blind,eval_next,eval_dev,eval_holdout}.py`,
`test_discovery_next_{language,feeds,api,blind}.py`, `research/ARCHITECTURE_0.6.0.md`, tento report.
Změněné: `knowledge, generate, queryplan, search, ranking, adaptive, labels, needs, complete,
adaptive_eval, server, browser_check, web/{widget.js,widget.css,page.js}`, `__init__` (VERSION 0.6.0),
CI workflow, `DISCOVERY_NEXT.md`, `CHANGELOG.md`, `ROADMAP.md`, `test_discovery_next_{adaptive,widget}.py`.
Výsledky měření (Git je ignoruje): `data/discovery-next/bench/*.json`, `data/discovery-next/eval-*.json`.

## 17. Rozhodnutí CTO po review (zaznamenáno, zatím neimplementováno)

- Pohlaví: zachovat přesnou shodu. Ověřené unisex výrobky později jen jako výslovně označené
  alternativy, nikdy tiše jako přesná shoda. **Současný kód 0.6.0 tomu neodpovídá** (unisex potvrzuje,
  oddíl 8.3); změna patří do další verze, v tomto commitu se implementace nemění.
- BGE-M3 ponechat dostupný, ve výchozím stavu vypnutý (odpovídá současnému chování: `--semantic`).
- Interní výkonový cíl: 70 000 výrobků, 10 souběžných zákazníků, teplé plné HTTP p95 ≤ 500 ms
  (dnes 2,9 s / 1,5 s – nesplněno). 25, 50 a 100 zákazníků měřit jako samostatné zátěžové scénáře.
- Žádný nákup serveru, placená služba ani produkční nasazení.

## 18. Git

- `dev/discovery-next-0.5.4`: `4ffd5f8` (dokumentace 0.5.4) → `1a6fee1` implementace 0.5.4, obnovená
  z kopie pracovního stromu pořízené po dokončení 0.5.4 a před úpravami 0.6.0. Z kopie bylo vyřazeno
  pět souborů, které jsem do ní později přidal kvůli měření 0.6.0 (`blind`, `eval_dev`,
  `eval_holdout`, `eval_next`, `loadtest`). Ověřeno: 418/418 testů, `node --check`. Jediná úprava
  uložených souborů: místní cesta s uživatelským jménem v `DISCOVERY_NEXT.md` nahrazena obecnou.
- `dev/discovery-next-0.6.0`: implementace 0.6.0 jako samostatný commit nad `1a6fee1`.
- V Gitu nejsou databáze, snímky, exporty, listy hodnocení, výsledky měření ani cache (`data/` je
  ignorovaná).
