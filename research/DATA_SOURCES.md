# SOCIAI Discovery Next 0.5 — zdroje dat, modely a enginy

Datum: 2026-12-14. Licence uvedené jako „ověřeno“ byly potvrzeny ve zdroji při tomto výzkumu; „ověřit“ znamená, že před použitím je nutné přečíst LICENSE/model card. Nejde o právní stanovisko.

## 1. Data produktu (kritická cesta)

| Zdroj | Co přináší | Stav / podmínka |
|---|---|---|
| Autorizovaný export MotoVšem (BSADMIN XLSX/XML, 170k+) | názvy, varianty, ceny, sklad po variantách, kategorie, parametry | Nutný reprezentativní export se souhlasem vlastníka; necommitovat (AGENTS.md) |
| Strukturované atributy výrobců | membrána/nepromokavost, materiál, certifikace (ECE 22.06, EN 17092 třída, EN 13594, EN 1621-1/-2, EN 13634), velikostní tabulky po modelu | Od dodavatelů/výrobců se svolením; ukládat zdroj a verzi |
| Fitment dodavatelů (díly × vozidlo × rok × varianta) | kompatibilita | Jen autoritativní zdroj s provenance; bez dat = neznámé |
| TecDoc / komerční vozidlové databáze | fitment, OE čísla | Placené licence – mimo „no paid services“; jen evidovat jako možnost |
| ACES/PIES (standard používaný v USA, Algolia jej podporuje) | vzor datového modelu fitmentu | Inspirace schématu, ne zdroj dat pro CZ |
| Poradna/obsah obchodu | odpovědi na „jak vybrat“ | Vlastní obsah tenanta se svolením |
| Anonymizované vyhledávací logy MotoVšemu | reálné dotazy, nulové výsledky, reformulace | Se svolením, bez osobních údajů; základ nezávislé sady |
| Hodnocení dotazů prodejci (seller judgments) | relevance a správnost | Vlastní anotace, viz BENCHMARK_PLAN |

Obohacení textu (LLM extrakce atributů z popisů) je povolené **jen jako kandidát** s evidenčním úsekem textu; filtrem se stává až po schválení člověkem (PRODUCT_REQUIREMENTS AD-3).

## 2. Veřejné datové sady pro vývoj a srovnání (ne pro produkční doporučení)

| Datová sada | Obsah | Licence | Použití |
|---|---|---|---|
| Amazon Shopping Queries (ESCI), https://github.com/amazon-science/esci-data | ~130k dotazů, ~2,6M hodnocení E/S/C/I (EN, ES, JA) | Apache-2.0 dle forku repozitáře – **ověřit** v oficiálním LICENSE | metodika hodnocení, trénink/kalibrace rerankeru na EN |
| Shopping Queries Image Dataset (SQID), https://arxiv.org/abs/2405.15190 | ESCI + obrázky | **ověřit** | multimodální experimenty později |
| Wayfair WANDS, https://github.com/wayfair/WANDS | 480 dotazů, 42k produktů, 233k hodnocení | uvedeno v repozitáři – **ověřit** (pravděpodobně MIT) | vzor anotačního schématu |
| DaReCzech (Seznam) | český relevance dataset dotaz–dokument | obvykle nekomerční/výzkumná – **ověřit** | jen interní srovnání embeddingů v CZ, pokud licence dovolí |
| MTEB / MMTEB, https://github.com/embeddings-benchmark/mteb | benchmark embeddingů | Apache-2.0 (kód) | orientační výběr modelů; CZ úloh málo |
| SkMTEB (ACL 2026) | slovenský benchmark 31 sad | **ověřit** | SK podpora, blízký jazyk |

Žádná veřejná sada nenahrazuje česká moto data – rozhodující bude vlastní sada (BENCHMARK_PLAN).

## 3. Modely (komerční použitelnost)

### 3.1 Embeddingy
| Model | Velikost | Licence | Poznámka |
|---|---|---|---|
| BAAI/bge-m3 | 568M | MIT (ověřit) | už v našem labu; dense+sparse+multi-vector; 8k kontext |
| Qwen3-Embedding-0.6B / 4B / 8B | 0.6–8B | **Apache-2.0 – ověřeno** (blog Qwen, tech. report arXiv 2506.05176) | 8B #1 MMTEB 70.58 (6/2025); pro CPU jen 0.6B |
| intfloat/multilingual-e5-small / base / large | 118M–560M | MIT (ověřit) | rychlá CPU varianta; Typesense má vestavěný `ts/e5-small` (EN) |
| Seznam RetroMAE-Small, Dist-MPNet (https://github.com/seznam/czech-semantic-embedding-models) | small | **ověřit** | česky trénované, ~8× menší než base; DaReCzech P@10 ~42 |
| EmbeddingGemma-300M | 308M | Gemma Terms of Use – **ověřit omezení** | malá, multilingvní |
| jina-embeddings-v3 | 570M | **CC BY-NC 4.0 – ověřeno, NEKOMERČNÍ** | vyřadit (jen s placenou licencí Jina) |

### 3.2 Rerankery
| Model | Licence | Poznámka |
|---|---|---|
| BAAI/bge-reranker-v2-m3 | Apache-2.0 (ověřit) | multilingvní, ~568M, ONNX na CPU |
| Qwen3-Reranker-0.6B | **Apache-2.0 – ověřeno** | MMTEB-R 4B 72.74 / 8B 72.94 (dle Qwen blogu); 0.6B pro CPU |
| jina-reranker-v2-multilingual | CC BY-NC – vyřadit | — |

### 3.3 Malé LLM pro parse/vysvětlení
| Model | Licence | Poznámka |
|---|---|---|
| Qwen2.5-7B-Instruct (dnes používán) | Apache-2.0 (ověřit; některé velikosti Qwen2.5 mají jinou licenci, např. 3B) | naměřeno pomalé na CPU |
| Qwen3 malé varianty (0.6B–4B) | Apache-2.0 (ověřit per model) | kandidát na JSON parse ≤ 1,5 s |
| Mistral Small rodina | Apache-2.0 u vybraných verzí (ověřit) | alternativa |
| Llama 3.x | Llama Community License (omezení) | méně vhodné pro SaaS |

Doporučený postup: model vybrat **na naší sadě** (BENCHMARK_PLAN §4), ne podle leaderboardu.

## 4. Vyhledávací enginy a infrastruktura

| Komponenta | Licence | Role |
|---|---|---|
| Typesense 30.x | GPL-3.0 (ověřit) | primární retrieval (už v `compose.search-lab.yml`) |
| OpenSearch | Apache-2.0 | alternativa pro velmi velké tenanty, těžší provoz |
| Vespa | Apache-2.0 | alternativa s nativním rankingem/LTR, vyšší složitost |
| Meilisearch | MIT (community), část funkcí enterprise licencí – ověřit | alternativa jednoduchého enginu |
| Elasticsearch | AGPL / SSPL / Elastic License – ověřit pro SaaS | spíše ne |
| Qdrant | Apache-2.0 | samostatný vektorový index, pokud by Typesense nestačil |
| PostgreSQL + pgvector | PostgreSQL License | zdroj pravdy, fitment, menší vektorové úlohy |
| ONNX Runtime | MIT | inference embeddingů/rerankerů na CPU |
| llama.cpp / Ollama | MIT | lokální LLM |
| sentence-transformers | Apache-2.0 | export/ladění modelů |
| Lucene CzechStemmer (koncept) | Apache-2.0 | lehký český stemming jako inspirace |
| MorphoDiTa / UDPipe (ÚFAL) | kód MPL, **modely CC BY-NC-SA** – ověřit | lemmatizace výborná, ale modely nekomerční bez licence |
| Playwright | Apache-2.0 | UI testy a měření latence widgetu |
| Locust | MIT | zátěžové testy API |

## 5. Pravidla správy dat

1. Žádná reálná data, klíče, DB, logy ani screenshoty s daty zákazníků v gitu (`research/screenshots/` je ignorováno).
2. Každý atribut a fitment má zdroj, verzi a čas; změna zdroje = nový import s možností rollbacku.
3. Do cloudového LLM jen dotaz a minimum polí kandidátů; ve výchozím stavu žádný cloud.
4. Data konkurence: pouze veřejné stránky a oficiální dema; žádné scrapování katalogů, žádné dotazování produkčních vyhledávačů třetích stran.
