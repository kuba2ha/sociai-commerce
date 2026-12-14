# SOCIAI Commerce — Claude Code instructions

@AGENTS.md

AGENTS.md above is the source of truth for product and security rules. Also read DISCOVERY.md before changing the discovery preview. Where AGENTS.md names Codex for repository edits, Claude Code does the same work when the owner asks for it.

## Commands (Windows)

    python -m unittest discover -v
    node --check web/sdk/discovery.js

## Discovery request path

`discovery_assistant.assist` → `discovery.search` (rules) → `moto_recovery.recover` (exact templates, then `need_parser` compositional reading) → `smart_search` / hybrid / `unified_preview` (optional local AI). Recovery runs before any model call.

## Rules for language handling

- Do not fix a failed query by adding its sentence. Extend a slot (body part, problem, product head, property, constraint) and add variation, negative and ambiguous tests.
- Voděodolný is not nepromokavý; use `hybrid_policy.water_kind` for any new water check.
- A new AI fallback must pass `requirement_guard` first, so no stated requirement disappears.
- A word that is not understood means abstain. Never add a word to `need_parser.CONTEXT` if it could narrow the product choice.
- Product properties come from catalogue data only. Report missing data; never relax a stated constraint.
- Test modules that touch search import `setUpModule, tearDownModule` from `isolated_env`.

## Git

Work on a development branch. No push or merge before CTO review.
