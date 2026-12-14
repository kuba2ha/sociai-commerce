# SOCIAI Discovery Next 0.5 — cílová architektura

Datum: 2026-12-14. Návrh k revizi CTO. Žádná změna aplikace v tomto kroku.

## 1. Výchozí stav (z repozitáře, HEAD f04c0a0)

- Python stdlib, `http.server` v `app.py`, SQLite (`catalog.sqlite3`, `catalog_index.sqlite3`), bez pip závislostí. 290/290 testů OK.
- Cesta dotazu: `discovery_assistant.assist` → `discovery.search` (pravidla) → `moto_recovery.recover` (šablony, `need_parser`) → `smart_search` / hybrid / `unified_preview` (volitelný lokální Qwen2.5:7b přes Ollama) – s `requirement_guard` před AI.
- Laboratoře: Typesense 30.2 (docker compose), BGE-M3 dense index, `prepared` in-process index (170k syntetických: p95 8.8 ms, 793 req/s / 4 workery), `catalog_engine.py` (SQLite FTS5 + ověřený fitment).
- **Strukturální problém:** jazykové moduly (`need_parser`, `query_language`, `moto_domain`, `requirement_guard`, `moto_recovery`, `smart_search`, `local_advisor`) importují `discovery` – modul s presentačním katalogem („Never use as real inventory“). Porozumění jazyku je tak svázané s demo daty a nejde přenést na jiného tenanta ani na reálný katalog bez přepisu.
- Měřený problém kvality: LLM druhý průchod 3,6 s medián / 18,5 s p95 (owner audit 0.3.1); advice first pass 1/15 na nezávislejší sadě; přidávání vět a aliasů neškáluje (ROADMAP 0.4.5: „stop increasing vocabulary metrics“).

## 2. Zachovat / nahradit / přepracovat

| Prvek | Rozhodnutí | Důvod |
|---|---|---|
| Princip „neověřené = neznámé“, abstence, `requirement_guard` | **Zachovat** a povýšit na samostatnou vrstvu *Constraint Verifier* | Naše hlavní odlišnost od trhu |
| `hybrid_policy.water_kind`, certifikační a cenové kontroly | **Zachovat**, přesunout do knihovny pravidel atributů (data-driven) | Ověřená doménová logika |
| `need_parser` kompoziční sloty, `moto_domain` taxonomie, `discovery_spell`, číselné kotvy | **Zachovat jako QU v1**, ale oddělit od `discovery` – vstup slovníky/fasety tenanta, výstup QueryPlan | Rychlé, deterministické, testované |
| Prepared in-process index | **Zachovat** jako lokální/testovací backend a fallback | Prokázaná rychlost |
| Regresní a auditní sady (80, 143 dotazů) | **Zachovat** jako regresi, ne jako důkaz kvality (už nejsou holdout) | Poctivost metrik |
| Ruční věty v `moto_recovery` šablonách | **Nahradit** generickou cestou QueryPlan → retrieval → verifier | Nepřenositelné, rostoucí dluh |
| Qwen2.5-7B jako druhý průchod nad kandidáty | **Nahradit**: malý model jen na *strukturovaný parse zbytku* (≤ 1,5 s) + cross-encoder reranker | Latence a nepřesnost naměřeny |
| `http.server` monolit s admin+public | **Přepracovat**: oddělené veřejné read-only Search API a Admin API (ROADMAP 0.6) | Bezpečnost, škálování |
| SQLite jako zdroj pravdy katalogu | **Nahradit** PostgreSQL (katalog, varianty, atributy s provenance, fitment, tenanti) | Multi-tenant, relace, migrace |
| Lexikální engine | **Typesense 30.x** jako produkční retrieval (už v compose); prepared index jako fallback | Fasety, typo, hybrid, scoped klíče, HA |
| `web/sdk/discovery.js` UI | **Přepracovat** na komponentu: focus panel, chipy QueryPlanu se stavem ověření, fasety, mobilní sheet, a11y | Viz PRODUCT_REQUIREMENTS |
| Stdlib-only politika | **Revidovat** pro služby (ne pro widget): povolit malé, licenčně čisté závislosti (psycopg, httpx, onnxruntime, typesense klient) | Bez nich nelze produkční hybrid |

## 3. Cílová architektura (logicky)

```
 Feedy / API e-shopu ──► [1 Ingest & Normalize] ──► PostgreSQL (zdroj pravdy)
                                   │                    │  products, variants, attributes(+provenance),
                                   ▼                    │  fitment(+source), stock(tri-state), tenants
                         [2 Enrichment (offline)] ──► review fronta (člověk) ──┘
                                   │
                                   ▼
                         [3 Index Builder] ──► Typesense kolekce per tenant
                                                (lexikální pole, fasety, embedding pole)

 Prohlížeč (widget) ──► [Public Search API]  (read-only, tenant key, rate limit, cache)
                              │
                              ▼
                 [4 Query Understanding]  normalizace → QU v1 sloty → (volitelně) LLM parse zbytku
                              │  QueryPlan (typovaný JSON)
                              ▼
                 [5 Retrieval]  hybrid: BM25/typo + dense, RRF, tvrdé filtry jen z ověřených atributů
                              │  ~200 kandidátů
                              ▼
                 [6 Ranking]  cross-encoder top 50 + obchodní signály (+ LTR později)
                              ▼
                 [7 Constraint Verifier]  každý požadavek: ✓ / ? / ✗ s odkazem na pole
                              ▼
                 [8 Response Composer]  karty, chipy, fasety, doptání, (volitelně) LLM vysvětlení z polí
                              ▼
                 [9 Events] ──► analytika, eval, A/B

 Admin API (oddělené): synonyma, pravidla, guided-selling stromy, review atributů, přehledy.
```

### 3.1 Datový model (podstata)
- `attribute(product_id, variant_id?, key, value, unit, source_type{feed|manufacturer|reviewed_enrichment|llm_candidate}, source_ref, evidence_span, verified_by, verified_at)` – **filtrovat lze jen podle `feed|manufacturer|reviewed_enrichment`**.
- `fitment(part_id, vehicle_id(make, model, variant, year_from, year_to, market), position, source, source_version)` – bez řádku = „neznámá kompatibilita“.
- `stock(variant_id, location, qty|null, updated_at)` – null je neznámý stav, ne nula.
- Tenant izolace: `tenant_id` všude, Typesense kolekce per tenant, scoped search key.

### 3.2 Query Understanding – vrstvy a rozpočet
1. Normalizace (diakritika, čísla, jednotky, měna) – < 1 ms.
2. QU v1 (dnešní sloty, oddělené od demo katalogu, slovník generovaný z faset tenanta + doménové balíčky „moto“) – < 5 ms.
3. Pokud zůstanou nepřečtené tokeny, které mohou zúžit výběr: (a) doptání chipem, nebo (b) LLM parse **jen do schématu** (enum hodnoty z faset tenanta, JSON schema / grammar-constrained decoding) – rozpočet 1,5 s, jinak přeskočit. Vzor: Typesense NL Search (`parsed_nl_query`), ale s naším `requirement_guard` a bez odesílání katalogu.
4. Validátor plánu: každé pole plánu musí mít kotvu v dotazu (span) – brání halucinovaným filtrům.

### 3.3 Retrieval a ranking
- Typesense hybrid: `q` + `vector_query` s `alpha` laděnou na naší sadě (default 0.3 vektor je výchozí bod). Embeddingy generujeme **sami** (stejný model pro index i dotaz) – kandidáti v DATA_SOURCES.md: `BAAI/bge-m3` (už vyzkoušen), `Qwen3-Embedding-0.6B`, `multilingual-e5-small/base`.
- Reranker: `bge-reranker-v2-m3` nebo `Qwen3-Reranker-0.6B` přes ONNX Runtime na CPU, top 30–50, rozpočet 150 ms; vypínatelný.
- Obchodní signály (sklad, marže, novinka, pin/boost) jako oddělená, auditovatelná vrstva po relevanci.
- LTR (LightGBM LambdaMART) až s analytikou z pilotu.

### 3.4 Constraint Verifier (jádro odlišnosti)
- Vstup: QueryPlan + kandidát. Výstup per požadavek: `satisfied | unknown | violated` + odkaz na atribut/zdroj.
- `violated` kandidát se nikdy nezobrazí jako shoda; může být jen v sekci „Nejbližší alternativy (nesplňují: …)“.
- `unknown` se zobrazí s otazníkem; pořadí: všechny ✓ > s ? > alternativy.
- Fitment, nepromokavost, certifikace, cena, velikost skladem = tvrdé typy. Metrika CFR (BENCHMARK_PLAN).

### 3.5 Latence (end-to-end rozpočet, bez LLM)
| Krok | p95 cíl |
|---|---|
| síť + API gateway | 40 ms |
| QU v1 | 5 ms |
| embedding dotazu (CPU, malý model, cache) | 25 ms |
| Typesense hybrid + fasety | 30 ms |
| rerank top 30 (volitelný) | 150 ms |
| verifier + compose | 10 ms |
| **Celkem** | **≤ 300 ms** (bez reranku ≤ 120 ms) |
Progresivní UI: lexikální výsledek ihned, reranked/AI vrstva doplní bez přeskakování layoutu.

### 3.6 LLM politika
- Výchozí: lokální malý model (Qwen3 malé varianty / Qwen2.5 Apache-2.0 velikosti – ověřit licenci konkrétní velikosti) přes Ollama/llama.cpp, jen pro parse a krátká vysvětlení z polí.
- Cloud LLM volitelně per tenant, s minimem dat (dotaz + max. 24 kandidátů s vybranými poli), nikdy celý katalog ani klíče (AGENTS.md).
- Každá LLM odpověď validována schématem; při chybě deterministický fallback.

### 3.7 Pozorovatelnost a hodnocení
- Strukturované logy bez osobních údajů, trace ID přes všechny vrstvy, latence po krocích.
- Offline eval harness (BENCHMARK_PLAN) v CI na zmraženém snapshotu; online A/B na pilotu.

## 4. Fáze 0.5.x (návrh, každá s měřitelnou bránou)

| Krok | Obsah | Brána |
|---|---|---|
| 0.5.0 | Eval harness + nezávislá sada dotazů + metriky (bez změny vyhledávání) | Baseline čísla současného systému |
| 0.5.1 | Oddělit QU v1 od `discovery` (QueryPlan schéma), beze změny chování | Všechny dosavadní testy + parity |
| 0.5.2 | PostgreSQL model + ingest reprezentativního autorizovaného exportu | Počty, provenance, rollback |
| 0.5.3 | Typesense hybrid + embedding model výběr na naší sadě | nDCG/Recall vs baseline, latence |
| 0.5.4 | Constraint Verifier + chipy ve widgetu | CFR, uživatelský test |
| 0.5.5 | Reranker + volitelný LLM parse | Zisk vs latence, rozhodnutí go/no-go |
| 0.5.6 | Analytika událostí + admin přehledy | Data z interního testu |

Každý krok na vlastní větvi, review CTO před merge, žádný push bez schválení (CLAUDE.md).

## 5. Rizika

- Reprezentativní autorizovaná data (atributy, fitment) jsou kritická cesta – bez nich žádná architektura nepřekoná konkurenci.
- Licence modelů a dat (viz DATA_SOURCES.md) – některé populární modely jsou nekomerční.
- Typesense je GPL-3.0 (ověřit aktuální licenci): provoz jako služba je obvykle v pořádku, úpravy zdrojáku a distribuce vyžadují právní kontrolu.
- Přechod na závislosti mění instalační příběh pro Windows; zachovat jednoduchý lokální režim.
