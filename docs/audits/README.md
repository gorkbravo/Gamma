# Gamma Audits

This directory contains dated audit records that are still useful for product, codebase, and frontend follow-up work.

Use this area for findings that should remain discoverable after the immediate branch or implementation pass is complete. Use `docs/archive/` for migration records, old handoffs, superseded prompts, and transition history that should be preserved but is not an active audit category.

## Categories

- [Ideas persona audits (I6), 2026-11-24](./ideas_persona_audits_2026-11-24.md): retail audit without TWS (accepted after one P0 fix) and quant audit with live data (not accepted on 2026-11-24 because Script runs never completed; re-scored in the UI with TWS on 2026-12-02 and accepted, with the Script run picker fixed and two new P2 findings), scored like the usability audit.
- [Script E3 live Operator closure, 2026-10-16](./script_e3_live_closure_2026-10-16.md): three passing live acquire → review → accept → isolated Python → synthesis journeys, five defects found live and fixed, remaining E2/runtime follow-ups.
- [Script E4 live lifecycle, 2026-10-15](./script_e4_live_lifecycle_2026-10-15.md): actual isolated-Python analytical results, retention, opening/saving and export evidence.

- [Commodity historical curves and exact spreads, 2026-10-06](./usability/commodity_curve_captures_2026-10-06.md): immutable curve captures, exact-contract comparison, restart replay, gap handling and live WTI evidence.

- [Strategy Lab saved experiments and Risk acceptance, 2026-10-06](./usability/strategy_lab_experiments_2026-10-06.md): exact saved inputs/histories, restart replay, retained benchmark Risk handoff, revised-weight comparison, and live TWS browser evidence.
- [Copilot Checkpoint 10 follow-up, 2026-10-06](./copilot_checkpoint10_followup_2026-10-06.md): market-open direct Options acceptance, provider/accounting fixes and exact remaining native-reader/billing gates.
- [Copilot Checkpoint 10 acceptance, 2026-10-05](./copilot_checkpoint10_acceptance_2026-10-05.md): representative live outcomes, release checks and historical cost accounting limitations.

- [`usability/`](./usability/): live workflow audits, trade-idea experiments, research-thread evaluations, and product friction reports.
- [`codebase/`](./codebase/): repository, architecture, dependency, provider, security-boundary, and data-feed audits.
- [`frontend/`](./frontend/): visual, interaction, design-system, accessibility, and frontend-specific implementation audits.

## Filing Rules

- Prefer dated filenames: `topic_YYYY-MM-DD.md`.
- Keep each audit self-contained: setup, scope, findings, severity or priority, and validation notes.
- Link follow-up specs or implementation docs instead of duplicating them.
- When an audit becomes obsolete, keep it here if it still explains why a change was made; move it to `docs/archive/` only if it is purely historical.
