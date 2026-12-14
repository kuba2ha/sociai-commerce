# SOCIAI Discovery Next 0.5.1 – lokální experiment

Samostatný balíček `discovery_next/`. Stávající aplikace, API a náhled se nemění.
Jen standardní knihovna Pythonu 3.12, žádný model, cloud ani placená služba.
Zadání: `research/IMPLEMENTATION_0.5.1.md`.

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
python -m discovery_next.knowledge --source fixture --input data/discovery-next/fixture-70k --db data/discovery-next/synthetic-70k.sqlite3
python -m discovery_next.benchmark --db data/discovery-next/synthetic-70k.sqlite3 --out data/discovery-next/benchmark-70k.json
```

Volitelná lokální data, pokud existují (nikam se nekopírují do Gitu):

```powershell
python -m discovery_next.knowledge --source moto-lab --input ../SOCIAI-Moto-Lab
python -m discovery_next.knowledge --source snapshot --input ../SOCIAI-MotoVsem/snapshot
```

Vše vygenerované a importované je v `data/discovery-next/` (ignorováno Gitem).

## Data a provenance

- Jedna databáze = jedna třída dat: `synthetic`, nebo `actual_reference`. Import je nikdy nesmíchá
  a benchmark je vykazuje odděleně.
- Atribut je fakt jen se stavem „známý“ a povoleným zdrojem. `llm_candidate` se ukládá, ale nefiltruje.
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

## Naměřeno 2026-12-14 (Windows 11, Python 3.12.10, seed 20261214, 200 dotazů)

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

- Žádné sémantické hledání, oprava překlepů, synonyma ani skloňování mimo vyjmenované vzory.
- Slovník slotů je ručně psaný a neúplný: viskozita oleje, rozměr pneumatik, hmotnost, rozsah
  „2000–3000“ nebo „za 3000“ zatím nic nepotvrdí.
- Fitment tabulka se ukládá, ale žádný dotaz ji zatím nepotvrzuje (chybí výběr přesné varianty a roku).
- Značka vozidla v dotazu (i u oblečení značky BMW, KTM…) se bere jako kompatibilita a nic nepotvrdí.
- Index je v paměti a po importu se musí znovu načíst. Ověřuje se každý kandidát, takže široké
  dotazy rostou lineárně s katalogem.
- Otevřené: reprezentativní skutečný katalog, nezávislé hodnocení relevance, sémantické
  vyhledávání, UI, PostgreSQL.
