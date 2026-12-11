# SOCIAI catalog engine – production foundation (local alpha)

Separate SQLite FTS5 index; no change to existing MotoVsem demo. Import only authorized data. This first adapter is not yet a production service or a vector/LLM engine. SQLite is chosen for local development; evaluate Typesense with lexical + vector search and PostgreSQL for product/vehicle/variant relations before deployment.

Run from repository (Python 3.10+ with FTS5):
```powershell
python catalog_engine.py samples/catalog_engine_demo.jsonl
python -m unittest -v test_catalog_engine
python -c "import catalog_engine as e; print(e.search('teplá bunda na zimní počasí'))"
```
The sample is entirely synthetic, especially vehicle compatibility. Never use these test parts for recommendations or publish them. The file format is JSONL: vehicles first, then products, then fitment. See the sample. Winter attributes must come from verified supplier information or reviewed catalog enrichment. Store a source for every fitment. Prices are CZK, stock is product-level and may be null. Existing index replaced only after successful full import; stop the app before rebuilding. No real feed importer yet.

Intent rules: warm clothing -> thermal base layers, jackets, winter gloves, etc.; specific jacket -> jackets only; summer products not returned as warm clothing. For named part categories require an exact model/year (and variant in vehicle ID) plus a matching fitment row. For other constraints the purpose suggestions are not guaranteed complete matches. Use a separate authoritative fitment service for all safety-relevant parts before production. FTS text search currently requires all tokens, with no typo tolerance. No cross-tenant API, variant stock, live sync, real product images, embedding search, query privacy policy or production load test yet.

Production next steps: map real XML/API/export, variant pricing and stock, bike IDs/fitment table and sources; enrich season/material/usage from source text with human validation; build versioned hybrid index, query intent planner and independent hard constraint checks, cache, analytics and controlled rollout. Benchmark 170k real or representative records before asserting latency or capacity. Do not send full catalogue or credentials to an LLM.
