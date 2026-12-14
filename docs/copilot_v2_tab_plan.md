# Copilot V2 Agentic Research Harness

_Living planning document. Future agents should update the status checklist and decision log as implementation progresses._

Last updated: 2026-12-14

### Official guidance reviewed 2026-12-14 — Macro Country Compare and goods partner network tools

Fetched directly (no Developer Docs connector in this session): [function calling](https://developers.openai.com/api/docs/guides/function-calling), [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [guardrails and approvals](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals) and [Agents overview](https://developers.openai.com/api/docs/guides/agents). All four returned HTTP 200 with no redirect. Review date: **2026-12-14**. The guardrails and Agents pages were read in full. The function-calling page was read verbatim up to about half its length, and Structured Outputs only partly. Their strict-mode limits, supported schema keywords and `tool_choice` details came from a summary and were not used for this decision. Relevant points:

- Function calling: a function tool is `type`, `name`, `description`, `parameters` and `strict`. The guide advises fewer than 20 functions available at the start of a turn, as a soft guideline. It says not to make the model fill arguments the application already knows. The application runs each call and returns a result for every `call_id`. The output is a string in a format the application chooses, such as JSON or an error code. The application enforces its own limits on function calls.
- Structured Outputs: strict schemas set `additionalProperties: false` and list every property in `required`. Use function calling to connect the model to tools.
- Guardrails and approvals: approvals pause a run before a side effect. Tool results are untrusted input. Enforce the user's permissions on your own server. The page has no formal read-only classification, so the read-only status remains Gamma's own registry metadata.
- Agents overview: the Agents API, Agents SDK, Responses API and ChatKit remain separate runtime options. Nothing here asks Gamma to change runtime for two read-only tools.

**Decision.** Gamma keeps the custom Responses loop and the Agents SDK Operator route unchanged. The macro domain gains two strict, read-only function tools (`read_context`, automatic, no approval). Both call the official-data services Gamma already runs for Macro › Country Compare and Macro › Trade Partners:

- `inspect_country_compare(country_ids, indicator_id, weo_year, include_history)` reads the Country Compare matrix (IMF WEO/IFS, OECD, BIS and Eurostat). It returns compact cells (value, rank, and the period only when it differs from the column's latest). Notes are kept only for not-covered, unavailable or lagging cells. A history (last 12 points, 8 economies at most) is added only on request for a single indicator. An unknown country or indicator, a WEO year outside the published editions, or a history request without an indicator fails visibly. Gamma does not substitute another year.
- `inspect_goods_partner_network(reporter_id, partner_limit, partner_code, include_history)` reads the IMF IMTS goods network for the latest 12-month window. It returns totals summed from the country partners, the top partners, and, when a partner is given, that bilateral relationship in detail: current and prior windows, change in USD bn and %, the share of the reporter's goods trade, mirror gaps, partner macro context and source dates. Monthly histories are dropped unless asked for. The tool rejects an unknown reporter, a partner equal to the reporter, an EU member as a partner of the EU (extra-EU flows only) and a limit outside 1–20. A partner outside the published network gives a degraded result with a warning. Gamma never invents a relationship.
- The registry rejects a single `trade` token in a tool id (`PROHIBITED_ACTION_TERMS`), so the goods tool is named `inspect_goods_partner_network`. The prohibition is unchanged.
- Arguments the user already chose are not asked of the model. The frontend sends only the selection of the visible Macro mode (the Country Compare basket, base, WEO year and indicator; or the Trade Partners reporter, partner count and pinned partner). The selection stays outside the thread fingerprint. The backend validates it (`MacroCountryCompareViewModel`, `MacroTradePartnersViewModel`), drops invalid ids, and passes it on as `attached_context.country_compare_view` / `attached_context.goods_partner_view`, plus deterministic defaults for the plan executor. Prompt economies come before the visible view.
- Every result carries provenance: primary and provider sources that navigate to the Macro mode, source dates, a transformation note and caveats. The caveats state that the data covers goods only, that IMF estimates are mixed in, that imports are CIF and exports FOB, and that mirror gaps are unadjusted. They also state that totals are summed from partners because the IMF world total is unreliable (in 2026 China's published total was close to double its partner sum). Outputs are compact JSON strings: the full 17-economy matrix stays well under the 50 KB Operator observation bound, and the bilateral detail under 12 KB.
- Planning: a cross-country prompt ("why did US–China goods trade fall?", "compare inflation in Japan and Germany") resolves to the intent `macro_cross_country_research`. It plans macro (deep) with only the matching tool, plus light external context when the prompt asks for causes. It skips the SEC entity search, because "US", "EU" and "UK" are not tickers there. A prompt with company terms keeps the existing equity routing. The macro domain now has six tools, below the guide's soft limit of 20.
- No model, orchestration, provider-storage, budget or permission change. Gamma's server remains the authority for exposure, validation, permissions and audit. Neither tool carries trading, order, account, wallet or arbitrary-code authority.

**Verification.** `tests/test_copilot_macro_country_tools.py` has 25 hermetic tests. They reuse the IMTS and Country Compare fixture fetchers and cover: the registry (strict, automatic, read-only, the `trade` token rejected, under 20 macro tools); the schemas; the bilateral detail (window, current and prior values, % change, mirror gap, caveats, no history unless asked, under 12 KB, source ids and navigation); a partner beyond the list; visible failures (missing partner, unknown ids, own partner, EU member, limit, unconfigured service); the compact and detailed matrix and its rejections; the full universe under 40 KB; the Research Agent's tool list; Operator planning and attached context for both views; deterministic arguments; and the bounded API selection. `app.test.ts` covers the frontend sending only the visible mode's selection. No live model run was made: the change adds tools over fixture-tested services, and a live run would spend API credit.

### Official guidance reviewed 2026-12-02 — Demo threads hidden in live mode (GUA-20261105-12)

Fetched directly (no Developer Docs connector in this session): [conversation state](https://developers.openai.com/api/docs/guides/conversation-state), HTTP 200, no redirect. Review date: **2026-12-02**. Relevant points:

- State is carried by the application (passing earlier items as input), by `previous_response_id`, or by a Conversations API object. Each continuation carries the earlier inputs and outputs forward, so earlier content influences later answers.
- Nothing in the API ties a conversation to the data it was grounded on. That provenance is the application's job.
- Stored responses are kept for 30 days by default; conversation objects and their items are not subject to that limit. Hiding a local session deletes nothing at the provider.

**Problem.** The 2026-11-05 audit found threads created in demo mode in the live session list, and a live follow-up continued the demo thread. One store (`data/copilot`) serves both modes, and sessions did not record the mode they were created in.

**Decision (owner, 2026-12-02): hide demo threads in live mode.**

- `CopilotSession.data_mode` records `demo` or `live` when the session is created (`CopilotStore(data_mode=...)`, set by the runtime from `mock_mode`). Rename, archive, restore and later turns keep it.
- Sessions stored before the field have no mode. They count as demo when a turn was answered by the mock Copilot provider or cites a source whose provider is `mock` (demo portfolio, demo option chains). Otherwise their mode is unknown and they stay visible. On the local data that check found 3 of 33 older threads: two answered by the mock provider and one Operator run on demo AAPL option chains.
- In live mode, `GET /copilot/sessions` leaves demo threads out and `GET /copilot/sessions/{id}` answers 404 for them. `_prepare_request` (research card, Agent and Operator streams) refuses a turn on a demo thread before any model call, with `CopilotSessionModeError`, served as 409 and code `copilot_session_demo_only`. The frontend treats a 404 for the selected thread as a stale selection: it moves to the newest visible thread, or clears the selection with no error when there is none.
- Demo mode still lists every thread, as before. Nothing is deleted, locally or at the provider, and switching back to demo shows the hidden threads again.
- No tool, model, orchestration, provider-storage or permission change. Gamma's local session records remain the authority.

**Verification.** `tests/test_copilot_demo_sessions.py` covers the stored mode surviving rename, archive, restore and new turns; the live and demo listings; the inference for older threads; and the routes (live list, 404 detail, 409 follow-up, no turn recorded). `copilot-lifecycle.test.ts` covers a hidden selected thread with no other thread to fall back to. Full backend and frontend suites pass. A live-mode backend on the real local data (no TWS) listed 30 of 33 threads. With a hidden thread left selected, the Copilot tab moved to a live thread with no error, and its sidebar showed the same 30 threads.

### Official guidance reviewed 2026-12-01 — SITREP rates table and linked-contract status in context (GUA-20261105-7, GUA-20261105-2)

Fetched directly (no Developer Docs connector in this session): [function calling](https://developers.openai.com/api/docs/guides/function-calling), [prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering) and [conversation state](https://developers.openai.com/api/docs/guides/conversation-state), all HTTP 200 with no redirect. Review date: **2026-12-01**. The function-calling page was read verbatim up to its best-practices section; its later sections came from a summary and were not used for this decision. Relevant points:

- Prompt engineering: give the model the information it needs and does not have, usually placed after the instructions, and keep it to what is most useful. Identifiers and other metadata can sit next to each item so the instructions can refer to them.
- Function calling: keep few functions available at the start of a turn and don't make the model fill arguments the application already knows.
- Conversation state: the context window counts input, output and reasoning tokens. Top-level instructions apply only to the request that sends them.

**Problem.** In the 2026-11-05 live audit (run 3), the Research Agent said the user's 3M bill quote was not in the SITREP summary or its drilldown. The context builder sent SITREP's macro section as focus items, divergences and events, without the Rates table the panel shows (Treasury curve nodes and policy metrics). Linked policy contracts reached the model without `status` or `end_time`, so a settled December 2025 FOMC contract could not be told apart from an open one. The macro-side fix (`e94fe62`) stopped linking resolved contracts, but the status never reached Copilot.

**Decision.** This is data Gamma already has and shows on screen, so it goes into the bounded context instead of a new tool. No tool, schema, model, orchestration, budget or permission change.

- SITREP's macro summary gains `rates` (curve rows with tenor, current, prior and change in bps; up to six policy metrics; provider and retrieval time), `policy_path_headline` and up to three `linked_policy_markets`. If the table is missing or empty, a `note` says why, so the model does not conclude the data does not exist.
- Macro's `rates_policy` summary gains `curve` and up to four `linked_markets`. Every linked contract (Macro cards, Rates & Policy, SITREP) now carries `status`, `end_time` and `macro_stance`. SITREP prediction rows gain `status` and `end_time`.
- The offline SITREP context grew to about 9 KB, inside its 44 KB scope budget, and the existing compaction still applies.

**Verification.** `tests/test_copilot.py`: the offline SITREP context carries the five-tenor curve and the open status and end date of each linked contract, without network; an empty or missing table carries a reason; a resolved contract reaches the Macro context as `resolved` with its end date. All Copilot tests and the full backend and frontend suites pass. No live model run: the change only adds facts to the context, and a live run would cost API credit without testing anything the deterministic tests do not.

### Official guidance reviewed 2026-11-27 — provider storage default and Research Agent authority

Fetched directly (no Developer Docs connector in this session): [conversation state](https://developers.openai.com/api/docs/guides/conversation-state), [Responses create reference](https://developers.openai.com/api/docs/api-reference/responses/create), [your data](https://developers.openai.com/api/docs/guides/your-data) and [reasoning](https://developers.openai.com/api/docs/guides/reasoning). Review date: **2026-11-27**. Reason: an app-wide map of the code against the docs found that this plan said Gamma runs with provider storage disabled by default while the code enables it, and that the Research Agent's real tools exceed the role described here.

- `store` defaults to `true` when omitted. Stored response objects are kept for 30 days by default; abuse-monitoring logs are kept for up to 30 days whatever `store` says.
- Without storage, a continuation passes the previous output items back as input. Reasoning items carry `encrypted_content` by default, so a stateless replay can keep them within one model family.
- Zero Data Retention projects always treat `store` as `false`.

**Decision (owner, 2026-11-27).**

1. Provider storage stays enabled by default (`configured_provider_storage` in `src/application/copilot_model_policy.py`; `GAMMA_COPILOT_STORE_RESPONSES=true` in `.env.example`), matching the API default and enabling `previous_response_id` continuation. Gamma-local session, working-analysis, approval and recovery records remain authoritative, and Copilot keeps working with storage disabled (`GAMMA_COPILOT_STORE_RESPONSES=false` or `GAMMA_COPILOT_PROVIDER_STORAGE=disabled`). Script runs always send `store=false`. This corrects the earlier statement that Gamma runs with storage disabled by default.
2. The Research Agent keeps its current tools, and this plan now describes them. The Agent receives the strict tools registered for the selected domain (`copilot_service.py` `generate_research_card`, `_execute_tool`): read-only `get_*`/`inspect_*` tools, that domain's `run_*` analyses (which may fetch provider data the tab has not loaded), news items, Ideas review tools, and `draft_idea_from_context`, whose draft applies only after the user accepts it. It does not plan, resolve new entities by name, create or materialize working analyses (those attach only on Operator paths), draft or run Scripts, propose DCF updates, or apply any change. The role definition, the capability table and completion item 3 below were updated to match.

No orchestration, model, budget or permission change: Gamma's server still owns tool exposure, validation, approvals and persistence.

### Draft leg names, 2026-11-25 — GUA-20261124-9 (Workstream 12)

**Official guidance re-checked 2026-11-25.** Fetched directly (no Developer Docs connector was available in this session): [function calling](https://developers.openai.com/api/docs/guides/function-calling), HTTP 200. Its function-definition best practices still ask to use code where possible and say: "Don't make the model fill arguments you already know." Strict schemas still need `additionalProperties: false` and every property in `required`.

**Problem.** In live I5 run 4 (2026-11-24) the energy draft's leg was shown with the model's free-text `label` ("Proposed oil ETF proxy; verify tracking…") instead of its ticker. The leg schema asked the model for a label, and Gamma stored it as the leg's name, so a note became a record field shown on the card and, once accepted, across the Ideas tab.

**Decision.** Gamma names a drafted leg by its validated identifier: the ticker in upper case for an equity or ETF, the CoinGecko id for a crypto leg, as `GET /ideas/history` already does. The `draft_idea_from_context` leg schema drops `label` (it now asks for `entity_type`, `symbol` and `weight`, all required, `additionalProperties: false`), and the mock provider follows it. A proposal stored before the change keeps its note in its JSON, but the card shows the symbol and accepting it creates the leg with the ticker, because acceptance rebuilds the legs through the same validation. The user can still rename a leg in the Ideas editor after accepting. No tool exposure, approval, permission or model change; the tool stays `draft_change` and Gamma-validated.

**Verification.** A regression test in `tests/test_idea_copilot.py` (the energy note on a USO leg and a crypto leg become `USO` and `bitcoin`; a stored proposal with the note creates the idea with `USO`; the leg schema has no `label`) and the stored-note case in `CopilotIdeaProposals.test.ts`, both failing without the fix; a headless-Chromium check of the proposal card against the mock backend in light and dark at 1440, 1000 and 390 px (legs "AAPL +1 · MSFT -1" from an idea whose legs are labelled Apple and Microsoft; no page overflow). No live run: the six allowed runs were used, so the schema change has not been exercised by `gpt-6.1-sol`.

### Operator routing to Ideas, 2026-11-25 — GUA-20261124-9 (Workstream 12)

**Official guidance re-checked 2026-11-25.** Fetched directly (no Developer Docs connector was available in this session): [function calling](https://developers.openai.com/api/docs/guides/function-calling), [agents](https://developers.openai.com/api/docs/guides/agents) and [orchestration and handoffs](https://developers.openai.com/api/docs/guides/agents/orchestration), all HTTP 200. Relevant points:

- Function calling: `tool_choice` defaults to `auto` and can be narrowed per turn (`required`, a named function, or `allowed_tools`); keep the functions available at the start of a turn few, and say in the instructions when to use each one. The `tool_choice` details were read from a summary of the page's last section and match the 2026-11-24 reading.
- Agents and orchestration: start with one agent and split into specialists (handoffs or agents as tools) only when the next branch needs different instructions, tools or policy.

**Problem.** In live I5 run 5 (2026-11-24), "Review this idea" with the Research Operator from the Ideas shelf never reached Ideas: the entity preflight read "idea" as a company name, the SEC search returned issuers named "Idea", and the run stopped at an issuer disambiguation.

**Decision.** Keep routing in Gamma's deterministic planner and one Operator loop: no new agent, no handoff and no `tool_choice` restriction. When an idea is selected (open in the Ideas tab, or an Ideas scope in a Copilot-tab synthesis) and the prompt refers to it ("this idea", "my trade idea", "the current idea"), the entity preflight skips the SEC issuer search, because the idea's legs already fix its instruments (as for baskets and Script workflows), and the domain plan puts `ideas` first with `review_idea`, so the domain budget never drops it. "idea" and "ideas" are Gamma tab words, not company names. A prompt about another idea ("a new idea on Nvidia") still resolves its company. The tools stay read-only and Gamma-authorized; the permission model is unchanged.

**Verification.** Three regression tests in `tests/test_copilot_ideas.py`, each failing without the fix; a headless-Chromium check against a mock backend (the shelf sent `role: research_operator` with the open `idea_id`, the Operator ran `review_idea`, and no SEC search was made); and the sixth allowed live run, on 2026-11-25, on a backend without TWS: Ideas shelf, Research Operator, "Review this idea" → `gpt-6.1-sol`, profile `auto` resolved to `quick`, reasoning `low`, Gamma custom loop; 2,789 input / 450 output / 0 reasoning tokens, 2 provider calls, 26.5 s; one `review_idea` call with the idea's id; sources `ideas.idea` and `ideas.tracking`; no warnings and no SEC search. The card concluded that the idea was too early to assess (no priced session yet), which is what its tracking showed.

### Official guidance reviewed 2026-11-25 — Script runtime completion (GUA-20261124-10)

Fetched directly (no Developer Docs connector in this session): [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter), [GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol), [reasoning](https://developers.openai.com/api/docs/guides/reasoning) and [shell](https://developers.openai.com/api/docs/guides/tools-shell). Review date: **2026-11-25**. Relevant points:

- The model writes the code Code Interpreter runs. No documented mode executes caller-supplied code as given; `tool_choice: "required"` forces a call, not its content.
- GPT-6.1 Sol lists Code Interpreter and a hosted shell. Reasoning effort is `low` to `max`, default `medium`. The only snapshot listed is `gpt-6.1-sol` itself, with no dated id.
- `max_output_tokens` includes reasoning tokens; reaching it returns `incomplete` with reason `max_output_tokens`.
- The hosted shell also runs model-written commands, so it would not remove the need to verify what ran.

**Decision.** Keep the custom Responses adapter, the configured model and every limit, and keep the acceptance rule: only a normalized character-for-character copy of Gamma's wrapper associates outputs with the visible revision. The changes are a stricter transport prompt, a persisted classification of every mismatch and retiring a container after unverified code. Accepting AST-equivalent wrappers, lowering reasoning effort or pinning another model are owner decisions, to be taken on evidence from a diagnosed live run. No Copilot or Operator tool, scope or authority changes. Details and evidence: the Script plan, section "Script runtime completion (GUA-20261124-10)". Addendum, same day: a live rerun showed the model inspecting the container before a verbatim wrapper call that never ran. The prompt is now `exact_copy_v3` (wrapper as the first and only call), and `usage.wrapper_check.calls` reaches the Operator with a sanitized per-call diagnosis. The acceptance rule and the Operator's authority are unchanged. A second live rerun with v3 showed the inspection persists even when the prompt forbids it. The recommended next step is a model pin (`gpt-5.6-luna`) through `GAMMA_RESEARCH_SCRIPT_MODEL`, which is the owner's decision. The owner approved it the same day. With the same adapter and gate, the run, a three-point sweep, the walk-forward and an Ideas weights signal all completed. On 2026-11-26, at the owner's request, `.env.example` set the Script model to `gpt-5.6-luna`. The Copilot model (`GAMMA_COPILOT_MODEL=gpt-6.1-sol`) is unchanged.

### I5 live acceptance, 2026-11-24 — Ideas in Copilot (Workstream 12)

**Official guidance re-checked 2026-11-24.** Fetched directly (no Developer Docs connector was available in this session): [function calling](https://developers.openai.com/api/docs/guides/function-calling), [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) and [guardrails and approvals](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals), all HTTP 200. Relevant points, unchanged from the 2026-11-23 review:

- Function calling: strict schemas need `additionalProperties: false` and every property in `required`, with optional values as nullable types; `tool_choice` is `auto` by default and can require a call, name one function or restrict the turn to an allowed subset; by default the model decides whether to call a tool.
- Guardrails and approvals: an approval-gated tool records an interruption instead of executing, and the run resumes after approval or rejection. Applications on the Responses API build this review into their own system.

**Live runs** (configured default `gpt-6.1-sol`, profile `auto` → `standard`, reasoning `medium`, `responses_custom_loop`; five of six allowed runs, on a backend without TWS):

| Run | Prompt | Tools | Tokens in / out / reasoning | Latency |
| --- | --- | --- | --- | --- |
| 1 | Ideas, Research Agent: "Review this idea" | none | 7,410 / 1,055 / 84 | 21.1 s |
| 2 | Same thread: "Draft a follow-up idea" | `draft_idea_from_context` ×1 | 17,835 / 977 / 47 | 19.1 s |
| 3 | Commodities: "What is driving Brent and WTI this week…" | `inspect_commodity_curve_fundamentals` ×1 | 23,609 / 998 / 72 | 23.9 s |
| 4 | Commodities: "Draft an idea from this commodities context…" | `draft_idea_from_context` ×1 | 22,361 / 982 / 81 | 21.1 s |
| 5 | Ideas, Research Operator: "Review this idea" | none (planner asked which "Idea" issuer was meant) | 1,153 / 333 / 0 | 12.2 s |

No refusals and no provider errors. Both drafts filled the strict schema and passed registry validation; accepting run 2's proposal created one draft idea and rejecting run 4's created nothing. Runs 1 and 3 did not draft; runs 2 and 4 drafted once each.

**Result.** The draft-only-on-request, validation, confirmation and cross-context behaviour is accepted. The expectation that "Review this idea" calls `review_idea` and `explain_criterion_state` is not met: with `tool_choice: auto` the model answered from the Ideas context, which already carries what those tools return, and the Operator planner still did not route to Ideas (fixed on 2026-11-25, see "Operator routing to Ideas, 2026-11-25").

**Decision (owner, 2026-11-25).** Accept context-grounded reviews; no harness change. Gamma remains the authority for tool exposure, validation, approval and audit state, and the run-1 review was grounded in Gamma-computed facts, which is what decision 1 of I5 requires: the Ideas context already carries the criteria evaluations and the tracking summary that `review_idea` and `explain_criterion_state` return. `tool_choice` stays `auto`, and both read-only tools stay exposed for questions the context does not answer. Not adopted: restricting the first turn of an explicit Ideas review to the two tools (`allowed_tools`, required) and having Gamma run `review_idea` itself as a default plan tool. With no harness change there was nothing to confirm live, so the sixth allowed run was not used. Routing the Research Operator to Ideas (GUA-20261124-9 in the [I6 audit](./audits/ideas_persona_audits_2026-11-24.md)) was fixed the same day; see "Operator routing to Ideas, 2026-11-25". Details: the spec's [I5 live acceptance](./idea_workspace_spec.md#i5-live-acceptance-2026-11-24).

### Official guidance reviewed 2026-11-23 — Ideas in Copilot (Workstream 12, I5)

Fetched the current official [function calling](https://developers.openai.com/api/docs/guides/function-calling), [Agents running](https://developers.openai.com/api/docs/guides/agents/running-agents), [guardrails and approvals](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals) and [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) guides directly (no Developer Docs connector was available in this session; the former `agents/human-in-the-loop` path now returns 404). Review date: **2026-11-23**. Relevant points:

- Function calling: the application executes each call and returns its output, keyed by `call_id`; strict schemas require `additionalProperties: false` and every property in `required`, with optional values expressed as nullable types.
- Guardrails and approvals: a tool marked as needing approval records an approval interruption instead of executing; the run state is approved or rejected and resumed, and approvals are treated as paused runs, not new turns.
- Structured Outputs: use function calling to connect the model to tools and `text.format` for the response shape; refusals and incomplete responses still need handling.

**Decision.** Gamma keeps the custom Responses loop and its server-owned authority. The Ideas domain adds a context builder and three strict function tools: `review_idea` and `explain_criterion_state` (`read_context`, Gamma-computed facts) and `draft_idea_from_context` (`draft_change`, `automatic_draft`). The draft does not execute anything the user has not approved: Gamma validates it, binds it as a pending `CopilotDraftMutation` through the existing confirmation service, and the user accepts it from the card (`ideas.apply_idea_draft`, `apply_change`, `confirmation_required`, token, session and proposal hash), which creates a draft idea only. This is the same pause-for-approval pattern the Agents SDK documents, held in Gamma's own state rather than in SDK run state, because the Agent card ends its turn and the approval may come much later. The Agents SDK Operator route still excludes draft changes and no Operator approval flow changes. No model, provider storage, budget or permission change; the read-only product boundary is unchanged (an idea carries no order, account, wallet or execution authority). Covered by `tests/test_idea_copilot.py`, `tests/test_copilot_ideas.py` and `tests/test_copilot_operator_attached_context.py`; live acceptance with the configured model is pending the owner's go-ahead, since it spends API credit.

### Official guidance reviewed 2026-11-05 — Runs that die while assembling context (GUA-20261105-1)

Fetched the current official [running agents](https://developers.openai.com/api/docs/guides/agents/running-agents) and [function calling](https://developers.openai.com/api/docs/guides/function-calling) guides directly (no Developer Docs connector was available in this session). Review date: **2026-11-05**. Relevant points:

- Running agents names runtime and validation failures (max turns, guardrail exceptions, tool errors) as outcomes of a run and asks the application to wait for a stream to finish before treating a run as settled. It does not cover failures before the first model call; the application owns state, persistence and retries.
- Function calling: the application executes calls and returns results, and the output string's format (including error codes) is the application's choice.

Defect, found live on 2026-11-05: a Research Agent run with Prediction Markets in its context stayed "running" for good. The context builder called the wallet summary, Polymarket's retired Data API v1 answered 410 Gone, and `_execute_agent_run` caught only `ValueError` around the builder, so the worker thread died before any provider call and no terminal event was written.

Decision: a context-assembly failure is an application outcome of the run, not a model or tool event.

- Any exception from the builder ends the run with a `failed` terminal event and a message that names the domain and the error type. A `ValueError` keeps its own wording, as Gamma's explanation. The synchronous research-card path returns the same error result instead of a 500.
- The agent and operator worker threads run under a guard that appends a `failed` terminal event if the worker ever dies unexpectedly; it is a no-op once the run is terminal.
- Provider gaps inside a context degrade to warnings. The Polymarket wallet summary moves to Data API v2 (`/v2/trades`, `/v2/holders`, filtered by `condition`), and a failed trades or holders request leaves that half of the summary empty with a warning.
- No change to Responses or Agents SDK responsibilities, tools, models, permissions or the read-only boundary. Covered by `tests/test_copilot.py` (stream failure, synchronous error, worker guard) and `tests/test_prediction_markets.py` (v2 parsing, degrade on 410). Live after the fix: the same Prediction Markets card completed in 15 s with wallet flow.

### Official guidance reviewed 2026-10-21 — Output budget, incomplete responses and trace hygiene (GUA-20261021-6, GUA-20261021-13)

Fetched the current official [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning), [Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs), [conversation state guide](https://developers.openai.com/api/docs/guides/conversation-state) and [Responses create reference](https://developers.openai.com/api/reference/resources/responses/methods/create) directly (no Developer Docs connector was available in this session). Review date: **2026-10-21**. Relevant points:

- `max_output_tokens` is an upper bound on generated tokens and covers reasoning, visible output and formatting tokens. Reasoning tokens are billed as output and reported in `output_tokens_details.reasoning_tokens`.
- Hitting the bound returns `status: "incomplete"` with `incomplete_details.reason: "max_output_tokens"` (other reasons: `content_filter`, `max_messages`, `steered`). The response may carry partial `output_text`, or none when the budget went to reasoning. The reasoning guide still recommends reserving at least 25,000 tokens for reasoning and output.
- Structured Outputs warns that an incomplete response may not match the JSON schema and should be handled separately from a parse failure.
- No endpoint resumes an incomplete response in place. Continuation is a new request: chained with `previous_response_id` when the response was stored, or by replaying the full input statelessly. Gamma runs with provider storage disabled by default. _(Corrected 2026-11-27: the code default is storage enabled, and the owner kept it; see the 2026-11-27 entry.)_

**Defect.** A five-context, four-part Research Agent synthesis stopped at the fixed 1,400-token cap (1,422 output tokens, 114 reasoning) after 49 s. It returned an empty `incomplete` card with no Continue control. The Commodities evidence held only the selected WTI curve, although the workspace payload already carried a 12-node Brent curve and Brent was a Strategy Lab leg.

**Decision.** Gamma keeps the custom Responses loop. The budget and continuation policy is server-owned:

- **Sized budget.** The Agent card budget is 2,000 / 4,000 / 8,000 tokens for Quick / Standard / Deep (Auto resolves as before). It adds 1,500 per extra included context and 600 per extra requested part (numbered markers or questions, at most 8). It is capped at the documented 25,000-token ceiling. The audit request now gets 11,800 instead of 1,400. The bound is a ceiling, so only generated tokens are billed.
- **One automatic continuation.** On `max_output_tokens`, Gamma re-issues the same input once with at least double the budget (capped), plus a short Gamma note asking for concise fields. The strict JSON card cannot be resumed mid-object, so this is a repeat, not a resume. The same rule applies to the non-streaming path and the Operator loop (1,600 → 5,600). No tool is re-executed: Operator observations are replayed as they are.
- **Visible state.** The stream emits one `warning` with `reset_provisional_text`, so the cut-off provisional text is cleared.
- **Partial answer.** If the second attempt is also cut off, Gamma closes the truncated JSON and keeps only the fields that arrived. The card is returned with status `incomplete` and labelled "Partial answer". Nothing is invented; with no text, the message says the budget was spent on reasoning.
- **Retry / Continue.** The incomplete card offers Retry, or Continue for a budget cut-off, in both the Copilot tab and the drawer. Continue replays the persisted prompt, request context and scopes with `output_budget: "expanded"`. The server maps that to the escalated budget within the same ceiling, so the client never chooses a token count. A missing original snapshot still blocks Retry, so it never runs on an empty context (closes GUA-20260904-2).
- **Commodities focus.** The context now details every focus instrument, not only the selected one. Focus instruments are the selected one, those viewed in the session (`viewed_instrument_ids`, identities only), Strategy Lab `commodity` legs and Commodities handoffs from any included scope, and instruments named in the prompt. They are capped at 6 and must be known to the workspace. The synthesis drilldown runs `inspect_commodity_curve_fundamentals` for each, with 12 nodes. A focus instrument with no loaded curve is disclosed as a warning, not fetched or inferred.

**Trace hygiene (GUA-20261021-13).**

- **Rendering.** Markdown tables and lists in card fields render through an escaped Svelte parser (no model HTML). Empty sections are omitted. Raw JSON in step and report details sits behind closed disclosures.
- **Warnings.** Same-kind warnings that differ only in an identifier are coalesced into one Operator step, for example "3 FRED series failed: HTTPError (…)". A context reused by a later step does not repeat its warnings. The originals stay in the result warnings and the event payload.
- **SEC identity.** Commodity and data codes (WTI, EIA, FRED, OPEC, …) and delivery months no longer count as company evidence; `$WTI` and "ticker WTI" stay explicit. The SEC-identity warning now appears only for name lookups. Explicit tickers get a scoped "used without SEC verification" note.
- **Snapshots.** Context snapshots are written as compact JSON and drop the duplicate copy of `operator_events` (kept in the turn). Measured on the audit snapshots: 4.58 → 2.44 MB (Agent) and 5.00 → 2.36 MB (Operator). The request context (about 2.4 MB, mostly the Commodities workspace) is kept intact because Retry replays it verbatim. Trimming it would change what a retried run sees.

No model, framework, tool exposure, permission or storage change. Covered by `tests/test_copilot_usability_20261021.py` (16 tests) and frontend tests in `copilot-text`, `CopilotTranscriptResult`, `copilot-run`, `copilot-result`, `copilot-lifecycle` and `copilot-commodities-context`. No live paid call was made; live acceptance of the larger budget remains for the integrator's browser pass.

### Official guidance reviewed 2026-10-20 — Script E4 weight book and E5 parameters

Fetched the current official [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter) guide and the [Create container file](https://developers.openai.com/api/reference/resources/containers/subresources/files/methods/create) reference directly (no Developer Docs connector was available in this session). Review date: **2026-10-20**. Relevant points:

- Files are added to an explicit container with "Create container file" (multipart or `file_id`); the returned object carries `id` and the container `path`.
- A container expires after 20 idle minutes and cannot be revived; files must be uploaded again to a new container. The guide still recommends treating containers as ephemeral.
- Generated files come back as `container_file_citation` annotations and are retrieved with "Retrieve container file content".

**Decision.** E5 delivers run parameters as one extra container file, not as source edits. Gamma canonicalizes the flat JSON object, hashes the exact bytes, uploads `gamma-parameters-<sha16>.json` once per container and parameter hash, and the existing exact wrapper gains lines that verify that hash and copy the bytes to `gamma_parameters.json` in the run directory before the initial-file snapshot. Runs without parameters use the unchanged wrapper. The copy is excluded from retained outputs and from current-run artifact association exactly like copied inputs. The container binding stays keyed by source and manifest hash, so a sweep reuses one container; an expired container replays with fresh uploads. No model, network policy, memory, timeout, retry, tool, orchestration or permission change.

**Operator.** No tool or scope changes. Operator exact runs remain parameterless; parameters, sweeps, comparison and walk-forward are user actions in Strategy Lab / Script. When the Operator observes a run, its existing bounded analytical observation now carries the run's parameter provenance for E5 runs and the causal weight book, with book rows and rebalances truncated to 20 like other observed series. The E4 weight book and E5 reports are deterministic server computations over retained, validated bytes; they grant no acquisition, execution, saving or trading authority.

**Live status.** At the user's request the opt-in `GAMMA_RUN_LIVE_SCRIPT_E5=true` gate ran on the unchanged configuration (`gpt-6.1-sol`, network disabled) and passed (1 passed in 34.92s): two real Code Interpreter executions returned the parameterized wrapper verbatim, verified and copied `gamma_parameters.json`, and did not retain it as an output. A first attempt failed only in the test's own rounding reference. See the Script plan.

### Official guidance reviewed 2026-10-19 — No silent Options underlying default

Re-fetched the current official [function calling](https://developers.openai.com/api/docs/guides/function-calling) guide. Review date: **2026-10-19**. Relevant points:

- Optional strict parameters are expressed as nullable types; the guide does not say a null should mean a hidden default.
- Each function should pass the "intern test": someone using only what the model was given should be able to call it correctly.
- Function output formats, including error codes, are up to the application. The application parses and executes calls.

**Defect.** When no symbol was supplied and no Options surface, session or plan ticker existed, `CopilotService._iv_target_symbol_from_state` returned `"SPY"`. `_build_iv_context` then put SPY into `target_symbol`, which every Options normalizer read first. A `symbol=null` call without Options context therefore drafted, compared or inspected SPY silently. A SPY draft was even retained as a working analysis. This was the unrelated-default substitution the Operator parameter contract forbids, and the schema text "null keeps the active Options symbol" failed the intern test when nothing was active.

**Decision.** Without an explicit, active or plan-derived underlying, Gamma now fails closed with the typed `OPTIONS_SYMBOL_REQUIRED_MESSAGE`. It never requests any surface in that case:

- **`draft_options_strategy`** returns an error observation, and no working analysis is retained.
- **`run_options_realized_implied_comparison`** returns an error observation. A labeled SPY default was rejected: it would spend a slow IV-provider call and Operator budget on an asset the user did not ask about, and invite misattribution in the synthesis.
- **`inspect_options_structure`** keeps its existing typed `unavailable` result with the warning.
- **IV context.** It now reports `target_symbol: null` with the same warning.
- **Deterministic option-set fallback.** It stops instead of reviving a capital-word ticker guess. That guess had never run, because SPY always masked it.

Explicit symbols, the active surface or session symbol, and plan tickers resolve exactly as before. The three nullable `symbol` descriptions now say so. Benchmark defaults (`benchmark_symbol` defaults to SPY in the Research and Risk schemas) are documented, separate defaults and are unchanged. No model, framework, permission or orchestration change.

Evidence: `tests/test_copilot_options_symbol_required.py` has 8 tests, covering the resolver, IV context, each Operator tool, the deterministic fallback, and a Responses-loop run whose model passes `symbol=null`. They assert that no surface request is made and nothing is retained. Seven of them fail on unmodified `HEAD`, where that loop run completed a SPY draft.

Suites and evals, run in a clean worktree:

- **Copilot suites:** 305 passed, 5 failed. They are the same five clean-checkout failures recorded on 2026-10-17. The Options one (8D) fails identically on `HEAD` because the IV service resolves `market_data_mode` to `delayed` instead of `auto` without local configuration.
- **Script Operator eval:** 17/17.
- **General Operator eval:** 31 cases, average 0.9083, unchanged. Only `hypothetical_portfolio_comparison`/custom fails, for the missing SPY history.

### Official guidance reviewed 2026-10-17 — Attached context for every Operator tool

Fetched the current official [function calling](https://developers.openai.com/api/docs/guides/function-calling), [agent runtime comparison](https://developers.openai.com/api/docs/guides/agents), [running agents](https://developers.openai.com/api/docs/guides/agents/running-agents) and [agent results and state](https://developers.openai.com/api/docs/guides/agents/results) pages directly (no Developer Docs connector was available in this session). Review date: **2026-10-17**. Relevant points:

- The application executes function calls and returns `function_call_output` observations. Strict mode guarantees schema adherence, not authorization.
- The function-calling best practices say: "Don't make the model fill arguments you already know". When the application already holds an identifier, it should pass it in code instead.
- In both runtimes the application keeps ownership of context and state, tools, approvals and storage. The running-agents and results pages do not separate local run context from model input; whatever the model must reason about has to be in its input.

**Defect generalized from Script E3.** The custom Responses loop (`_build_operator_user_message`) and the optional Agents SDK prompt (`_operator_prompt`) sent the task, plan and contracts, but not the request context the user had visibly attached. Plan `target_entities` carry selected ids only from the top-level context, and the comparison intent deliberately excludes them. As a result, a tool whose required argument exists only in UI state could not be completed. Deterministic tests missed this because fake providers inject ids directly. On 2026-10-16 the gap was fixed for Script only.

**Decision.** One Gamma-owned builder, `src/application/copilot_operator_context.py::operator_attached_context`, emits `attached_context` per planned tool. The same block goes to both runtimes. Its rules:

- **Resolution.** Each domain is resolved the same way as `_plan_execution_request_context`: the matching synthesis scope first, then the request context.
- **Bounds.** It carries bounded identities and user-set inputs only: legs ≤25, positions ≤100, workbench legs ≤8, domains ≤16, ids truncated to 200 characters, plus truncation flags. It never carries outputs, series, marks, payoffs or metrics.
- **Usage.** Each entry states its own usage. Explicit task values always win, and the selected prediction contract is added only when the task refers to it.
- **Authority.** Gamma still validates every argument and grants no new authority.
- **Script.** The Script block is unchanged and is still read only from `request.context`, consistent with `script_visible_to_request`.

Where the attached selection is the unambiguous default, Gamma already follows the official guidance: nullable "keep the active selection" arguments are filled server-side. Where the attached object is only a candidate, the model has to decide whether the user means it, or which part to change. Examples are "compare the selected market with X" and "backtest the current composition". In those cases Gamma sends the identity and validates the result rather than hard-wiring it. No tool schema, model, framework or permission change. The Operator instructions gained one sentence explaining `attached_context`.

**Inventory: Operator tools whose arguments can depend on attached UI state**

| Tool | Identity argument(s) | Where the value lives | Model could obtain it before 2026-10-17? | Now |
| --- | --- | --- | --- | --- |
| `strategy_lab.run_research_script` | `script_id`, `revision_id`, `input_snapshot_id`, `source_sha256`, `manifest_sha256` | `strategy_lab_state.script_state`, or a draft observation in the same run | Yes, since 2026-10-16 (`attached_context.script_state`) | Unchanged |
| `strategy_lab.script_inspect` / `script_add_input` / `script_read_inputs` / `script_draft_from_bundle` | `script_id`, snapshot ids, `expected_parent_sha256`; `object_id`, `preview_id` | `script_state`; discover/inspect/add observations | Yes, since 2026-10-16; catalog ids come from prior observations | Unchanged |
| `strategy_lab.script_discover`, `strategy_lab.draft_research_script` | `domain`/`query` from the prompt; draft reads `script_state` server-side | Prompt / server | Yes | Unchanged |
| `run_crypto_token_analysis` | `token_id` | Prompt (`crypto token <id>`) or the selected token (`crypto_token_id`) | Prompt: yes. Top-level selection: only as a plan target entity. Selection inside a multi-context (synthesis) scope: **no** | `attached_context.crypto.selected_token_id` |
| `run_prediction_market_comparison` | `market_ids` (2–6 exact) | Prompt ids; the selected contract (`prediction_market_id`) | **No** for "the selected market": the comparison planner keeps only prompt ids | `attached_context.prediction_markets.selected_market_id`, used only when the task refers to it |
| `run_macro_series_analysis` | `series_id`, `region`, `timeframe` | Series id: prompt only (the Macro tab has no series selection). Region/timeframe: prompt or the visible Macro view | **No** for "the current view" | `attached_context.macro_view` (region, timeframe) |
| `draft_options_strategy` | `legs` (side, type, expiry, strike, quantity), `contracts`; `symbol` nullable | Prompt or the Options workbench (`iv_state.workbench`) | **No** for workbench legs or the selected expiry (the only planned tool; no read) | `attached_context.options`: active symbol, selected expiry, contracts, legs without premiums. A workbench for another underlying is dropped, as in the Options summary |
| `run_strategy_lab_portfolio_backtest` | `legs`, `benchmark_symbol`, `lookback_days`, `min_observations` | Prompt or the current composition (`composition.portfolio_inputs`) | **No** for "the current composition" | `attached_context.strategy_lab_composition` (no return series) |
| `run_research_basket_analysis` | `positions`, `benchmark_symbol`, `lookback_days` | Prompt or the active Research scope (`research_state.result.weights`) | **No** for "the current scope" | `attached_context.research_scope` (no metrics or curves) |
| `inspect_country_compare` (added 2026-12-14) | `country_ids`, `indicator_id`, `weo_year` | Prompt economies, or the visible Country Compare basket (base first), WEO year and chart indicator | n/a (new tool) | `attached_context.country_compare_view`, sent only in Country Compare mode and used only when the task refers to the current view |
| `inspect_goods_partner_network` (added 2026-12-14) | `reporter_id`, `partner_limit`, `partner_code` | Prompt economies, or the visible Trade Partners reporter, partner count and pinned partner | n/a (new tool) | `attached_context.goods_partner_view`, sent only in Trade Partners mode; the pinned partner is passed as `partner_code` |
| `get_synthesis_domain_context` | `domain` | The included synthesis scopes | Yes, through `get_synthesis_scope_summary` (same plan), at the cost of one budgeted call (Quick allows 3) | `attached_context.synthesis_scope.included_domains` |
| `get_macro_series_history_summary` | `series_id` | No UI selection exists | Yes, from the `get_macro_workspace_drilldown` observation (`metrics[].series_id`, same plan) | Unchanged |
| `read_working_analysis` | `analysis_id` | Prompt (the intent requires `work_<id>`) | Yes | Unchanged |
| `run_hypothetical_portfolio_comparison` | `legs` | Prompt (the intent requires hypothetical wording) | Yes, by design | Unchanged |
| `run_risk_scenario_analysis` | `symbol_shocks[].symbol` | Prompt; portfolio symbols | Yes: prompt, or the `get_portfolio_positions_summary` observation when planned | Unchanged |
| `get_prediction_market_history_summary` | `outcome_id` (nullable) | Null uses the primary outcome | Default: yes. A specific outcome needs its id in the prompt | Unchanged |
| `fundamentals.propose_dcf_update` / `fundamentals.apply_dcf_update` | `ticker`, scenario ids / `mutation_id`, token | `fundamentals_state` / the confirmation flow | Not exposed to the model: DCF drafts take the deterministic path with server-built arguments; apply needs confirmation | n/a |
| Nullable "active selection" tools: `inspect_equity_research_context`, `run_research_scope_analysis`, `run_strategy_lab_backtest`, `inspect_commodity_curve_fundamentals`, `get_maritime_*`, `compare_prediction_markets`, `run_fundamentals_reverse_valuation`, `run_risk_contribution_analysis`, `inspect_options_structure`, `run_options_realized_implied_comparison` | Ids/symbols nullable | The context bundle Gamma builds | Yes: null keeps the active selection server-side | Unchanged |
| No-argument context tools (portfolio, research summaries, fundamentals, crypto, risk, IV, macro drilldown, commodities, news, synthesis summary) | None | — | n/a | Unchanged |

Saved research has no Operator tool that takes its id: scope analysis explicitly does not load saved objects.

Evidence: `tests/test_copilot_operator_attached_context.py` has 17 tests. They assert each identity is in the built message and absent from the rest of it, and that outputs (premiums, payoff, return series, metrics) are absent. Per gap, a model-like fake reads only the built user message and completes the real Gamma call end to end: crypto in a synthesis scope, the selected prediction contract, the Options workbench, the Strategy Lab composition, the Research scope (over HTTP, where `scope_type` arrives as an Enum), the Macro view, and the synthesis domains. The Agents SDK prompt carries the same block. With the builder disabled, 14 of the 17 fail. No live paid call was made. Live/provider-backed smoke for these domains remains open, as in the E3 closure audit.

Suites and evals, run in a clean worktree:

- **Copilot suites:** 297 passed, 5 failed (`test_copilot.py` hypothetical-portfolio ×2, 8C temporary-portfolio risk, 8D Options working analysis; the eval-harness test).
- **Script Operator eval:** 17/17 checks pass.
- **General Operator eval:** 31 cases, average 0.9083. One case fails: `hypothetical_portfolio_comparison` on the custom path.

Every one of these failures reproduces on unmodified `HEAD` in a clean checkout, so they are not regressions from this change. For the hypothetical comparison the error is "Comparison leg has no return stream: SPY": the clean checkout has no SPY history.

Follow-ups, not changed here:

- `draft_options_strategy` with `symbol=null` and no active Options context falls back to SPY (`_iv_target_symbol_from_state`), a silent default. Fixed on 2026-10-19; see the section above.
- A Script attached inside a multi-context synthesis scope is neither attached nor authorized; this follows the existing visibility predicate.

### Official guidance reviewed 2026-10-16 — Script E3 live closure

Fetched the current official [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning). `max_output_tokens` covers reasoning, visible and formatting tokens. Hitting it returns `incomplete` with reason `max_output_tokens`, possibly before any usable output. The guide recommends reserving at least 25,000 tokens for reasoning and output. The function-calling and Code Interpreter reviews of 2026-10-15 still apply.

Live investigation of the Script Operator loop found these defects, now fixed:

- **Attached Script was never sent to the model.** `_build_operator_user_message` omitted request context, so the model could not supply exact `script_id`/hashes. Decision: for `research_script_workflow` only, the user message carries `attached_context.script_state`, holding identities, hashes and canonical source capped at 8,000 characters, never run outputs or data. Instructions tell the model to use those exact ids. This is visibly attached user state, not new authority; Gamma still validates every argument.
- **Output ceiling.** Script workflows use `max_output_tokens=25_000`, per the guidance above, because a staging call carries full source (up to 64 KB) plus reasoning. Other Operator workflows keep 1,600.
- **Robustness.** The derived change summary is shortened to its 512-character limit. The opt-in usage audit retries a transient Windows rename lock and never aborts a model call on audit I/O failure. Code Interpreter wrapper hashes are recorded on the same normalized text used for exact-wrapper validation (`wrapper_hash_basis`).

Evidence: three passing live journeys, one with the default `auto` profile and two with `deep` ([audit](audits/script_e3_live_closure_2026-10-16.md)). No framework, model, tool-exposure or authority change: staged review and user acceptance remain mandatory. Finding for a future decision: `auto` resolves every Operator request to Quick (low reasoning). It sufficed once context was attached, but the policy was not evaluated for heavier Script tasks.

### Official guidance reviewed 2026-10-15 — Script E3 pending-defect fixes

Re-fetched the current official [function calling](https://developers.openai.com/api/docs/guides/function-calling) and [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter) guides. The application executes calls and owns validation, permissions and limits. Code Interpreter documents container expiry, memory tiers and rate limits but no per-execution time limit, so Gamma's 120-second Script runtime guard and the Operator's elapsed guard remain application decisions. Decisions, approved by the user on 2026-10-15:

- **Acquisition permission:** `script_acquisition_authorized` no longer treats any "add"/"combine" as permission. Unambiguous verbs (fetch/acquire/download, all inflections) authorize. Generic verbs (add, combine, load, include, retrieve, pull, import) authorize only when they refer to data nouns and not to code nouns ("add a returns column" does not). Negation covers every verb and "no new data". Ambiguity fails closed.
- **Reviewed-bundle binding:** this now applies only to the Operator's exact-run path. A user run of accepted source with a newer bundle the user chose is allowed. The Operator still cannot run reviewed code on unreviewed inputs.
- **Observation size:** Script observations are fitted under 40 KB before reaching the provider's 50 KB compaction. Samples, text, rows and diffs shrink; filenames, hashes, schemas and identities stay intact. The observation carries an explicit `bounded_for_operator` note.
- **Budget, Script only:** `script_discover` now counts as an external-provider call. A Script workflow whose prompt explicitly authorizes acquisition gets up to 4 provider calls (two datasets, discover plus inspect each). With a real streaming provider, a Script workflow gets a 180-second elapsed guard, covering the 120-second runtime plus model turns. Other workflows are unchanged.
- **Script context:** `script_state.input_snapshot_id`/`manifest_sha256` now carry the prepared next-run bundle, falling back to the selected run's. After acceptance the Operator receives the reviewed inputs, and `draft_research_script` no longer binds candidates to a stale run bundle.
- **Authority boundary unchanged (user decision):** Operator revisions after a Script exists remain staged and need user acceptance. A data-dependent "build and run" therefore completes over two turns: acquire and stage, then run after acceptance.

No framework, model or tool-exposure change. Covered by `tests/test_script_operator_e3.py`; the Script eval (17 checks) and the general Operator eval (31 cases, average 0.9093) pass.

### Official guidance reviewed 2026-10-15 — Script E3 access fix

Re-fetched the current official [function calling](https://developers.openai.com/api/docs/guides/function-calling) guide. The application executes model-proposed calls and returns their outputs; strict mode guarantees schema conformance, not authorization, so access control stays in Gamma's handlers. Defect: E3 Script handlers required `script.session_id == user_session_id`, but Strategy Lab creates Scripts under its own workspace session, so the Operator rejected every user-authored Script, including the visibly attached one ("Run this Python Script"). Decision: one shared server predicate (`script_visible_to_request`) admits a Script only when it is the Script visibly attached to the current request's Strategy Lab context or one created by the same Copilot session. Attaching a different Script grants nothing. Role, Script intent, per-operation scope, staged-revision acceptance and forbidden-authority checks are unchanged; no tool, model, runtime or framework change. Covered by `tests/test_script_operator_e3.py`.

### Official guidance reviewed 2026-10-15 — Script E4

Live lifecycle follow-up: current official Responses documentation (the `include` parameter at [Responses create](https://developers.openai.com/api/reference/resources/responses/methods/create), also indexed in [conversation-item outputs](https://developers.openai.com/api/reference/resources/conversations/subresources/items/methods/list)) and the installed OpenAI SDK both document `code_interpreter_call.outputs` for Python outputs. A real Sol journey returned files but omitted stdout because Gamma did not request that field. Add `include=["code_interpreter_call.outputs"]` to the existing one-call transport and assert it in adapter tests. No source wrapper, runtime/model, authority, retry, orchestration or execution-limit change is made; logs remain actual tool outputs rather than model summaries. Record corrected live acceptance in the Script plan. The initial failing lifecycle attempt remains retained evidence, not a successful certification.

User-selected model follow-up: the user explicitly corrected Script to **`gpt-6.1-sol`**. Fetched the current official [GPT-6.1 Sol model page](https://developers.openai.com/api/docs/models/gpt-6.1-sol), which lists Responses and Code Interpreter support. Set the local Script model and `.env.example` to that exact ID, retaining the live OpenAI runtime. Extend the adapter's stale GPT-5-only capability allowlist with this exact model only; unknown GPT-6 variants remain unavailable. Keep the current wrapper, custom Responses architecture, SDK comparison, network policy, compute and execution limits. The earlier Luna preservation note below is superseded by this explicit user instruction.

Configuration follow-up: after the user's explicit request to leave Script mock mode, rechecked the official Code Interpreter container guidance and set only the local Script runtime selector to `openai`. Keep the existing `gpt-5.6-luna`, no-network policy, 1 GiB container, 120-second guard, exact-source wrapper and Gamma authority. The opt-in configured-runtime E4 supplied-file test passes with actual isolated Python, retained structured output, validation, current-run association and numerical handoff/restart fidelity (17.12s). No framework or Copilot orchestration change is made. E3's broader live Operator acceptance and E4's weight mapping gate remain open; the former mock-runtime blocker below is historical after this explicit switch.

Fetched current official [function calling](https://developers.openai.com/api/docs/guides/function-calling) and [agent runtime comparison](https://developers.openai.com/api/docs/guides/agents) through the Developer Docs connector. Function outputs are application-provided observations; application permission, persistence and runtime responsibilities remain separate from model selection and schema compliance. Responses provides direct model/tool interaction; Agents SDK packages the application loop while retaining application control of storage, approvals and runtime integration.

Also fetched current official [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter) guidance before adding artifact-generation association evidence. Containers may be reused and contain both uploaded and generated files; Gamma must retain bytes while they remain available rather than treating citations as durable run identity.

Decision: retain Gamma's custom Responses default, optional SDK comparison, configured models/runtime and all existing limits. No new analytical opening/saving tool is exposed. The existing authorized Script input-read observation offers an optional ordinary-Python JSON example; the existing run observation adds bounded server validation of actual retained analytical bytes, with execution status, validity, provenance, limitations and truncation separately labeled. Optional serialization grants no acquisition, revision, execution, materialization or saving authority. Staged revisions and reviewed-input bindings remain unchanged. Gamma alone validates retained files and explicit UI handoffs/saves; safe previews cannot open derived analyses. The existing Code Interpreter wrapper, network policy and collection stay in place; an additive retained association flag requires a new provider file identity in the exact current run directory and excludes copied inputs. A citation to a previous container file cannot confer analytical eligibility. No evidence justifies a framework migration. E3 and E4 live acceptance remain open because the configured Script runtime is non-executing `mock_safe_preview`; see the active Script plan.

### Official guidance reviewed 2026-10-15 — Script E3

Reviewed current official [function calling](https://developers.openai.com/api/docs/guides/function-calling) and [Agents runtime comparison](https://developers.openai.com/api/docs/guides/agents). Function calling requests application execution and returns its observation to the model; strict schemas do not replace application authorization. Responses function names permit letters, digits, underscores and hyphens. The SDK packages orchestration while application storage, approval and runtime responsibilities remain application-owned.

Decision: retain Gamma's custom Responses loop, configured models, isolated runtime and registry/store authority for Script. The SDK remains the comparison path for verified native analytics; its unverified Script path explicitly returns unavailable. No framework/model migration is justified. E3 reuses E2's catalog and E1's immutable bundles. Dotted registry IDs receive double-underscore aliases only at the Responses transport boundary; permissions and traces retain registry IDs. Live HTTP 400 evidence revealed this transport defect; corrected wire calls and dispatch are verified.

Acquisition, draft/revision and execution have separate current-request checks. Agent has no Script authority. Reviewed candidates bind immutable inputs and require user acceptance; failed runs cannot rewrite/retry in the same run. Synthesis sees retained text/rows/metrics and artifact identities; safe preview receives a server-owned non-execution caveat.

E3 remains **in progress**. A bounded live journey discovered exact SPY/QQQ identities and acquired one real yfinance-backed SPY preview, then exhausted the unchanged 12,000 ms Operator elapsed guard. The configured runtime is `mock_safe_preview`, with `executes_source=false`. No complete live multi-dataset retention, isolated Python execution or output synthesis is certified. See the active Script plan for deterministic evidence and remaining gates.

#### 2026-10-14 — Strategy Lab Script extension discovery

Reviewed current official [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter) and [agent runtime comparison](https://developers.openai.com/api/docs/guides/agents) documentation for the user's Script capability inventory and extension brainstorming. Review date: **2026-10-14**.

Planning decision: retain the existing provider-neutral Script service, exact-source execution gate, copied input snapshots, server-owned permissions/persistence, custom Responses Operator default and optional Agents SDK comparison while exploring dataset bundles, typed analytical outputs and bounded experiments. Responses supplies model/tool interactions; the SDK is an optional orchestration layer, not a replacement for sandbox execution or Gamma authority. A runtime migration, dependency expansion or model change requires concrete workload evidence and acceptance tests; none is selected or implemented in this discovery pass. Official container memory tiers and ephemeral lifecycle are provider capabilities, not newly enabled Gamma features. Implementation scope remains open for user brainstorming.

Implementation follow-up: the user authorized checkpoint-based expansion. [Script checkpoints E1-E6](research_script_workspace_plan.md#expansion-checkpoints--2026-10-14) now track the work. E1 changes only ordinary-Python onboarding and copied input-bundle preparation/retention/UI; it introduces no new Operator tool, execution permission or runtime/model selection. E3 will separately evaluate visibly authorized Operator-assisted custom research against the existing role, staged-revision and exact-source evals.

#### 2026-10-06 — Market-open Options acceptance and accounting hardening

Reviewed current official OpenAI [function calling](https://developers.openai.com/api/docs/guides/function-calling), [agent runtime comparison](https://developers.openai.com/api/docs/guides/agents) and [pricing](https://developers.openai.com/api/docs/pricing). Review date: **2026-10-06**. Decision: retain the configured `gpt-6.1-sol`, custom Responses loop and optional SDK comparison; Gamma owns exposure, validation, permissions, persistence, recovery and audit state. Disable hidden SDK transport retries and expose opt-in per-attempt metering across every Responses consumer plus Script container creation. Preserve unknown charges on cancellation rather than treating missing usage as zero; keep provider storage disabled.

The market-open Options Operator gate now passes: unloaded SPY acquisition, IBKR underlying-stock 30-day historical volatility, exact compact/live/four-expiry inputs, two computed IV premiums/ratios, honest missing-IV rows and observation-grounded continuation. The Options path requests generic tick 104 on the underlying rather than relying on option-contract fields, labels the provider window/unknown estimator/date and forward-horizon mismatch, allows bounded chain initialization and retains a non-durable owning-tab result. Further fixes preserve explicit UI/ATM ticker cues, separate oil delivery month from expiration (including cache replay), calculate EIA point changes chronologically, and persist filing-summary/Script usage.

**Checkpoint 10 remains open (~94%)** for native screen-reader acceptance. Account billing now reconciles exactly: 20 default Sol calls cost $0.3542906 at standard rates, plus $0.0075 for the container, matching $0.3617906. The other 49 earlier Sol calls, two Luna calls and six October 6 calls are incentivized-tier usage; the prior delayed-posting explanation is superseded. Historical summary usage is recovered by subtraction, and there is no cancelled-call usage residual in the export. Native Windows controls are available, but Narrator did not launch into a usable window and no spoken-output capture is available. See [October 6 follow-up](audits/copilot_checkpoint10_followup_2026-10-06.md) for exact billing evidence, release checks and the native-reader acceptance checklist. Keep public-rate reservations for future requests; no account sharing settings were changed.

#### 2026-10-05 — Checkpoint 10 live acceptance; certification remains open

Reviewed current official documentation through the OpenAI Developer Docs connector: [GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol), [function calling](https://developers.openai.com/api/docs/guides/function-calling), [agent runtime comparison](https://developers.openai.com/api/docs/guides/agents), [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching), [pricing](https://developers.openai.com/api/docs/pricing), and [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter). Review date: **2026-10-05**.

Decision: preserve the user's `gpt-6.1-sol` Copilot configuration and the custom Responses default. The model selects strict authorized Gamma tools; Gamma validates arguments and owns permissions, observations, persisted recovery, approval effects and audit state. Keep the SDK comparison flag without a migration. After a DCF approval/rejection, synthesize from the persisted observations and authoritative effect with **no exposed tools**; reserve the provider-call budget before synthesis, and never reapply an effect on replay. Sol supports low/medium/high reasoning; do not route it to unsupported none/minimal profiles. Cache reads, writes and reasoning-output tokens require separate accounting. Script retains its independently configured model and network-disabled immutable-execution contract.

Live verification now covers unloaded LMT, exact 60% SPY / 40% TLT versus SPY over 252 observations, exact +100 bp / −10% risk shock, degraded Options → Macro adaptation, useful oil synthesis, Agent reviews, Options handoff/Stop/Retry with retained evidence, reconnect, and same-run DCF approve/reject after restart. Approval creates one rollback snapshot; rejection creates none; duplicate decisions return 409. Fixes address false assumption-edit detection, hypothetical routing, observation-window fidelity, bounded-output loss, approval final synthesis, sampled Options breakevens and M1–M6 indexing. Final backend **772 passed / 1 opt-in skipped**; frontend **461 passed**, typecheck/build/desktop checks and **31 browser journeys** pass. A separately invoked live isolated Script acceptance passes.

**Checkpoint 10 remains open (~94%).** Direct Options-tool historical-volatility fields remain unavailable; retained price-history RV/IV review succeeds but does not replace that tool acceptance. Native screen-reader acceptance is unverified. Copilot and Script usage is measured, but one cancelled request and a separate Fundamentals filing-summary call prevent exact total-charge reconciliation. Provider contract-label/inventory warnings and bounded latency limitations remain documented. See [Checkpoint 10 acceptance, 2026-10-05](audits/copilot_checkpoint10_acceptance_2026-10-05.md) for the complete passed/failed/blocked matrix, spend bounds and remaining certification actions. Fixtures and historical live failures are not counted as live success.

#### 2026-10-04 — User-selected Copilot model

Reviewed the official [GPT-6.1 Sol model documentation](https://developers.openai.com/api/docs/models/gpt-6.1-sol). The exact API identifier is `gpt-6.1-sol`; Responses tool calling, streaming and structured outputs are supported, including Gamma's low/medium/high reasoning profiles.

Decision: at the user's explicit request, set `GAMMA_COPILOT_MODEL=gpt-6.1-sol` in the local configuration and `.env.example`. Keep the existing Responses runner, optional SDK path, server permissions and approval contract. This is a user-selected configuration override, not an eval-certified baseline migration. No live API request was made; Checkpoint 10 remains open. Restart the backend to load the model setting.

#### 2026-10-04 — Options continuity hardening

Reviewed current official [Conversation state](https://developers.openai.com/api/docs/guides/conversation-state) and [Agent runtime comparison](https://developers.openai.com/api/docs/guides/agents). Responses supports app-managed replay; SDK orchestration does not remove the application's obligation to preserve the evidence and authority of a request.

Decision: retain Gamma's custom Responses default and optional SDK runner. Repair app-owned state continuity rather than migrating runtimes or provider storage. Options retains a session-local editable draft across view unmounts; navigation freezes the surface/session/workbench evidence together. Context identity includes marks, payoff, Greeks, sizing, RV/IV values and surface data, not just leg identifiers. Retained evidence is explicitly described as a snapshot. Dedicated-tab Retry replays the persisted request context, scopes, profile and Agent/Operator role in a new run; it does not resume an approval or silently switch to today's selected entity. Missing original evidence blocks Retry. Server validation, permissions and persistence remain authoritative.

Browser regressions cover Options → Copilot → Options, symbol invalidation, background-provider updates and Operator retry. These use deterministic fixtures and the real Svelte views/store request path. Live IBKR/OpenAI certification remains open; this pass does not change the completion percentage or certify Checkpoints 9/10.

Acceptance: 454 frontend tests, 17 focused IV-grounding/provider-diagnostics backend tests, TypeScript typecheck and production build passed. Eight browser checks passed, including the actual app shell restoring an older Macro conversation after an explicit Options handoff, and preserving user edits to a temporary Copilot option set rather than reapplying its initial inputs on remount. Options and Copilot screenshots were inspected at 1440, 1200 and 800 px; no page runtime errors occurred in those fixture journeys. Options handoff scope remains selected across automatic conversation refresh and is released by explicit conversation selection or New chat. Draft restoration is session-local, not app-restart persistence. No live broker/model calls were used. Existing Svelte accessibility/unused-export build warnings remain.

## Start Here

Gamma's Copilot should become a broad **agentic research assistant** that can use Gamma's research surfaces intelligently, not a DCF-specific assistant and not a trading/execution agent.

Before implementing changes, read:

- [`../roadmap.md`](../roadmap.md) for the core product boundary and current Workstream 1 / Workstream 7 direction.
- [`provenance_expectations.md`](./provenance_expectations.md) for source, freshness, and transformation expectations.
- [`design_principles.md`](./design_principles.md) before changing the Copilot UI.
- [`research_script_workspace_plan.md`](./research_script_workspace_plan.md) before changing Operator script drafting, Script-mode materialization, hosted runtime behavior, source revisions, or script-run permissions.

Relevant current code:

- `src/application/copilot_service.py`: current Copilot context builders, tool registry, tool execution, persistence handoff.
- `src/services/openai_copilot_provider.py`: current Responses API provider wrapper and structured research-card output.
- `src/models/copilot.py`: Copilot request/result/session/memo models.
- `src/models/copilot_context.py`: compact context contract and read-only safety metadata.
- `src/models/platform_boundary.py`: app-wide read-only boundary.
- `src/api/routes/copilot.py`: Copilot card, stream, sessions, and memo routes.
- `src/services/copilot_store.py`: local session, turn, context snapshot, and memo persistence.
- `src/api/routes/fundamentals.py`: example of a domain that already has local state-changing research routes for DCF save/snapshot.
- `src/application/fundamentals_service.py`: DCF materialization, saving, snapshots, reverse valuation, peers, and reference/filing context.

## Product Intent

The target is a **Gamma research agent**:

- It can understand broad research requests such as "Research NVDA", "what is going on in oil?", or "is my portfolio exposed to a rate shock?"
- It can decide which Gamma domains are relevant and how deep to go in each one.
- It can run analyses through typed Gamma tools across Equity Research, Strategy Lab, Risk, Options, Fundamentals, Macro, Commodities, Prediction Markets, Crypto, Portfolio, Sealanes, and item-level news.
- It can fetch limited outside context, such as recent news, analyst expectations, transcripts, filings, and official events, through approved read-only adapters.
- It can save research sessions, source snapshots, DCF/model snapshots where applicable, memos, and final reports.
- It can propose local research-state edits and apply them only after explicit user confirmation.

It should not:

- place, modify, cancel, or route orders;
- rebalance a portfolio;
- submit wallet transactions, sign messages, or connect wallets;
- execute unrestricted or host-integrated user code; the only approved exception is the isolated Research Script Workspace contract, which grants no Gamma, host, credential, broker, wallet, network, or execution authority;
- browse the UI visually as its primary mechanism;
- use unrestricted web browsing as a default substitute for provider adapters;
- hide unsupported data gaps behind confident prose.

## Two Copilot Roles

Copilot should develop into two related roles. They are not separate products and the user should be able to move between them naturally, but they imply different orchestration, permission, and UI expectations.

### 1. Research Agent

The Research Agent is the context-bounded interpretation role. It helps form, structure, and challenge a thesis from the context the user supplied or selected. It identifies supporting evidence, counter-evidence, missing data, and outputs an opinion, explanation, thesis, memo, or report without operating the app on the user's behalf. It may call the read-only tools registered for the selected domain, including that domain's `run_*` analyses, and may draft an idea that applies only after the user accepts it. It does not plan, resolve new entities by name, create working analyses, draft or run Scripts, or apply changes (owner decision, 2026-11-27).

Examples:

- "Is the market underpricing oil disruption risk?"
- "Research NVDA into CPI/Fed week."
- "Compare AI crypto tokens against AI equities."
- "Does this prediction market disagree with macro data?"

Expected behavior:

- read and synthesize the current surface, selected scopes, and other context already attached to the turn;
- separate source-backed claims from model-inferred claims;
- make disconfirming evidence and missing data explicit;
- produce concise thesis structures, memos, and reports;
- do not load missing entities, run analytical workflows, or create/modify app working state;
- explain when the question cannot be answered from the supplied context and offer an Operator workflow instead of silently escalating its own authority;
- avoid changing durable local research state unless the user explicitly asks for an artifact to be saved.

This role can remain mostly compatible with the current context, synthesis, session trace, and report path. The selected role is an authority ceiling: an Agent turn must not silently become an Operator turn.

### 2. Research Operator

The Research Operator can run Gamma workflows on the user's behalf. It may still help form a thesis, but its distinguishing behavior is that it chooses and runs appropriate app-native tests, simulations, and local research-state workflows, then produces a traceable report the user can read before making any real-world decision.

Examples:

- adjust DCF assumptions, show the diff, and apply only after confirmation;
- run reverse valuation and compare implied expectations to current model assumptions;
- run portfolio/risk stress tests for a rate shock, oil shock, or drawdown scenario;
- build hypothetical or saved research portfolios and compare them to benchmarks;
- run Strategy Lab backtests over imported return streams or Gamma object compositions;
- draft a transparent Python research script, materialize it into Strategy Lab, and run it only when the user explicitly invokes the isolated Script workflow;
- compare options implied moves, realized volatility, macro event context, and fundamentals for a single-name event;
- save a final memo or report with tool traces, sources, warnings, and generated artifacts.

Expected behavior:

- produce a structured plan before non-trivial operation;
- call typed Gamma tools rather than visually clicking the UI as the primary mechanism;
- resolve and load entities or analytical inputs even when they are not already active in the UI;
- create session-scoped working objects, set temporary assumptions, and run bounded read-only analyses automatically when they fit the request;
- create an isolated Script draft only for an explicit Operator Script request; after materialization, preserve user-controlled canonical source and stage any later Operator revision as a visible diff;
- inspect each tool result, revise parameters or choose another authorized tool, and continue until it can answer or reaches a declared stopping condition;
- draft durable local research-state changes automatically, but apply them only under the active confirmation policy;
- preserve source refs, warnings, tool traces, and before/after diffs;
- synthesize the final user-facing conclusion from the actual tool outputs, rather than returning a generic execution summary;
- materialize relevant results in Gamma's corresponding tab or working state where useful, and navigate the UI only as a convenience after the authoritative backend action has run.

The Research Operator is the stronger justification for Agents SDK or a hybrid orchestration layer because it needs a genuine model-tool-model loop, resumable run state, progress streaming, approval interruptions, trace inspection, and evals for whether it selected appropriate tests. Even if Agents SDK is adopted, Gamma's backend remains the authority for permissions, execution, persistence, and the read-only product boundary.

### Authority And Interaction Contract

The two roles are differentiated by authority, not by how verbose or capable the model sounds:

| Capability | Research Agent | Research Operator |
|---|---|---|
| Interpret attached/current Gamma context | Yes | Yes |
| Produce analysis, opinions, theses, and reports | Yes | Yes |
| Acquire an entity that is not loaded | Not through entity resolution or planning; disclose the missing context and offer Operator. The selected domain's read-only tools may still fetch provider data the tab has not loaded, such as a macro series or a ticker named in an Equity Research prompt | Yes, through entity-addressable Gamma tools |
| Run DCF, risk, portfolio, options, or strategy workflows | Only the read-only `run_*` analyses registered for the selected domain, on demand; no working analyses, DCF proposals or Script | Yes |
| Set temporary/session-scoped analytical inputs | No | Yes, automatically and visibly |
| Adapt the plan after observing tool output | No plan; at most five tool-using model turns within the selected domain | Yes, within budgets and the action registry |
| Persist a new artifact explicitly requested by the user | Yes | Yes |
| Draft a change that applies only after the user accepts it | An idea drafted from context | Ideas, DCF updates and Script revisions |
| Change existing durable research state | No | Only through the applicable confirmation policy |
| Trade, rebalance, route orders, mutate accounts/wallets, or execute unrestricted/host code | Never | Never; Operator may use only the isolated Script Workspace contract |

An explicit Operator request authorizes app-native research work within the selected scopes and the registry's limits; it does not authorize real-world execution. If the user is in Agent mode and asks for work that requires operating Gamma, Copilot should explain the required workflow and offer a visible transition to Operator. It must not hide the authority change.

### Reference Operator Workflow: “What Is The Fair Value Of LMT?”

When this request is made in Operator mode, `LMT` does not need to be preloaded. The intended workflow is:

1. Resolve `LMT` to a supported instrument and acquire the required provider-backed company, filing, market, and valuation context through Gamma services.
2. Create or reuse a session-scoped Fundamentals/DCF working object without silently saving it as durable user state.
3. Inspect data availability and quality, select an appropriate valuation workflow, and expose any defaults or temporary assumptions it introduces.
4. Run the DCF, reverse valuation, sensitivity, or related authorized tests needed to answer the question.
5. Inspect the results and adapt: for example, change a temporary assumption, request an additional sensitivity, or stop with a typed degraded state when evidence is insufficient.
6. Produce a fair-value estimate or range grounded in the tool results, with assumptions, provenance, warnings, and the distinction between reported inputs and model judgment.
7. Optionally open/materialize the resulting DCF in Fundamentals. Persisting edits to an existing saved DCF remains confirmation-gated.

The same contract applies to portfolio composition, risk scenarios, options analyses, Strategy Lab runs, and other tab-owned research capabilities. A tool's analytical depth is limited by its owning tab/service, but the Operator must be able to acquire inputs, invoke it, react to its results, and complete the workflow without requiring the user to pre-stage every screen.

### Reference Operator Workflow: “Draft And Run A Moving-Average Strategy”

When this request explicitly invokes the Script workflow in Operator mode, the intended flow is:

1. Resolve the supported instrument and acquire provider-backed historical data through Gamma services.
2. Create a copied, read-only input snapshot plus provenance manifest.
3. Create a session-ephemeral Python draft with an immutable source revision and SHA-256 hash.
4. Materialize the draft into `Strategy Lab / Script`; do not silently save a durable strategy.
5. If the user requested execution, run that exact revision in the approved isolated runtime and return the outputs as observations.
6. Persist logs, tables, images, files, warnings, usage, source refs, and provider diagnostics in Gamma-owned storage before the provider container expires.
7. Synthesize the result from the actual run outputs. Any later Operator code change is a staged revision, while the visible canonical source remains user-controlled.

This workflow grants no local shell, Gamma API, environment, credential, TWS/IBKR, account, wallet, order, host-filesystem, or outbound-network authority. The detailed contract and delivery status live in [`research_script_workspace_plan.md`](./research_script_workspace_plan.md).

## Core Design Principle

The agent should "use the app" by calling app-native tools, not by clicking the UI.

Preferred model:

```text
User request
  -> resolve role, intent, entities, and authority
  -> create a bounded Gamma-owned run and working-analysis state
  -> model proposes a typed plan or next tool call
  -> Gamma validates permission, schema, context, and budget
  -> app-native backend tool executes
  -> result returns to the model
  -> model adapts, calls another authorized tool, stops for approval, or finishes
  -> final synthesis from actual tool results with citations/warnings
  -> saved session/memo/report
  -> optional app materialization or confirmed durable local state change
```

The loop is complete only when tool results are returned to the model as observations and the model can choose the next authorized step. A deterministic prewritten sequence can remain a fallback or a workflow primitive, but it is not by itself the desired Research Operator.

Avoid:

```text
User request
  -> model directly controls UI
  -> hidden clicks / fragile DOM state
  -> untyped side effects
  -> weak audit trail
```

UI navigation can still exist as a convenience action, such as opening the Fundamentals DCF view after a DCF analysis. It should not be the authority for analysis execution.

## OpenAI References

### Standing Review Rule

Before any material Copilot architecture, orchestration, tool, approval, run-state, model-routing, or related documentation change, the implementing agent must refresh the current official OpenAI guidance. Prefer the OpenAI Developer Docs connector when available; otherwise use only official `developers.openai.com` pages. Record the review date, URLs, and resulting decision in this section or the decision log below. These notes are a dated snapshot, not permanent API truth.

Do not switch frameworks or models solely because a newer option exists. Compare the current Responses API and Agents SDK guidance against Gamma's required loop, permission invariants, persistence model, eval results, latency, reliability, and cost.

### Official Guidance Re-Reviewed 2026-09-06 — Checkpoint 8 Completion

Revalidated on **2026-10-04** through the OpenAI Developer Docs connector: [Agents SDK](https://developers.openai.com/api/docs/guides/agents/sdk), [running agents](https://developers.openai.com/api/docs/guides/agents/running-agents), [results and state](https://developers.openai.com/api/docs/guides/agents/results), [guardrails and human review](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals), [orchestration](https://developers.openai.com/api/docs/guides/agents/orchestration), [tracing](https://developers.openai.com/api/docs/guides/agents/integrations-observability), and [strict function calling](https://developers.openai.com/api/docs/guides/function-calling). Decision unchanged: Responses handles model/tool observations and streaming in the default runner; the optional SDK may manage the loop, but Gamma owns validation, permissions, local state and approvals. No framework, model, key or permission expansion is warranted by Checkpoint 8 retention or Checkpoint 9 interruption work. This review also governs the 2026-10-04 Checkpoint 9 completion: Gamma persists the original run checkpoint and approval state, streams continuation through the shared lifecycle, and prevents committed-effect replay independently of either runner.

Fetched the current official [Agents SDK / Responses comparison](https://developers.openai.com/api/docs/guides/agents) through the OpenAI Developer Docs connector. Responses is appropriate when the application owns the loop and state; the SDK can manage the loop while the server still owns tools, persistence and approval decisions.

Decision: retain the custom Responses default and optional Agents SDK path. Finish app-native exact-input analyses and retain their typed evidence in Gamma; do not migrate frameworks, models, or provider conversation storage. Both runners must carry the current server-owned request/session to retained-evidence reads. Existing API configuration is authorized for reuse and unchanged. Durable promotion remains dependent on Checkpoint 9's reusable confirmation/resume contract. In-app visual testing is explicitly deferred at the user's request; automated backend, SSR component and contract checks remain required.

### Official Guidance Re-Reviewed 2026-09-06 — Checkpoint 8H Research Scope

Reviewed the current official [Agents SDK versus Responses API](https://developers.openai.com/api/docs/guides/agents#agents-sdk-vs-responses-api) through the Developer Docs connector. Decision: keep the custom Responses loop and optional SDK runner; Gamma owns exact input validation, provider execution, observation compaction, retention and materialization in both. The new strict `run_research_basket_analysis` action preserves the legacy active-scope tool's compatibility while rejecting implicit inputs, duplicate symbols, invalid weights and out-of-bounds windows. Exact-basket analytics remain in ResearchService; no SDK migration, model change, key change or additional authority is needed. Existing key reuse remains authorized.

### Official Guidance Re-Reviewed 2026-09-05 — Domain Routing Reliability

Re-read the official [function-calling flow](https://developers.openai.com/api/docs/guides/function-calling#the-tool-calling-flow) and [Agents SDK versus Responses API](https://developers.openai.com/api/docs/guides/agents#agents-sdk-vs-responses-api) through the Developer Docs connector. Decision: fix the shared Gamma-owned company preflight, retaining the custom Responses default and optional SDK loop. A multi-leg portfolio or imported Strategy Lab result does not require one primary SEC issuer. Plain macro/news/commodity requests must not acquire an issuer from generic prompt words. Named-company and explicit equity requests retain identity validation and ambiguity stops. No framework, model, key, tool permission, or durable-state change is justified by this routing defect.

### Official Guidance Re-Reviewed 2026-09-05 — Checkpoint 8G Prediction Comparisons

Reviewed the current official [Function calling](https://developers.openai.com/api/docs/guides/function-calling) and [Agents SDK / Responses comparison](https://developers.openai.com/api/docs/guides/agents) pages through the OpenAI Developer Docs connector.

Decision: keep the existing custom Responses loop and optional Agents SDK runner. This slice adds an app-native strict-schema analytical action, not new orchestration. Gamma validates the exact venue-prefixed IDs, range, and nullable resolution, executes the existing read-only comparison service, and owns persistence and non-durable materialization. The model receives compact per-contract statistics, pair analytics, coverage and warnings; chart geometry stays in the seven-day working record so it cannot crowd useful evidence out of either runner's observation budget. No framework, model, credential or authority change is needed. The existing key was authorized for reuse and remains unchanged.

### Official Guidance Re-Reviewed 2026-09-04 — Checkpoint 8F Strategy Lab Inputs

- [Compare the Responses API and Agents SDK](https://developers.openai.com/api/docs/guides/agents#compare-the-responses-api-and-agents-sdk): Responses remains the direct primitive for application-owned custom workflows and loops; the Agents SDK is the higher-level option when the application benefits from managed orchestration, handoffs, streaming, and traces.

Resulting decision:

- Keep Gamma's custom Responses loop as the default and the Agents SDK as the feature-flagged comparison. Exact Strategy Lab inputs and temporary assumptions are Gamma-owned analysis and materialization state, so this slice does not justify an orchestration or model migration.
- Add one strict automatic read-only `run_strategy_lab_portfolio_backtest` action. The model may provide explicit signed listed-market legs, benchmark, lookback, and minimum overlap; Gamma validates them, resolves only exact identifiers, and runs the existing Strategy Lab composition service.
- Persist exact inputs, metrics, alignment diagnostics, leg contributions, provenance, warnings, and explicit zero-cost/no-slippage/no-rebalancing assumptions in `copilot.working-analysis.v1`. Provider response state is not authoritative.
- Materialize non-durably into Strategy Lab / Composer as `copilot.strategy-lab-working-analysis.v1`. The visible module and editable composer stay session-ephemeral and expose no save, rebalance, order, or trading authority.

### Official Guidance Re-Reviewed 2026-09-04 — Checkpoint 8E Option-Set Drafts

- [Compare the Responses API and Agents SDK](https://developers.openai.com/api/docs/guides/agents#compare-the-responses-api-and-agents-sdk): the Responses API remains appropriate when the application owns custom loops and branching; the Agents SDK adds a managed run lifecycle, resumable state, approvals, and built-in traces.

Resulting decision:

- Keep Gamma's custom Responses loop as the default and the Agents SDK as the feature-flagged comparison. Option-set drafting is an application-owned typed state/materialization problem and does not justify an orchestration migration.
- Add one strict `draft_options_strategy` action under the existing sequential registry. The model may supply exact underlying, expiry, strike, side, ratio, and collection settings; Gamma validates them, resolves only exact normalized provider contracts, and refuses nearby-contract substitution.
- Persist provider-priced legs, requested inputs, collection/quality metadata, pricing assumptions, warnings, and provenance in `copilot.working-analysis.v1`. Provider response state is not the authoritative option-set record.
- Materialize only into Options / Strategies as `copilot.options-strategy-working-analysis.v1`. The visible draft is session-ephemeral and unsaved, and it exposes no save, order, staging, or trading authority.

### Official Guidance Re-Reviewed 2026-09-04 — Documentation Alignment

- [Responses create reference](https://developers.openai.com/api/reference/cli/resources/responses/methods/create): application-defined custom tools retain typed input/output contracts, while tool choice and provider streaming remain separate from application execution and durable state ownership.
- [Latest model guidance](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.5): the Responses API remains the recommended primitive for reasoning, tool use, and multi-turn work; custom tools connect an application to its own systems, and Agents SDK patterns remain available for agentic applications.
- [Containers create reference](https://developers.openai.com/api/reference/cli/resources/containers/methods/create): hosted containers have explicit expiration and network-policy controls, including disabled or allowlisted egress.

Resulting decision:

- No architecture, framework, or model change is required by this documentation refresh. Keep Gamma's custom Responses loop as the default and the Agents SDK as a feature-flagged comparison under the same action registry.
- Keep Gamma's server authoritative for tool exposure, validation, permissions, budgets, provider access, working state, approvals, persistence, materialization, and terminal truth. The model may choose only among the app-native tools Gamma authorizes.
- The shipped Research Script Workspace remains consistent with current container controls: containers are ephemeral, outbound network stays disabled, inputs and exact source revisions are copied in, and Gamma immediately retains typed outputs and provenance outside provider state.
- Continue using Gamma's evals, reliability, latency, cost, and permission invariants for any future framework or model migration; recency alone is not a migration reason.

### Official Guidance Re-Reviewed 2026-09-04 — Stateless Tool Continuation

- [Function calling — handling function calls](https://developers.openai.com/api/docs/guides/function-calling#handling-function-calls): preserve the prior response output items in order, append `function_call_output` items keyed by `call_id`, and send the combined input back to Responses. The request examples represent `function_call` input with `type`, `id`, `call_id`, `name`, and `arguments`, without the response-only completion status.
- [Responses create reference](https://developers.openai.com/api/reference/cli/resources/responses/methods/create): the response form of a function call can include a top-level `status`; the create-input schema is the authority when serializing a stateless continuation.

Resulting decision:

- The 2026-09-04 live diagnostic captured the previously missing provider parameter: `input[1].status`. Gamma had converted SDK response objects into plain dictionaries and replayed the output-only top-level `status`, which the create endpoint rejected.
- Keep the stateless sequence and every output item, including encrypted reasoning content, but remove only the top-level response `status` while normalizing output items into create-input dictionaries. Keep `function_call_output` construction and Gamma-owned tool execution unchanged.
- This is a transport-schema correction, not a reason to enable provider storage, switch orchestration frameworks, change models, or alter Gamma's server authority.

### Official Guidance Re-Reviewed 2026-09-03 — Tool-Continuation Failure Diagnosis

Context: the 2026-09-03 fix-verification audit saw both bounded Copilot attempts succeed on the initial Responses call, complete `run_options_realized_implied_comparison`, then fail with a 4xx on the continuation. Gamma runs with `GAMMA_COPILOT_STORE_RESPONSES=false`, so the working hypothesis was that replayed reasoning items were unresolvable without stored state.

_Historical diagnosis: the 2026-09-04 stateless-tool-continuation review above supersedes its replay-verbatim conclusion after the provider exposed the exact rejected parameter._

- [Reasoning models](https://developers.openai.com/api/docs/guides/reasoning): under `store: false` the Responses API returns `encrypted_content` on reasoning items **by default**, and the caller must preserve and replay every output item. The `include: ["reasoning.encrypted_content"]` request parameter is legacy back-compat and is no longer required.
- [Conversation state](https://developers.openai.com/api/docs/guides/conversation-state): `previous_response_id` is only valid against stored responses; a stateless exchange must replay the full item sequence in order.

Resulting decision:

- The hypothesis was **rejected**. `_continuation_output_items` already replays every output item verbatim, preserving `encrypted_content`, and `previous_response_id` is already gated on `_store_responses(request)`. No architectural or framework change is warranted on current guidance.
- The upstream `error.code` and `error.param` were never rendered, so the audit could locate the failure point but not its cause. `param` identifies the exact rejected input item and `code` names the violated rule, and both are provider metadata rather than prompt content. Surface them alongside the status and request id.
- Attach a continuation-context warning naming the turn, the replayed input-item count, the tool-result count, and the recent tool names, so a first-call failure and a replay failure are distinguishable without provider-side logs.
- Do **not** speculatively restructure the replay, drop reasoning items, or switch to a stored-response exchange. The next live audit should capture `code`/`param` and drive the fix from that evidence.
- Gamma's server remains the authority for tool exposure, validation, permissions, persistence, and terminal truth. Nothing here grants the model new authority.

### Official Guidance Re-Reviewed 2026-09-01 — Repository Audit Skill

- [Build skills](https://developers.openai.com/codex/build-skills): repository-scoped skills live under `.agents/skills`, use `SKILL.md` as their required instruction surface, and may add focused references, scripts, and UI metadata while keeping instructions progressively disclosed.

Resulting decision:

- Add `.agents/skills/gamma-usability-check` as a repository-local, audit-only QA workflow. It may drive Gamma's UI because the product interface is the object under test, but it is external to Gamma's Copilot execution architecture and grants no authority to the in-product model.
- Keep Gamma's server as the authority for Copilot tool exposure, validation, provider access, permissions, persistence, approvals, and audit state. The skill does not alter the action registry, model routing, orchestration framework, or read-only product boundary.
- Limit skill-authored repository changes during an audit to the usability report, its index entry, and selected supporting evidence. Findings remain recommendations with acceptance criteria; remediation requires a separate task.

### Official Guidance Re-Reviewed 2026-09-01

- [Responses create reference](https://developers.openai.com/api/reference/cli/resources/responses/methods/create): application-defined custom tools retain typed input schemas while tool selection remains separate from application execution and state ownership.

Checkpoint 8D architectural decision from the 2026-09-01 review:

- Keep `run_options_realized_implied_comparison` behind Gamma's existing strict action registry and IV service. The model may select the authorized tool and provide schema-valid arguments; Gamma remains responsible for validation, provider access, complete output capture, lifecycle state, and tab materialization.
- Create `copilot.options-working-analysis.v1` only when the user explicitly requests an Options/IV/realized-versus-implied workflow. A comparison invoked as supporting evidence for an unrelated workflow must not silently create an extra Options working object.
- Persist the exact bounded comparison rows, requested depth and market-data mode, quality, warnings, provider, origin, and source ids in Gamma-owned session state. Provider response state is not the authoritative copy.
- Materialize only into the existing Options / Realized vs IV surface as visibly temporary, non-durable state. Opening may hydrate the selected symbol's read-only Options context, but it cannot save an option set, place an order, or acquire trading authority.
- No framework or model migration is justified by this slice. The custom Responses loop remains the default and the Agents SDK remains the feature-flagged comparison under the same server-owned authority contract.

### Official Guidance Re-Reviewed 2026-08-31

- [GPT-5.6 Luna model](https://developers.openai.com/api/docs/models/gpt-5.6-luna): the exact `gpt-5.6-luna` model supports Responses, function calling, structured outputs, and Code Interpreter, with the reasoning levels needed by Gamma's existing profiles.
- [Latest model guidance](https://developers.openai.com/api/docs/guides/latest-model): model choice remains workload- and eval-dependent even when a newer family is available.

Resulting decision:

- At the user's direction, `gpt-5.6-luna` is now the one active default across Copilot, the Operator/Agents path, Research Script Code Interpreter, and Fundamentals summaries. Existing Quick/Standard/Deep reasoning-effort policy remains server-owned and observable.
- This is a model/configuration migration, not an orchestration migration. Gamma's custom Responses loop remains the default, the Agents SDK remains feature-flagged, and the same strict action registry, sequential authorization, permissions, persistence, approvals, and audit contracts apply.
- The Research Script adapter keeps exact source/input hash gates, network-disabled containers, typed terminal states, immediate artifact retention, and server-owned output provenance. Luna text-token cost estimates are labeled as estimates and exclude hosted-tool charges.
- Verification: 30 affected Script/runtime/Agents smoke tests and 4 focused Copilot model-policy checks passed; 386 frontend tests, typecheck, and production build passed. An opt-in real-provider smoke and a browser-level Luna Code Interpreter run both passed; the latter retained CSV/SVG artifacts with authenticated rendering and OpenAI provenance.
- This review supersedes the older active-default guidance in the dated 2026-08-29 notes. Those notes remain below as implementation history.

### Official Guidance Re-Reviewed 2026-08-29

- [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter): the hosted tool writes and runs Python in a sandboxed container, accepts uploaded files, and can generate files/images. Containers are ephemeral, so Gamma must persist source, manifests, run metadata, and retained outputs independently.
- [Function calling](https://developers.openai.com/api/docs/guides/function-calling): Script draft/run actions remain strict application-defined tools with `additionalProperties: false` and every property required, using nullable types for optional values.
- [Responses create](https://developers.openai.com/api/reference/resources/responses/methods/create): the Responses request owns model/tool selection and returns typed output items. Gamma continues to own tool exposure, sequential observations, permissions, validation, persistence, and terminal truth.

Installed SDK review: `openai==2.38.0`. The inspected package supports `responses.create`, `responses.cancel`, `containers.create`, `containers.files.create`, `containers.files.list`, and `containers.files.content.retrieve`, along with Code Interpreter output items and container-file annotations. OpenAI SDK and Responses types remain confined to the provider adapter. Synchronous v1 Research Script execution does not claim provider cancellation support; Gamma records the honest capability and reconciles late results after a local terminal cancellation.

Research Script Workspace architectural decision from the 2026-08-29 review:

- Approve the narrow Workstream 2A exception documented in [`research_script_workspace_plan.md`](./research_script_workspace_plan.md): Operator may draft and explicitly run Python only through the Strategy Lab `Script` workflow.
- Use a provider-neutral runtime contract. `MockResearchScriptRuntime` lands first; OpenAI Code Interpreter is the preferred first real adapter only if the exact-source/hash spike passes.
- Keep source revisions, input snapshots, runs, outputs, limits, permissions, and audit state Gamma-owned. Provider container/response state is transport metadata, not the authoritative record.
- Treat containers as ephemeral and download retained files into Gamma-owned storage immediately. Expired containers are recovered by replaying the same immutable revision and input snapshot in a new container.
- Keep outbound network disabled and acquire external data through Gamma's provider adapters. Do not expose provider credentials, Gamma APIs, localhost, TWS/IBKR, accounts, wallets, host files, or environment variables to the runtime.
- Keep the current custom Responses Operator as the default control plane and the Agents SDK as the feature-flagged comparison. No framework or default-model switch is justified by the Script Workspace.
- Preserve user edit authority after materialization: Operator-created follow-up changes are staged revisions or diffs, never silent canonical-source overwrites.
- Keep Gamma's configured `gpt-5.4` default. Its published capability supports Code Interpreter; the adapter capability-checks the configured provider/model and keeps the mock runtime when unsupported instead of silently selecting another model.
- Approve `strategy_lab.draft_research_script` and `strategy_lab.run_research_script` as the only new Script action ids. `run_strategy_lab_backtest` remains unchanged. Draft requires an explicit Script workflow; run requires an explicit current-turn execution request plus exact script, revision, snapshot, source-hash, and manifest-hash arguments.
- Extend `copilot.working-analysis.v1` with `copilot.strategy-lab-script-working-analysis.v1`, materialized non-durably to Strategy Lab / Script. The visible canonical editor, staged accept/reject controls, and stale-parent conflicts remain Gamma-owned.
- App-native input acquisition may copy only supported bounded data (v1: configured symbol history) into the immutable snapshot. Unsupported acquisition produces explicit warnings and never grants runtime network, shell, package, broker, account, wallet, order, credential, localhost, or host-filesystem authority.
- Verification on 2026-08-29: 12 Script Operator tests passed inside the combined `55 passed, 1 skipped` Script/API suite and again in a focused `12 passed in 2.37s` rerun; 14 selected existing action/permission/store/custom-loop regressions passed; the Script-specific eval passed all 12 checks; the retained Operator eval passed all 31 deterministic outcomes with average score `0.9092741935483871`; 384 frontend tests, typecheck, and production build passed. The retained eval harness now forces mock/sample providers unless a live flag is explicit. A broader `tests/test_copilot.py` run retained seven unrelated current-worktree failures in legacy entity/intent, elapsed-budget, and external-context cases (`132 passed, 7 failed`); none exercises the Research Script action/runtime/permission/materialization family, and this scoped implementation did not modify those expectations.

### Official Guidance Re-Reviewed 2026-08-25

- [Latest model guidance](https://developers.openai.com/api/docs/guides/latest-model): GPT-5.6 is the current documented production baseline family, but model migration still requires Gamma's representative quality, latency, reliability, and cost evals rather than an alias-only change.
- [Conversation state](https://developers.openai.com/api/docs/guides/conversation-state): Responses supports provider-managed continuation through Conversations or `previous_response_id`; response storage has provider retention consequences, so Gamma-local session, working-analysis, approval, and recovery records remain authoritative and must work with provider storage disabled.
- [Function calling](https://developers.openai.com/api/docs/guides/function-calling): strict schemas remain recommended; object schemas require `additionalProperties: false` and every property marked required, with nullable types for optional values. Disabling parallel tool calls remains appropriate when each observation can change the next authorized decision.

Checkpoint 8 architectural decision from the 2026-08-25 review:

- Keep the Gamma-owned custom Responses loop as the default and the Agents SDK as a feature-flagged comparison. This checkpoint adds no framework or default-model migration because the working-analysis problem is application authority and state ownership, not provider orchestration novelty.
- Keep `parallel_tool_calls=false` semantics for the adaptive Operator path. Entity acquisition, analytical output, warnings, and temporary materialization can change the next bounded decision and therefore remain sequential observations.
- Treat provider conversation/response state as optional transport continuation, never as Gamma's only working-state copy. `copilot.working-analysis.v1` is persisted locally with entity identity, inputs, outputs, sources, context fingerprint, lifecycle timestamps, and typed owning-tab materialization.
- Opening a working analysis may set temporary visible UI state, but it does not save or mutate a durable DCF. Existing durable Fundamentals changes remain behind the server-owned confirmation contract.

Natural-language entity-resolution addendum from the same 2026-08-25 review:

- [Function calling](https://developers.openai.com/api/docs/guides/function-calling) confirms the application-defined boundary used here: the model may select a strict function and supply schema-valid arguments, while the application executes the lookup and returns the observation. Gamma therefore uses one forced, strict `propose_equity_entity` function call only as a semantic proposal for natural company names.
- The proposal is not canonical identity. Gamma validates the proposed ticker and legal issuer name against the existing SEC Fundamentals reference adapter, records the proposal and authoritative candidates separately, and injects a ticker into Operator context only after one unique match is established.
- Explicit user tickers and the active server-owned Fundamentals ticker bypass the model proposal. Deterministic plan previews use SEC name search without spending a model call. Ambiguous issuer/share-class matches produce a typed `entity_disambiguation` plan with zero analytical tool budget and require an explicit ticker before the run can continue.
- The preflight follows the selected provider-storage policy, uses `parallel_tool_calls=false`, records its provider usage in the terminal run, and grants no new tool, mutation, trading, order, account, wallet, portfolio, or arbitrary-code authority. No framework or default-model change was justified by this addition.

Checkpoint 8C working-state addendum from the same 2026-08-25 review:

- [Responses create reference](https://developers.openai.com/api/reference/cli/resources/responses/methods/create) continues to define function tools as application-supplied custom code with typed inputs and outputs. Gamma therefore keeps portfolio construction, Risk execution, validation, persistence, and materialization in app-native services; the model only chooses among authorized strict tools and supplies arguments.
- Provider response continuation remains optional transport state. The exact temporary legs, normalized weights, shocks, observations, sources, and lifecycle timestamps are merged into one Gamma-owned `copilot.working-analysis.v1` record and replay without `previous_response_id` or provider storage.
- No framework or default-model switch was justified. The custom Responses loop remains the default and the Agents SDK remains the feature-flagged comparison; both call the same registry handlers and working-analysis decorator. Risk materialization is a typed temporary view in the existing Risk tab, never a saved portfolio, rebalance, order, or trading action.

### Official Guidance Re-Reviewed 2026-07-30

- [Build agents and compare the Responses API with the Agents SDK](https://developers.openai.com/api/docs/guides/agents#compare-the-responses-api-and-agents-sdk): Responses is appropriate when the application owns a custom loop; the Agents SDK provides a built-in lifecycle for bounded workflows, sessions, guardrails, approvals, traces, and orchestration.
- [Running agents](https://developers.openai.com/api/docs/guides/agents/running-agents): a real agent run is a model-tool-model loop that continues until final output or a declared stopping condition; sessions are the preferred default for durable history and resumable approvals.
- [Orchestration](https://developers.openai.com/api/docs/guides/agents/orchestration): start with one agent and add specialists only when their contracts differ; use manager-style agents-as-tools when one orchestrator must retain ownership of the final answer.
- [Guardrails and approvals](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals): validate inputs, outputs, and tool calls near the relevant boundary; approval is an interruption carrying resumable run state, followed by approve/reject and continuation of the same run.
- [Agent results and state](https://developers.openai.com/api/docs/guides/agents/results): results expose final output, interruptions, and continuation state; Gamma should persist the application-owned snapshot required to inspect and resume safely.
- [Tools](https://developers.openai.com/api/docs/guides/tools): expose narrow, typed function tools with strict schemas and clear behavior rather than granting general UI or compute access.
- [Tracing](https://developers.openai.com/api/docs/guides/agents/integrations-observability#tracing) and [trace grading](https://developers.openai.com/api/docs/guides/trace-grading): capture model calls, tool calls/results, guardrails, approvals, and orchestration spans; grade end-to-end traces to catch workflow regressions, not only final-answer errors.
- [Agent evals](https://developers.openai.com/api/docs/guides/agent-evals): keep repeatable workflow-level evals around tool selection, argument fidelity, observation use, stopping, final-answer quality, and regressions rather than judging the harness only by a final string.
- [Latest model guidance](https://developers.openai.com/api/docs/guides/latest-model), [Streaming Responses](https://developers.openai.com/api/docs/guides/streaming-responses), [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), and [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching): keep model routing and provider behavior versioned, observable, and eval-backed.

Architectural interpretation for Gamma:

- The harness is Gamma's control plane: it owns the loop, action registry, permissions, state, budgets, approvals, recovery, tracing, and final persistence. The model proposes actions; Gamma authorizes and executes them.
- The direct Responses API remains valid for the context-bounded Research Agent and for a deliberately custom Operator loop. Agents SDK is preferred when it materially simplifies the required sessions, interruptions, guardrails, tracing, or orchestration without weakening Gamma's authority.
- Use one manager Operator first. Add tab/domain specialists only when separate instructions, tool sets, or handoff contracts demonstrably improve eval outcomes; the manager retains final-answer ownership.
- Use strict, entity-addressable Gamma function tools. Each tool contract states what it does, when to use it, required inputs, whether it creates ephemeral or durable state, retry/idempotency behavior, outputs, failure states, and provenance.
- Persist a Gamma-owned run/session snapshot even when provider-managed continuation is enabled. Provider state must never be Gamma's only transcript, approval, or recovery record.
- Treat approvals as paused runs, not fresh chat turns. An approval token must resume the same unfinished run with the same plan, context fingerprint, observations, budgets, and audit trail.
- Trace and evaluate the full workflow: entity resolution, plan quality, parameter choice, tool selection, adaptation, stopping behavior, synthesis, citations, approval behavior, and permission-boundary compliance.
- Do not add general sandbox or arbitrary-code execution to Copilot. OpenAI sandbox guidance is not a reason to cross Gamma's research-only boundary; analytical compute remains inside typed, bounded Gamma services.
- Hosted web/file/deep-research tools may be considered only as explicit, bounded research features with retention, cost, source, and permission controls. Approved provider adapters remain preferred for durable Gamma workflows.

Checkpoint 7 decision from the 2026-07-30 review:

- Keep the Gamma-owned custom Responses loop as the default orchestration path when the configured provider supports it; keep the Agents SDK as the maintained feature-flagged comparison path. The current guidance supports both responsibility splits, so the choice remains governed by Gamma's permission invariants and evals rather than framework novelty.
- In both paths, expose one strict function schema per authorized read-only Gamma action. The model supplies the complete arguments; Gamma re-authorizes the action, validates the JSON-schema subset at the server boundary without hidden defaults/coercion, executes it, and returns the bounded observation to the same run.
- Treat `final_output`/the final structured Responses message as the user-facing synthesis only after at least one required validated observation exists. Tool-count summaries, malformed argument fallback, and a final card detached from tool outputs do not satisfy the contract.
- Keep approval resumption and generalized working-state persistence for Checkpoints 8-9. Checkpoint 7 does not delegate those responsibilities to provider state or add any trading, order, account, wallet, rebalancing, or arbitrary-code authority.

## July 2026 Copilot Completion Plan

This section is the authoritative remaining-work layout for completing the in-app Copilot. It reconciles the current roadmap, the shipped code, the June/July UI rebuild, and the current OpenAI model/API guidance. Older phase notes below remain useful implementation history, but this section owns priority and completion scope.

#### 2026-09-07 — Checkpoint 9 approval/recovery review

Reviewed current official [Guardrails and human review](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals) and [Responses / Agents SDK comparison](https://developers.openai.com/api/docs/guides/agents#compare-the-responses-api-and-agents-sdk). Approval interrupts an unfinished run; delayed decisions serialize state and resume the same run rather than creating a new user turn. Validation belongs beside the side effect.

Decision: preserve the custom Responses loop and optional SDK routing. Gamma owns versioned local interruption records, exact proposal validation, run identity, remaining budgets, continuation and rollback evidence. Keep the existing DCF mutation as the first consumer; do not expose new durable mutation families or provider-managed authority. Reuse the project's existing configured provider boundary for this authorized checkpoint; no credential/configuration changes are required.

### Current Reality

Gamma already has more than a chat shell:

- a dedicated chat workspace and a contextual shelf;
- local sessions, turns, context snapshots, archive/search, and new-chat flows;
- structured research cards with source-backed and inferred claim fields;
- planner, bounded executor, action registry, operator plans, confirmation checkpoints, persisted traces, reports, and Markdown export routes;
- a direct Responses API provider and an Agents SDK Research Operator behind a feature flag;
- typed read-only tools across most major Gamma domains;
- a narrow confirmed DCF mutation flow with rollback context;
- offline and optional live operator eval paths.

The earlier 97% claim measured a narrower completion boundary: a grounded chat workspace plus a bounded, registry-owned workflow executor. Against the clarified end state, Copilot is **approximately 94% complete**, with Checkpoint 8 complete on 2026-09-06 and Checkpoint 9 verified on 2026-10-04. Checkpoints 1–7 remain the foundation. Checkpoints 8A–8H cover representative acquisition, temporary assumptions, materialization and evidence reuse; Checkpoint 9 adds same-run approval/recovery and explicit authority transitions. Checkpoint 10 live/provider and broader release acceptance remains open. See [Checkpoint 9 acceptance](audits/copilot_checkpoint9_acceptance_2026-10-04.md).

The material remaining gaps are product behavior, not only release hardening:

- public-company names have SEC-validated acquisition; Macro/Crypto use explicit provider/Gamma identifiers. Broader natural-language identity resolution is optional future depth beyond the representative checkpoint gate;
- loaded account snapshots and imported Strategy Lab results remain explicit supplied inputs. Gamma does not invent broker/account state or reconstruct missing uploaded CSV rows;
- the versioned session-scoped working-analysis contract covers the representative owning surfaces and retained cross-tool reads; broader analytical depth remains tab-owned, and future durable promotion must use the verified interruption/diff/rollback/permission contract;
- representative computed results now materialize non-durably in their owning tabs; additional specialized visualization and broader provider depth remain tab-owned follow-up work;
- the reusable same-run interruption/recovery record is verified with the existing DCF consumer; additional durable mutation families remain product decisions and must prove their own consumer validation;
- bounded retries, permission-constrained remaining-plan revisions and restart recovery are verified deterministically; broader live adaptive/release evidence remains outstanding;
- Agent-to-Operator selection and approval authority are explicit on the shelf and dedicated tab; broader accessibility certification remains part of Checkpoint 10;
- accessibility, first-run, responsive, and representative live-provider release evidence also remains open after the Operator outcome work.

### Completion Boundary

Copilot is complete for the clarified Gamma pass when a user can do all of the following without leaving the app or reading backend logs:

1. Start, search, rename, archive, restore, and delete a research conversation.
2. See exactly which Gamma contexts, entities, timeframes, freshness states, and warnings ground the turn.
3. Use Research Agent to interpret the attached/current context, calling only the selected domain's read-only tools and drafting changes the user must accept, without planning, resolving new entities, creating working analyses, using Script, or changing app state.
4. Ask Research Operator a goal such as “What is the fair value of LMT?” when the entity is not loaded and have it resolve the entity, create an ephemeral working analysis, run the required app-native workflows, adapt to results, and answer.
5. Ask Research Operator to compose a hypothetical portfolio, run a specified risk scenario, run a DCF/reverse valuation, or invoke another supported tab-owned research workflow without manually pre-staging every tab.
6. Inspect the plan, temporary assumptions, parameters, tool calls, progress, results, warnings, and stopping reason; stop the run safely when desired.
7. Receive a final answer synthesized from the actual tool outputs, clearly separating source-backed facts, analytical outputs, assumptions, inference, missing data, and warnings.
8. See relevant Operator work materialized in the appropriate Gamma tab or session-scoped working object without confusing temporary state with saved state.
9. Reach an inline confirmation checkpoint for any durable local research-state mutation, inspect the before/after diff and rollback context, then approve or reject and resume the same run.
10. Reopen or recover a run and retain its transcript, context snapshots, working state, observations, plans, events, budgets, artifacts, approvals, and provider metadata faithfully.
11. Create, edit, autosave, duplicate, and export a memo or report inside the Copilot workspace.
12. Get explicit `unavailable`, `degraded`, `refused`, `incomplete`, `cancelled`, and `error` states instead of a neutral empty card.
13. Use the shelf for quick contextual work and promote that exact thread/context into the full workspace without losing state.

Voice, unrestricted web browsing, unrestricted code execution, trading/account/wallet actions, and automatic durable mutations are not current-pass completion requirements. The completed Research Script Workspace is tracked in Roadmap Workstream 2A and remains a narrow isolated-computation capability rather than a blocker or a grant of general code authority. Explicit long-running external deep research is a later opt-in extension, not the default answer path.

### Final In-App Layout

Copilot remains one research workspace, not a collection of top-level modes. `Research Agent` and `Research Operator` are visible authority controls, not tab modes.

```text
Copilot workspace
  Left rail (14-16rem)
    New conversation
    Search / active / archived filters
    Conversation list
    Saved artifacts for selected conversation

  Primary transcript
    Compact run header
      Context scope + freshness/warning count
      Agent / Operator
      Depth: Quick / Standard / Deep
      Model profile: Auto (resolved model shown, advanced override optional)
    Transcript
      User turns
      Streamed answer blocks
      Plans and approval checkpoints
      Live operator steps
      Cards, diffs, memos, and reports
    Pinned composer
      Prompt / stop / retry
      Plan or run action
      Explicit save/export action

  Collapsible support inspector (18-22rem)
    Context
    Run / trace
    Sources and warnings
    Artifacts
    Provider / model / token / latency diagnostics
```

At medium widths, the inspector becomes an in-workspace drawer. At narrow widths, the conversation rail becomes a compact overlay and the transcript remains primary. The quick shelf keeps its smaller card-oriented layout and gains `Open in Copilot` rather than reproducing the full operator/artifact UI.

Required UI behavior:

- render the full research-card contract in the dedicated tab, including required data, confounders, next steps, caveats, source-backed claims, inferred claims, tools, and warnings;
- put citations beside the claims they support and let a source open the originating Gamma tab/mode/entity when a handoff exists;
- show provider/model as secondary metadata, not as the main answer label;
- replace the client-side typewriter simulation with provider deltas and a stable final structured render;
- keep partial text visibly provisional until the schema-valid final result is available;
- show tool-start/tool-result/confirmation/error events as compact status rows and move verbose payloads to the inspector;
- add Stop, Retry, Copy, Save as memo, Export report, and Open source actions;
- preserve selected contexts and role/depth per session, while preventing stale context from silently carrying into a new conversation;
- keep destructive session deletion and durable mutation application confirmation-gated.

### OpenAI Model Fit And Routing

The current OpenAI guidance names GPT-5.6 as the latest family. All three GPT-5.6 tiers support Responses, streaming, structured outputs, function calling, web/file search, prompt caching, text/image input, and a 1,050,000-token context window. Gamma should expose product-level profiles and record the resolved model on every turn rather than force most users to choose raw model slugs.

| Gamma workload | Candidate | Starting effort | Rationale |
|---|---|---:|---|
| Standard Research Agent answer and synthesis | `gpt-5.6-luna` | `medium` | Current app baseline; benchmark alternative tiers only through retained evals. |
| Quick follow-up, title, compact summary, low-risk formatting | `gpt-5.6-luna` | `low` or `none` | High-volume efficiency; only adopt where evals show no grounding/citation regression. |
| Standard Research Operator tool selection | `gpt-5.6-luna` | `low`, compare `medium` | Current app baseline with existing Gamma-owned authorization and trace contracts. |
| Deep cross-domain synthesis or difficult final report review | `gpt-5.6-luna` | `medium` or `high` | Keep one active model until retained evals justify workload-specific routing. |
| Quality-first final review | same selected GPT-5.6 tier with `reasoning.mode: pro` | eval-backed | Use only for non-interactive, quality-first work; it is not the normal streaming chat path. |
| Explicit outside-source deep research | `o4-mini-deep-research` or `o3-deep-research` | background job | Optional future workflow requiring source tools, long-run UX, retention disclosure, and separate cost limits. |

Migration policy:

- keep `gpt-5.6-luna` as the active app baseline until retained live operator and research-card evals authorize a workload-specific route;
- benchmark any future Terra/Sol or legacy comparison profile against the Luna baseline rather than changing active defaults through aliases;
- do not route by model marketing tier alone; route by depth profile, task risk, tool complexity, latency budget, and measured eval performance;
- resolve `Auto` server-side and persist model, reasoning effort/mode, provider, usage, latency, cache reads/writes, and routing reason;
- allow an advanced per-run override, but keep provider availability and safety policy authoritative;
- use a versioned model-policy configuration instead of scattering model strings through runtime, tests, and UI.

Feature fit:

- **Provider-native Responses streaming:** adopt now. It directly solves the largest UX/reliability gap.
- **Structured Outputs:** keep, but generate/validate the schema from one typed source where practical; handle refusal and incomplete events separately from parse failure.
- **Persisted reasoning and response continuation:** evaluate per session with explicit retention controls. Do not let OpenAI response state become Gamma's only transcript store.
- **Prompt caching:** instrument current cache behavior first. For GPT-5.6, evaluate explicit breakpoints around stable instructions/tool schemas and track both cache reads and billable cache writes.
- **Programmatic Tool Calling:** do not use it to replace Gamma analytics. Consider it only for bounded, read-only filtering/joining/reduction after direct function-tool execution remains authoritative.
- **Responses Multi-agent beta:** do not make it the default operator. It can parallelize independent domain research, but its beta schema, shared tool visibility, extra token use, and lack of `max_tool_calls` support conflict with Gamma's current deterministic budget controls. Re-evaluate behind a flag after provider streaming and single-agent operator promotion.
- **Agents SDK:** maintain as the feature-flagged Research Operator candidate behind Gamma's action registry. Promote it only when the clarified trace/eval suite shows a material advantage for sessions, interruptions, guardrails, traces, maintainability, quality, reliability, latency, or cost.
- **Deep research models:** add only as an explicit `External deep research` job with provider/data-retention disclosure, background progress, cancellation, citations, and hard spend/tool limits.
- **Realtime/voice:** defer until the text workspace meets the completion gate.

### Remaining Engineering Workstreams

#### A. Provider transport and run lifecycle — checkpoint 1 complete (76%)

- [x] Replace raw `urllib` with the supported OpenAI SDK typed Responses client while preserving the provider protocol.
- [x] Stream Responses semantic events through one Gamma NDJSON event contract without buffering provider deltas behind the final result.
- [x] Stream completed function-call arguments, tool start/result, refusal, incomplete, provider error, usage, cancellation, and final events.
- [x] Add run ids, monotonic sequence ids, bounded cursor replay, cancellation, timeouts, and idempotent finalization.
- [x] Make shelf Agent, workspace Agent, and custom-loop Operator use the same frontend run-event reducer.
- [x] Persist finalized result plus bounded trace; provisional UI deltas are not durable truth.

Implementation note (2026-07-17, checkpoint complete):
- `OpenAIResponsesCopilotProvider` now uses `openai>=2.38,<3` and `client.responses.create(..., stream=True)`. Typed SDK events are normalized at the provider boundary; no raw `urllib` transport remains. Function arguments, refusal, incomplete, failed/error, text, usage, and tool rounds map into Gamma semantics.
- `CopilotService` owns a bounded 512-event, 15-minute in-memory replay record per active/recent run. POST reconnect uses `last_seen_sequence`; `GET /copilot/runs/{run_id}/events?after_sequence=N` resumes without re-execution. Closing a subscriber does not cancel server work. Duplicate run ids may only reattach to the identical request.
- Agent and custom-loop Operator runs each have one Gamma run id, monotonic sequences, post-terminal event rejection, explicit pre-first-event/safe-boundary cancellation, timeout, and exactly one persisted terminal result. Operator plan, step/tool, warning, confirmation, artifact, report, and final states stream over the shared envelope.
- The shelf now calls the same streaming loader as the dedicated workspace. The client retries a disconnected stream from its last accepted sequence; the reducer drops foreign, stale, duplicate, and post-terminal events. One selected context resolves to its native typed domain; two or more resolve to synthesis.
- Checkpoint evidence: `85 passed` across `tests/test_copilot.py`, Agents SDK smoke, and Operator eval; frontend `41 files / 259 tests` passed; typecheck, build, and desktop check passed. Mock Agent and Operator were inspected at 1440x900 and 720x900 with no console errors. Live-provider release smoke remains intentionally unclaimed.

#### B. Answer contract and evidence UX — checkpoint 2 complete (80%)

- [x] Unify `ResearchCard`, operator result, plan, report, confirmation, mutation diff, artifact, and error rendering around typed transcript block models.
- [x] Restore dedicated-tab parity with the shelf's full card/source/tool/warning rendering.
- [x] Add claim-level evidence resolution and deep links through `CrossTabHandoffEnvelope` where possible.
- [x] Validate every cited source id against the context/tool source registry before persisting a source-backed claim.
- [x] Keep inference, assumption, missing-data, and warning categories visibly distinct in cards and reports. Checkpoint 3 preserves those categories in artifact editing, replay, duplication, reopen, and Markdown export.

Implementation note (2026-07-24, checkpoint complete):
- `frontend/src/lib/copilot-transcript.ts` now maps finalized results and transcript extras into discriminated blocks for messages, cards, plans, Operator steps/results, reports, confirmations, mutation diffs, artifacts, typed non-success states, evidence, and provider metadata.
- `CopilotTranscriptResult.svelte` is the canonical shelf/workspace renderer. It presents source-backed claims, inference, assumptions, missing data, and warnings as distinct states and keeps provider/model metadata in secondary provenance details.
- The backend evidence resolver now runs before service return, before persistence, and when legacy records are read. Unknown refs are removed from source-backed claims and reclassified instead of surviving as citations.
- Supported evidence refs build `CrossTabHandoffEnvelope` navigation and retain mapped entity, mode, timeframe, region, lens, instrument, market, or token context. Unsupported refs remain inspectable without pretending to be navigable.
- Checkpoint evidence: `86 passed` in `tests/test_copilot.py`; `3 passed` across Agents SDK smoke and Operator eval; frontend `42 files / 267 tests` passed; typecheck, production build, and desktop check passed. Live UI inspection covered ready/error/cancelled states and a claim-source handoff to Macro Snapshot preserving the 3M timeframe, with zero console errors.

#### C. Context and tool coverage — checkpoint 5 complete (94%)

- [x] Finish Sealanes context and bounded read-only route/chokepoint drilldowns without inventing congestion, cargo, sanctions, ownership, operational-risk, or vessel-risk labels.
- [x] Make news a first-class external-context drilldown with stable item ids, validated URLs, publication/retrieval/freshness metadata, deterministic deduplication, and cross-feed provenance.
- [x] Add complete, registry-owned IV structure, commodity curve/fundamentals, and equity-research drilldowns through Gamma's authoritative domain services.
- [x] Add typed, versioned contracts, per-scope and aggregate context budgets, deterministic compaction/summaries, omission disclosure, and freshness-based invalidation.
- [x] Add source navigation mappings and canonical context fingerprints for every selectable scope.
- [x] Persist concise selected/omitted-domain reasons and context diagnostics through restart replay without exposing private reasoning or provider payloads.
- [x] Validate every claim reference against the active source registry and represent inspectable-but-nonnavigable sources honestly.

Implementation note (2026-07-25, checkpoint complete):
- Every selectable scope emits `copilot.context.v2` metadata. Fingerprints use canonical domain/entity/mode/timeframe/lens/object/source-version/retrieval inputs; equivalent inputs remain stable while materially changed or stale inputs invalidate. Sensitive keys are redacted.
- Per-scope budgets are explicit and the aggregate synthesis ceiling is 96 KB. Compaction is deterministic, preserves protected facts/source refs/warnings/freshness, and reports summarized or omitted material rather than silently truncating it.
- Maritime context reuses `MaritimeService`; sparse AIS and unavailable historical routes return typed degraded/unavailable results. News keeps normalized item-level provenance across deduplicated reporting sources and rejects unsafe navigation URLs.
- `inspect_options_structure`, `inspect_commodity_curve_fundamentals`, and `inspect_equity_research_context`, plus the maritime and news drilldowns, are bounded read-only registry actions with typed unavailable/degraded states and explicit navigation support.
- NVDA, CPI/Fed, oil-disruption, and portfolio-rate-shock planner/eval cases select the expected domains and retain compact omission reasons. The oil case never fabricates maritime cargo or risk facts, and the portfolio case remains confined to Portfolio/Risk/Macro with no mutation capability.
- Evidence: 209 focused backend tests, the full 461-test backend suite, 315 frontend tests, typecheck, production build, desktop check, and 22/22 deterministic eval outcomes passed. The eval used explicit sample maritime/commodities/news providers and a mock Copilot provider. No new live-provider success is claimed; the earlier OpenAI quota limitation remains external.

#### D. Research Operator productionization — checkpoint 4 complete (91%)

- [x] Stream custom and Agents SDK plan/provider/step/tool/warning/artifact/final progress through the shared run contract.
- [x] Cancel the custom loop between tools and the Agents SDK at its `after_turn` safe boundary.
- [x] Keep one validated server-side registry and permission path for automatic reads, automatic drafts, and confirmed mutations.
- [x] Bind durable confirmations to tool, session, context fingerprint, proposal hash, expiry, and single-use persisted state.
- [x] Render exact DCF proposals, rationale/warnings/source ids, before/after diff, pre-change snapshot policy, and apply/reject controls inline.
- [x] Reconcile apply/reject/expiry into persisted confirmations, mutation refs, embedded events, turn terminal status, and restart replay.
- [x] Cover provider failure, stale context, partial tool failure, budget enforcement, cancellation, forbidden actions, repeated/expired confirmation, and restart resume.

Implementation note (2026-07-25):
- Explicit DCF mutation prompts are intentionally routed through Gamma's deterministic authority path even when Agents SDK orchestration is enabled. The SDK can coordinate bounded read-only actions, but it cannot mint, consume, or bypass a local mutation confirmation.
- `CopilotConfirmationService` atomically consumes a single active token and durably marks expiry. Applying DCF saves a pre-change Fundamentals snapshot and replaying the token fails.
- The Agents SDK branch now uses the maintained `Runner.run_streamed` interface, emits bounded provider-progress events, retains the non-streaming fallback for compatible test doubles, and calls `cancel(mode="after_turn")`.
- The custom loop remains default. The retained custom-versus-offline-SDK benchmark passes both permission/trace paths; no new live quality or latency result justifies changing the default.
- Evidence: 104 backend/eval tests and 309 frontend tests passed with typecheck, production build, and desktop check.
- A bounded authorized live smoke reached the real Agents SDK/Responses transport and emitted `provider.progress`, then terminated through Gamma's typed failure path because the configured OpenAI account was quota exhausted before any tool call. It is not counted as a successful live Operator run.

#### E. Artifacts, memos, and reports — checkpoint 3 complete (86%)

- [x] Bring memo/report creation into the dedicated workspace instead of relying on backend-only endpoints or a separate floating surface.
- [x] Add template choice, source-turn selection, title/body editing, autosave state, explicit overwrite confirmation, duplicate, and delete.
- [x] Add canonical preview and Markdown export; PDF/DOCX remain excluded without a real requirement.
- [x] Preserve claim labels, inline citations, source metadata, warnings, model/provider metadata, context snapshots, and tool-trace summary in exports.
- [x] Link artifacts back to the exact source turns and show artifacts in the selected-session inspector.

#### F. Sessions, retention, and model policy — checkpoint 6 complete (97%)

- [x] Add session rename, archive/restore, delete, schema versioning, migrations, and non-destructive corrupted-record recovery.
- [x] Persist role, depth, requested/resolved provider/model metadata, selected scopes, context fingerprints/snapshots, run status, cancellation, usage, plans, events, confirmations, warnings, sources, traces, and artifacts.
- [x] Create each new conversation as one authoritative empty session and keep selected, inactive, running, and archived states distinct.
- [x] Add visible Settings/run-inspector language explaining Gamma-local storage versus provider-side response storage.
- [x] Support a tested `store: false` path without response-id dependence by reconstructing bounded continuation from Gamma's local structured transcript.
- [x] Put Auto/Quick/Standard/Deep aliases, efforts/modes, routing rules, capabilities, storage behavior, and explicit degradation in the server-owned `copilot.model-policy.v1` contract.

Implementation note (2026-07-25, post-checkpoint regression pass; the checkpoint percentage is unchanged):
- `POST /copilot/sessions` creates one authoritative empty session. Passing an explicit `session_id` is idempotent, so a double activation reattaches instead of creating a duplicate. `New chat` now creates the session before selecting it, which removes the not-found reconciliation that made it silently open an existing conversation.
- The client no longer mints a session id just to read state. An unselected workspace is a real state: with no persisted selection Gamma adopts the newest unarchived session, or shows an honest empty workspace when none exists, instead of surfacing a not-found error.
- `selected`, `inactive`, `running`, and `archived` are independent facts in `frontend/src/lib/copilot-workspace.ts`. Selection is not proof of an active run; switching conversations or starting a new chat does not cancel a server-owned run, the source conversation keeps a running indicator, and the settled turn stays with its own session rather than being appended to the transcript now on screen.
- Composer clearing is driven by run acceptance (`CopilotRunState.accepted`, set on the first acknowledged run event), not by the final status. Quota, provider-error, refusal, incomplete, cancellation, timeout, and zero-tool Operator outcomes all clear the composer because the turn is already persisted; a submission rejected before acceptance preserves the draft, and Retry resends the persisted turn prompt.
- The storage-recovery warning is now an in-flow status strip in the chat column with a `RECOVERY` badge, a plain-language explanation that originals were preserved, an inspectable list of safe record details (record type, recovery action, store-relative path, message), a session-scoped dismiss, and a `Storage` header control for rediscovery. It is statically positioned with no `z-index`, so it cannot cover the composer, artifact controls, or confirmation dialogs at desktop or narrow widths.
- Checkpoint 6 adds schema-v4 fields for selected/resolved profile, provider/model, policy version, product-level routing reason, reasoning mode/effort, orchestration path, total/provider latency, available input/output/reasoning/cache tokens, provider/tool call counts, cancellation outcome/boundary, and safe provider error correlation. Legacy placeholders migrate to `null` when the provider never supplied a value; raw provider usage payloads are discarded.
- `copilot.provider-storage.v1` keeps Gamma-local persistence distinct from provider response retention. When effective storage is disabled, OpenAI requests use `store: false`, omit `previous_response_id`, and include a bounded safe local continuation contract. Providers that cannot honor a requested storage mode return typed degradation.
- The server policy resolves Auto, Quick, Standard, and Deep and records user selection separately from the final resolution. Unsupported provider/model/profile combinations return explicit safe states. The current `gpt-5.6-luna` model baseline and Gamma-owned custom orchestration path remain defaults; the model migration was explicitly requested and verified on 2026-08-31, while no authorized comparative evidence justified switching the default orchestrator to Agents SDK. After Checkpoint 7, the custom path is adaptive when the configured provider supports `stream_research_operator`, with deterministic execution retained for mock/disabled fallback fixtures.

#### G. Shelf/full-workspace continuity — checkpoint 6 complete (97%)

- [x] Add `Open in Copilot` from the shelf, preserving the exact source session, turn ids, snapshot ids, context fingerprint/version, selected scopes, role/profile, sources, warnings, freshness, domain decisions, and supported entity/lens/account-or-research-book boundary.
- [x] Keep quick shelf responses concise and card-oriented; plans, traces, diagnostics, confirmations, and artifacts remain in the full workspace.
- [x] Make promotion reference the authoritative persisted turns instead of copying transcript content, with deterministic idempotency and typed `incomplete`, `stale`, `unavailable`, and `already_promoted` states that survive restart replay.

#### H. Diagnostics and first-run experience — diagnostics complete; release polish remains

- [x] Show provider configuration, selected/resolved profile/model, routing result, orchestrator, local/provider storage mode, last provider error, and capability state in Settings and the run inspector.
- [x] Surface structured provider errors with category-specific retry/configuration guidance and a copyable `cp6.<category>.<hash>` diagnostic id; never leak credentials, stack traces, authorization values, raw prompts, or provider payloads.
- [x] Record and replay available latency, input/output/reasoning tokens, cache reads/writes, provider calls, tool calls, and cancellation outcome/boundary without inventing missing values.
- Add first-run guidance for disabled, unconfigured, unavailable, rate-limited, and quota-exhausted states.

Implementation note (2026-07-25, checkpoint 6 complete):
- The supported deterministic CLI scored grounding, citation validity, domain selection/omission, warning preservation, tool selection, permission stops, trace completeness, and final usefulness. It passed 31/31 outcomes across 11 retained cases: Auto/custom covered all 11, while Quick/custom, Standard/custom, Deep/custom, and Standard/Agents-SDK-stub each covered the four Checkpoint 5 representative prompts plus the DCF permission stop. Average score was 0.9093.
- The eval records wall/provider latency and returned usage when present, labels all executed variants `deterministic_mock`, and emits an explicit routing decision. No live-provider flag or spend was authorized, so no live pass is claimed and no default changed.
- Verification: 125/125 focused Copilot/Agents/eval tests; 50/50 affected API/provider/capability/usage tests; 468/468 full backend tests; 320/320 frontend tests across 46 files; typecheck, production build, and desktop check.
- Final release evidence still requires full first-run/accessibility/focus/reduced-motion/narrow-layout certification and representative successful live Agent and Operator smoke when provider access, quota, and spend are intentionally authorized. This gate now follows the clarified Operator workstreams.

#### I. Closed-loop Research Operator — checkpoint 7 complete (82%)

- [x] Replace the fixed capable-provider Operator sequence with a bounded model-tool-model loop that observes each result before selecting the next step.
- [x] Make request-to-schema translation model-assisted and validated: preserve the user's entities, portfolio legs, weights, scenario shocks, DCF assumptions, dates, horizons, and comparison targets instead of substituting unrelated fixed defaults.
- [x] Return successful tool observations to the final synthesis step and require the final answer to address the user's goal; a generic count of completed steps is not a successful result.
- [x] Define explicit stopping conditions for final answer, insufficient evidence, user cancellation, elapsed/tool/provider/request-limit budget exhaustion, refusal, incomplete output, and typed provider failure. Approval interruption remains generalized Checkpoint 9 work because Checkpoint 7 adds no new durable mutation family.
- [x] Keep deterministic workflows as tools, fallbacks, and test fixtures; do not confuse a prewritten sequence with the capable-provider Operator harness.

Implementation note (2026-07-30, checkpoint complete):

- `OpenAIResponsesCopilotProvider.stream_research_operator` now owns the repeated Responses model turns while Gamma owns tool exposure, re-authorization, strict server validation, execution, observation construction, budgets, cancellation, events, persistence, and the final typed terminal. The custom path sends the complete bounded tool observation back as `function_call_output` and accepts a schema-valid final `ResearchCard` only after required evidence exists.
- `ResearchActionRegistry.validate_arguments` enforces the bounded JSON-schema subset used by Gamma actions: required fields, exact objects, nested types, arrays, enums, numeric limits, and patterns. It does not fill hidden defaults or coerce strings into numbers. Malformed model JSON is preserved as a deterministic validation failure, including for otherwise-empty action schemas.
- The Agents SDK path now exposes one maintained `FunctionTool` per authorized action using the action's exact strict schema, returns bounded complete observations to the agent, parses typed `final_output` into the shared `ResearchCard`, and enforces tool, per-action request, external-provider, elapsed, and model-turn limits. The old generic `(tool_id, arguments_json)` wrapper remains only for injected legacy test doubles.
- Both variants write `copilot.operator.loop.v1` final events with a typed `stop_reason`, `synthesis_source`, observation-linked output summaries, retained bounded outputs, and budget counters. A ready workflow with planned tools but no validated observation, or without a schema-valid model final card, is downgraded to a typed non-success.
- Retained tests cover exact `+75 bps`, `-12%`, and `7.5 year` scenario arguments; schema rejection and model correction; observation-driven continuation; unapproved-action blocking; tool-budget exhaustion; provider failure; cancellation; and model-final persistence/replay. The eval gate rejects generic tool-count cards for closed-loop traces.
- Verification: 31 focused Operator tests, 8 focused Checkpoint 7 contract tests, 2 Agents SDK smoke tests, the full 542-test backend suite, 368 frontend tests across 50 files, TypeScript typecheck, and the production frontend build passed. The installed `openai 2.38.0` / `agents 0.17.4` contract was exercised without dependency changes.
- Authorized live smoke reached the real Responses transport on 2026-07-30 with provider storage disabled. The provider returned a streamed quota exhaustion before any tool call; Gamma persisted a safe `quota_exhausted`/`provider_error` `copilot.operator.loop.v1` terminal with zero tools and no fallback card. This validates the live error boundary, not a successful live model-tool-model result.

#### J. Entity-addressable tools and working-analysis state — checkpoint 8 complete (92%, 2026-09-06)

- [x] Prove unloaded entity acquisition with `LMT` reverse valuation: the planned ticker hydrates Fundamentals context and remains the authoritative tool argument without requiring the tab to be preloaded.
- [x] Add `copilot.working-analysis.v1` as Gamma-owned session-scoped state for Fundamentals reverse-valuation outputs, including entity, inputs, complete bounded output, provenance, context fingerprint, read-only safety, expiry, restart replay, discard, and recoverable session deletion.
- [x] Distinguish this slice as `session_ephemeral`, expose `TEMPORARY` state in the run inspector and Fundamentals, and record that typed materialization is non-durable with explicit confirmation required for any later saved-DCF change.
- [x] Materialize the active result into Fundamentals / Reverse Valuation through a server-recorded typed target plus normal app navigation; UI clicking remains non-authoritative and no DCF draft is silently written.
- [x] Add the Checkpoint 8B public-company identity preflight: natural names may be proposed by the configured model, but Gamma validates them against SEC reference data, injects only a unique canonical ticker, records resolution provenance/usage, and stops with typed candidates on issuer or share-class ambiguity.
- [x] Generalize the same contract to user-specified hypothetical portfolios and Risk, preserving exact legs, normalized weights, typed shocks, complete bounded outputs, provenance, restart/discard/expiry, and typed non-durable Risk materialization.
- [x] Add the Checkpoint 8D Options vertical slice: explicit realized-versus-implied requests retain exact expiry comparisons, requested collection settings, quality, warnings, and provenance, then materialize non-durably into Options / Realized vs IV.
- [x] Add the Checkpoint 8E option-set vertical slice: explicit legs retain exact side, right, expiry, strike, ratio, contract count, provider price, quality, warnings, and provenance, then materialize non-durably into Options / Strategies without nearby-contract substitution.
- [x] Add the Checkpoint 8F Strategy Lab vertical slice: explicit signed listed-market legs, benchmark, lookback, and minimum-overlap inputs retain exact identity and assumptions, execute through the existing portfolio-composition service, and materialize non-durably into Strategy Lab / Composer.
- [x] Add the Checkpoint 8G Prediction Markets slice: exact venue-prefixed baskets run without preloading a contract, retain comparison evidence, and open as a non-durable snapshot in Compare.
- [x] Add Checkpoint 8H exact Research basket working analyses: explicit fractional weights, benchmark and lookback run without preloading a scope, retain bounded charts and full-history statistics, and materialize into Equity Research / Scope without updating the live draft or saved research. Missing constituents prevent partial-basket materialization. See [8H acceptance](audits/copilot_checkpoint8h_2026-09-06.md).
- [x] Repair primary-company routing after 8G: multi-leg hypothetical/Strategy Lab workflows and imported strategy analyses bypass single-issuer preflight; plain macro/news requests retain their domain routing. Preserve named-company validation and ambiguity stops. See [routing regression acceptance](audits/copilot_domain_routing_2026-09-05.md).
- [x] Complete representative Research scope, imported Strategy Lab, Macro series, Crypto token and commodity evidence retention. Add exact-input Macro/Crypto acquisition and session/role/scope-checked `read_working_analysis`, verified through deterministic execution, simulated Responses and the SDK runner. See [Checkpoint 8 completion acceptance](audits/copilot_checkpoint8_completion_2026-09-06.md).
- [x] Integrate the separately tracked Research Script Workspace after its mock contracts, immutable revision store, and Script-mode materialization payload became stable. Completed and verified 2026-08-31 with Code Interpreter network disabled, retained typed outputs, and unchanged `run_strategy_lab_backtest`; Script execution remains isolated from general Operator authority.
- [x] Preserve the temporary-versus-durable boundary: all Checkpoint 8 results expire/discard and reopen non-durably. No additional durable promotion is required by these representative workflows. Existing memo/report persistence and the narrow confirmed DCF path remain available; new promotion families are explicitly owned by Checkpoint 9 after reusable approval/resume, rather than silently inferred from temporary-state support.

Implementation note (2026-08-25, Checkpoint 8A):

- The Operator decorates successful `run_fundamentals_reverse_valuation` observations in deterministic, custom Responses, and Agents SDK paths with the same stored working-analysis reference. Analysis ids are run/entity/tool-derived, and records live under the Copilot store without changing the store schema version or saved Fundamentals state.
- The session detail and dedicated lifecycle routes list, inspect, materialize, and discard working analyses. Active records expire after seven days, materialization is idempotent, discarded/expired records cannot be reopened, and session deletion moves them into recoverable local trash with the rest of the session.
- The run inspector uses the existing compact inspector plane to show temporary status, owning surface, expiry, open, and discard actions. Fundamentals reuses the existing Reverse Valuation mode and displays a temporary-state banner; it loads the named ticker through the normal provider-backed service path and never populates or saves the editable DCF draft.
- Retained acceptance coverage starts from an unprepared Copilot session, asks for `LMT`, verifies the strict `ticker=LMT` tool call and complete stored output, reopens the exact record through a restarted store, materializes it, discards it, rejects reopening, and verifies recoverable session cleanup. A separate expiry test and frontend typed-target tests cover invalid lifecycle/target states.
- Verification on 2026-08-25: the two focused Checkpoint 8 backend tests, all 372 frontend tests, TypeScript typecheck, and the production frontend build passed. The broader backend run reached 537 passes with seven unrelated current-clock/data-fixture failures (six expired August commodities-contract cases and one SITREP NaN serialization case). A live `store=false` Responses transport smoke succeeded with the configured `gpt-5.5-2026-04-23` model; this was a provider-boundary check, not a live model-tool-model acceptance run.
- The in-app browser visual pass was unavailable because the local browser-control kernel could not install its assets. Targeted run-inspector and Fundamentals component tests were added and passed, but a later browser screenshot pass should still verify the final rendered density and interaction states.

Implementation note (2026-08-25, Checkpoint 8B):

- Operator execution now runs entity preflight before plan/context construction. The configured Responses provider can return one strict `copilot.entity-resolution.v1` proposal containing the natural-language mention, likely ticker, legal issuer name, exchange, confidence, and reason. Gamma then searches its SEC-backed Fundamentals company reference and creates typed resolved, ambiguous, or not-found state; the model output alone can never authorize a ticker.
- Unique resolution replaces only the request's ephemeral `fundamentals_ticker`, so existing Fundamentals, Equity Research, IV, and reverse-valuation plan/tool contracts continue to receive canonical symbols without requiring tab preload. Explicit tickers bypass the proposal, and the shared acronym filter prevents finance terms such as `DCF`, `WACC`, `SEC`, and `EBITDA` from becoming ticker entities.
- Plan previews remain deterministic and free of model cost. Execution records proposal-provider usage in the ordinary run usage record. Resolved provenance and ambiguous candidates render inline in the existing Copilot plan plane; no tab or secondary surface was added.
- Issuers with multiple listed share classes remain unresolved until the user names a ticker. The server returns an `incomplete` terminal, a `confirmation-needed` event, a zero-tool `entity_disambiguation` plan, and authoritative candidates instead of allowing the model to choose silently.
- Verification on 2026-08-25: all 138 Copilot backend tests and all 373 frontend tests passed, along with TypeScript typecheck and the production frontend build. The repository-wide backend run reached 542 passes with the same seven unrelated date/data failures recorded for this worktree (six August futures-expiry commodity fixtures and one SITREP NaN serialization case). Focused coverage includes strict proposal schema/storage policy, model-proposed `Apple` → SEC-validated `AAPL`, deterministic no-model plan resolution, persisted resolution provenance, `Alphabet` share-class ambiguity, and explicit-ticker/acronym handling. A bounded live `store=false` proposal smoke returned `AAPL` / `Apple Inc.` from the configured `gpt-5.5-2026-04-23` model in one provider call; Gamma's separate SEC validation remained the authority-bearing step.

Implementation note (2026-08-25, Checkpoint 8C):

- `run_risk_contribution_analysis` and `run_risk_scenario_analysis` now accept a strict nullable `temporary_portfolio` input in addition to a loaded portfolio/research snapshot. An unprepared request can therefore preserve its named legs and weights, build the fixed-notional read-only snapshot inside Gamma, and run the existing Risk engine without loading or mutating the Portfolio or Research tabs.
- The representative two-tool portfolio-plus-scenario plan has a dedicated 60-second elapsed guard. This remains bounded, but leaves room for two app-native analytics and the required observation-driven model turns instead of inheriting the generic 12-second single-surface guard.
- Hypothetical comparison and subsequent Risk observations share a run/portfolio-derived analysis id. Gamma merges `portfolio_comparison`, `risk_scenario` or `risk_contribution`, exact normalized inputs, source ids, warnings, and provenance into one session-ephemeral record. Provider retries cannot resurrect discarded/expired state, and the same seven-day restart/discard/expiry policy remains in force.
- The existing Risk tab owns materialization through `copilot.risk-working-analysis.v1` in Overview or Scenarios mode. Its compact `TEMPORARY` module shows the portfolio definition, typed shocks, estimated proxy impact, warnings, and provenance without populating a saved portfolio, changing the live account snapshot, or exposing save/rebalance/order controls.
- The retained unprepared-session acceptance asks for `60% AAPL / 40% TLT`, `+100 bps`, and `-10% equity`; it verifies both exact tool calls, one merged working record, restart replay, typed Risk materialization, discard/reopen rejection, and an unchanged portfolio snapshot. Verification on 2026-08-25: all 139 Copilot backend tests and all 375 frontend tests passed, along with TypeScript typecheck and the production frontend build. The repository-wide backend run reached 544 passes with the same seven unrelated current-clock/data failures recorded before 8C (six expired August futures fixtures and one SITREP NaN serialization case). The build retained pre-existing IV/Surface3D warnings unrelated to this checkpoint.
- A bounded live `store=false` custom-Responses smoke with the configured `gpt-5.5-2026-04-23` model selected both intended tools and preserved `AAPL=0.6`, `TLT=0.4`, `+100 bps`, and `-10%` exactly. The default 12-second guard stopped before the second observation, which led to the intent-specific 60-second guard above. A test-only 90-second rerun executed the Risk scenario and created the correct temporary Risk / Scenarios record, but Yahoo history rate limits degraded the comparison and the final Responses continuation returned HTTP 400. This is useful live argument/state evidence, not a successful end-to-end live acceptance claim.

Implementation note (2026-09-01, Checkpoint 8D):

- A successful explicit `run_options_realized_implied_comparison` observation now creates one seven-day `copilot.working-analysis.v1` record with `analysis_type=options_realized_implied_comparison`, the exact strict inputs, complete expiry rows and summary/quality/collection output, warnings, source ids, provider/origin, restart lifecycle, and `copilot.options-working-analysis.v1` materialization metadata. Supporting Options evidence in a non-Options prompt is intentionally not decorated with a second working object.
- The existing Options / Realized vs IV mode owns materialization. Its compact `TEMPORARY` module presents the exact retained comparison separately from the freshly hydrated surrounding surface, shows provider and collection boundaries, and states that it does not save an option set, place an order, or create trading authority.
- Options session polling now preserves a renderable explicitly selected symbol when an older session-status surface belongs to a different symbol. This prevents a materialized AAPL analysis from being shown inside a stale SPY shell while retaining the session status separately.
- Retained backend acceptance starts from an unprepared Copilot session, verifies exact `AAPL`, expiry, depth, and market-data arguments, complete stored output/source ids, restart replay, typed Options materialization, discard, and rejected reopen. Three focused backend regressions passed. All 392 frontend tests, TypeScript typecheck, and the production build passed; the build retains the pre-existing IV SVG-interaction and Surface3D unused-export warnings.
- A mock browser acceptance opened the analysis through the run inspector and verified aligned AAPL context plus the temporary module at 1440, 1024, and 640 pixel widths with no console errors. No live-provider/model-tool-model acceptance is claimed for this checkpoint.

Implementation note (2026-09-04, Checkpoint 8E):

- `draft_options_strategy` is an automatic read-only registry action with one exact strict schema for the symbol, name, contract count, collection settings, and one to eight option legs. Gamma resolves only the requested expiry/strike/right combinations against its normalized provider-priced IV pairs; a missing contract or display price produces an explicit incomplete leg instead of a nearby substitution.
- Successful explicit drafts create one seven-day `copilot.working-analysis.v1` record with `analysis_type=options_strategy_draft`, exact inputs, provider-priced legs, net debit/credit, collection/quality metadata, pricing assumptions, warnings, provenance, and `copilot.options-strategy-working-analysis.v1` materialization metadata. Supporting Options work in unrelated prompts does not create a draft.
- Options / Strategies owns the non-durable materialization. The `TEMPORARY` module hydrates the exact strategy legs and contract count into the existing analysis controls while keeping the draft visibly unsaved and exposing no order, staging, save, or trading authority.
- Retained acceptance starts from an unprepared Copilot session, verifies deterministic intent and the single exact tool call, provider-priced legs, restart replay, typed Strategies materialization, discard, and rejected reopen. A separate regression proves that an unavailable exact strike is not substituted. Verification on 2026-09-04: all 143 Copilot backend tests and all 427 frontend tests passed, along with TypeScript typecheck and the production frontend build. Mock browser checks at 1440, 1024, and 640 pixels preserved the exact retained legs across surrounding-surface refreshes, stayed within the viewport, and produced no application console errors; the production build retained only the pre-existing IV SVG-interaction and Surface3D unused-export warnings.
- A bounded configured live diagnostic selected `draft_options_strategy`, preserved the exact requested SPY expiry/strikes, executed the provider-priced Gamma tool, and created the correct temporary Strategies record. Final model synthesis then failed because the stateless continuation replayed output-only `status`; the transport now strips that field while preserving encrypted reasoning and has deterministic regression coverage. Because the corrected continuation was not intentionally rerun against the live provider, this is tool-selection/argument/state and failure-diagnosis evidence, not successful live model-tool-model acceptance.

Implementation note (2026-09-04, Checkpoint 8F):

- `run_strategy_lab_portfolio_backtest` is an automatic read-only registry action with one strict schema for a name, benchmark, lookback, minimum shared observations, and one to 25 exact signed listed-market legs. Gamma rejects missing identifiers, zero/non-finite weights, unsupported asset classes, out-of-range assumptions, and insufficient history instead of inventing or substituting inputs.
- The action uses `ResearchService.compose_strategy_lab_portfolio`, preserving requested signed weights in the authoritative inputs while the established analytics path gross-normalizes exposure for return composition. Output retains metrics, period coverage, alignment diagnostics, leg contributions, bounded Risk-leg summaries, provenance, warnings, and explicit temporary assumptions: zero risk-free rate, excluded costs/slippage, and no simulated rebalancing.
- Successful explicit requests create one seven-day `copilot.working-analysis.v1` record with `analysis_type=strategy_lab_portfolio_backtest` and `copilot.strategy-lab-working-analysis.v1` materialization metadata. Strategy Lab / Composer displays a compact `TEMPORARY` module and hydrates the exact name, benchmark, lookback, minimum-overlap value, identifiers, classes, and signed weights into the existing editable draft; opening does not save, rebalance, or trade.
- Deterministic acceptance starts from an unprepared Copilot session, requests `QQQ=+0.60`, `IWM=-0.40`, `SPY`, 504 days, and 100 minimum observations, verifies the exact provider lookups and tool arguments, then covers restart replay, materialization, discard, and rejected reopen. Focused backend and frontend coverage, the full 431-test frontend suite, TypeScript typecheck, and production build passed. Mock browser verification exercised the actual Copilot-run-inspector-to-Strategy-Lab handoff at 1800, 1024, and 640 CSS pixels: the exact draft and temporary module remained visible, no viewport overflow was introduced, and the application console stayed error-free. The build retained only the pre-existing IV SVG-interaction and Surface3D unused-export warnings. No live API call was needed or claimed; the configured key remained unchanged.

Implementation note (2026-09-05, Checkpoint 8G):

- `run_prediction_market_comparison` accepts two to six exact, distinct normalized market IDs, one supported range, and an explicit nullable resolution. It never adds the current contract, discovers related alternatives, truncates the requested basket, or substitutes an unavailable contract. Prediction-comparison prompts bypass public-company identity resolution. The legacy selected-contract context tool remains available with its existing behavior.
- The existing comparison service supplies per-contract statistics, aligned probability changes, pairwise spread/correlation analytics, basket framing, provider timestamps, coverage and methodology. Missing contracts remain explicit IDs and warnings. A result with fewer than two loaded contracts is unavailable and cannot materialize; a usable partial comparison is degraded. Retained charts are capped at 400 points per contract and 200 per pair, with a visible sampling warning when needed; full-observation statistics remain unchanged.
- Seven-day `prediction_market_comparison` working records use `copilot.prediction-comparison-working-analysis.v1`. Compare displays their original evidence independently of live selections and saved sets. Opening and refreshing do not recompute the comparison or save a basket. The temporary banner shows the retained timestamp, requested range/resolution, expiry, and a return-to-live action. Expired evidence is withheld instead of replaced under the temporary heading.
- Verification and baseline failures are recorded in [Checkpoint 8G acceptance](audits/copilot_checkpoint8g_2026-09-05.md). This is deterministic and simulated Responses acceptance, not a claim of successful live OpenAI or venue acceptance. The approximate 90% overall completion estimate stays unchanged while remaining representative analyses, generalized approval/resume and the release gate remain open.

#### K. Generalized interruptions, recovery, and role transition — checkpoint 9 complete (94%, 2026-10-04)

The [Checkpoint 9 acceptance report](audits/copilot_checkpoint9_acceptance_2026-10-04.md) certifies the deterministic exit criteria: original run/turn/context/observations/budgets survive approval and restart; confirmed DCF effects never repeat; stale context, rejection, cancellation, retry exhaustion and interruption are typed/tested; shared shelf/tab lifecycle supports progress, Stop, reconnect and recovery. Agent controls cannot approve or execute Operator work before explicit authority selection. No additional durable mutation family or permission was introduced. The final focused recovery suite has 30 cases, frontend has 460 tests, the standalone eval has 31 deterministic passing cases, and 16 browser journeys cover the affected flows and Options continuity. Broader live/release gates remain in L.

- [x] Generalize the DCF proposal pattern into reusable pause/approve-or-reject/resume-the-same-run. Future durable local research-state consumers must supply typed diffs, persistence/rollback and permission tests; add explicit working-analysis promotion only where a product workflow requires it.
- [x] Persist the unfinished run snapshot, plan cursor, observations, budgets, working-state ids, context fingerprint, pending tool call, and approval decision.
- [x] Add bounded tool retry, replan, resume-after-restart, and stale-context behavior without replaying already committed side effects.
- [x] Make Agent-to-Operator escalation visible and intentional. The original Agent run may propose the workflow, but it cannot execute until Operator authority is selected.
- [x] Keep all execution-capable families structurally absent from both roles.

#### L. End-state validation and release gate — blocker

2026-10-05 acceptance: backend/frontend/eval and bounded live outcomes are verified as recorded in the [dated acceptance report](audits/copilot_checkpoint10_acceptance_2026-10-05.md). **Do not mark this gate complete:** the direct Options comparison, native screen-reader certification and complete charge reconciliation remain open. Reduced-motion, responsive/keyboard, migration/replay, mock/disabled-provider contracts and the isolated Script contract have current evidence; provider-specific limitations retain their warnings.

- Backend: provider event parsing, structured output/refusal/incomplete handling, closed-loop continuation, cancellation, working-state persistence/replay, migrations, permission/confirmation invariants, and model-policy tests.
- Frontend: streamed reducer, transcript blocks, source navigation, app materialization, temporary-versus-durable state, artifact editing, error states, Stop/Retry, responsive inspector, keyboard navigation, and accessibility tests.
- Evals: entity acquisition, argument fidelity, plan quality, tool selection, adaptation after observations, stopping behavior, grounded synthesis, citation validity, warning preservation, approval interruptions, resume behavior, final usefulness, and cost/latency capture.
- Representative acceptance cases: unloaded `LMT` fair value; a user-specified hypothetical multi-asset portfolio; a specified portfolio risk shock; an options realized/implied comparison; and one cross-domain workflow requiring replanning after a degraded tool result.
- Live smoke: Agent and Operator paths for representative single-name, CPI/Fed, oil, portfolio-risk, and approval-resume prompts against intentionally configured providers.
- Regression: shelf and dedicated-tab parity, session/run reopen after restart, offline/mock behavior, disabled-provider behavior, and no execution-capable tools.

### Delivery Order

1. ~~Provider-native streaming, shared run lifecycle, bounded replay, and explicit provider state.~~ Completed 2026-07-17 at checkpoint 1 (76%).
2. ~~Typed transcript blocks, validated claim/source resolution, and dedicated-tab evidence parity.~~ Completed 2026-07-24 at checkpoint 2 (80%).
3. ~~In-tab artifacts/memos and session lifecycle completion.~~ Completed 2026-07-25 at checkpoint 3 (86%).
4. ~~Fix the focused New Chat, composer-clear, and storage-warning presentation regressions recorded in the archived `docs/archive/copilot_v2_checkpoint3_prompt.md`.~~ Completed 2026-07-25 (see the note under workstream F).
5. ~~Live operator events, cancellation, and inline confirmations.~~ Completed 2026-07-25 at checkpoint 4 (91%).
6. ~~Missing context/tool coverage and source navigation.~~ Completed 2026-07-25 at checkpoint 5 (94%).
7. ~~Versioned, capability-aware model/storage policy and eval-backed routing decision.~~ Completed 2026-07-25 at checkpoint 6 (97%). The historical GPT-5.5 baseline was superseded by the explicitly requested and verified `gpt-5.6-luna` migration on 2026-08-31; the custom Operator remains the default orchestrator because no authorized live comparison justified a switch.
8. ~~Agents SDK checkpoint-4 default decision.~~ Keep the custom loop as default until a later live comparison demonstrates a measured advantage.
9. ~~Safe provider/model/storage diagnostics and replayable observability.~~ Completed 2026-07-25 at checkpoint 6. First-run guidance, accessibility, responsive/live UI certification, and the full release gate remain after the clarified Operator outcome checkpoints.
10. ~~Build the closed-loop Operator and model-assisted, schema-validated argument path.~~ Completed 2026-07-30 at Checkpoint 7 (82%).
11. ~~Entity-addressable tools, session-scoped working analyses and owning-tab materialization.~~ Checkpoint 8 complete on 2026-09-06 (92%); the acceptance matrix covers representative domain families and exact retained evidence reuse in both runners.
12. ~~Generalize approval interruption, same-run resume, recovery/replanning, and visible Agent-to-Operator transition.~~ Checkpoint 9 verified 2026-10-04 (94%); existing DCF consumer, shared run lifecycle and deterministic recovery/authority acceptance.
13. Pass trace-level deterministic and live acceptance cases against the clarified completion boundary.
14. Optional external deep research; later voice.

Do not start with model-string replacement alone. Any future candidate-model rollout must use the Checkpoint 6 policy and land with provider streaming, capability validation, usage instrumentation, and recorded eval/live evidence so it improves the product rather than merely changing metadata.

The percentages attached to completed Checkpoints 1 through 7 below are historical gates under earlier completion boundaries. They document verified foundation work but do not override the current **approximately 94%** end-state estimate after Checkpoint 9.

### Definition Of Done

- Provider-native deltas reach the UI before completion; the fake typewriter path is removed.
- Every completed live turn ends in one schema-valid final block or a typed non-success state.
- All source-backed claims resolve to known source ids; unsupported claims are inference or missing data.
- All operator tools pass the server action registry; forbidden market/account/wallet/host-code actions do not exist in the registry. The separately approved Script actions are limited to their isolated runtime and exact-source/input contracts.
- An Operator request can acquire an unloaded supported entity, create explicit ephemeral working state, run tools, observe results, adapt, and synthesize the requested conclusion.
- User-specified analytical parameters survive intent translation into strict tool schemas or fail visibly; hidden unrelated defaults do not count as success.
- Tool observations feed the same run's next decision and final answer; generic execution summaries do not satisfy analytical requests.
- Temporary work can materialize in the owning Gamma surface without becoming durable user state.
- Confirmation-required actions cannot apply without the exact active token and visible diff; approve/reject resumes the same unfinished run.
- Session replay after app restart reproduces the final transcript, trace, artifacts, context metadata, working-state references, observations, budgets, and pending interruption.
- The dedicated tab supports full memo/report editing and export.
- The shelf can promote a thread into the tab without context loss.
- Model/profile/orchestrator routing is replayable and backed by recorded eval results against the current `gpt-5.6-luna`/custom-loop baseline plus retained historical comparisons; no future default changes without measured evidence.
- Trace evals and live/frontend/backend suites cover entity acquisition, parameter fidelity, adaptation, stopping behavior, synthesis, approval/resume, and happy, degraded, unavailable, refused, incomplete, cancelled, and provider-error paths.
- When Workstream 2A is present, Script evals additionally prove role separation, explicit-run intent, staged Operator revisions, immutable source/input hashes, output retention, and the absence of Gamma/host/credential/broker/wallet/network authority.

## Smart Depth Policy

The agent must not run every domain for every request. It should adapt the plan to the request.

Example depth behavior:

| Request | Expected depth |
|---|---|
| "Research NVDA" | Deep Fundamentals and Equity Research, medium Options/news/estimates, light Macro unless relevant. |
| "Research NVDA into CPI/Fed week" | Medium Fundamentals, deep Macro/Rates and Options event risk, recent news/context. |
| "What is going on in oil?" | Deep Commodities and relevant Sealanes, Macro, Prediction Markets, and news context; explicit degradation when AIS, curves, inventories, routes, or feeds are unavailable; no DCF or invented maritime risk. |
| "Is my portfolio exposed to rate shock?" | Deep Portfolio/Risk/Macro within the selected account or research-book boundary; no rebalance, trade, order, or company memo unless separately requested. |
| "Stress my AI basket if front-end rates rise 100 bps" | Deep Strategy Lab/Research/Risk/Macro; light Fundamentals/Options only for major constituents if requested. |

Depth profiles:

- `quick`: answer from current context plus at most a small number of cheap tools.
- `standard`: run the most relevant domains and save a session trace.
- `deep`: broader cross-domain pass, outside context, explicit missing-data list, and report-ready synthesis.
- `user_directed`: user names domains or analyses; planner respects those unless impossible or unsafe.

The planner should produce a structured plan before execution for non-trivial requests:

```json
{
  "intent": "single_company_research",
  "target_entities": [{"kind": "ticker", "id": "NVDA"}],
  "depth_profile": "standard",
  "domain_plan": [
    {"domain": "fundamentals", "depth": "deep", "reason": "single-company valuation request"},
    {"domain": "options", "depth": "medium", "reason": "earnings/event risk may matter"},
    {"domain": "macro", "depth": "light", "reason": "background context only"}
  ],
  "requires_confirmation": false,
  "expected_artifacts": ["session_trace", "research_memo"]
}
```

## Action Taxonomy

All tools should be classified by action type.

### 1. Read Context

Loads already available Gamma state or fetches a domain workspace payload.

Examples:

- `portfolio.get_snapshot`
- `research.get_scope_context`
- `fundamentals.get_company_context`
- `macro.get_workspace_context`
- `commodities.get_workspace_context`
- `options.get_surface_context`

Default permission: automatic.

### 2. Run Analysis

Runs deterministic Gamma analytics from typed inputs.

Examples:

- `risk.run_var`
- `risk.run_contribution`
- `risk.run_scenario`
- `research.run_scope_analysis`
- `options.compare_realized_implied`
- `fundamentals.run_reverse_valuation`
- `commodities.inspect_curve_spreads`
- `prediction_markets.compare_related_contracts`
- `strategy_lab.run_research_script` only under the separate isolated Script Workspace contract and an explicit current-turn run request

Default permission: automatic if read-only and bounded by request limits.

### 3. Fetch External Context

Uses approved read-only providers for current context.

Examples:

- `news.fetch_recent_company_news`
- `news.fetch_macro_context`
- `estimates.fetch_consensus_snapshot`
- `transcripts.fetch_recent_earnings_transcript`
- `filings.fetch_latest_company_filing`

Default permission: automatic for configured providers if no sensitive credentials are exposed to the model. Must include provenance and freshness. General web search should be a fallback or explicit user-directed mode, not the default durable provider strategy.

### 4. Draft Change

Produces a proposed local research-state mutation without applying it.

Examples:

- `fundamentals.propose_dcf_update`
- `research.propose_saved_scope`
- `strategy_lab.propose_composition`
- `strategy_lab.draft_research_script`
- `copilot.propose_memo_edit`

Default permission: automatic. Must return a diff, rationale, expected impact, warnings, and rollback/snapshot path if applicable.

### 5. Apply Change

Applies a local research-state mutation after user confirmation.

Examples:

- `fundamentals.apply_dcf_update`
- `fundamentals.save_dcf_snapshot`
- `research.save_scope`
- `copilot.create_memo`
- `copilot.update_memo`

Default permission: confirmation required unless the user explicitly requested an unambiguous save-only action.

Confirmation policy can become more permissive later after trust is earned through usage, but the initial Research Operator posture should stay conservative:

- automatic for read-only context loading, bounded analytics, simulations, and draft diffs;
- automatic for passive session traces;
- confirmation-required for durable local research-state changes such as DCF edits, saved strategy objects, saved scopes, memo overwrites, watchlists, or model snapshots unless the current user turn explicitly requested the exact save/export action;
- never allowed for market execution, account modification, wallet signing, wallet transactions, rebalancing, local/host code execution, or code execution outside the approved isolated Research Script Workspace.

### 6. Save Artifact

Persists research output.

Examples:

- `copilot.save_session`
- `copilot.create_memo`
- `copilot.export_report_markdown`
- `fundamentals.save_dcf_snapshot`
- `research.save_research_object`

Default permission: confirmation usually not required for passive session trace; required for overwrites or model changes.

### 7. Navigate UI

Opens a relevant tab/mode/lens for user inspection.

Examples:

- `ui.open_fundamentals_dcf`
- `ui.open_risk_scenarios`
- `ui.open_macro_rates_policy`

Default permission: automatic if non-destructive. This is a convenience layer, not the analytical execution layer.

## Tool Registry Requirements

Every agent tool should have:

- stable `tool_id`;
- domain;
- action type;
- read-only flag;
- mutation flag;
- confirmation policy;
- input schema;
- output schema;
- provenance behavior;
- timeout/retry policy;
- request-limit policy;
- whether it can call external providers;
- expected warnings/failure modes;
- test coverage owner.

Example shape:

```python
@dataclass(frozen=True)
class ResearchActionDefinition:
    tool_id: str
    domain: str
    action_type: str
    description: str
    input_schema: dict[str, object]
    output_schema: dict[str, object]
    read_only: bool = True
    mutates_local_state: bool = False
    requires_confirmation: bool = False
    external_provider: str | None = None
    timeout_seconds: float = 30.0
```

## Domain Coverage Target

Initial target domains and likely tools:

### Portfolio

- snapshot summary
- exposure/concentration summary
- performance/local-history context
- handoff into Risk

### Equity Research

- build single-name scope
- build synthetic scope
- run scope analysis
- compare scope vs benchmark
- save/reload research object

### Strategy Lab

- inspect imported return stream
- compose Gamma objects
- run backtest/analyze
- run regime/stress lens
- save run
- draft a session-ephemeral research script through the strict Workstream 2A action
- explicitly run an immutable Script revision in the isolated runtime and return typed outputs
- stage Operator code revisions without overwriting the user-controlled canonical source

### Risk

- run VaR/CVaR
- run contribution analysis
- run beta/correlation
- run scenario stress
- summarize coverage gaps

### Options / IV

- load IV surface
- inspect skew and term structure
- compare realized vs implied
- inspect session status and data-quality warnings
- summarize event/volatility risk

### Fundamentals

- search/select company
- load overview
- load financials
- load peers
- load filings/reference context
- run reverse valuation
- load DCF
- propose DCF change
- apply DCF change after confirmation
- save DCF snapshot

### Macro

- load snapshot
- load cross-asset divergences
- load rates/policy context
- load events/regimes
- load trade/country context (since 2026-12-14: `inspect_country_compare` for the official cross-country matrix and `inspect_goods_partner_network` for IMF IMTS goods partners and a single bilateral relationship)
- identify relevant macro context for a non-macro query

### Commodities

- load workspace
- inspect selected curve
- inspect spreads
- inspect inventories/fundamentals
- inspect events/cross-domain notes

### Prediction Markets

- screen markets by topic
- load market detail/history
- inspect flow/wallet context
- inspect related markets
- inspect calibration

### Crypto

- screen token universe
- load token detail
- load price/liquidity/flow summary
- compare token to basket
- inspect narrative/sector context

### External Context

- recent news
- analyst estimates
- earnings transcript snippets
- SEC/company filing deltas
- official macro/event calendars

External context must be strictly read-only and provenance-rich.

## Confirmation Policy

Confirmation is required when:

- a tool mutates local research state beyond passive session logging;
- a tool overwrites an existing saved object;
- a tool changes DCF assumptions, peers, saved strategy objects, memos, or watchlists;
- a tool creates a report intended as a durable artifact and the user did not explicitly ask to save/export;
- the action is ambiguous or the planner cannot identify the target entity confidently.

Confirmation can be skipped when:

- reading data;
- running bounded analytics;
- creating an ephemeral session trace;
- generating a draft;
- saving a memo/report that the user explicitly requested in the current turn and no overwrite is involved.

For DCF/state edits, always return:

- current value;
- proposed value;
- rationale;
- downstream valuation impact if available;
- source ids used;
- warnings;
- snapshot/rollback plan.

## Persistence And Reports

The final harness should persist:

- session id;
- user prompt;
- normalized research plan;
- tool call trace;
- tool outputs or compact summaries;
- source refs and warnings;
- context snapshots;
- generated synthesis;
- saved artifacts;
- user confirmations;
- final report or memo.

Reports should separate:

- source-backed claims;
- model-inferred claims;
- assumptions;
- missing data;
- warnings/caveats;
- tool trace summary;
- saved Gamma artifacts such as DCF snapshots or saved scopes.

## Architecture Recommendation

Short term:

- Extend the current `CopilotService` tool registry and provider wrapper.
- Add a structured planner output before tool execution.
- Keep using the current Responses API provider if the orchestration remains simple.

Medium term:

- Introduce a `ResearchActionRegistry` separate from `CopilotService`.
- Move domain tool definitions closer to their domain services while exposing a shared registry interface.
- Add confirmation tokens and durable action traces.
- Add external context provider adapters.

Long term:

- Migrate orchestration to the OpenAI Agents SDK when the workflow needs specialists, handoffs, guardrails, tracing, resumable state, or richer eval loops.
- Keep Gamma's own tool execution and permission checks server-side.
- Treat the model as planner/orchestrator, not as the authority on whether an action is allowed.

## Suggested Backend Modules

Potential module split:

```text
src/models/research_actions.py
src/application/research_action_registry.py
src/application/copilot_planner.py
src/application/copilot_orchestrator.py
src/application/copilot_confirmation_service.py
src/application/copilot_report_service.py
src/services/news_adapters.py
src/services/estimate_adapters.py
```

Do not introduce all of these at once. Add them when the current `CopilotService` starts becoming too large or when tests need clearer seams.

## Progression Path

Future agents should update this checklist in place.

### Phase 0 - Documentation And Boundary

- [x] Create living agentic harness spec.
- [x] Reconcile this document with `roadmap.md` if the roadmap changes.
- [x] Add current GPT-5.6, streaming, structured output, caching, Multi-agent, and deep-research references.

### Phase 1 - Planner-Only Prototype

- [x] Add structured research-plan schema.
- [x] Add planner route or planner mode that returns intent, entities, depth profile, domain plan, and expected artifacts.
- [x] Add tests for representative prompts:
  - "Research NVDA"
  - "Research NVDA into CPI/Fed week"
  - "What is going on in oil?"
  - "Is my portfolio exposed to rate shock?"
- [x] Show plan preview in Copilot workspace for non-trivial requests.

### Phase 2 - Read-Only Multi-Domain Execution

- [x] Convert current Copilot drilldown tools into action-registry entries or a compatible adapter.
- [x] Add bounded read-only execution against the selected plan.
- [x] Add tool traces to persisted sessions.
- [x] Add source/warning aggregation across domains.
- [x] Add tests for planner-to-tool execution.

Implementation note:
- First-pass execution lives at `/copilot/research-plan/execute`. It reuses the deterministic planner, executes only registered read-only Gamma tools, bounds execution to a small number of domains/tools, skips missing loaded contexts and unavailable external-provider work with explicit warnings, aggregates sources/tool traces, and persists the execution as a Copilot session turn.

### Phase 3 - Smart Depth And Budgeting

- [x] Implement `quick`, `standard`, `deep`, and `user_directed` profiles.
- [x] Add per-domain cost/latency estimates.
- [x] Add max tool-call, max provider-call, and max elapsed-time guards.
- [x] Add "why this domain was/was not used" output.

Implementation note:
- Phase 3 keeps the deterministic planner/executor path and adds profile-level execution budgets, per-domain tool/provider/latency estimates, explicit selected/omitted domain decisions, and bounded executor guards for max domains, tool calls, provider calls, and elapsed time. The Copilot workspace plan preview now surfaces the budget envelope and domain-use rationale. Representative tests cover quick, standard, user-directed, planner-budget metadata, domain decisions, and quick executor bounds.

### Phase 4 - External Context Providers

- [x] Harden news provider boundary for company, macro, commodity, and event context.
- [x] Add analyst estimate provider boundary if a viable provider is selected.
- [x] Add transcript/filing delta context if needed.
- [x] Add provenance and freshness labels for all external context.
- [x] Add fallback behavior when providers are missing or stale.

Implementation note:
- Phase 4 now executes through the same bounded planner/executor path as the read-only Gamma tools. `external_context` is a real Copilot context domain with `get_external_context_summary`, backed by the existing normalized `NewsService` provider boundary. It classifies company, macro, commodity, and event prompts into a compact external-context profile, fetches only approved read-only news/event provider data, filters relevant items, emits source refs for the feed and individual items, and returns freshness labels on the feed and every item. Analyst estimates, transcripts, and filing deltas are represented as explicit unavailable provider boundaries until a viable adapter is selected; company filing chronology should continue to come from the SEC-backed Fundamentals context rather than invented external deltas. Missing, failing, unavailable, and stale providers return warnings and unavailable/stale freshness labels instead of confident claims. Tests cover the tool boundary and planner execution path.

### Phase 5 - Research Reports

- [x] Add report schema and templates.
- [x] Generate reports from session traces and selected artifacts.
- [x] Export memo/report as Markdown.
- [x] Include source-backed claims, inferred claims, assumptions, missing data, warnings, and tool trace summary.
- [x] Add report snapshot tests.

Implementation note:
- Phase 5 now has a deterministic report layer over persisted Copilot session traces. `CopilotResearchReport` and `CopilotReportToolTraceSummary` define the typed report contract, `CopilotReportService` compiles selected turns and memo artifacts into source-backed claims, inferred claims, assumptions, missing-data warnings, source refs, and tool traces, and `/copilot/sessions/{session_id}/report` plus `/copilot/sessions/{session_id}/report/export` expose JSON and Markdown outputs. Memo Markdown export remains supported through the existing memo route. Tests cover report generation and Markdown snapshot sections.

### Phase 6 - Confirmed Local Research-State Mutations

- [x] Add draft mutation schema and diff renderer.
- [x] Add confirmation token flow.
- [x] Add `fundamentals.propose_dcf_update`.
- [x] Add `fundamentals.apply_dcf_update` after confirmation.
- [x] Save DCF snapshot before or after confirmed edits according to UX decision.
- [x] Add similar confirmed flows only where there is clear product value.

Implementation note:
- Phase 6 now has a narrow confirmed-mutation backend path for local Fundamentals DCF research state. `/copilot/mutations/fundamentals/dcf/propose` accepts explicit typed DCF assumption / override updates, returns a persisted draft mutation with structured diff entries, rendered diff text, warnings, and a confirmation token, and does not change the DCF model. `/copilot/mutations/{mutation_id}/apply` requires the matching confirmation token, saves a pre-change DCF snapshot as rollback context, applies the DCF payload through the existing Fundamentals service, and records the mutation as applied. The Copilot action registry now distinguishes `draft_change` from `apply_change`, with only the apply action marked as local-state mutating and confirmation-required. No other confirmed mutation families were added because DCF is the only current high-value, well-bounded research-state edit target in this phase.

### Phase 7 - Agents SDK Operator Orchestration

- [x] Decide whether to adopt Agents SDK for the Research Operator path.
- [x] Prototype Agents SDK orchestration behind the existing Gamma action registry.
- [x] Preserve existing Gamma permission checks and local persistence.
- [x] Add traces/evals for tool selection quality.

Implementation direction:

- The user has approved adopting Agents SDK for the Research Operator path. Treat Phase 7 as a controlled migration, not an open-ended rewrite.
- Keep the Research Agent path working on the current planner/executor/report foundation while the operator path is prototyped.
- Build the Agents SDK operator behind the same Gamma action registry shape used by the current executor. Agents SDK may plan, coordinate, trace, and hand off, but it must not bypass Gamma's server-side permission checks, confirmation tokens, or persistence.
- Compare the hybrid prototype against the current custom loop on concrete operator tasks: DCF edit proposal/apply, reverse valuation plus report, risk shock analysis, hypothetical portfolio comparison, Strategy Lab backtest, and cross-domain single-name event report.
- Promote Agents SDK into the default Research Operator orchestrator after the prototype preserves existing behavior and materially improves progress streaming, trace quality, resumable state, handoffs, eval coverage, or maintainability as tools grow.

Research Operator build path:

1. Define operator-grade action contracts.
   - Move tool metadata toward a standalone `ResearchActionRegistry`.
   - Require every operator tool to declare action type, permission policy, input/output schema, provenance behavior, timeout, retry safety, and mutation behavior.
   - Keep domain services as the execution authority.

2. Add operator plans.
   - Extend the planner so it can output an ordered test plan, not just domain relevance.
   - Include intended artifacts, confirmation checkpoints, expected runtime/cost, and what would cause the plan to stop early.
   - Show the plan to the user before long or state-changing runs.

3. Expand read-only operator tools first.
   - Prioritize `risk.run_scenario`, `risk.run_contribution`, `fundamentals.run_reverse_valuation`, `strategy_lab.run_backtest`, `research.run_scope_analysis`, options event/volatility comparisons, and portfolio/hypothetical comparison tools.
   - These should run automatically when bounded and relevant because they do not mutate durable state.

4. Expand draft-and-confirm mutation tools second.
   - Generalize the DCF mutation pattern to other high-value local research state only after the read-only operator path is reliable.
   - Candidate families: saved research scopes, Strategy Lab compositions, memo edits, watchlists, scenario/model snapshots, and hypothetical portfolio definitions.
   - Every mutation must return a diff, rationale, warnings, source ids, and rollback/snapshot context where applicable.

5. Add progress, trace, and report surfaces.
   - [x] Emit plan, step-start, tool-result, warning, confirmation-needed, artifact-created, and final-report events.
   - [x] Persist the full operator run as a session trace.
   - Generate reports that distinguish source-backed claims, inferred claims, assumptions, missing data, warnings, and exact tool calls.

Implementation note:
- Operator progress events ride on `/copilot/operator-plan/execute` results as `operator_events` and are persisted with Copilot turns. The backend remains authoritative for execution state; the Copilot workspace renders the trace for inspection only. Checkpoint 7 adds observation-linked `copilot.operator.loop.v1` traces for both capable-provider custom Responses execution and the Agents SDK variant, while deterministic fallback traces remain supported for mock/disabled providers.
- Operator trace events now include compact `output_summary` payloads on completed/failed tool results and `output_summaries` plus `failed_steps` in final reports. Full `outputs` remain available for compatibility, while the compact summaries make per-step results easier to scan and distinguish skipped steps from actual tool failures.
- Research report generation now consumes persisted operator events in addition to tool traces, so confirmation-needed, skipped, completed, and failed step statuses retain source ids, compact output summaries, and event-level warning provenance in exported report summaries.
- Generated research reports now expose a structured `warning_provenance` section alongside the existing flat `warnings` list. Precise operator event warnings are preferred, final-report aggregate warnings are used only as fallback provenance, and Markdown exports include a compact warning-provenance section.
- Custom-loop and Agents SDK operator final events now include `output_retention` metadata. The `outputs` key remains present for compatibility, but very large full outputs are replaced with per-step compact summaries once they exceed the payload budget.
- Agents SDK orchestration exists behind `GAMMA_COPILOT_OPERATOR_ORCHESTRATOR=agents_sdk`. Gamma-owned custom orchestration remains the default, now using the adaptive Responses loop when the provider supports it and deterministic fallback otherwise. The SDK path exposes one strict `FunctionTool` per authorized read-only action, independently re-authorizes and validates every model-produced argument object through `ResearchActionRegistry`, returns bounded observations to the agent, emits the shared event contract, and persists the model's typed final card as a normal Copilot turn.
- A local benchmark harness lives in `evals/copilot_operator_eval.py`. It compares the custom path with an offline stubbed Agents SDK path on the approved benchmark set and can optionally include a live Agents SDK run when `OPENAI_API_KEY` is configured and the caller passes the live flag. Its closed-loop gate requires `model_final_output`, observation summaries, a typed stop reason, and a substantive card; a generic executed-tool count fails. A no-secret SDK contract smoke test verifies exact manual `FunctionTool` schemas, `Runner.run`/`run_streamed(..., max_turns=...)`, and `ModelSettings(parallel_tool_calls=False)` without an API call.
- Live smoke note: using the existing `.env` `OPENAI_API_KEY`, the real Agents SDK path successfully ran the bounded portfolio rate-shock operator case on 2026-05-31. The run used `GAMMA_COPILOT_MODEL=gpt-5.4`, executed registry tools through `openai_agents_sdk_operator`, emitted the normal operator event contract, and returned `ready`. The current OpenAI docs list `gpt-5.5` and medium reasoning as the newer baseline, so model/reasoning migration should be handled as a separate eval-backed tuning pass rather than folded into the operator default switch.
- GPT-5.5 migration note: a narrow live benchmark on 2026-06-03 compared the custom loop, `gpt-5.4` low, `gpt-5.5` medium, and `gpt-5.5` low on the existing Research Operator eval set. The custom loop passed all cases and remains the default orchestrator. The `gpt-5.4` low Agents SDK path missed the required reverse-valuation tool on the cross-domain event-report case and hit the max-turn guard. Both `gpt-5.5` variants passed all cases; `gpt-5.5` low matched medium on tool selection, confirmation stops, and trace/report quality while using fewer measured SDK tokens and lower SDK latency, so the feature-flagged Agents SDK operator config now defaults to `gpt-5.5` with `low` reasoning. This does not change Gamma's action registry, permission boundaries, or default custom-loop orchestrator.

Current Research Operator state (foundation inventory, not the desired end state):

- `run_risk_contribution_analysis` is automatic read-only and runs Gamma's existing risk engine from the active portfolio or research snapshot. It returns contribution rank, coverage/concentration metrics, VaR/beta/correlation context, bounded Monte Carlo diagnostics when requested, warnings, and provenance without relying on a precomputed UI risk result or changing any state.
- `run_risk_scenario_analysis` is automatic read-only and now accepts typed, bounded shock inputs (`scenario_type`, `rate_shift_bps`, `equity_shock_pct`, `duration_proxy_years`, and explicit `symbol_shocks`). Gamma still computes VaR/contribution/frontier metrics through the existing risk engine; the new `shock_proxy` block is a transparent position-level estimate, not full curve or factor repricing.
- `run_research_scope_analysis` is automatic read-only and runs Gamma's existing ResearchService scope analysis from an active single-name or synthetic research result, or explicit typed scope arguments. It returns scope metrics, structure, coverage, constituent diagnostics, warnings, and provider provenance without saving scopes, loading durable research objects, rebalancing, or modifying state.
- `run_strategy_lab_backtest` is automatic read-only and summarizes the active normalized Strategy Lab imported result, composition, or comparison. It does not execute strategy code, restore raw uploaded CSV rows, save research objects, rebalance, or modify portfolios.
- `run_strategy_lab_portfolio_backtest` is automatic read-only and resolves exact signed listed-market legs plus benchmark/lookback/minimum-overlap assumptions through the existing Strategy Lab portfolio-composition service. It persists a session-ephemeral Composer working analysis with explicit zero-cost/no-slippage/no-rebalancing assumptions and never saves, substitutes identifiers, rebalances, routes orders, or trades.
- `run_hypothetical_portfolio_comparison` is automatic read-only and builds a temporary long-only synthetic research scope from typed legs/weights, compares its normalized return stream to a benchmark through the existing Compare/Scenario service path, and can optionally hand the temporary fixed-notional snapshot to Risk for bounded contribution analytics. It returns coverage, relative metrics, optional risk handoff output, warnings, and provenance without saving, rebalancing, or trading anything.
- `run_options_realized_implied_comparison` is automatic read-only and uses Gamma's existing IVService surface path or active Options state to compare ATM implied volatility against available provider historical-volatility fields by expiry. It returns implied moves, vol premium/ratio rows where data is sufficient, missing-history or missing-IV statuses where it is not, surface quality/collection metadata, warnings, and provenance without direct Copilot provider calls or state changes.
- `run_fundamentals_reverse_valuation` remains automatic read-only. DCF update proposals stop at draft/confirmation checkpoints; `fundamentals.apply_dcf_update` remains confirmation-required and is not run by automatic operator execution.
- `evals/copilot_operator_eval.py` currently passes for both the custom loop and offline stubbed Agents SDK path on DCF confirmation stop, reverse valuation, risk rate shock, hypothetical portfolio comparison, Strategy Lab backtest, Options realized-versus-implied comparison, research scope analysis, and cross-domain single-name event report. Checkpoint 7 adds retained argument-fidelity, validation-correction, observation-continuation, forbidden-action, budget-stop, and model-final tests plus the generic-summary eval rejection. Checkpoint 8 adds retained lifecycle and cross-tool observations in both runner paths. Remaining release benchmark gaps are broader degraded cross-domain replanning and representative live-provider acceptance, including live same-run approval resumption. Deterministic interruption/recovery acceptance is certified by Checkpoint 9.

What remains for the next agents:

1. Preserve the completed Checkpoints 8 and 9 contracts and acceptance matrices. Start Checkpoint 10: end-state trace, live-provider and release acceptance.
2. Reuse workstream K's interruptions and recovery. Any future durable mutation consumer must independently prove its exact diff, rollback, persistence and permissions before exposure.
3. Extend the Checkpoint 7 trace gate with degraded-result cross-domain replanning, unnecessary-tool, stale-context, remaining unloaded-entity families, working-state, and same-run approval-resume cases.
4. Compare the custom Responses loop and Agents SDK as later end-state contracts enter the benchmark. Promote Agents SDK only if sessions, interruptions, traces, maintainability, quality, reliability, latency, or cost show a practical advantage without weakening permissions.
5. Continue adding narrower read-only drilldowns only where they enable a representative end-to-end Operator goal. Tab-specific analytical depth remains owned by the corresponding Gamma service.

## Open Decisions

Future agents should update this section.

| Decision | Current stance | Notes |
|---|---|---|
| Direct Responses API vs Agents SDK | Keep Agents SDK as the maintained, feature-flagged Research Operator comparison path behind Gamma's registry; keep the Gamma-owned custom path as the product default, adaptive for capable providers and deterministic only for fallback/test providers. | Checkpoint 7 implements the same closed-loop authority contract in both variants. The 2026-07-30 live custom-path smoke validated typed quota failure but did not produce successful live quality/latency/cost evidence, so no orchestrator switch is justified. |
| Desired Operator harness | Closed-loop model-tool-model execution with strict server-owned authority, budgets, state, and stopping rules. | Deterministic plans remain useful fallbacks/primitives, but cannot satisfy the clarified adaptive Operator end state alone. |
| UI control vs backend tools | Backend tools are authoritative; UI navigation is convenience only. | This preserves auditability and avoids fragile DOM automation. |
| Outside info | Provider adapters first; general web search only as fallback or explicit mode. | News and estimates are context, not execution. |
| Copilot roles | Research Agent plus Research Operator, differentiated by authority. | Agent interprets the selected context with that domain's read-only tools and drafts the user must accept, without planning or operating Gamma; Operator acquires inputs and runs app-native research workflows. Authority changes are visible, never silent. |
| Working analysis | Operator may create and modify explicit session-scoped ephemeral state automatically. | Hypothetical portfolios, DCFs, scenarios, assumptions, and intermediate outputs must not be confused with durable saved objects. |
| Research Script Workspace | Complete as a narrow Strategy Lab mode behind a provider-neutral isolated runtime; mock and network-disabled Code Interpreter paths passed the exact-source/hash and retained-output gates. | Operator may draft and explicitly run, but has no unrestricted code authority. Canonical post-materialization edits are user-controlled and later Operator changes are staged. See `research_script_workspace_plan.md`. |
| Local state changes | Allowed only for research state and confirmation-required when an existing durable object will be changed. | Approval pauses and resumes the same run. Never permit market/account/wallet execution. |
| DCF | Important first confirmed-mutation use case, but not the agent's whole identity. | The agent should be domain-broad. |
| Official OpenAI guidance | Refresh before material agentic work and record the review. | Current framework/model guidance informs the design but does not override Gamma's evals or product boundary. |
| Ideas review path | Context-grounded reviews accepted (owner, 2026-11-25): `tool_choice` stays `auto`; `review_idea` and `explain_criterion_state` stay exposed for questions the Ideas context does not answer. | Decided after the I5 live acceptance, where "Review this idea" answered from the context without calling the tools. Revisit if live reviews stop being grounded in the context or the context stops carrying the criteria evaluations and tracking summary. |

## Agent Handoff Notes

When continuing this work:

1. Refresh the official OpenAI agent/tool/orchestration/state/approval/tracing guidance and record the date, URLs, and architectural effect before material changes.
2. Update the checklist above before or after implementation.
3. Keep changes aligned with Gamma's read-only boundary.
4. Prefer typed backend tools over UI-driving behavior.
5. Add trace-level tests for entity resolution, argument fidelity, planner decisions, tool adaptation, final synthesis, resumption, and permission behavior.
6. Preserve provenance and source refs in every new payload.
7. Make missing data explicit. Do not let Copilot imply a provider was available when it was not.
8. Keep the user-facing Copilot experience concise: plan, temporary assumptions, progress, findings, warnings, approvals, and saved artifacts.
9. Read and update [`research_script_workspace_plan.md`](./research_script_workspace_plan.md) before adding Script actions, materialization, runtime calls, source revisions, or script-run evals. Do not repurpose `run_strategy_lab_backtest` for code execution.
