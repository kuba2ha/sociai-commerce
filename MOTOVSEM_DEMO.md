# MotoVšem local pilot (11 December 2026)

Open http://127.0.0.1:8765/motovsem-demo after restarting the local server.
Independent seven-row sample in samples/motovsem.csv, sourced from public product pages (each row includes its original URL). Prices are historical snapshots from indexed public pages of varying ages, not live price verification. SKU values are internal demo identifiers derived from product URLs, not manufacturer codes. Stock is unknown; no invented quantity. Sizes are listed options where found, not confirmed stock. Descriptions are abbreviated factual summaries.

Two public product-image links are included, but availability could not be verified. External photos are disabled by default; enable them explicitly in the demo. Other products use clearly labeled generic silhouettes. The homepage is a locally authored approximation of public category/header structure, not an exact reproduction. No real cart, login or purchase functionality. Do not publish without permission.

Tests: python -m unittest -v test_motovsem_demo. Sample is read-only and bypasses the main database and logging. Search uses the existing rules, with optional Ollama reranking; no vector search yet. All seven sample helmets have ECE 22.06 according to source listings. No result can be confirmed as in stock. No automated scraping or changes to the real website.
