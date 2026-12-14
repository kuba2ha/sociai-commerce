# Discovery Next 0.5.1 — CTO implementation handoff

Owner decision 2026-12-14: GitHub-first workflow. No manual ZIP transfers required for development. Keep generated datasets, private exports, actual product images and snapshots outside Git. Existing optional local files may be imported if present; they are not required. No further bulk collection. Synthetic and actual-reference datasets must remain separate.

## Scope
Read AGENTS.md, CLAUDE.md, ROADMAP.md, CHANGELOG.md, README.md, SEARCH_SDK.md, CATALOG_ENGINE.md, DISCOVERY.md and the five research documents. Preserve current APIs and preview. Work on this branch, based on e8c1115; baseline f04c0a0 had 290 passing tests. Inspect git status first.

1. Add a deterministic stdlib synthetic fixture generator (small default, optional >=70,000 products, variants, Czech descriptions, categories, price boundaries, mixed material, unknown stock and provenance). Generated outputs stay in an ignored directory. Do not copy real brand/model identities or assert real certifications/fitment for synthetic items.
2. Build independent product/variant knowledge schema and local import, preserving provenance and unknown values. Optional adapters for existing local SOCIAI-Moto-Lab and real-seed files if present, without requiring them or copying them into Git.
3. Typed QueryPlan, lexical baseline and strict product/variant constraint verification. Preserve exact model/SKU, do not silently relax exclusions or price limits. Unknown mandatory attributes are not confirmed matches. Never infer safety-relevant compatibility.
4. Separate opt-in local read-only Discovery Next endpoint, no changes to legacy routes. No final UI, PostgreSQL migration, cloud API, paid dependencies or live site changes yet.
5. Benchmark runner with reproducible seed, counts, timing p50/p95, memory method, violations and separate synthetic/actual-reference results; small Czech regression suite. No independent relevance or competitor superiority claim from developer-authored synthetic tests.
6. Run existing Python and JS checks plus new tests, document results and limitations. Add Windows-compatible commands and CI for new tests. Review diff; commit and push only this development branch after CTO review, no merge. Report changed files and exact results in Czech.

## Gates
A working generator, importer, endpoint and measured baseline; existing tests preserved. If local reference data missing, explicitly report that and proceed with synthetic tests. Representative actual catalog, independent human relevance judgments, semantic retrieval and UI acceptance remain open. No user action to locate ZIP files.
