# SOCIAI Commerce roadmap

Updated 2026-12-15. Current development line: Discovery Next 0.6.2 on dev/discovery-next-0.6.2 (uncommitted, awaiting CTO review); 0.6.1 on dev/discovery-next-0.6.1 (pushed, not merged); legacy preview 0.4.9 compositional needs awaits browser retest; 0.2 browser acceptance and 0.3 production-scale validation remain open. Preview features do not imply completed milestones.

| Stage | Scope | Exit criteria |
|---|---|---|
| 0.2 | Local prototype and audit | Clean checkout, all baseline tests pass, actual local browser smoke tests, secret handling verified, known issues recorded |
| 0.3 | Hybrid AI search | Compare Typesense lexical and vector search, evaluate Ollama/BGE-M3 Czech relevance and GPU memory, import representative authorized data, benchmark 170k records; retain verified filters |
| 0.4 | AI Product Advisor | Use-case queries, verified attributes, strict fitment and vehicle disambiguation, no unsupported product claims |
| 0.5 | Smart Catalog | Authorized XML/API/CSV feeds, variants, stock and price synchronization, provenance, retry and rollback |
| 0.6 | Universal Widget | Accessible responsive SDK, isolated read-only public API, domain/config controls, platform adapters, fallback |
| 0.7 | Search Analytics | Privacy-aware event pipeline, dashboards, relevance evaluation, conversion measurement |
| 0.9 | MotoVšem pilot | Representative actual catalogue and compatibility sources, load test, security review, owner permission, limited rollout and rollback |
| 1.0 | Commercial SaaS | Tenant isolation, authentication, quotas, billing, monitoring, backups and recovery, documented deployment |

Tool sequence: Git/Python first, GitHub CLI if useful; Codex for local coding and testing after baseline. Evaluate Docker and Typesense at 0.3; BGE-M3 via Ollama after checking local GPU capacity. PostgreSQL for structured multi-tenant data/fitment when architecture requires it; Playwright for browser testing (already used optionally for local visual demo). No new paid tools until a concrete blocker; API usage optional and separately billed. Benchmark before selecting paid hosting. Claude Code optional independent review. No production latency or capacity claims without measurement.

0.6.2 (branch dev/discovery-next-0.6.2, uncommitted): relevance-first evaluation on fresh frozen TEST062; rules-only stays default (77/96 vs 0.6.1 75/96, BGE-M3 opt-in 75/96); gender OR asks; Typesense HNSW matches exact cosine on ≤2,000 synthetic products but adds no end-to-end gain there; bounded BM25 cache; typo-index reload leak fixed. Open: anti-fog complaint intent, 70k load smoke and semantic HTTP latency (not run, low memory), seller judgments, authorized catalogue, 70k vectors (owner approval). See research/REPORT_0.6.2.md.

0.6.1 (branch dev/discovery-next-0.6.1, pushed for independent CTO review, not merged): performance engine with byte-identical answers to the 0.6.0 full scan; 70k products, 10 concurrent, cache off, 1 process on the test laptop (AC): p95 223/211 ms (0.6.0: 1,052/1,067 ms); exact gender policy; tenant generation coherence. Open: 50+ concurrent on one process, server hardware, representative authorized catalogue, seller judgments. See research/REPORT_0.6.1.md.

0.6.0 (dev/discovery-next-0.6.0, commit 014c9fa, draft PR #8, not merged; its concurrency gap is addressed by 0.6.1): Czech/Slovak intents, exact catalogue fitment, schema 3 incremental import with Heureka and MotoVšem adapters, versioned loopback API with tenants and limits, premium widget, frozen holdout and blind seller sheet. Measured gap: p95 < 500 ms is not met at 70k products under concurrency on the test laptop (see research/REPORT_0.6.0.md). Open: authorized catalogue with price/stock/URL/photos and real fitment, seller judgments, server hardware, 70k dense vectors (owner approval), production proxy/TLS/key management.

0.5.4 local search widget (awaiting CTO review): opt-in `/next/demo` on the real adaptive API, constraint-preserving follow-ups, Edge/Playwright checks at 1440, 390 and 320 px on 600 synthetic products. Still open: owner acceptance on real devices, screen reader and other browsers, seller-written judgments, authorized catalogue with real photos, links and attributes, GPU, 70k indexing, concurrency, public read-only API and production gates.

0.5.3 adaptive routing (awaiting CTO review): opt-in local API connects rules, typo repair, need slots and BGE-M3 to verified responses. Developer holdout: 34/44 correct, 0 false confirmations, 0 constraint violations, but weak out-of-domain calibration (5/8 rejected, 2 in-domain rejected) and only 3/6 useful type suggestions. Open gates: seller relevance judgments on an authorized catalogue with real descriptions, recalibration there, decision on the similarity gate for need queries, GPU and cold-load timing, scale/ANN, concurrency, UI acceptance.

0.5.2 hybrid retrieval lab (awaiting CTO review): on 600 synthetic products BGE-M3 dense found far more need-style and typo queries than BM25 (nDCG@10 0.77 vs 0.52, developer labels); hybrid fusion added nothing measurable, dense never abstains and cannot negate. Confirmed matches had 0 constraint violations because eligibility stays with the verifier. Open gates: representative authorized catalogue, independent relevance judgments, abstention threshold, reranking, owner approval for 70k dense indexing (estimated 3.5–4 h CPU, not measured), concurrency, UI/browser acceptance. No superiority claims.

Immediate next step: git status, git --version, gh --version, python --version, python -m unittest discover -v. Do not install dependencies or migrate databases until baseline is recorded.

0.3.1 quality gate: reproduce owner Windows audit on smart routing, then test independent partial-name/typo/advice queries and measure real browser latency before scaling the catalogue. Prioritize relevance and predictable first results over adding features. No paid services until measured bottleneck warrants them.

0.3.2 next gate: compare current local rules and raw Typesense lexical search at 555 and 10,000 products, including four concurrent workers on the larger index. Keep all existing quality checks and browser acceptance open; advance only after measuring. Full hybrid indexing, representative authorized product data, API/browser timings and 170k-scale validation remain required.

0.3.3: synthetic 170k in-process lexical performance gate passed (80/81, p95 8.8 ms, 793 req/s at four workers). Opt-in prepared local search integration and HTTP parity tests; next owner browser acceptance, hybrid and advisor evaluation. Production-scale representative catalogue, sustained HTTP load, vector capacity, real data and UI validation remain open.

0.4.0 first language gate: owner-reported compact 52 cm circumference, Czech slang/typos and shopping phrasing. Recognize dimensions locally, preserve product/price constraints, abstain on ambiguous measurements and never invent fit. Validate on independent customer questions and ingest verified model-specific manufacturer size charts. 0.3 representative hybrid, sustained HTTP and browser validation remain open.

0.4.1: cover gear, protection, helmet accessories, electronics, luggage/accessories, maintenance, parts, vehicles and service. Separate language recognition from product evidence and catalogue gaps. Run generated lexicon + authored assistant audit, gather independent seller-labeled queries and permissioned anonymized search statistics, prioritize verified attribute/size/fitment imports and structured intent. No automatic guesses for missing compatibility.

0.4.2: expanded domain taxonomy, typed diagnostic signals, guarded missing-topic recognition and regression checks. Next audit 143 actual assistant probes, independent seller-judged queries and authorized catalogue evidence; enforce all hard constraints before recommending, add confidence-aware clarification and measure zero-result rate separately. No production readiness until representative data and pilot acceptance.

0.4.3: fix wrong crash-protection substitution, add bounded evidence recovery for selected natural-language queries, report actual offline outcomes in CI. Next gate: representative authorized catalog and independent seller-reviewed queries; do not treat empty data-gap responses as successful product retrieval. No production rollout.

0.4.5: stop increasing vocabulary metrics as primary goal. Compare unconstrained semantic candidate recall with existing lexical results, then bounded model ranking, enforce hard constraints before recommendation and require actual catalog evidence. No customer-facing deployment of the experimental diagnostic. Obtain representative authorized catalogue and independent seller judgments before pilot.

0.4.7: integrate compact AI category proposals as explicit new-search choices in the Discovery widget. Preserve exact and evidence-based paths. Require real local browser acceptance, live-model tests, attribute validation and real catalogue before automatic semantic product recommendation. Notebook CPU development continues; desktop GPU benchmark deferred.

0.4.8: owner acceptance failed; correct data-gap messaging and narrowly recover evidence-backed original needs, clarify unavailable wireless/noise data. Do not claim general relevance from these regression cases. Next require local browser retest and representative authorized product export, with real product attributes and independent query set.

0.4.9: replace sentence-by-sentence recovery for body-part cold/wet needs with compositional slots; highway noise and modular helmet under 3000 CZK remain partial because noise data and an in-budget item are missing from the sample. Review fixes separate waterproof from water resistant and keep unprovable requirements visible; structured waterproof, material and certification attributes belong in the authorized export. Next: owner browser retest with own wording, then a representative authorized product export with warmth, waterproof and noise attributes and an independently written query set.
