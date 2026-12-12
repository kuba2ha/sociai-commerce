# Changelog

## Discovery presentation preview (branch preview/discovery)
- Measured synthetic 170k: 80/81, serial first p95 55.8 ms, four workers p95 210.9 ms/69 req/s (gate not met), eight workers p95 463.6 ms. Preserve numeric anchors in contextual fallback and use pre-sorted category price lists for exact count/top-24 simple relevance queries. Add memory reporting and regression tests; rerun pending.
- Measured inverted 50k: 80/81, first p95 10.0 ms, four/eight workers p95 63.4/67.7 ms, four-worker throughput 306.2 req/s, zero first/repeat differences and sampled parity 14/14. CI 208/208 both OS. Advance to 170k synthetic prepared-only benchmark; no engine changes.
- Measured prepared 50k: 80/81, first p95 191.8 ms, repeat 192.1 ms, sampled parity 14/14; four/eight workers p95 948.5/1573.2 ms. Add prepared title/description/numeric inverted postings and indexed model suggestions; keep final scoring and fallback. Rerun 50k before 170k; memory and live latency pending.
- Measured prepared 10k: 74/75 checks, zero full-response differences, p95 46.3 ms serial, 214.1 ms at four workers, 111 req/s. Add separate 50k prepared-only diagnostic (optional 170k), first/repeated passes and four/eight workers, extra budget/code checks and sampled parity; no storefront changes.
- Measured 10k lexical audit: current rules 74/75, p95 1365.8 ms; raw Typesense 58/75, p95 62.6 ms, two unknown-code checks failed. Add explicit prepared catalogue snapshot with precomputed vocabulary and candidate indexes, preserve shared validation/scoring; audit full response parity and concurrent timings. Storefront not switched; actual 10k parity/performance pending.
- Add isolated lexical scale audit at 555 and 10,000 records, original name/constraint regression queries and generated model lookups, raw Typesense serial/four-worker timings and temporary collection cleanup. No storefront changes or vectors; live scale results and earlier clarification browser acceptance remain pending.
- Guarded semantic owner audit: 185 tests passed, new cases 7/15 advice checks, 14/15 other abstentions, one wrong accepted, p95 165.5 ms. Do not enable automatic semantic recommendations. Add opt-in semantic clarification with cached local prototypes, clickable generic search choices, unchanged existing matches and explicit no-transfer notice; live browser verification pending.
- Owner rerun: 180 tests; 59/60 name hit@5, 5/5 checks, first-pass advice 1/15, p95 46.4 ms. BGE-M3 intent 14/15 advice and 4/10 other, p95 156.3 ms. Add isolated guarded semantic diagnostic with provisional thresholds and 30 new cases; no storefront changes. Guarded quality and latency pending.
- Fresh owner audit: name hit@5 52/60, first-pass advice 1/15, checks 5/5, p95 49.1 ms. Protect exact short brands and add constrained contextual fuzzy recovery for empty title results; preserve original constraints and numeric tokens. Add isolated BGE-M3 intent diagnostic; no storefront semantic classifier integration or index change. New benchmark pending.
- Fix diagnostic generator after owner Windows run: 172/174 tests passed; two generator errors (Apex MT300 prefix). Permit three-letter prefixes of four-letter words. Audit did not reach search measurement; no ranking, catalogue or index changes.
- Measured smart Windows audit: 170 tests passed; all 19 repeated cases pass, median 21.9 ms and p95 60.2 ms, no LLM calls. Add frozen 80-query fresh relevance audit with deterministic name mutations and separately authored advice; no ranking changes. Fresh score and real browser latency pending.
- Windows audit: all modes 12/12 target names; rules/hybrid/LLM advice 0/5, 0/5, 3/5; settled median 20.6/37.5/3682.6 ms. Introduce smart routing: bypass inference for strong lexical results; conservative evidence-based fast advice, no winter results for overheating; optional LLM only for unresolved requests. Add smart audit mode and regression tests; actual new Windows timing pending. No index change.
- Add read-only performance audit for 19 fixed queries, three actual handler modes, per-service latency and failures, target top-five hits and evidence checks. Owner reports slow/inaccurate preview. No functional changes; local results pending.
- Add opt-in Ollama Qwen2.5:7b second-pass structured intent interpretation and eligible product-name ranking / explicit suggestions, curated use-case advice. Immediate baseline results, idle/submit enrichment and stale response guards. No change to catalogue or index, no cloud or real checkout. Live model quality/latency pending.

- Expand corpus to 555 public/synthetic SKU records and showcase 50 per each of ten categories, progressive product cards. Restore original search objective: incomplete names, misspelled prefixes, exact numeric aliases, explicit model completion choices. No live cart or authoritative fitment changes. Rebuild index and test UI locally.
- Expand sample corpus from 289 to 390 (5 public MotoVsem summer base layers and 96 fictional SOCIAI LAB records). Fix conversational residual query words and prioritize public evidence candidates. Product-first storefront layout, larger two-column compact results, labelled illustration fallback. Rebuild local preview index; real photo delivery and browser visual check pending.
- Second measured benchmark: guarded legacy 86.7%, evidence coverage/precision 100/100%, 0 mismatches, median 161.9 ms on 12 development queries. Add opt-in persistent public/synthetic index and constrained hybrid storefront adapter; preserve private, exact-model, bike and measurement paths. Local integration and independent holdout pending.
- First real Windows hybrid lab benchmark: 289 records, 51.04 s indexing; rule/lexical/raw hybrid legacy attribute scores 68.3/46.7/68.3%, median 33.6/52.0/222.8 ms. Add guarded lab retrieval and corrected evidence coverage/precision metrics; no storefront integration or production quality claim. Live guarded benchmark pending.
- Record manual feedback: 10 OK / 3 partial / 2 failed of 15 rated scenarios. Add isolated Typesense 30.2 + Ollama BGE-M3 evaluation lab and tests. No storefront integration yet; raw retrieval candidates are not verified recommendations. Disable simulated cart by default; link to actual product detail. Clear unsupported motorcycle context. New CI pending.
- Context-only bike controls and cart visibility; import 11 sourced supplier samples via normalized CSV, one separately labelled public supplier accessory reference. No native feed connection or actual orders. Previous c5da9557 passed 95/95 tests on Windows and Linux; this revision requires CI and browser validation.

- Minimal contextual assistant: original search input, vehicle/year questions, explicit synthetic fitment fixtures, demo-only size tables, in-memory simulated cart, no live orders or cloud calls. Preserve existing search API and photos. Previous f49bdc80 Windows/Linux CI passed; new tests authored.
- Respond to owner usability feedback: compact anchored panel, progressive results, collapsed filters, conservative typo correction before intent recognition, cached lexical fields, exact model numbers, local guidance and visible correction. Previous CI 57e360c5 succeeded; new tests pending. No production latency claims.
- Add researched photo references for all 17 public records, labelled category examples for synthetic/imported records, source links, larger images, comparison thumbnails and real-product filter. Images load in browser; remote delivery and reuse rights remain unverified. Previous CI run at b15e8153 succeeded; new tests pending.
- Owner reported Windows baseline test suite OK after SQLite cleanup; browser logs confirm local HTTP 200, not live OpenAI success.
- Add isolated Discovery overlay and demo catalogue with local XLSX import; synthetic products labelled, private data excluded from cloud payload. No production fitment or vector index.
- New tests authored; execution on Windows pending.

## Unreleased — v0.2 audit
- Fix read-only SQLite connection lifetime: explicitly close after searches, including early returns. Windows test log at 42184e3: 39/48 passed, 9 cleanup errors (WinError 32); Windows rerun required.
- Establish repository-level agent instructions, milestone roadmap and recorded verification gates.
- No application behavior changes in this documentation commit.

## Existing preview history (not release-certified)
- 3d234806: local SQLite FTS5 catalogue, seasonal query rules and synthetic fitment fixtures; baseline tests not yet verified.
- 7b06bc51: shorthand budget parsing, visible AI mode and local homepage screenshot mode; full regression/browser tests not verified.
- ac6b8ad1: preserve recognized hard filters on cloud fallback.
- 6508e887: optional OpenAI semantic selection for small isolated MotoVšem sample; live API not verified.
- 0f7fc281: isolated MotoVšem demo sample.
- e8d32d07: same-origin storefront SDK and local shop demo.
- 702a27de: local prototype files and update launcher.

Known gaps: no proven hybrid/vector engine, real 170k-item load test, complete authoritative fitment data, automated feed sync, production tenant isolation or verified production SDK. Local screenshot is not an interactive HTML clone. Do not treat synthetic fixtures as real compatibility. Record test evidence before release.
