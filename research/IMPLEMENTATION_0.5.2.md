# Discovery Next 0.5.2 — hybrid retrieval lab
Base 8639c6e7e9c532d0701da005f7d57a79071d6c1f. PR #4 is a draft review of 0.5.1; do not merge. CI run 49305373410 verified 322 tests on Windows and Ubuntu, JS and smoke benchmark. 70k measurements are local synthetic results only.

Read AGENTS.md, CLAUDE.md, DISCOVERY_NEXT.md, prior architecture/research and PR #4 review findings. Inspect git status first. Preserve existing app and endpoints. Work in dev/discovery-next-0.5.2. No manual ZIP downloads.

## A — verifier and baseline corrections
- Relevance mode currently orders by price/ID; give lexical candidates a real, documented score, with exact identifiers first and deterministic ties. Index descriptions as well as titles, brand/model. Explicit price sort remains separate.
- Validate known attribute types and conflicting facts conservatively. Unreviewed llm_candidate must never supply confirmed core fields or variant price/stock/size. Add explicit source/known-state checks, preserve unknowns and reject invalid records. Keep actual and synthetic datasets separate.
- Separate garment breathability/mesh fabric from intercom mesh networking. Require exact certification evidence (not substring); distinguish readiness from inclusion when appropriate. Keep unresolved requirements out of confirmed matches.
- Add negative and adversarial *local functional* regressions for these findings, same-variant constraints and exact SKU preservation. Do not solve by enumerating whole customer sentences.

## B — opt-in semantic retrieval experiment
- Reuse existing Typesense/Ollama integrations where appropriate; check installed versions, running services, and model availability first. Do not overwrite any existing index or pull large models without owner approval. Prefer locally available BGE-M3; if absent, report the exact missing prerequisite rather than fabricate live embedding results. Use the existing local hardware, no paid/cloud API.
- Build a separate local candidate-retrieval lab with lexical, dense and hybrid modes. Versioned embedding cache, index and model metadata, bounded candidate sets and deterministic fusion (e.g. RRF). Use descriptions as retrieval evidence, not automatically verified facts. Exact identifiers must not be displaced by semantic results.
- Keep candidate retrieval separate from final eligibility. The existing typed QueryPlan and strict verifier remain authoritative. Natural language with unread constraints may yield diagnostic candidates but must not be called confirmed matches or silently have requirements removed. Separate diagnostic candidates from any confirmed response. No autonomous vehicle fitment guesses.
- First compare on the default small generated catalogue; report lexical/dense/hybrid Recall@K or nDCG only for explicitly labeled developer-authored queries, candidate coverage and final constraint violations separately, timing p50/p95, indexing time, memory method, model/hardware and failures. Do not run full 70k dense indexing until small lab is validated and owner approves resource cost. Use local synthetic data only in model experiments unless actual-data permissions are separately confirmed. Do not feed snapshot records to external LLMs.
- If live model/service unavailable, implement offline mocks/tests and report blocked live benchmark honestly. Do not treat mocks as actual embeddings.

## Acceptance
Run all 322 existing tests plus new tests, existing JS checks and CI-compatible offline smoke tests. Update DISCOVERY_NEXT.md, ROADMAP.md, CHANGELOG.md with actual results and open gates. No final UI, PostgreSQL migration, production deployment, paid tools or raw catalogues/photos in Git. Stop before commit/push/merge, report exact files and results in Czech. Representative real catalogue, independent relevance judgments, UI/browser acceptance and live performance remain open. No superiority claims.
