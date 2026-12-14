# SOCIAI Discovery Next 0.5 — produktové požadavky

Datum: 2026-12-14. Vychází z `research/COMPETITIVE_ANALYSIS.md`, AGENTS.md, ROADMAP.md a DISCOVERY.md. Návrh k revizi CTO; nic z toho není implementováno.

## 1. Produktová teze

**„Vyhledávání, kterému zákazník i obchodník může věřit.“** Rychlé jako klasický search, rozumí větě jako AI prodavač, a u každého požadavku ukáže, zda ho výsledek prokazatelně splňuje.

Proti konkurenci (viz analýza): Yasan vyhrává rychlostí nasazení a „prodavačem“, Luigi's Box zralostí search+merchandisingu+analytiky, Algolia strukturovaným fitmentem. Žádný veřejně neukazuje ověření požadavků. Abychom je *měřitelně* překonali, musíme dodat:
1. paritu v základech (rychlost, překlepy, fasety, našeptávač, merchandising, analytika),
2. převahu v porozumění CZ dotazům a v **constraint fidelity** (výsledek nesmí tiše porušit požadavek),
3. nulovou toleranci k nepodloženým tvrzením (fitment, nepromokavost, certifikace, sklad).

## 2. Persony a úkoly (jobs-to-be-done)

| Persona | Typický dotaz | Úspěch |
|---|---|---|
| Znalý kupující (ví co chce) | „LS2 FF800 Storm L“, „HF303“ | Přesná shoda na 1. místě do 100 ms, i s překlepem |
| Kupující s potřebou | „mrznou mi prsty na ranním dojíždění, do 2000“ | Relevantní kategorie + ověřené atributy, cena dodržena, neověřené označeno |
| Začátečník | „první helma na skútr“ | Krátké doptání (2–3 chipy), vysvětlení pojmů, bezpečnostní minimum (ECE 22.06) z dat |
| Mechanik / opravář | „destičky Yamaha N-MAX 125 2016 přední“ | Jen díly s přesnou fitment shodou a zdrojem; jinak „nevíme“ + výběr vozidla |
| Mobilní uživatel | krátké dotazy, palec | Celoobrazovkový panel, velké chipy, výsledky nad klávesnicí |
| Obchodník / merchandiser | — | Pin/boost/skrytí, synonyma, přehled nulových výsledků a ztracených tržeb |
| Provozovatel SaaS (my) | — | Izolace tenantů, kvóty, monitoring, náklady na dotaz |

## 3. Funkční požadavky

Priorita: **M** = musí být v 0.5, **S** = mělo by (0.5–0.6), **C** = později. Každý požadavek má akceptační kritérium; „hotovo“ jen s naměřeným výsledkem (AGENTS.md).

### 3.1 Vyhledávací pole a našeptávač
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| SB-1 | Napojení na stávající pole e-shopu (bez redesignu), izolované styly, fallback na původní submit | M | Funguje na demo e-shopu i bez JS chyb při výpadku API |
| SB-2 | Panel při focusu: poslední hledání (lokálně), populární/sezonní dotazy a produkty z analytiky, vstup „Poraďte mi“ | S | Zobrazení < 150 ms z cache; žádná osobní data na server |
| SB-3 | Našeptávač při psaní: dotazy, kategorie, značky, produkty (obrázek, cena, dostupnost) | M | Server p95 ≤ 50 ms, vnímaný p95 ≤ 250 ms při debounce |
| SB-4 | Tolerance překlepů, diakritiky, CZ skloňování, moto slang | M | ≥ 95 % na sadě překlepů (BENCHMARK_PLAN) |
| SB-5 | Přesné identifikátory (SKU, EAN, OEM číslo, rozměr) nikdy neopravovat | M | 0 oprav číselných tokenů v regresní sadě |

### 3.2 Porozumění dotazu (Query Understanding)
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| QU-1 | Výstupem je typovaný **QueryPlan** (produktový typ, atributy, rozsah ceny, velikost, vozidlo, vyloučení, použití, nepřečtené tokeny) | M | Schéma JSON verzované; 100 % odpovědí validních |
| QU-2 | Každý požadavek z dotazu je **viditelný jako chip** se stavem: ✓ ověřeno daty / ? nelze ověřit / ✗ nesplněno; chip lze odebrat | M | Uživatelský test: 8/10 lidí správně vysvětlí význam stavů |
| QU-3 | Nerozpoznané slovo, které může zúžit výběr → abstence nebo doptání, nikdy tiché zahození (CLAUDE.md pravidlo) | M | 0 tichých ztrát v auditu `requirement_guard` |
| QU-4 | LLM fallback jen pro nepřečtený zbytek, výstup omezený na enumy z katalogových faset, vždy přes `requirement_guard` | S | Odpověď ≤ 1,5 s p95 na CPU nebo se přeskočí |
| QU-5 | Vyloučení a negace („ne černou“, „bez Pinlocku“, „jiné než LS2“) | M | Sada negací ≥ 90 % |
| QU-6 | Rozdíl voděodolný × nepromokavý, certifikace (ECE 22.06, EN 17092 třídy, EN 13594, EN 1621) jen z dat | M | Zachováno z 0.4.9 |
| QU-7 | Vícejazyčnost: CZ, SK, EN dotazy na CZ katalogu | S | Sada SK/EN ≥ 85 % CZ výkonu |

### 3.3 Výsledky a produktové karty
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| RS-1 | Hybridní retrieval (lexikální + vektorový) s tvrdými filtry jen z ověřených atributů | M | nDCG@10 ≥ lexikální baseline + 10 % na NL dotazech, bez poklesu u přesných |
| RS-2 | Karta: foto, název, varianta/velikosti skladem, cena (akční), dostupnost trojstavově (skladem / není / **neznámo**), „proč to vidím“ (1 řádek z dat) | M | 0 tvrzení na kartě bez zdrojového pole |
| RS-3 | Dynamické fasety podle kategorie a QueryPlanu (předvyplněné, odstranitelné) | M | Fasety odpovídají kategorii top výsledků |
| RS-4 | Nulové výsledky: nejbližší alternativy se zvýrazněním nesplněného požadavku + nabídka uvolnit konkrétní podmínku | M | Nikdy nezobrazit alternativu jako shodu |
| RS-5 | Porovnání 2–4 produktů v tabulce jen z katalogových atributů; chybějící hodnota = „neuvedeno“ | S | Žádné LLM generované hodnoty |
| RS-6 | Přidání do košíku přímo z panelu přes adaptér platformy | S | Funguje na Shoptet demo |
| RS-7 | Řazení: relevance, cena, novinky, dostupnost | M | — |

### 3.4 Konverzace a poradenství
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| CV-1 | Konverzace je **upřesnění QueryPlanu** („a levnější“, „v M“, „pro ženy“) – kontext jako struktura, ne volný text | M | Sada 50 vícekrokových relací ≥ 90 % správný plán |
| CV-2 | Doptání max. 1 otázka na krok, 2–4 chipy, vždy lze přeskočit | M | Medián kroků do výsledku ≤ 2 |
| CV-3 | Guided selling stromy definované obchodníkem pro technické kategorie (helmy, relé, řetězy, oleje) | S | Editor v adminu, A/B měřitelné |
| CV-4 | Krátké vysvětlení doporučení generované jen z polí produktu (šablona, volitelně LLM s citací polí) | S | Audit: 0 nepodložených tvrzení na 200 odpovědích |
| CV-5 | Poradna/články jako zdroj odpovědí (RAG nad obsahem obchodu s odkazem) | C | Odpověď vždy s odkazem |

### 3.5 Vozidlo a kompatibilita
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| FT-1 | „Moje garáž“: výběr značka → model → rok → varianta; uložit lokálně | M | Persistuje mezi stránkami bez účtu |
| FT-2 | Kompatibilita jen z fitment tabulky s uvedeným zdrojem a přesnou variantou | M | 0 fitment tvrzení z textu/LLM |
| FT-3 | Při neúplném vozidle doptání (rok/variantu), při chybějících datech „kompatibilitu neumíme potvrdit“ + kontakt na prodejnu | M | — |
| FT-4 | Import ACES-like / dodavatelských fitment dat s verzí a provenance | S | Viz DATA_SOURCES |

### 3.6 Obchodník (admin, oddělené od veřejného API)
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| AD-1 | Synonyma, pin/boost/skrytí pro dotaz, redirect | S | Změna účinná ≤ 60 s |
| AD-2 | Přehled: top dotazy, nulové výsledky, dotazy s nízkým CTR, odhad ztracených tržeb, nepřečtené výrazy | S | — |
| AD-3 | Fronta k ověření obohacených atributů (navržené LLM, schvaluje člověk) | S | Atribut se stává filtrem až po schválení |
| AD-4 | Kvalita dat: chybějící atributy podle kategorie (např. 60 % bund bez membrány) | S | — |

### 3.7 Analytika a experimenty
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| AN-1 | Události: search, suggest_view, result_impression, click, add_to_cart, purchase (webhook), clarification_answer, chip_removed | M | Schéma verzované, bez osobních údajů, IP neukládat |
| AN-2 | A/B framework (náhodné přiřazení, SRM kontrola) | S | — |
| AN-3 | Offline hodnoticí harness napojený na CI | M | viz BENCHMARK_PLAN |

### 3.8 Integrace a kanály
| ID | Požadavek | P | Akceptace |
|---|---|---|---|
| IN-1 | Feed import: Shoptet XML, Heureka XML, Google Merchant XML, CSV; varianty, sklad po variantách | M | 0.5 Smart Catalog dle ROADMAP |
| IN-2 | Adaptéry Shoptet, Upgates, WooCommerce, Shopify | S/C | Shoptet první (MotoVšem, MotoCheb trh) |
| IN-3 | Read-only veřejné API s doménovým omezením a rate limitem | S | Oddělené od admin API |
| IN-4 | MCP/agent endpoint (vyhledání + odkaz na košík) | C | Po stabilizaci API |

## 4. Nefunkční požadavky

| Oblast | Cíl (měřeno, ne odhadováno) |
|---|---|
| Latence našeptávače | server p95 ≤ 50 ms, end-to-end v prohlížeči p95 ≤ 250 ms |
| První výsledky po odeslání (TTFR) | p95 ≤ 300 ms bez LLM |
| Settled odpověď s AI vrstvou | p95 ≤ 2,5 s; nad limit vrátit výsledek bez AI a označit |
| Propustnost | 170k produktů, 50 req/s na jednom 4 vCPU uzlu bez GPU pro cestu bez LLM |
| Dostupnost | widget nikdy nerozbije e-shop; fallback na nativní search |
| Přístupnost | WCAG 2.2 AA (klávesnice, ARIA combobox, kontrast, focus) |
| Mobil | panel přes celou obrazovku, cíle dotyku ≥ 44 px, výsledky nad klávesnicí |
| Soukromí | GDPR DPA, data v EU, LLM ve výchozím stavu lokální; do cloudu jen minimum polí (AGENTS.md) |
| Bezpečnost | oddělené veřejné/admin API, scoped klíče na tenant, žádné tajné klíče v klientovi |
| Výkon webu | widget ≤ 35 kB gzip JS, lazy-load, nesmí zhoršit LCP e-shopu |

## 5. Co se neměří úspěch

Ne počet slovníkových aliasů, ne počet testů, ne „funguje na mých větách“. Úspěch = metriky v BENCHMARK_PLAN.md na **nezávislé** sadě dotazů a reprezentativním autorizovaném katalogu, a poté online A/B na pilotu.

## 6. Mimo rozsah 0.5

Zákaznická podpora/objednávky (Yasan doména), e-mail, WhatsApp, personalizace podle profilu, vizuální a hlasové vyhledávání, MCP. Zvážit od 0.7+ podle dat.
