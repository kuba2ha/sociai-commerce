# SOCIAI Discovery Next 0.6.2 – relevance-first AI search (report pro CTO)

Datum: 2026-12-14/15. Autor: Claude Code (Opus 5.5). Větev `dev/discovery-next-0.6.2` nad `41d0899`
(kód = 0.6.1 `c842068`). **Oprava stavu (0.6.3): 0.6.2 je commitnuto jako `81deb89` a pushnuto na `origin/dev/discovery-next-0.6.2` (draft PR #10); text „necommitnuto“ byl v době psaní pravdivý, dnes je zastaralý. Nemergnuto, nic nenasazeno.** Žádné stažení modelu,
žádná placená služba, žádná nová závislost, žádná skutečná data, 70k vektorů nevznikalo.

## 1. Shrnutí

1. **Výchozí cesta zůstává jen pravidla.** Sémantika (BGE-M3) ani v 0.6.2 nepřekonala pravidla na
   nové zmrazené sadě TEST (75/96 proti 77/96). Doporučuji ji nechat vypnutou (negativní výsledek).
2. Pravidla 0.6.1 → 0.6.2 na nové sadě TEST (96 dotazů, jeden běh, prahy zmrazené):
   správná reakce 75 → **77/96**, užitečná otázka 3 → **9/11**, pokrytí 30 → **33/50**,
   Recall@10 0,461 → **0,517** (jmenovatel 50 pozitivních dotazů včetně nezodpovězených),
   0 porušení podmínek, 0 neověřené kompatibility. **Falešná potvrzení 1 → 2** (oddíl 4.3).
3. „Pánská nebo dámská bunda“ (i „alebo“, „či“, „pro muže nebo pro ženy“) → krátká otázka
   „Hledáte pánské, nebo dámské provedení?“ s tlačítky, ověřenými během dotazu. Podmínky se neslučují
   (AND) ani neuvolňují. Odpověď mimo nabídku zůstává přísná.
4. Nativní HNSW v Typesense 30.2 proti přesnému kosinu: ANN recall@10 0,989–1,000 a recall@50
   0,977–1,000 podle `ef`. Vzdálenost odpovídá 1 − kosinus (chyba ≤ 1e-6). Na 600 a 2 000
   výrobcích je HNSW přes HTTP pomalejší (~60 ms p50) než přesný kosinus v procesu (14 a 51 ms).
   Že se výhoda HNSW projeví u větších katalogů, je **hypotéza**; zde nebyla změřena (jen 600 a 2 000 syntetických výrobků).
5. Hybrid (RRF) ani dense na úrovni kandidátů nepřináší konzistentní zisk. Surový top-10 porušuje
   podmínky v 4,3–6,3 z 10 položek, takže kandidáti bez ověřovače se nesmí ukazovat.
6. Cache BM25 je omezena počtem položek i dvojic. Prázdný posting stojí 1. Skóre zůstává bitově shodné.
7. Reloady: v 0.6.1 nalezen únik **index překlepů staré generace** (`needs._NEAR` držel až 16
   starých slovníků). 70k: RSS 777 → 1 164 MB za 5 reloadů. Opraveno (cache vázaná na život slovníku).
   Měření 0.6.2 na 70k **přerušil systém kvůli nedostatku paměti**. Ověřeno jen na 2 000 (oddíl 6).
8. **Neprovedeno:** výkonový test 70k (1 a 10 uživatelů) a sémantické HTTP p50/p95/p99. Volná RAM
   byla 2,2 GB z 16 GB, oddíl 7.
9. Testy 517/517 (488 stávajících beze změny + 29 nových), JS OK. Prohlížečová kontrola neběžela.

## 2. Hodnoticí sady (nové, autor vývojář)

- `discovery_next/eval_062.py`: **DEV062** (60 dotazů, smí se ladit), **TEST062** (96 dotazů,
  zmrazené). Obě sady jsem napsal před jakoukoli změnou 0.6.2. SHA-256:
  DEV `2cd8ca38…3336c24`, TEST `e2ea5a80…b087c6`. Test hlídá, že se otisky nezmění.
- Skupiny: potřeby CZ/SK, více podmínek, NEBO (pohlaví, barva, typ), rozpory, nejasné, mimo sortiment,
  zápor, kódy, rozpočet/měna, chybějící fakta, varianta (velikost + cena + sklad na jedné variantě),
  kompatibilita, překlepy, konverzace.
- Metriky odděleně: správná reakce (ukázat / zeptat se / odmítnout), pokrytí, falešná potvrzení,
  kvalita otázky (otázka obsahuje očekávané volby), tvrdá porušení, neověřená kompatibilita.
  Recall@10 a nDCG@10 se počítají standardně: každý pozitivní dotaz se počítá, nezodpovězený = 0.
  Podmíněné P@5 a nDCG@10 (jen dotazy, které něco ukázaly) uvádím zvlášť.
- **Veřejná errata (bez tichých změn).** Kontrola štítků proti databázi proběhla před během TEST.
  4 pozitivní dotazy nemají v katalogu žádný vyhovující výrobek, takže správně je nic neukázat:
  DEV „pánské nepromokavé boty 44“ a „kožené rukavice na zimu do 2500“, TEST „dámská zimní bunda
  velikost M do 5000“ a „pánske kožené topánky veľkosť 43“. Při hodnocení se použijí přes
  `ERRATA`, n-tice v sadě zůstávají beze změny.
  Počet errat je **4** (2 DEV, 2 TEST). Průběžný záznam relace uváděl nejdřív 3: kontrola ještě se
  starou pravdou, která brala směs textil+kůže jako koženou. Mezikrok obsahoval 5 položek: jednu
  („kožené pánské rukavice velikost XL“) jsem po přepočtu odstranil, protože vyhovující výrobek má.
  Platí 4 položky v `eval_062.ERRATA`, ověřené `python -m discovery_next.eval_062 hash`.
- **Hodnoticí pravda „kožené“:** `eval_next.Truth` počítala směs textil+kůže jako koženou. Produktové
  pravidlo (`search.check_product`) žádá čistou kůži. Pro 0.6.2 pravda následuje produktové pravidlo
  (`StrictLeather`, rozhodnuto před TEST). Starý `Truth` je beze změny kromě volitelné n-tice barev.
- Nález po zmrazení: „rukavyce“ z TEST je i ve starší sadě DEV 0.6.0. Hlásím ho, sadu jsem neměnil.
- Ani jedna sada není nezávislý úsudek prodejce. Slepé hodnocení (`blind.py`) zůstává **nevyřízené**.

## 3. Co se změnilo v jazyce (vše laděno jen na DEV062)

Rozšířil jsem sloty a nepřidával žádné věty:

| Slot | Změna | Záporné/nejasné testy |
|---|---|---|
| Pohlaví NEBO | `gender_choice` jen při spojení „nebo“/„či“ (+ SK „alebo“). Otázka s ověřenými tlačítky, odpověď za „ – “ | „pánské i dámské“ a „pánská a dámská“ zůstávají přísné (nic). Odpověď mimo volbu je přísná. Zápor beze změny. Prostý `Index.search` volbu nikdy nepotvrdí |
| Pohlaví | slovo „unisex“ | „pánská“ dál nepotvrdí unisex |
| Cena | „maximálně / max / nejvýše **za** N“ | „maximálně za 1400 g“ není cena |
| Výplň | jakákoli/jakýkoli/…, „budu“ | zápor „kromě“ zůstává |
| Interkom | „interkom pro dva/4“ = počet jezdců, jen se slovem interkom | „rukavice pro dva“, „pro 2 000“, „pro 2 tisíce“ = nic |
| SK | alebo→nebo, počas→během, jazdy→jízdy, dažďu→dešti, sa→se | |
| Voda | „proti / před deštěm“ | bez typu oděvu → otázka |
| Potřeba | „mokne/moknu“, „rozkrok/zadek“ → otázka „kalhoty, nebo pláštěnku?“ | „nemokne mi rozkrok“ = nic. Měsíc („v listopadu“) zůstává nepřečtený |
| Sémantika (jen opt-in) | `domain_guard`: nízká podobnost u dotazu se slovem moto*/jezd*/jízd* dá otázku, ne „mimo sortiment“ | „vysavač“ dál mimo sortiment |

## 4. Výsledky

### 4.1 Zmrazený TEST062 (96, každý engine spuštěn jednou, katalog 600 smyšlených výrobků)

| Engine | Reakce | Porušení | Neověř. kompat. | Fal. potvrzení | Pokrytí | Otázky | R@10 (/50) | R@10 cap | nDCG@10 | podm. P@5 / nDCG | p95 ms (v procesu) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.6.1 pravidla | 75 | 0 | 0 | 1 | 30/50 | 3/11 | 0,461 | 0,590 | 0,593 | 1,0 / 0,988 | 1,2 |
| 0.6.1 + BGE-M3 | 73 | 0 | 0 | 1 | 30/50 | 3/11 | 0,461 | 0,590 | 0,593 | 1,0 / 0,988 | 107,5 |
| **0.6.2 pravidla** | **77** | 0 | 0 | **2** | **33/50** | **9/11** | **0,517** | **0,650** | **0,653** | 1,0 / 0,989 | 1,4 |
| 0.6.2 + BGE-M3 (strážce) | 75 | 0 | 0 | 2 | 33/50 | 9/11 | 0,517 | 0,650 | 0,653 | 1,0 / 0,989 | 103,2 |
| 0.6.2 + BGE-M3 bez strážce | 75 | 0 | 0 | 2 | 33/50 | 9/11 | 0,517 | 0,650 | 0,653 | 1,0 / 0,989 | 111,7 |

Podle skupin (0.6.1 → 0.6.2 pravidla): NEBO 7 → 9/10, více podmínek 8 → 9/10, potřeby 10 → **9**/18,
ostatní beze změny. Čeština 58 → 60/75, slovenština 17/21 beze změny.

### 4.2 DEV062 (laděno, jen pro informaci)

0.6.1 pravidla 50/60, 0.6.1 + BGE-M3 47/60. 0.6.2 pravidla 55/60, 0.6.2 + BGE-M3 54/60,
bez strážce 53/60. Otázky 3/8 → 8/8. Pokrytí 22 → 27/32. 0 porušení ve všech.

### 4.3 Negativní výsledky a chyby nalezené na TEST (nic podle nich nebylo laděno)

- **Nové falešné potvrzení:** „zahmlieva sa mi prilba“ (stížnost na vlastní helmu, čekána otázka).
  Mapování SK „sa“→„se“ ho poslalo do stávajícího záměru „mlžení“ (helmy s Pinlockem). Ten už
  v 0.6.1 stejně chybně potvrzoval českou obdobu „zamlžuje se mi plexi na helmě“. Jde o chybu
  záměru (stížnost × přání), ne o porušení podmínek. Opravu navrhuji v další verzi s novou sadou.
- Potřeby: 10 → 9/18. „zahmlieva“ přešla ze správné odpovědi na chybnou. Dalších 8 potřeb selhává
  v obou verzích (přítelkyně „když jede se mnou“, „v partě po pěti“, „teplou bundu do zimy“ s
  „pořádně“, „pro manželku“ apod.).
- BGE-M3 na TEST: „mikrovlnka“ → nabídne bundu/rukavice (chybný návrh). Slovenské „jazdím do práce
  aj keď prší“ → „mimo sortiment“. Strážce domény nezná SK „jazd-“, mezera nalezena až na TEST.
  Strážce pomohl na DEV (+1), na TEST nic nezměnil.
- Řazení ověřených výrobků podobností: na smyšleném katalogu jsou všechny ověřené výrobky stejně
  relevantní (binární pravda), takže zisk změřit nejde. Podmíněné nDCG je 0,988–0,989 ve všech
  enginech.

### 4.4 Staré sady (regrese)

Dev 178: 176/178 (beze změny). Holdout 144: 132 → 133/144 („chcem sa rozprávať so spolujazdcom“
nově potvrdí interkom). 0 porušení, 0 falešných potvrzení, podmínky 692/692.

## 5. Vektory: přesný kosinus vs. nativní HNSW (Typesense 30.2)

Prostředí: BGE-M3 `7907646426…` (lokálně, nestahováno), 1024 dim, Ollama 0.40.22. Typesense běžel
jako **dočasný samostatný kontejner** na 127.0.0.1:8109 s náhodným klíčem (nepoužit sdílený kontejner
ani jeho klíč). Kolekce `sociai_next_lab_*` byla smazána, kontejner odstraněn a klíč smazán.
HNSW M=16, ef_construction=200. Dotazy: 156 (DEV+TEST). Embedding dokumentů z cache.
Nový smyšlený katalog 2 000 (seed 20261215) se embedoval 397 s. Při tom souběžně běžel jiný test,
takže číslo je horní odhad.

| | 600 výrobků | 2 000 výrobků |
|---|---|---|
| ANN recall@10 vs přesný (výchozí / ef 64 / ef 256) | 0,999 / 1,000 / 1,000 | 0,989 / 0,999 / 1,000 |
| ANN recall@50 vs přesný | 0,989 / 0,996 / 1,000 | 0,977 / 0,990 / 1,000 |
| shodné top-10 (ze 156) | 155 / 156 / 156 | 149 / 154 / 156 |
| \|vzdálenost − (1 − kosinus)\| max | 1e-6 | 1e-6 |
| hledání Typesense přes HTTP, bez embeddingu, p50/p95/p99 | 60 / 86 / 89 ms | 66 / 91 / 103 ms |
| přesný kosinus v procesu (Python) p50/p95 | 14 / 25 ms | 51 / 66 ms |
| embedding dotazu p50/p95/p99 | 90 / 114 / 139 ms | 91 / 115 / 187 ms |
| import do Typesense | 1,6 s | 5,6 s |
| RAM kontejneru (prázdný → po importu → po dotazech) | 130 → 193 → 147 MiB | 137 → 236 → 193 MiB |

První měření na 600 dalo embedding dotazu p95 3,5 s, protože souběžně běželo embedování 2 000
dokumentů. Toto měření jsem zahodil a zopakoval.
Vzdálenost i kosinus jsou pořadové signály, ne pravděpodobnost.

Kandidáti (pozitivní dotazy bez kódu; capped recall a nDCG nad surovým pořadím, neověřeno):

| Katalog / sada | BM25 R@50 | dense R@50 | hybrid RRF R@50 | BM25 nDCG@10 | dense nDCG@10 | hybrid nDCG@10 | porušující v top 10 |
|---|---|---|---|---|---|---|---|
| 600 DEV (30) | 0,605 | 0,898 | 0,914 | 0,253 | 0,491 | 0,479 | 4,6 / 5,4 / 5,5 |
| 600 TEST (46) | 0,801 | 0,892 | 0,926 | 0,344 | 0,433 | 0,469 | 5,6 / 6,0 / 5,7 |
| 2 000 DEV (30) | 0,296 | 0,539 | 0,532 | 0,277 | 0,423 | 0,445 | 4,3 / 5,7 / 5,6 |
| 2 000 TEST (47) | 0,377 | 0,520 | 0,496 | 0,294 | 0,384 | 0,381 | 5,8 / 6,2 / 6,3 |

HNSW dává prakticky stejné hodnoty jako přesný kosinus. Dense najde víc kandidátů než BM25, ale
end-to-end to odpověď nezlepšilo (4.1): vše podstatné rozhoduje čtení dotazu a ověřovač.
Reranker ani LLM nebyl přidán, žádný lokální reranker není nainstalován a nebyl důvod.

## 6. Robustnost (část B)

**Cache BM25** (`ranking.BM25._remember`): mez 1 000 000 dvojic **a** 50 000 položek. Každá položka
stojí alespoň 1, takže prázdné postingy nerostou bez meze. Hodnota větší než mez se neukládá.
Při překročení se cache vyprázdní (`cache_resets`). Testy: 1 000 neznámých slov při mezi 10,
klíče `ranked`, a bitově shodná skóre i `top()` pro meze (1,1)…(1e6,5e4).

**Opakované reloady** (`python -m discovery_next.reload_audit`, v procesu, vynucený reload, dotazy
včetně překlepu):

- 0.6.1, 70k (`bench-70000-v3`), `freeze`: RSS 777 → 1 050 → 1 050 → 1 136 → 1 136 → 1 164 MB.
  Zmrazených objektů přibývá ~3 935 na reload, `indexes_alive` = 1. Samotný index se tedy uvolňuje,
  ale `needs._NEAR` držel slovník a index překlepů starých generací (až 16). Načtení 15–20 s,
  plný GC ≤ 2 ms, dotaz p50 8–13 ms.
- Oprava: `_NEAR` je klíčovaný `id(vocabulary)` se slabou referencí a zpětným voláním. Záznam zmizí
  se slovníkem. Diagnostika (2 000, 13 reloadů): růst sledovaných objektů 0, `_NEAR` = 1 záznam
  (dříve rostl o ~3 900 seznamů na reload).
- 0.6.2, 2 000, 30 reloadů, tři režimy: RSS 52 → 72 MB, po ~5 reloadech stabilní, ve všech
  režimech `indexes_alive` = 1, 0 `gc.garbage`. Plný GC: `freeze`/`refreeze` 0,2–0,6 ms,
  bez `freeze` 18–26 ms. Načtení 0,3 s. Zbývající růst ~37 zmrazených objektů na reload pochází
  z evidence samotného auditu (bez auditu 0, ověřeno).
- **0.6.2 na 70k nezměřeno:** běh zastavil Claude Code kvůli kritickému nedostatku RAM. Znovu jsem
  ho nespustil.
- `gc.freeze` jsem ponechal beze změny. Ve 2 000 nebyl měřitelný rozdíl mezi `freeze` a `refreeze`
  a stará generace se uvolní počítáním odkazů. Jedinou změřenou vadou byla cache překlepů a ta je
  opravena. `refreeze` (unfreeze → collect → freeze) je zdokumentovaná alternativa, nepřepnuto.
- Pozorováno: v systému běží desítky starých nečinných procesů `multiprocessing.spawn` (5–60 MB)
  z dřívějších relací. Nespustil jsem je, neukončoval jsem je. Mohou ovlivňovat RAM a měření.

## 7. Výkon – neprovedeno

Výkonový smoke test 70k (1 a 10 souběžných, cache vypnutá, párově s 0.6.1) a sémantické HTTP
(p50/p95/p99, studené/teplé, výpadky) **neběžely**. V době měření byla volná RAM 2,2 GB z 16 GB,
komprese paměti 4 GB a systém už jednou ukončil úlohu. Čísla by nebyla důvěryhodná. Proto
**netvrdím žádné zlepšení ani zachování** p95 ≤ 500 ms. Změny 0.6.2 v horké cestě jsou malé
(regexy parseru, cache BM25 – jen jiné účetnictví). Bez měření to ale není důkaz.

Dostupné jen v procesu (katalog 600, bez HTTP): pravidla p95 1,2–1,4 ms na dotaz (TEST). Se
sémantikou p95 103–112 ms, kterou tvoří embedding dotazu ~90–115 ms. Příkazy na doměření:

```powershell
python -m discovery_next.loadtest --sizes 70000 --users 1 10 --requests 300 --out data/discovery-next/bench/report-0.6.2.json
python -m discovery_next.loadtest --tree <export 41d0899> --sizes 70000 --users 1 10 --requests 300 --out data/discovery-next/bench/report-0.6.1-pair.json
python -m discovery_next.reload_audit --db data/discovery-next/bench/bench-70000-v3.sqlite3 --reloads 5 --mode freeze
```

## 7a. Souhrn neprovedených testů (checkpoint, ne akceptace milníku)

| Test | Stav | Důvod |
|---|---|---|
| Výkon 70k, 1 a 10 souběžných, párově s 0.6.1 | neprovedeno | málo volné RAM (2,2 GB z 16 GB) |
| Sémantické HTTP p50/p95/p99, studené/teplé, výpadky | neprovedeno | málo RAM (model 1,2 GB) |
| Opakované reloady 0.6.2 na 70k | přerušeno systémem | kritický nedostatek RAM; 0.6.1 na 70k a 0.6.2 na 2 000 změřeny |
| Kontrola v prohlížeči (`browser_check`, Edge) | neprovedeno | nespuštěno; widget beze změny, nová tlačítka mají stávající tvar |
| Slepé hodnocení prodejcem | nevyřízeno | chybí prodejce a autorizovaný katalog |

BGE-M3 zůstává ve výchozím stavu vypnutý (`--semantic` je dál opt-in). Negativní výsledky sémantiky
a obě falešná potvrzení jsou ponechány v tabulkách beze změny.

## 8. Doporučení

1. Pravidla 0.6.2 jako výchozí: lepší reakce, otázky a pokrytí, 0 porušení. Před merge opravit
   záměr „mlžení“ (stížnost na vlastní helmu = otázka) a ověřit ho novou sadou.
2. BGE-M3/HNSW **nezapínat** pro zákazníky. Na tomto smyšleném katalogu nic nepřidávají. Znovu
   hodnotit až na autorizovaném katalogu se skutečnými popisy a se štítky od prodejce.
3. Pro velký katalog je HNSW v Typesense technicky použitelný (recall ≈ přesný při ef ≥ 64).
   Plné indexování 70k vyžaduje souhlas vlastníka (CPU čas, RAM) a zůstává otevřené.
4. Doměřit oddíl 7 na stroji s volnou RAM.

## 9. Soubory

Změněné: `discovery_next/{__init__,adaptive,eval_next,language,needs,queryplan,ranking,semantic}.py`,
`DISCOVERY_NEXT.md`, `CHANGELOG.md`, `ROADMAP.md`. Nové: `discovery_next/{eval_062,vector_eval,reload_audit}.py`,
`test_discovery_next_062.py`, tento report. Mimo Git (`data/`): `synthetic-2000-v3.sqlite3`,
`fixture-2000/`, embeddingy v `lab/embeddings-v1.sqlite3`. Výsledky měření jsou v dočasné složce relace.
Stávající testy nebyly upraveny.
