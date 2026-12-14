# SOCIAI Discovery Next 0.5.2 – lokální experiment

Samostatný balíček `discovery_next/`. Stávající aplikace, API a náhled se nemění.
Základ je jen standardní knihovna Pythonu 3.12. Volitelná laboratoř používá lokální Ollama
(BGE-M3) a lokální Typesense; žádný cloud ani placená služba.
Zadání: `research/IMPLEMENTATION_0.5.1.md`, `research/IMPLEMENTATION_0.5.2.md`.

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

- Ověřené shody: žádné sémantické hledání, oprava překlepů, synonyma ani skloňování mimo
  vyjmenované vzory. Sémantika je jen v diagnostické laboratoři a není napojená na server ani UI.
- Slovník slotů je ručně psaný a neúplný: viskozita oleje, rozměr pneumatik, hmotnost, rozsah
  „2000–3000“ nebo „za 3000“ zatím nic nepotvrdí.
- Fitment tabulka se ukládá, ale žádný dotaz ji zatím nepotvrzuje (chybí výběr přesné varianty a roku).
- Značka vozidla v dotazu (i u oblečení značky BMW, KTM…) se bere jako kompatibilita a nic nepotvrdí.
- Index je v paměti a po importu se musí znovu načíst. Ověřuje se každý kandidát, takže široké
  dotazy rostou lineárně s katalogem.
- Otevřené: reprezentativní skutečný katalog, nezávislé hodnocení relevance, práh pro odmítnutí
  u sémantiky, plné indexování 70k, měření pod souběhem, UI a test v prohlížeči, PostgreSQL.
