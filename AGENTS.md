# SOCIAI Commerce — agent instructions

Goal: commercial, multi-tenant AI search for Czech and international shops, with MotoVšem as the first authorized pilot (170k+ products, 50k+ monthly visitors reported by owner).

Read ROADMAP.md, CHANGELOG.md, README.md, SEARCH_SDK.md and CATALOG_ENGINE.md before changes. Current gate: v0.2 audit. Do not start new features before recording the baseline test results. Preserve working functionality; avoid unrelated rewrites. Use small branches and review diffs before merge. Run python -m unittest discover -v on each code change, record actual results, and do not call untested features complete. Add regression tests for fixes. Use Windows-compatible instructions.

Security and product constraints: never commit API keys, real private catalog exports, databases, screenshots containing customer data or logs. No production website changes without explicit approval. Do not test competitor systems; use own authorized environments. Do not infer safety-relevant motorcycle compatibility; require authoritative exact vehicle/variant/part data. Unknown stock is unknown. Price and certifications come from catalogue evidence. Send only minimal relevant catalogue data to optional LLM, never entire catalog or secrets. Keep public search separate from admin API.

ChatGPT handles architecture, planning, and review; Codex handles repository edits and local tests. Evaluate Superpowers as an optional agent workflow after baseline, not a mandatory dependency. Claude Code is optional independent review later, not a required paid subscription. Report tests, blockers, costs, and next single step in Czech for the owner.
