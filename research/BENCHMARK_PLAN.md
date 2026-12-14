# SOCIAI Discovery Next 0.5 — plán benchmarku

Datum: 2026-12-14. Cíl: umět **poctivě a opakovatelně** tvrdit, zda jsme lepší než Yasan a Luigi's Box, a v čem. Do té doby žádné tvrzení o převaze (AGENTS.md: žádná neměřená tvrzení).

## 1. Principy

1. Srovnání konkurence jen na **stejném autorizovaném katalogu** a stejné sadě dotazů. Ne na jejich produkčních zákaznících (žádné dotazování MotoChebu ani jiných e-shopů).
2. Legitimní cesta k head-to-head: zkušební verze, které dodavatelé sami nabízejí (Yasan 14 dní zdarma bez karty, Luigi's Box 30 dní zdarma / bezplatný náhled vyhledávání, Algolia Free plan, Typesense self-host), napojené na **testovací kopii e-shopu MotoVšem** – pouze se souhlasem vlastníka, bez nákupu, v souladu s jejich podmínkami. Pokud podmínky zkušebních verzí benchmarking zakazují, srovnáváme jen vůči open-source baseline a vlastním předchozím verzím.
3. Holdout sada je zamčená: vývojáři ji nevidí, regrese se z ní nedělá.
4. Každé číslo s datem, commitem, hashem snapshotu katalogu a intervalem spolehlivosti.

## 2. Sada dotazů (cíl ~600 + 50 relací)

| Vrstva | Počet | Zdroj | Příklad |
|---|---|---|---|
| Known-item (název, model, SKU, OEM, EAN) | 100 | logy + katalog | „hf303“, „ls2 ff800 storm“ |
| Překlepy / zkratky / slang | 80 | logy, nezávislí autoři | „helma integralka“, „rukavky“ |
| Kategorie + atributy | 100 | prodejci | „pánská textilní bunda s membránou XL“ |
| Potřeba přirozenou větou | 100 | nezávislí zákazníci (ne vývojáři) | „na dálnici mi helma strašně hučí“ |
| Cena / rozpočet / dostupnost | 60 | logy + autoři | „výklopná do 6 tisíc skladem“ |
| Kompatibilita s vozidlem | 60 | prodejci (s fitment ground truth) | „řetězová sada MT-07 2019“ |
| Velikosti a míry | 30 | autoři | „helma obvod 58 cm“ |
| Negace / vyloučení | 30 | autoři | „nejsou černé“, „jiná značka než LS2“ |
| Mimo sortiment / nesmysl | 40 | autoři | „pračka“, „asdf“ |
| Vícekrokové relace (2–5 kroků) | 50 relací | prodejci + zákazníci | „bunda na léto“ → „levnější“ → „dámská M“ |

Rozdělení: 60 % vývojová, 40 % zamčený holdout. SK/EN varianty u 10 % dotazů. Autoři dotazů nesmí znát implementaci.

## 3. Anotace

- Hodnocení top 10 výsledků každého systému (pooling): 3 = přesně odpovídá, 2 = vhodná náhrada, 1 = související, 0 = irelevantní (ESCI-like).
- Navíc binárně per výsledek a požadavek: **porušuje tvrdý požadavek?** (cena, velikost skladem, kompatibilita, certifikace, nepromokavost, vyloučení).
- U textových odpovědí: každé faktické tvrzení → podloženo katalogem ano/ne.
- 2 anotátoři (prodejce MotoVšemu + nezávislý), Cohenova κ ≥ 0,6, spory řeší třetí.

## 4. Metriky

### Kvalita vyhledávání (offline)
| Metrika | Definice | Cíl 0.5 (návrh) |
|---|---|---|
| nDCG@10 | gradovaná relevance | ≥ nejlepší srovnávaný systém na NL vrstvě, ≥ parita na known-item |
| MRR / Hit@1, Hit@5 | known-item | Hit@1 ≥ 90 %, Hit@5 ≥ 98 % |
| Recall@100 (retrieval) | podíl relevantních mezi kandidáty | ≥ 95 % u kategorie+atribut |
| Zero-result rate | podíl dotazů bez výsledku | ≤ 3 % (Yasan tvrdí 3,4 % „slepých uliček“ [V]) – měřeno jen na dotazech, kde sortiment existuje |
| **Constraint Fidelity Rate (CFR)** | podíl top-10 výsledků prezentovaných jako shoda bez porušení tvrdého požadavku | ≥ 99 % |
| **Unsupported Claim Rate** | nepodložená tvrzení / všechna tvrzení v odpovědích | ≤ 0,5 %, u fitmentu 0 |
| Abstention precision | abstence/doptání bylo oprávněné | ≥ 85 % |
| Clarification efficiency | medián kroků do relevantního výsledku v relacích | ≤ 2 |
| Mimo sortiment | správně „nemáme“ bez nesmyslných nabídek | ≥ 90 % |

### Výkon a náklady
| Metrika | Měření | Cíl |
|---|---|---|
| Našeptávač | server p95; v prohlížeči (Playwright, keydown → render) p95 | ≤ 50 ms / ≤ 250 ms |
| TTFR po odeslání | v prohlížeči | p95 ≤ 300 ms |
| Settled s AI | v prohlížeči | p95 ≤ 2,5 s |
| Propustnost | Locust, 170k katalog, 4 vCPU | ≥ 50 req/s při p95 ≤ 300 ms |
| Náklad | Kč / 1 000 dotazů (CPU, případně LLM) | reportovat; cíl pod cenou Yasan Pro při 250k návštěvách |
| Dopad na web | LCP / JS velikost widgetu | +0 ms LCP, ≤ 35 kB gzip |

### Online (pilot, se souhlasem vlastníka)
Search CTR, konverze ze search, add-to-cart z panelu, exit rate po hledání, reformulace, tržby na hledání, podíl nulových výsledků. A/B min. 14 dní, SRM test, předem stanovený primární ukazatel (konverze ze search) a minimální detekovatelný efekt.

## 5. Systémy ve srovnání

| ID | Systém | Poznámka |
|---|---|---|
| B0 | SOCIAI 0.4.9 (dnešní) | baseline, zmrazený commit |
| B1 | Typesense lexikální (výchozí nastavení) | open-source baseline |
| B2 | Typesense hybrid + vybraný embedding | |
| B3 | B2 + reranker | |
| S1 | SOCIAI Next (QU + hybrid + verifier) | kandidát 0.5 |
| C1 | Luigi's Box (trial / náhled na testovací kopii) | jen se souhlasem a dle podmínek |
| C2 | Yasan (trial na testovací kopii) | jen se souhlasem a dle podmínek |
| C3 | Algolia Free (volitelně) | |

Výběr modelu embeddingu/rerankeru (DATA_SOURCES §3) proběhne jako podúloha: bge-m3 vs Qwen3-Embedding-0.6B vs multilingual-e5-base vs Seznam small, na vývojové části sady, měřit nDCG@10, Recall@100 a latenci CPU.

## 6. Postup a nástroje

1. `research → eval/`: formát sady JSONL `{id, query, layer, session_id?, hard_constraints[], judgments{}}`; snapshot katalogu s SHA-256.
2. Runner (Python) volá každý systém stejným adaptérem, ukládá top 10 + latenci + odpověď.
3. Playwright skript měří vnímanou latenci widgetu (jen náš widget a trialy na naší testovací kopii).
4. Statistika: bootstrap 95% CI (10 000 vzorků), párový test mezi systémy na stejných dotazech; Holm korekce pro více srovnání.
5. Report: tabulka per vrstva + celkem, s CI; seznam nejhorších 20 dotazů per systém; vše do CHANGELOG s commitem.
6. CI: vývojová část jako regresní brána (neklesnout o > 1 p.b. nDCG ani CFR); holdout jen při vydání.

## 7. Brány pro tvrzení „lepší než konkurence“

Smíme tvrdit převahu jen pokud:
- S1 je statisticky významně lepší (95% CI rozdílu nad nulou) v nDCG@10 na celé holdout sadě **a** neztrácí na known-item vrstvě,
- CFR a Unsupported Claim Rate jsou lepší nebo rovné,
- latence splňuje cíle,
- výsledky jsou ze stejného katalogu, stejného dne a zdokumentované.
Jinak tvrdíme jen to, co čísla ukazují (např. „vyšší CFR při paritní relevanci“).

## 8. Nejbližší krok

Získat od vlastníka: (a) souhlas a reprezentativní autorizovaný export, (b) anonymizované logy dotazů, (c) dva prodejce na anotaci ~10 h, (d) rozhodnutí, zda chce head-to-head přes zkušební verze konkurence na testovací kopii e-shopu.
