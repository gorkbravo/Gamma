# Gamma Roadmap

## Source Of Truth

This is the only active roadmap for Gamma product direction, feature expansion, architecture planning, and "what to build next" decisions.

The previous phase-plan roadmap has been archived at [`docs/archive/roadmap_v1_phase_plan.md`](./docs/archive/roadmap_v1_phase_plan.md). Use that archive only for historical context about completed and paused first-roadmap scope. Do not treat archived phase details as current implementation instructions when they conflict with this file, the current repo state, or the README.

`roadmap_v2.md` has been removed as an active root document. Its current-state snapshot, workstreams, provider strategy, and beta-readiness direction have been merged here so agents and contributors have one planning source.

---

## Purpose

This roadmap defines the current expansion layer for **Gamma** after the first roadmap's completed and paused phase checkpoints.

The original roadmap moved Gamma from a portfolio/risk application into a first-pass multi-domain research environment. The current roadmap is about turning those first-pass surfaces into a deeper, more coherent research platform while adding only the new domains that are large enough to justify their own workspaces.

The core product boundary remains unchanged:

**Gamma is a read-only research environment, not an execution platform.**

Gamma can ingest market data, study portfolios, inspect strategies, analyze commodities, monitor vessels, compare companies, explore wallet behavior, use AI to structure research, and run isolated research scripts over copied read-only data. It should not place trades, rebalance portfolios, run execution bots, or provide unrestricted code paths with access to the Gamma host, broker/account/wallet capabilities, provider credentials, or execution systems.

This roadmap should therefore support four goals:

1. Harden and deepen the first-pass research tabs.
2. Add new research domains only when their data model and analytical surface justify the complexity.
3. Improve the shared platform layer so new tabs do not become isolated UI experiments.
4. Prepare Gamma for external testing through installer, tutorial, diagnostics, and friend/family beta readiness.

---

## Historical Roadmap 1 Checkpoint

The original roadmap is no longer active planning guidance, but its phase checkpoints explain how Gamma reached the current app shape.

| Original phase | Checkpoint status | Current interpretation |
| --- | --- | --- |
| Phase 1 - Prediction Markets | Complete first pass | Continue as an active workstream. The second pass added history depth, multi-contract comparison, and mode navigation; calibration correctness, Copilot tool access, and event-book depth remain. |
| Phase 2 - Macro | Paused around 84% | Continue as Macro hardening and global/provider depth inside this roadmap. |
| Phase 3 - Keyboard Navigation & Workspace Customization | Complete first pass | Preserve and extend as shared workspace infrastructure where useful. |
| Phase 4 - AI Copilot | Paused around 70% | Superseded by Workstream 7, now approximately 94% toward the clarified Agent/Operator end state through verified Checkpoint 9. |
| Phase 5 - Crypto | Paused around 73% | Continue as wallet/on-chain depth, narrative baskets, DEX context, and saved crypto research. |
| Phase 6 - Fundamentals | Paused around 83% | Continue as fundamentals hardening, raw/normalized inspection, reverse valuation, peers, and broader provider coverage. |

Anything previously marked deferred or paused is eligible current-roadmap scope, but should not be continued blindly. The priority rule is:

**Prioritize work that strengthens Gamma as a cross-domain research platform.**

Provider adapters, data models, reusable analytics, provenance, cross-tab handoffs, and Copilot grounding should usually outrank UI-only additions.

---

## Current App State Snapshot

_Updated: 2026-09-04; the Ideas tab was added to this snapshot on 2026-11-26; tab percentages re-checked on 2026-12-02_

Gamma is now a broad read-only research application with two primary workspaces:

- `Portfolio`: Portfolio, Risk, and Options.
- `Research`: SITREP, Ideas, Equity Research, Strategy Lab, Macro, Prediction Markets, Crypto, Fundamentals, Commodities, Sealanes, Copilot, plus cross-listed Risk and Options.

The implemented app state is materially ahead of the original second-pass starting point:

- `Portfolio` is a working account and history surface with IBKR/mock data paths, base-currency conversion, persisted local history, benchmark-aware performance, diagnostics, and account-subscribe helpers.
- `Risk` is a real read-only analytics surface for Portfolio and Research contexts, including contribution, concentration, drawdown/cumulative/rolling analytics, beta/correlation style views, Monte Carlo-style terminal return modeling, and coverage warnings.
- `Options` now has a registered multi-mode IV workspace with Overview, Chain, Surface, Realized vs IV, Implied Distribution, and Strategies views. It has live/mock IV surface collection, session start/stop/status routes, market-data mode controls, selectable display-grid surface models, option-chain quality metadata, derived skew/term/realized analytics, a local implied-probability surface, a strategy-builder payoff matrix, Gamma-owned chain/strategy Greeks, and Copilot tools.
- `SITREP` is the locked Research home and cross-domain triage surface. It reuses Research, Macro, Commodities, Prediction Markets, and News payloads, plus media/provider/status context, rather than acting as a standalone provider.
- `Ideas` (Workstream 12) joins a written thesis with evidence pinned from other tabs, criteria stated in advance and evaluated read-only by a background scheduler, hypothetical forward tracking (a canonical daily series plus an IBKR intraday layer), test and risk snapshots, Script or CSV signals with walk-forward validation, a journal and a closing review. It has Board, Idea and Review modes, a read-only Python client, and Copilot drafts that the user must accept.
- `Equity Research` owns equity market overview, scope analysis, comparables, scenario context, and saved equity research. `Strategy Lab` owns Composer, Script, Backtest / Analyze, Regime / Stress, Imports, and Saved Runs, including the completed isolated no-network Research Script Workspace.
- `Macro` is now a six-mode workspace with Snapshot, Cross-Asset, Rates & Policy, Events / Regimes, Trade Partners, and Country Compare. It has FRED, Treasury, DB.nomics, Census trade-partner, IBKR FX proxy, US event, prediction-market linkage, coherence/lead-lag, policy path, event-study, bilateral trade-context, and country-comparison logic.
- `Prediction Markets` is a four-mode workspace (Screener, Contract, Compare, Calibration) with Polymarket/Kalshi adapters, screener/detail/wallet/related routes, range- and resolution-controlled probability history with derived window statistics, per-outcome history, multi-contract comparison with spread and change-correlation analytics, event-level books that sum sibling contracts and report completeness, read-only order-book depth behind every spread reading, outward Macro/Commodities/Sealanes handoffs, backend-persisted watchlists and named comparison sets, venue status, filtering, canonicalization, freshness, and research ranking. Its Calibration mode was rebuilt on 2026-07-27 to sample each resolved contract at fixed pre-resolution lead times; the settlement print is now only a convergence diagnostic and a curve is withheld unless the sample clears a stated minimum.
- `Crypto` is a substantial first-pass workspace with CoinGecko and GeckoTerminal adapters, token overview/deep-dive/flows-liquidity modes, narratives, synthetic portfolios, DEX liquidity, flow proxies, comparison analytics, and Copilot grounding.
- `Fundamentals` is a deep current-roadmap workspace with Overview, Financials, Peers, DCF, Reverse Valuation, and Reference / Filings modes. It uses SEC/EdgarTools ingestion, IBKR market context, local peer/DCF persistence, raw-versus-normalized inspection, DCF snapshots, reverse solves, and Copilot tools.
- `Commodities` is a first-pass current-roadmap domain tab with six modes, sample/EIA/FRED/IBKR provider paths, curve/spread/inventory/event/cross-domain models, Energy and Metals analytics, and Copilot grounding.
- `Sealanes` is a paused five-mode maritime prototype with normalized maritime models, sample/static context, AISstream server-side websocket proxying, viewport live subscriptions, map overlays, route/chokepoint/port/vessel/event concepts, and clear data-provider limits.
- `Copilot` now exists both as the shell shelf and as a dedicated workspace rebuilt as a standard chat interface: conversation sidebar with search/archive/new-chat, chat transcript, pinned composer, multi-select context-scope dropdown, and Agent/Operator role controls. It supports grounded research cards, read-only domain tools, OpenAI/mock/disabled provider boundaries, versioned local sessions/turns/context snapshots, synthesis/active-tab focus, provider-native Responses streaming through a Gamma run-event contract, cancellation/timeout/idempotent terminal persistence, and typed finalized-result transcript blocks with full current ResearchCard/source/tool/warning rendering in the dedicated tab. Checkpoint 3 added rename/archive/restore/delete lifecycle operations, safe legacy migration and corrupted-record recovery, faithful restart replay, and an in-tab memo/report inspector with source-turn selection, templates, editing/autosave, preview, duplicate/delete, provenance-preserving Markdown export, and stable artifact selection. Checkpoint 7 added the bounded observation-driven Operator loop; Checkpoint 8A proves unloaded `LMT` reverse valuation with versioned session-ephemeral working state, restart/discard/expiry, and non-durable typed materialization into Fundamentals; Checkpoint 8B adds model-assisted, SEC-validated natural company-name resolution with typed ambiguity stops; Checkpoint 8C generalizes working state to exact hypothetical-portfolio legs/weights plus typed Risk shocks, with one restart-safe record and non-durable Risk materialization; Checkpoint 8D adds the same exact, restart-safe, visibly temporary contract for explicit Options realized-versus-implied comparisons; Checkpoint 8E adds exact provider-priced option-set drafts in Options / Strategies with no nearby-contract substitution or trading authority; and Checkpoint 8F adds exact signed Strategy Lab portfolio inputs plus explicit temporary assumptions and non-durable Composer materialization.
- `System` now exposes health, status, provider capabilities, provider usage diagnostics with activation-aware health labels, read-only boundary metadata, diagnostics, connection toggles, market-data mode, base-currency mutation, and account-subscribe helpers. Provider calls are attributed to the adapter that made them rather than collapsing into `unknown`, and a health row no longer quotes another provider's failure (GUA-20260903-10).
- `News` has a first-pass sample/RSS provider boundary and `/news/latest` feed route for lightweight event context.

The main remaining roadmap gaps are no longer "make the tabs exist." They are live/provider-backed reliability, provider depth, provenance adoption consistency, real cross-tab handoff actions, saved workflow depth, live-provider smoke coverage, installer/first-run readiness, tutorial flows, and richer beta-facing diagnostics/error states built on the new provider usage visibility.

### Current Tab Progress Snapshot

This table tracks the visible app tabs. It was first written on 2026-09-04 and re-checked on 2026-12-02 against the code, the commit history and the usability coverage ledger. Percentages are implementation snapshots, not release promises. Since 2026-12-02 a tab whose workstream has a mode breakdown takes the unweighted mean of that breakdown, rounded, excluding only modes the roadmap rules out of scope by design. Before, several figures sat 7 to 15 points above their own breakdown. Tabs without a breakdown keep a judgment figure. A figure is only as good as the last real use behind it: see [`docs/audits/usability/coverage-ledger.md`](./docs/audits/usability/coverage-ledger.md).

| Workspace | Tab | Current completion | What is left |
| --- | --- | ---: | --- |
| Portfolio | `Portfolio` | ~97% | The July 27 monitoring pass closed the deterministic portion of the current-pass contract. Snapshot, local history, and performance now have independent request/data states, degrade independently, and retain the last successful section through refresh and failure; duplicate snapshot/history requests coalesce while performance preserves latest intent; local history uses atomic replacement, schema/numeric/date validation, mixed-currency rejection, quarantine, interrupted-write recovery, and archive-based clearing behind an explicit confirmation; mock/provider/freshness/coverage provenance is explicit and mock mode never masks provider failure; and disconnected, unavailable-provider, unusable-subscription, empty-account, partial-quote, thin-history, missing-FX, and unexpected-failure paths have distinct messages and safe remediation. The frontend typecheck blocker recorded in that verification was cleared by the July 27 Prediction Markets fixtures. The read-only live TWS smoke gate that July 27 left open passed on 2026-12-02, after the US close, once two P2s found during it were fixed the same evening: every EUR→USD conversion used the prior session's EUR.USD close instead of the current bid/ask midpoint (GUA-20261202-12), and the local-history headline showed an account-value change that included an external cash movement as a return (GUA-20261202-14; it now reads "Stored Value Change", marked not flow-adjusted). Net liquidation and every position reconcile with TWS's own values, and the multi-session trail, restart persistence and disconnect/reconnect held. Raised from ~95% to ~97% because the gate that withheld the completion marker has passed; it is not marked complete because the four P3s it left (GUA-20261202-15 to -18: live quotes labelled "Unknown" in `Auto`, history one write behind after Retry snapshot, contradictory degraded-state wording, two unlabelled weight bases) were fixed on 2026-12-11 and merged into main on 2026-12-11 (merge commit 7475fe9), but -15 still needs its live retest in session, flow-adjusted attribution needs a cash-flow source the TWS snapshot does not provide, and quote classification has not been checked live during the regular session. Evidence: [`docs/audits/usability/gamma_portfolio_verification_2026-07-27.md`](./docs/audits/usability/gamma_portfolio_verification_2026-07-27.md) (deterministic) and [`docs/audits/usability/gamma_portfolio_live_verification_2026-12-02.md`](./docs/audits/usability/gamma_portfolio_live_verification_2026-12-02.md) (live). |
| Portfolio / Research | `Risk` | ~88% | Validate optimization assumptions more deeply, add more stress episodes or user-defined windows where useful, and expand interactive test coverage. On 2026-10-20 the Scenarios mode stopped showing frontend proxy numbers. The old "COVID-style" and "2022 rates" replays were formulas, the per-position impact had no empirical basis, "Stress corr estimate" was benchmark corr + 0.15 and "VaR breach" compared a multi-week loss with a 1-day VaR. It now uses a backend historical replay (`POST /risk/stress-replay`, loaded when Scenarios opens): the current weights are held through six documented S&P 500 peak-to-trough episodes (2007-09, Q4 2018, COVID 2020, 2022, Aug 2024, 2025 tariffs) using each position's own price history in base currency. It reports book, benchmark and active return, in-episode max drawdown and worst day, per-position P&L and share, and coverage; positions without history are flagged and treated as flat, never proxied. `/risk/compute` also returns volatility regimes (calm vs high-vol benchmark days with portfolio vol, 1-day VaR/ES and correlation), which replace the fake stress correlation. Only benchmark shocks remain hypothetical, labelled as linear beta estimates. On 2026-10-20 the per-leg research-book decomposition was verified as already complete: variance shares and parametric component VaR reconcile exactly with the book, including short legs. The same pass added historical expected-shortfall contributions per position, which sum exactly to the historical CVaR for accounts, research scopes and books and show as `ES %` / `Tail ES` in Contribution Detail. It also moved research-book correlations, the dependency network and the long-only efficient frontier from the one-column aggregate to the legs; the frontier is withheld with a stated reason when a book has shorts. Strategy Lab book handoff and idempotent auto-compute now work. The research-book / live-account mix (GUA-20260708-4, reopened as GUA-20260903-7) was closed on 2026-09-03: render identity follows the computed result rather than the source selector, so account holdings can no longer appear under a research-book header. Covered by unit and browser regressions, and re-verified live against TWS on 2026-12-02: switching between the live account and a Strategy Lab book never put holdings under the wrong header in any of the six modes, and every computed result followed the computed source. That check found that the account's dependency network paired every instrument with its cached OHLCV twin (GUA-20261202-13, P2, fixed the same evening; [verification](./docs/audits/usability/gamma_portfolio_live_verification_2026-12-02.md)). The figure stays at ~88%: the live check closes a verification gap, not the optimization, stress-window and test-coverage work above, and the Research Scope Snapshot source has not been exercised live. |
| Portfolio / Research | `Options` | ~68% | Harden live-provider smoke coverage, broaden the verified manual IV/skew capture history, improve expiry/strike and moneyness controls, make source/Greeks assumptions more inspectable, make underlying-history sourcing more durable, and deepen Research/Fundamentals/Copilot handoffs. View-scoped adaptive polling, visible-symbol loading, scoped IV errors, and honest empty-surface reasons landed on July 12; SSVI visuals now separate observed option-pair IV points from fitted surface/smile/term geometry. A July 24 live XLE API/browser retest passed with 21 provider-backed points. Checkpoint 8D adds typed non-durable Copilot realized-versus-implied materialization and prevents an older session-status surface from overwriting an explicitly selected symbol; live-provider acceptance for that workflow is still open. Re-based on 2026-12-02 to the mean of its mode breakdown (it read ~76%). A live SPY check in session on 2026-12-02 passed the Max surface, the linear-to-SSVI switch, a probability slice, the Straddle template with Net Theta, realized volatility and the Strategies read-only wording ("Research sizing only. Gamma does not route, place, or stage orders."), so that wording is not missing as the re-base said; it found that a sparse expiry's flat strike extension fed the Term headline and the owned Greeks unmarked (GUA-20261202-11, P2, fixed the same evening: Term now spans only expiries quoted around the money, and Greek rows without a quote at their strike are marked; [findings](./docs/audits/usability/gamma_usability_findings_2026-12-02-options.md)). |
| Research | `SITREP` | 100% / Complete for this pass | Closed with backend-persisted triage notes/states and migration, grounded Copilot context, enriched/deduped multi-source news, lens-preserving handoffs, shared provenance/quality badges, per-section age/oldest-section reporting, and verified Bloomberg fallback behavior at the external-embed ceiling. Its Copilot context lacked the Rates table that the panel shows until 2026-12-01 (GUA-20261105-7, fixed). |
| Research | `Ideas` | I1-I6 merged; P2 follow-ups open | On 2026-12-02 the quant persona audit was re-scored in the UI with TWS and met I6's bar (no P0/P1; cross-tab workflow 8, speed to insight 8), and the Script run picker was fixed (GUA-20261124-11); both were merged into main the same day (merge commit 790fa36). Two new P2 findings were opened: the Script signal's instrument map was not prefilled (GUA-20261202-20), and Risk's "Attach to idea" used a fixed 252-session window (GUA-20261202-21). Both were fixed on 2026-12-11 on branch `claude/ideas-portfolio-followups` (prefill from the run's weight book with unmapped instruments named; the snapshot uses the window Risk shows) and verified in the browser against a local fixture backend; merged into main on 2026-12-11 (merge commit 7475fe9). The retail audit was accepted after one P0 fix. The I5 review path answers from context, which the owner accepted on 2026-11-25; the close-out fixes (Operator routing to the selected idea, drafted legs named by their ticker) were merged into main on 2026-11-28. Checkpoints and evidence: [`docs/idea_workspace_spec.md`](./docs/idea_workspace_spec.md). |
| Research | `Equity Research` | ~80% | Add fuller index/reference universes, broader non-US coverage, richer Fundamentals/Risk/IV/Copilot handoffs, comparables depth, scenario context, and explicit provider selection. Now a self-contained view with latest-day KPIs and price provenance. The short-leg warning is in place: Scope Analysis names the short legs and hands signed books to Strategy Lab. No deep usability audit since 2026-09-01. |
| Research | `Strategy Lab` | ~91% | Deepen Gamma object composition and saved-run workflows. The silent compose no-op before validation (GUA-20260708-8) was fixed on 2026-10-06, when Compose Portfolio stopped depending on Validate Book and began reporting every outcome; a browser test covers it since 2026-11-28. The composer draft now survives tab switches (GUA-20260903-9, GUA-20260708-8), and Regime Stress states its rolling window and full observation dates (GUA-20260903-11). The isolated Research Script Workspace is complete: bounded Gamma exports, immutable source/input runs, typed retained outputs, comparison/export/lifecycle/recovery UX, OpenAI Code Interpreter with network disabled, and mock/live/disabled acceptance are verified. On 2026-10-20 Script E4 closed with a causal weight-book handoff into Backtest / Analyze, and E5 added hashed run parameters, parameter sweeps and causal walk-forward validation that reports out-of-sample results ahead of the labeled in-sample optimum. The live parameter-wrapper gate passed on 2026-10-20; Operator parameter use is open. |
| Research | `Macro` | ~81% | Add services trade and commodity drilldowns to Trade Partners, expand EU/global official data, improve source citations, and wire real handoffs to Commodities, Sealanes, Prediction Markets, and Copilot memos. Individual FRED, comparison, and IBKR FX series failures now degrade explicitly without discarding the remaining snapshot. Re-based on 2026-12-02 to the mean of its mode breakdown (it read ~86%; Country Compare ~45% and Trade Partners ~58% pulled it down). On 2026-12-14 Country Compare V2 replaced its hard-coded rows with live IMF WEO, OECD, BIS and Eurostat data (~45% → ~78%), which lifts the mean to ~79%. On 2026-12-14 Trade Partners V2 replaced its curated rows with IMF IMTS bilateral goods trade for 16 reporters plus the EU and the world (~58% → ~74%), which lifts the mean to ~81%. Also on 2026-12-14, Copilot gained the read-only tools `inspect_country_compare` and `inspect_goods_partner_network` for those two modes (Copilot integration ~78% → ~82%; the mean stays ~81%). On 2026-12-01 the meeting ladder became tenor-consistent, the FOMC calendar parser was fixed, and the Treasury curve moved to Treasury's annual archives after the old feed returned 404 and broke the US snapshot. No deep usability audit since 2026-09-03. |
| Research | `Prediction Markets` | ~95% | All six items of the third pass landed on July 27 and were verified live: lead-time calibration, Copilot windowed-history/outcome/comparison/calibration tools, event-level books, backend-persisted saved research, outward cross-domain handoffs, and read-only order-book depth. What is left is provider-shaped rather than missing code. Polymarket's recent settlement flow is almost entirely sports contracts and its market list pages 100 at a time, so a research-category calibration sample is not reachable from that venue today - the mode correctly withholds a curve and says why, but the number a user wants is only available from Kalshi. Related-market matching was not deepened for commodity and maritime events, and the Sealanes side of the handoff can only open a chokepoint detail shelf because Workstream 9 is paused at a single-map prototype. |
| Research | `Crypto` | ~58% | Add real wallet/transfer adapters, persistent narrative baskets, deeper pool monitoring, transaction-level DEX context, derivatives overlays, and saved crypto research sessions. Re-based on 2026-12-02 to the mean of its mode breakdown (it read ~74%; Wallets & Flows is ~30%). First usability audit on 2026-12-02 ([findings](./docs/audits/usability/gamma_usability_findings_2026-12-02-crypto.md)): market data, DEX reserves and the synthetic basket match their sources, but layer buckets are size tiers, narrative screens hold only three names per category and the "AI" label matches inside "BNB Chain" (GUA-20261202-1 to -3, P1). Overview and Narratives & Baskets were lowered after it. The three P1s were fixed the same day: layers come only from layer data, narrative membership from each category's member list, and keywords match whole words. On 2026-12-03 its six P2s and the P3 were fixed. Sub-cent prices keep significant figures, and Deep Dive and the comparisons take price and changes from the screen's own markets-list row. Flow and comparison text no longer infer from missing data. Simultaneous requests share one CoinGecko call, and a rate limit serves the stored copy with a note or answers 503 instead of 500. Stablecoins and tokenized assets are left out of the flow rankings and the screen score, and the Pool Tape shows the token's own price in each pool with its deviation from the aggregate. A P2 found while verifying them was fixed on 2026-12-10: a search-matched pool counts toward the DEX totals only when one side is exactly the token's symbol and its price is within 10% of the aggregate, so BTC no longer counts other tokens named BTC (GUA-20261203-1). The mean is ~58% (~68% without Derivatives). |
| Research | `Fundamentals` | Complete (100% current pass) | Complete-for-now US SEC company research workspace. July 13 completion added exact-match focus continuity with explicit unsupported-instrument states, keyboard/browser-drivable search, Fundamentals-to-Strategy-Lab/Copilot/Equity Research/Risk/Options handoffs, YoY/QoQ statement trends, amendment/restatement context, terminal-value multiple framing, section-level degradation warnings, and targeted browser/reliability coverage. Broader non-US providers and consensus-estimate depth remain optional future expansion, not current-pass blockers. No deep usability audit since 2026-09-03. |
| Research | `Commodities` | ~68% | Add vendor-grade futures-chain history, continuous/roll-adjusted mapping, historical curve snapshots, real metals warehouse data, seasonal inventory surprise models, unit-normalized basis checks, and live cross-domain handoff flows. The Strategy Lab handoff no longer loses the loaded series when the provider reload returns less than the screen showed (GUA-20260903-8); live IBKR re-verification is still open. The `% CHG` prior-close fix, dated daily references, and coherent fresh-to-cached drill retention are verified live; cached change remains `N/A` unless the exact provider current/prior pair is retained. Re-based on 2026-12-02 to the mean of its mode breakdown (it read ~76% here and ~75% in Workstream 8; Events / Cross-Domain is ~40%). Since 2026-10-06 displayed curves can be retained as immutable local captures with exact calendar-spread history; that is prospective capture, not vendor curve history. |
| Research | `Sealanes` | Paused ~41% | Evaluate AIS/historical data providers, add durable AIS caching, keep static chokepoint context rendering when the live sample is empty, improve chokepoint baselines, build real event replay, enrich vessel metadata, and avoid risk labels until methodology is validated. Re-based on 2026-12-02 to the mean of its mode breakdown, excluding Risk Signals, which is out of scope by design (it read ~45%). |
| Research | `Copilot` | **~94%; Checkpoint 10 partially verified** | Checkpoints 8 and 9 remain verified. October 5 proves LMT, hypothetical portfolio/shock, adaptation, retained Options, approvals/recovery and isolated Script. October 6 passes the market-open direct Options Operator comparison and hardens provider normalization and API metering. Native screen-reader acceptance remains open. Account exports reconcile completed usage and actual spend exactly after separating incentivized-tier calls from default calls. See the [October 6 follow-up](docs/audits/copilot_checkpoint10_followup_2026-10-06.md); no full release certification. |

### Completion Boundary For The Current Pass

_2026-10-04 continuity follow-up: Options-to-Copilot evidence now freezes the surface, session and visible workbench together; editable expiry/legs/contract sizing survive the return to Options. The context fingerprint includes complete analytical evidence. Dedicated Copilot Retry uses the original persisted evidence and role rather than current selections. Deterministic browser acceptance is covered by `frontend/e2e/options-copilot-continuity.spec.ts`; live IBKR/OpenAI acceptance is still required. Existing tab percentages and the beta completion boundary remain unchanged._

Gamma should not keep adding major tabs or broad new domains just to fill the roadmap. For the current pass, "complete for now" means the app is ready to be treated as a stable first-pass personal research environment and a candidate for controlled external testing. The bar is provider-backed/live behavior where Gamma has configured credentials or public provider access; mock/sample data is fallback, demo, and test support, not the definition of completeness.

The current pass should be considered complete when:

- active docs agree on the current app shape, tab list, mode registry, and product boundary;
- the existing Portfolio, Risk, Options, SITREP, Equity Research, Strategy Lab, Macro, Prediction Markets, Crypto, Fundamentals, Commodities, Sealanes, and Copilot surfaces keep their current first-pass workflows working against live or provider-backed data wherever the required credentials, public endpoints, entitlements, or TWS session are available;
- provider-backed paths have smoke coverage or explicit unavailable/degraded labels, rather than silently falling back to sample data or blank states;
- cross-tab handoffs that already exist preserve the selected entity/lens well enough for normal research use;
- provider usage, provenance, freshness, and read-only boundary warnings are visible enough that a user can tell what is live/provider-backed, delayed, cached, sample, stale, derived, or unsupported;
- every shipped analytic measures what its label claims, or is explicitly marked unvalidated - the Prediction Markets calibration curve was the open example and was closed on 2026-07-27 by measuring at fixed pre-resolution lead times and withholding the curve below a stated minimum;
- README run commands, validation commands, and provider setup notes are accurate;
- beta-facing diagnostics, empty states, and first-run guidance are good enough for a trusted tester who has not read the code.

Everything beyond that line should be treated as targeted future deepening, not as required to call the current app "complete for now." In particular, broader Script packages or multi-file workflows, deeper wallet analytics, vendor-grade futures history, full global macro coverage, exhaustive options modeling, broader non-US fundamentals, richer maritime AIS history, Copilot voice, and optional external deep research are valuable future work, but they are not blockers for this completion boundary. The current single-file, isolated Research Script Workspace is complete for its approved pass. Copilot V2's own 100% gate below is intentionally stricter than the app-wide first-pass completion boundary. A feature that only works through sample data when a real provider path is available should be treated as incomplete or degraded, not as done. The same applies to an analytic whose method does not support its label: a number that is wrong is worse than a number that is missing, because a caveat note does not stop a user from acting on it.

---

## Progress Tracking

This roadmap is intentionally not written as a strict linear phase plan. Most workstreams can move in parallel as long as their data dependencies are respected.

Status markers:

- `Not started (0%)`
- `Planned`
- `In progress (~X%)`
- `Blocked`
- `Complete (100%)`

Dependency markers:

- `Foundation`: should happen early because many workstreams depend on it.
- `Parallelizable`: can be worked on alongside other roadmap surfaces.
- `Independent`: can be implemented with little dependency on other roadmap work.
- `Blocked by X`: should not be started deeply until a specific prerequisite is resolved.
- `Opportunistic`: should be done only when adjacent work creates a clear need.

Progression notes in this roadmap should be read as **implementation gravity**, not as mandatory sequencing. For example, mode-level keybindings can be built while Maritime Intelligence is still unstarted. A futures-curve analytics layer, however, should not be built before Gamma has a reliable futures-chain provider shape.

---

## Guiding Product Principles

### 1. Read-only by design

Gamma should continue to aggregate, transform, visualize, compare, and explain data without becoming an execution venue.

This matters most for:

- IBKR / TWS integration,
- strategy analysis,
- Copilot tooling,
- crypto wallet analytics,
- future commodities and futures workflows.

The practical rule is:

- market-data access is allowed,
- portfolio inspection is allowed,
- strategy-return analysis is allowed,
- simulation and scenario analysis are allowed,
- order placement and automated execution are not allowed.

### 2. Provider adapters before feature sprawl

Every new provider should sit behind a clear adapter boundary. Tabs should consume normalized records, not provider-native payloads.

Provider-specific behavior should be explicit:

- entitlement requirements,
- rate limits,
- freshness and delay,
- symbol conventions,
- asset coverage,
- historical depth,
- source timestamp,
- transformation notes.

### 3. Modes over tab sprawl

New top-level tabs should be rare. A tab deserves to exist when it has:

- a distinct data model,
- a distinct research workflow,
- enough internal modes to avoid being a single-page dashboard,
- cross-tab relationships that add value to the rest of Gamma.

This is why `Commodities` and `Maritime Intelligence` can justify top-level surfaces, while smaller additions should usually become modes inside existing tabs.

### 4. Research, not just monitoring

Every major surface should help answer:

- What changed?
- Why might it matter?
- What is inconsistent?
- What should be compared?
- What would disconfirm the current interpretation?

Raw charts are useful, but V2 should focus on research workflows, not quote screens.

### 5. Imported strategy data before isolated research scripting

Gamma should continue to prefer typed app-native analytics and imported strategy data, but it may also support a narrow research-script workflow without becoming an execution platform or general-purpose local IDE.

The V2 bias should be:

- allow imported return streams,
- validate and normalize external CSVs,
- compare imported strategies to benchmarks and factors,
- support scenario analysis and risk diagnostics,
- add code only through the explicit Research Script Workspace described in Workstream 2A,
- execute scripts in an ephemeral isolated runtime over copied read-only inputs,
- keep the Gamma host, local filesystem, environment variables, provider credentials, TWS/IBKR, accounts, wallets, and order-routing capabilities structurally unavailable to the runtime.

The approved boundary is **isolated research computation, not unrestricted in-app code authority**. The Operator may draft a script and run it when the user's request explicitly invokes the Script workflow; after materialization, canonical source edits are user-controlled, and Operator revisions must appear as staged revisions or diffs. No other tab or Copilot tool may smuggle arbitrary code execution into an existing analysis action.

### 6. Cross-tab handoffs should become first-class

Gamma's value increases when tabs talk to each other.

Important V2 handoffs include:

- Research to Risk,
- Research to IV,
- Research to Fundamentals,
- Macro to Commodities,
- Commodities to Maritime Intelligence,
- Commodities to Prediction Markets,
- Fundamentals to Copilot,
- IV to Copilot,
- Maritime Intelligence to Macro and Commodities.

### 7. Copilot must remain grounded

Copilot should be powerful because it understands Gamma's internal state, not because it acts as a generic chatbot.

V2 Copilot should:

- cite loaded Gamma context,
- distinguish source-backed facts from inference,
- expose scope and warnings,
- use read-only internal tools,
- persist research sessions,
- draft memos from actual app state.

### 8. Beta readiness is product work

Installer, tutorial, setup flow, mock mode, diagnostics, and clear error states are not polish-only tasks. They determine whether Gamma can be tested by people who are not already familiar with the codebase.

---

## Workstream 1 - Cross-Cutting Platform Foundation

_Status: In progress (~77%)_
_Dependency marker: Foundation_
_Parallelization note: Some pieces are independent, but this workstream should start early because it shapes most V2 tabs._
_Recent progress: Workstream 1 now has shared provenance/freshness primitives, provider-agnostic cache freshness policies, a generic cross-tab handoff envelope, a compact Copilot context contract, explicit read-only boundary metadata at `/system/read-only-boundary`, hardened provider capability metadata for active/optional/sample/planned providers, an in-memory provider usage ledger exposed through `/system/provider-usage`, activation-condition metadata that distinguishes `idle_by_design`, `not_requested`, `needs_config`, `healthy`, `degraded`, and `unavailable` provider states, a compact provider-usage diagnostics surface in Settings, a reusable frontend mode-registry helper, local saved-research / fundamentals / Copilot persistence stores, first-pass diagnostics routes, a news provider boundary, and broad mode registration across Research, Macro, Crypto, Fundamentals, Commodities, Sealanes, and Options. Since June it also gained a shared provenance-badge contract adopted across views, cross-tab handoff session expiry with an earlier-sessions queue, a frontend request coordinator and adaptive poller for market-data loading, design type/space/radius token scales migrated across all views, and split runtime/system/portfolio frontend stores._

### Why this workstream matters

V2 adds deeper surfaces and new domains. Without stronger platform foundations, each tab will end up solving the same problems separately:

- provider selection,
- cache behavior,
- provenance,
- symbol mapping,
- mode navigation,
- Copilot context,
- cross-tab handoffs.

This workstream prevents V2 from becoming a collection of unrelated dashboards.

### Goal of the workstream

Build shared infrastructure that makes V2 tabs easier to implement, easier to trust, and easier to connect.

It should help answer engineering questions such as:

- Which provider supplied this value?
- Is this value live, delayed, stale, mocked, or derived?
- Which instruments are supported by which source?
- Can this tab safely hand context to another tab?
- Can Copilot explain exactly what context it is grounded in?

### Functionality

#### 1. Provider capability registry

Gamma should maintain a normalized registry of provider capabilities.

For each provider, the app should know:

- supported asset classes,
- supported regions,
- live vs delayed coverage,
- historical depth,
- rate or pacing limits where known,
- entitlement requirements,
- whether the source is official, broker-sourced, public-market, on-chain, filing-based, or model-generated,
- whether the source supports batch fetching,
- whether the source is safe for background refresh.

This should help decide when Research uses TWS, when Commodities needs a dedicated futures provider, when a field should be marked unavailable, and what warnings Copilot should see.

Implementation note:
- `/system/provider-capabilities` now exposes a static read-only capability registry with active, optional, sample, and planned provider records. Existing providers remain separated from planned candidates such as Polygon, Twelve Data, Financial Modeling Prep, EODHD, ALFRED, Nasdaq Data Link, AISHub, and paid AIS vendors. Planned records document expected domains, freshness, entitlements/API-key needs, limitations, provenance notes, and read-only safety notes without making live calls or implying adapters are implemented.

#### 2. Read-only IBKR / TWS market-data boundary

IBKR / TWS can be a strong paid data source for live equities, ETFs, options, futures, FX, IV surfaces, and portfolio snapshots.

However, Gamma should keep the adapter explicitly data-only.

The V2 IBKR boundary should:

- expose market-data and portfolio-inspection methods,
- expose entitlement and session state,
- expose pacing and market-data-line pressure where possible,
- avoid order-placement methods,
- avoid account-modification methods,
- avoid any feature path where Copilot can call execution-related functions.

This lets Gamma benefit from IBKR data without turning into an execution platform.

First-pass boundary note: Gamma relies on TWS API read-only configuration for the hard execution lock. Gamma's app-side responsibility is to keep its own adapter, UI, and Copilot paths data-only by exposing no order-placement or account-modification capabilities.

Implementation note:
- `/system/read-only-boundary` exposes Gamma's platform-level read-only contract. It records allowed research/data actions, prohibited execution/account/wallet actions, the TWS API read-only operator lock, and app-side notes that Gamma exposes no order placement, account modification, rebalancing, wallet signing, or transaction submission path.
- Copilot context bundles now carry default read-only safety metadata, and the OpenAI provider payload includes that metadata alongside workspace context and warnings.

#### 3. Research market-data abstraction

The Research workspace should not assume TWS is the only source of listed-market data.

The abstraction should support:

- provider priority by asset class,
- fallback providers,
- explicit source labels,
- source-specific warnings,
- base-currency conversion,
- corporate-action awareness where available,
- benchmark and sector metadata.

Potential sources include:

- `IBKR / TWS` for live entitled data,
- `Polygon`, `Twelve Data`, `Financial Modeling Prep`, or `EODHD` as optional market-data providers,
- `FRED`, `US Treasury`, `BLS`, `BEA`, `EIA`, `ECB`, and `Eurostat` for official macro and economic context,
- `SEC EDGAR` for filings and company data.

The first implementation does not need every provider. It needs the boundary to avoid hard-coding the research product around one source.

Implementation note:
- Research Overview and SITREP now use explicit listed-market provider policies instead of assuming TWS. The default live Research Overview policy is `yfinance,ibkr`, while SITREP defaults to `yfinance`; both use a short 5-minute overview cache and keep source providers visible in returned payloads and warnings. `AKShare` is recognized as a planned China/Asia hook but does not have an active adapter yet.

#### 4. Normalized V2 entity schemas

V2 should extend Gamma's internal schemas to include:

- research scopes,
- imported strategy return streams,
- market overview nodes,
- futures contracts,
- futures curves,
- commodity spreads,
- commodity inventory series,
- maritime vessels,
- ports,
- chokepoints,
- shipping routes,
- AIS position points,
- Copilot sessions,
- saved memos,
- saved research workflows.

The schema design should preserve provider ID, normalized ID, source timestamp, retrieval timestamp, transformation note, and quality warnings where relevant.

Implementation note:
- Shared `ProvenanceRecord`, `FreshnessLabel`, `FreshnessRecord`, and `ProvenanceSummary` primitives now exist for future providers and context builders. They cover live, delayed, stale, historical, mocked, derived, model-generated, unavailable, and unknown labels without forcing a big-bang retrofit of every legacy response.

#### 5. Cache and freshness policy

Gamma should make cache behavior more explicit.

V2 cache records should distinguish:

- live values,
- delayed values,
- stale values,
- historical values,
- mocked values,
- derived values,
- model-generated values.

The UI should not need to know every provider rule, but it should be able to display a compact freshness/provenance label.

Implementation note:
- A provider-agnostic `CacheFreshnessPolicy` and `CacheFreshnessAssessment` skeleton now tracks retrieval timestamps, source timestamps, TTLs, stale behavior, refresh needs, usability, warnings, and compact freshness labels. Default internal policies cover short-lived snapshots, daily research series, historical references, and generated/mocked context.

#### 6. Mode-level keybindings

The first roadmap completed workspace and tab-level keyboard navigation. V2 should extend this to mode-level navigation inside tabs.

The intended model:

- `Ctrl+1` through `Ctrl+N` still switch tabs in the current workspace order.
- A separate shortcut family should move between modes inside the active tab.
- Mode keybindings should be discoverable in the keybindings viewer.
- The active mode should be visible and stable across refreshes when reasonable.

This should apply to Research, Macro, IV, Crypto, Fundamentals, Commodities, Maritime Intelligence, and the dedicated Copilot workspace.

Current implementation note: `Shift+1` through `Shift+N` and `Shift+Left` / `Shift+Right` switch registered modes in the active tab. The shared registry now covers Equity Research, Strategy Lab, Macro, Prediction Markets, Crypto, Fundamentals, Commodities, Sealanes, Risk, and Options; the keybindings viewer derives its mode map from the same metadata. Portfolio, SITREP, and Copilot intentionally have no secondary mode bar.

Implementation note:
- The frontend mode registry now has a small `defineTabModes` helper, duplicate validation, `hasRegisteredModes`, and `getModeRegistrySnapshot` so future mode-bearing tabs can join the existing shortcut/keybindings surface without inventing a separate metadata path.

#### 7. Cross-tab context handoff layer

Gamma already has some handoffs, such as Research to Risk and Research to IV. V2 should make this pattern explicit.

A handoff should carry:

- source tab,
- source mode,
- selected entity,
- selected timeframe,
- selected provider/source,
- relevant warnings,
- normalized IDs,
- timestamp,
- intended target tab/mode.

Examples:

- a Research scope opens Risk with its weights and history coverage,
- a single equity opens IV with its selected symbol,
- a Fundamentals company opens IV or Research with the same ticker,
- a Macro inflation divergence opens Commodities with energy and metals lenses,
- a Commodities oil curve opens Maritime Intelligence with tanker/chokepoint context,
- a Maritime chokepoint event opens Macro with geopolitical/risk context.

Implementation note:
- A shared `CrossTabHandoffEnvelope` defines source tab/mode, selected entity, selected timeframe, provider/source, warnings, normalized IDs, timestamp, and intended target tab/mode. SITREP handoffs are complete for this pass; Equity Research, Fundamentals, Prediction Markets, and the Strategy Lab inbound queue have meaningful domain behavior; Options, Commodities, Macro, Sealanes, Risk, and Copilot participate in narrower or partially hardened flows. Remaining work is domain coverage and target-owned analytical state, not invention of another generic envelope.

#### 8. Copilot context contract

Every V2 tab should expose a compact context builder for Copilot.

The context builder should include:

- active mode,
- selected entity,
- selected timeframe,
- visible headline metrics,
- source/provenance summaries,
- warnings,
- available drilldown tools,
- saved notes or session context when applicable.

Copilot should not scrape UI state loosely. It should consume intentional, tab-owned context payloads.

Implementation note:
- A compact `CopilotContextContract` skeleton now defines active mode, selected entity, selected timeframe, headline metrics, provenance summaries, warnings, available read-only drilldown tools, generated timestamp, and read-only safety metadata. Existing Copilot V1 behavior is preserved; this is the contract future tab-owned builders can adopt before Copilot V2 UI/session work begins.

### Data requirements

This workstream needs mostly internal metadata:

- provider definitions,
- capability records,
- entitlement/session records,
- cache entries,
- normalized IDs,
- cross-tab handoff payloads,
- mode definitions,
- keybinding definitions,
- Copilot context schemas.

### Data sources / APIs

Potential sources include:

- `IBKR / TWS` for broker and listed-market data,
- official macro and filing APIs,
- existing Gamma provider adapters,
- optional market-data providers selected later,
- local app state and cache records.

### Progression notes

This workstream should start with the smallest foundation that unblocks V2:

1. Define provider capability metadata.
2. Harden the IBKR read-only market-data boundary.
3. Add mode-level keybinding primitives.
4. Add a generic cross-tab handoff shape.
5. Add Copilot context-builder expectations for new tabs.

It does not need to build every provider before tab work starts. It only needs enough structure that tabs do not hard-code around a single source.

Current standalone ceiling note:
- Workstream 1 is now close to its practical standalone ceiling before more provider and beta work begins. The remaining foundation work is mostly adoption work: wiring `CrossTabHandoffEnvelope` into actual UI actions, applying provenance/freshness consistently across all legacy and V2 payloads, making provider selection user-facing where needed, expanding domain-specific saved workflow models, broadening activation-condition coverage as more conditional providers are identified, and turning diagnostics/setup metadata into a beta-ready first-run experience.
- Frontend platform layer and visual refresh (approved 2026-10-28): the target look is "B′ Tonal compact", with light and dark themes and the existing navigation drawer kept. Shared primitives (V1) and token completeness (V2) come first and do not change the look; theme infrastructure, B′ values and the `design_principles.md` rewrite follow. Plan, measurements and acceptance gates: [`docs/visual_refresh_plan.md`](./docs/visual_refresh_plan.md).

### Deliverable

At the end of this workstream, Gamma should have a clearer platform layer for provider selection, source transparency, read-only enforcement, mode navigation, cross-tab handoffs, Copilot grounding, and cache/freshness display.

---

## Workstream 1A - SITREP

_Status: Complete for this pass (100%)_
_Dependency marker: Cross-domain aggregator; improves with provider foundation_
_Recent progress: A first-pass locked `SITREP` tab is now the Research workspace home. It aggregates Research Overview, Macro Snapshot, Commodities Overview, Prediction Markets screener, and News payloads into a dense situation-report surface with a Bloomberg Television embed, cross-domain change triage, equities, FX, yields, commodities tables, provider caveats, system/provider mode context, and row handoffs into Research, Macro, Commodities, and Prediction Markets. The July 12-13 completion passes added the backend-owned concurrent workspace contract, backend-persisted follow-ups with notes/resolved states and localStorage migration, a grounded SITREP Copilot context, RSS breadth plus high-confidence entity/ticker tagging and cross-feed deduplication, source reliability labels, shared provenance badges, per-section age and oldest-section reporting, and target-consumed entity/lens/timeframe handoffs. A live mock/provider-backed browser audit verified one aggregate bootstrap request, all panels populated with honest live/delayed/historical/sample labels, follow-up persistence through reload, SITREP Copilot selection, SPY news handoff, WTI Energy-lens handoff, Bloomberg fallback messaging/links, and no console errors._

### Why this workstream matters

SITREP is the operating picture for Gamma. It should not replace the domain tabs. Its job is to answer:

- What changed?
- What matters right now?
- Which deeper workspace should I open next?

This makes it different from `Research`, `Macro`, `Commodities`, or `Prediction Markets`. Those tabs remain analytical domains. SITREP is the entry point and triage layer that compresses signals from them.

### Current composition

The composition reuses existing domain payloads, but since 2026-07-13 the backend owns the aggregate contract (`SitrepService` / `GET /sitrep/workspace`) instead of the frontend firing six separate requests:

- `Research Overview` supplies equity market-map nodes, leaders, laggards, coverage, and freshness labels (plus the global-indices board).
- `Macro Snapshot` supplies focus items, FX/rates metrics, divergences, event windows, and warnings.
- `Commodities Overview` supplies commodity price, curve, inventory, event, and provider coverage context.
- `Prediction Markets` supplies open market/event context and freshness warnings.
- `News` supplies the market-news feed.
- Bloomberg Television is embedded through the public YouTube channel live-stream endpoint when YouTube/Bloomberg allow embedding.

Sections load concurrently server-side; a failing section degrades into an explicit `section_warnings` entry and a null section rather than failing the report, and the frontend keeps per-panel refresh buttons on the targeted per-domain loaders.

### Provider and data needs

Required for the next meaningful step:

- `News hardening`: complete for this pass. Normalized source, URL, publication time, detected tickers/entities, tags, summary snippets, cross-feed item deduplication, reliability/freshness labels, provenance, expanded curated RSS configuration, and explicit RSS/sample fallback behavior are implemented. Broader institutional-news coverage remains targeted future depth, not a current-pass blocker.
- `SITREP response model`: complete for this pass. `SitrepService` owns the cross-domain contract behind `GET /sitrep/workspace` with section subsets, force-refresh, concurrent composition, per-section degradation, API coverage, backend follow-up persistence, and grounded Copilot synthesis; embedded section timestamps/freshness drive section-specific age reporting.
- `Provider-neutral listed-market data`: broader and fresher equity/index/ETF coverage beyond the current narrow Research Overview seeds.
- `FX and rates freshness policy`: clearer distinction between delayed IBKR, FRED/public daily series, and unavailable intraday context.
- `Media embed fallback`: complete at the external ceiling. Gamma cannot control Bloomberg/YouTube/HLS availability; the player keeps honest loading/unavailable status plus Bloomberg and YouTube fallback links.
- `Cross-tab handoff wiring`: complete for this pass. Listed-market/news handoffs carry the selected symbol and research timeframe, FX/rates carry region/timeframe/theme, commodities carry mode plus selected instrument, prediction markets carry market ID, and persisted follow-ups preserve the same request for reload/reopen.
- `Copilot context`: complete for this pass. SITREP is a selectable grounded scope backed by a compact server-built context bundle containing workspace sections, section warnings, and persisted follow-ups.

### Completion snapshot

- `Locked navigation home`: 100% complete for this pass. SITREP is pinned as the first Research workspace tab and remains the locked Research home.
- `Dense visual shell`: 100% complete for this pass. The tokenized terminal-density shell includes market tables, Events & Markets, saved Follow-Ups, provenance, stable empty/degraded states, and responsive one-column fallback.
- `Cross-domain aggregation`: 100% complete for this pass. `SitrepService` concurrently composes all six domains behind the single workspace request with section subsets, force refresh, explicit degradation, section-specific clocks, saved triage, and Copilot synthesis on the same contract.
- `News`: 100% complete for this pass. The RSS/sample boundary now includes expanded curated feeds, headline/snippet entity detection, clickable listed-market chips, item-level cross-feed deduplication, and per-source reliability/freshness labels. Further paid/institutional breadth is future depth.
- `Bloomberg TV`: 100% at the external ceiling. HLS is best-effort because Gamma cannot control remote embed policy; loading/unavailable messaging and external Bloomberg/YouTube links are verified.
- `Provider transparency`: 100% complete for this pass. The four market tables and news use the shared provenance badge, source-quality labels are shown where supplied, Provider Status exposes per-section source/freshness/as-of/age, and the header explicitly labels the oldest loaded section.
- `Cross-tab handoffs`: 100% complete for this pass. Market/news/follow-up handoffs preserve and consume the selected entity, target mode, and available region/timeframe/theme/instrument/market lens.
- `Saved triage / follow-ups`: 100% complete for this pass. Follow-ups are capped and schema-validated in the backend JSON store with CRUD routes, notes, open/resolved state, persisted handoffs, reload durability, and one-time migration of existing `gamma.sitrep.follow_ups.v1` localStorage data.
- `Copilot context`: 100% complete for this pass. SITREP is selectable in the dock and grounds synthesis in loaded workspace summaries, section warnings, provenance sources, and saved follow-ups.

### Deliverable

At the end of SITREP V2, Gamma should open into a credible cross-asset situation report that shows market movement, news/events, live media, freshness/caveats, and direct drilldowns into the deeper research tabs without becoming a generic quote dashboard or execution surface.

---

## Workstream 2 - Research V2

_Status: In progress (~79%)_
_Dependency marker: Parallelizable, but improved by provider foundation_
_Parallelization note: The multi-mode UI can begin before all market-data providers are selected, but Strategy Lab and Overview need reliable data contracts._

### Why this workstream matters

The current Research tab is useful but narrow. It builds and analyzes single-name or synthetic scopes. This roadmap should turn Research into a more general research hub without violating Gamma's read-only boundary.

Research V2 should become the place where the user can define a market or strategy scope, understand current market structure, import external strategy returns, compare scopes and benchmarks, and hand off selected context to Risk, IV, Fundamentals, and Copilot.

### Goal of the workspace

Research V2 should provide a multi-mode environment for broad listed-market research and strategy-return inspection.

It should help answer:

- What is this scope exposed to?
- How did this basket behave versus benchmarks?
- Which sectors or market groups are leading?
- Is an imported strategy actually differentiated after drawdown and risk analysis?
- How does a strategy perform across regimes?
- What should be sent to Risk, IV, Fundamentals, or Copilot next?

### Product structure

Research should evolve from a single page into a multi-mode workspace.

Suggested modes:

- `Overview`
- `Scope Analysis`
- `Strategy Lab`
- `Compare / Scenario`
- `Saved Research`

The current Research tab should become `Scope Analysis`, not be discarded.

Implementation note:
- The former combined Research tab has been split into two mode-bearing tabs. `Equity Research` owns `Overview`, `Scope Analysis`, `Comparables`, `Scenario / Context`, and `Saved Equity Research`; `Strategy Lab` owns `Composer`, `Script`, `Backtest / Analyze`, `Regime / Stress`, `Imports`, and `Saved Runs`. Legacy `/Research/*` navigation still maps into the split tabs, and the existing single-ticker and synthetic-portfolio analyzer remains available under `Scope Analysis`. As of July 2026 the split is physical, not just navigational: the shared 4,825-line `ResearchView.svelte` was deleted and each tab is a self-contained view building as an independent lazy chunk. Strategy Lab additionally supports signed long/short book composition with per-leg validation, an inbound handoff queue with session expiry, a working `Open In Risk` handoff, verified Copilot grounding, and the completed isolated Research Script Workspace.

#### 1. Scope Analysis mode

This mode preserves and improves the current Research workflow.

It should support:

- single-ticker research scopes,
- synthetic portfolio scopes,
- benchmark selection,
- base-currency conversion,
- scope preview before execution,
- historical return analysis,
- concentration diagnostics,
- constituent-level performance,
- handoff into Risk,
- handoff into IV for eligible single-name scopes,
- handoff into Fundamentals for eligible equities,
- Copilot grounding from the active scope.

V2 improvements should focus on clearer data-source labels, better missing-data diagnostics, saved/reloadable scopes, improved benchmark and sector metadata, better non-US support where provider coverage allows, and clearer separation between broker-derived and research-provider-derived histories.

The mode should remain explicit that research scopes are synthetic analysis contexts, not broker portfolios.

Implementation note:
- Scope Analysis now emits clearer missing-history diagnostics that include the requested lookback and explicitly state that unavailable symbols are excluded from the aligned return stream. Saved scope payloads include compact builder metadata so safe saved scopes can be reloaded into the Scope Analysis builder without persisting raw uploads or introducing execution behavior.

#### 2. Overview mode

This mode should provide a market-map view instead of a single-scope view.

It can include:

- equity index overview,
- sector and industry maps,
- country or region maps where data exists,
- ETF group views,
- breadth metrics,
- leadership/laggard tables,
- relative strength by sector or basket,
- volatility and drawdown heatmaps,
- market-cap weighted tree maps,
- watchlist mosaics,
- handoff from a map node into Scope Analysis or Fundamentals.

This mode should answer:

**What parts of the market are moving, leading, lagging, or breaking down?**

The first pass can be narrow:

- US large-cap sectors,
- selected major ETFs,
- user-defined watchlists,
- provider-backed price history,
- simple breadth and return metrics.

Later passes can expand to European equities, global ETFs, factor baskets, style buckets, and thematic groups.

Implementation note:
- A first-pass `/research/overview` data contract now returns provider-neutral overview nodes, group nodes, rankings, coverage, freshness/source labels, warnings, and transformation notes. The frontend consumes that payload in the default `Overview` mode with a local treemap-style view and leader/laggard/risk panels. Current coverage is intentionally narrow: `Sample equities` is an offline-friendly sample/watchlist, `Major ETFs` depends on provider history, and `Broad US Market` uses static S&P 500-derived proxy metadata for first-pass sector/industry and market-cap sizing. It is not live index membership or complete market coverage, and nodes fall back to limited/equal sizing when market-cap data is unavailable.
- A follow-up pass made the static/proxy boundary more explicit in both payloads and UI: overview coverage now carries priced ratios, missing/thin-history counts, observation ranges, history-source labels, reference-metadata labels, and universe coverage labels. `Broad US Market` remains a static large-cap seed, not a complete or live S&P 500 membership model.

#### 3. Strategy Lab mode

This existing data-first mode should continue to let the user analyze strategy return streams without requiring code. The separate `Script` mode completed in Workstream 2A is an optional deeper workflow, not a replacement for imports, Composer, or Gamma-owned analytics.

The first V2 implementation should support imported CSV files containing:

- date,
- strategy return,
- optional strategy NAV/equity curve,
- optional benchmark return,
- optional exposure fields,
- optional metadata columns.

Gamma should validate date parsing, duplicate dates, missing values, return versus level interpretation, frequency, outliers, benchmark alignment, and base currency if relevant.

Strategy Lab should compute:

- cumulative return,
- annualized return,
- annualized volatility,
- Sharpe-style and Sortino-style metrics where assumptions are clear,
- max drawdown,
- drawdown duration,
- rolling return,
- rolling volatility,
- rolling beta/correlation to benchmark,
- monthly/annual return tables,
- regime slices if Macro context is available,
- downside capture/upside capture where benchmarks exist.

This base mode should not invoke the script runtime implicitly, call broker execution APIs, send orders, or treat uploaded returns as a live strategy. Script execution is allowed only through the explicit Workstream 2A contract and its isolated runtime.

Implementation note:
- A first-pass `POST /research/strategy-lab/analyze` flow accepts JSON rows parsed from pasted CSV, maps date/value/optional benchmark columns, supports return or NAV/level interpretation, validates duplicate dates, missing values, minimum observations, frequency, outliers, and benchmark alignment, and returns cumulative/annualized return, annualized volatility, Sharpe-style and Sortino-style metrics, max drawdown and duration, rolling statistics, monthly/annual tables, capture ratios when benchmark data is present, warnings, and uploaded-CSV provenance. The frontend exposes this as a dense data-only Strategy Lab mode; this existing route does not execute strategy code or introduce broker actions.
- Validation now also warns on likely whole-percent versus decimal mistakes, keeps benchmark overlap failures non-fatal when the strategy stream is otherwise valid, and supports restoring a saved normalized Strategy Lab result into the Strategy Lab result state. Raw uploaded CSV rows are still not persisted by default.

#### 4. Compare / Scenario mode

This mode should compare multiple research objects.

Potential comparisons:

- scope versus scope,
- imported strategy versus benchmark,
- imported strategy versus synthetic basket,
- single equity versus peer basket,
- current portfolio versus research scope,
- period A versus period B,
- pre-event versus post-event windows.

The mode should support aligned return windows, normalized starting NAV, rolling correlation, rolling beta, relative drawdown, contribution analysis where weights exist, scenario-style weight edits without execution, and handoff to Risk for deeper risk analysis.

The word "scenario" should remain research-oriented. It means "what would the historical analytics look like under this hypothetical scope," not "rebalance the portfolio."

Implementation note:
- A first-pass `POST /research/compare-scenario/analyze` flow compares normalized return streams from the latest Scope Analysis result, latest Strategy Lab result, or saved return-stream objects. It aligns observations, normalizes starting NAV, reports relative return, volatility gap, max-drawdown gap, rolling correlation and beta where available, warnings, and per-leg metrics. The frontend renders comparison selection, normalized charting, and side-by-side metrics without portfolio modification or rebalance behavior.
- Compare now returns explicit left/right observation counts plus overlap start/end diagnostics, warns on thin or short common windows, and surfaces relative drawdown as a dedicated read-only visualization. Scenario remains historical analytics only.

#### 5. Saved Research mode

This mode should make research reusable.

It can store:

- saved scopes,
- saved imported strategy runs,
- selected benchmarks,
- notes,
- provider warnings,
- run timestamps,
- Copilot-generated research cards,
- follow-up tasks.

This is not a full notebook initially. It is a structured saved-research layer that later Copilot and beta workflows can use.

Implementation note:
- A first-pass local JSON saved-research layer now supports list, create, load, and delete routes under `/research/saved`. It stores typed items with schema version, object type, normalized payload, notes, warnings, source/provenance fields, and timestamps. The frontend can save current Scope Analysis and Strategy Lab results, list saved items in a dense table, delete them, and reuse saved return streams in Compare / Scenario. Raw uploaded CSV files are not persisted by default.
- Saved Research now supports safer reuse: saved Scope Analysis objects can reload compatible builder inputs, saved Strategy Lab objects can restore normalized result state, saved return streams remain available to Compare / Scenario, and future/unknown schema versions are loaded best-effort with explicit warnings. It is still a compact structured store, not a full notebook.

### Data requirements

Research V2 needs instrument metadata, price history, FX history, benchmark metadata, sector/industry/classification metadata, watchlists, imported return streams, normalized research scopes, saved runs, provenance, and warning records.

### Data sources / APIs

Potential sources include:

- `IBKR / TWS` for entitled live and historical listed-market data,
- optional market-data providers such as `Polygon`, `Twelve Data`, `Financial Modeling Prep`, or `EODHD`,
- `FRED` and official macro sources for regime context,
- `SEC EDGAR` and Fundamentals adapters for company links,
- local CSV imports for strategy returns.

### Progression notes

Suggested progression:

1. Harden the current Research tab into `Scope Analysis`.
2. Add the multi-mode shell and mode keybindings.
3. Add saved scopes and clearer provider diagnostics.
4. Add CSV-based Strategy Lab.
5. Add first-pass Overview with a narrow universe.
6. Add Compare / Scenario workflows.
7. Add richer handoffs to Fundamentals, Risk, IV, and Copilot.

Implementation note:
- Items 1-6 now have first-pass implementations plus a second hardening pass for coverage diagnostics, saved-object reload/reuse, Strategy Lab validation, Compare alignment/relative-drawdown diagnostics, and a split Equity Research / Strategy Lab mode shell. Remaining Research workstream scope is mainly provider-backed depth and cross-domain breadth: full index/reference data, broader non-US coverage, richer Fundamentals/Risk/IV/Copilot handoffs, deeper macro-aware regime slicing, and a true provider-selection layer beyond the current IBKR/mock/static-reference setup.

### Deliverable

At the end of Research V2, Gamma should have a genuine research hub that can inspect market scopes, imported strategies, market overview maps, comparisons, and explicitly isolated research scripts without becoming an execution platform or exposing unrestricted code authority.

---

## Workstream 2A - Research Script Workspace

_Status: Complete (100%)_
_Dependency marker: Builds on Strategy Lab modes, Copilot Operator working analyses, provider/provenance contracts, and an isolated hosted runtime_
_Decision date: 2026-08-29_
_Detailed implementation plan: [`docs/research_script_workspace_plan.md`](./docs/research_script_workspace_plan.md)_

_2026-10-14 expansion: Script is being deepened as an ordinary Python research surface for tasks more naturally expressed in code than through existing screens. The existing plan now tracks checkpoints E1-E6. E1 adds cumulative Gamma datasets, multiple external UTF-8 CSV/JSON/text files, preview/removal, immutable bundle history/recovery and a top-level Python starter. It is verified with deterministic/mock acceptance; E2 broader exports are delivered below; Operator-assisted custom research, optional typed results, parameter experiments and execution/reproducibility remain separate planned checkpoints. The original isolated-runtime boundary is unchanged._

_2026-10-15 E2 delivery: Script now offers a shared discoverable dataset catalog with exact selection and schema/unit/coverage/source previews, then immutable JSON export through owning services. Bounded slices cover normalized Fundamentals statements/ratios, retained Options captures with observed/fitted distinctions, commodity prices/current curves/spreads/inventories, token histories/current market and DEX liquidity, and exact Prediction Market outcome histories/event metadata. Preview and Add share retained bytes; earlier bundle files, timestamps, provenance and run bindings survive append/restart. Unsupported history and provider degradation are explicit. E2's deterministic/mock gate passed: 72 backend tests, 17 frontend tests, typecheck, production build and inspected 1440/1000/390 browser workflows. This is not live-provider certification; initial configured-provider requests during fixture setup are not accepted as a cross-domain live gate. Full scope, unsupported slices and evidence are in the existing Script plan. E3–E6 remain planned; runtime and Operator authority are unchanged._

_2026-10-15 E3 implementation (acceptance open): Operator now adapts Script's shared catalog and immutable bundles, reads actual file/schema samples, stages reviewed Python with retained input binding, and receives output-grounded logs/table rows/metrics/artifact observations. Role/operation/session scopes, unresolved-input refusal, exact execution, unsaved-edit protection, failed-run rewrite/retry rejection and safe-preview truth have deterministic coverage. Responses aliases fix live dotted-name rejection without changing Gamma authority. Frontend tests/typecheck/build and 1440/1000/390 browser review pass. A bounded live journey reached exact discovery and one yfinance-backed SPY preview, then hit the unchanged Operator elapsed guard; the configured runtime remains non-executing safe preview. E3 is not complete: live multi-dataset retention, isolated Python and actual-output synthesis remain open. E1/E2 broader live workflows remain uncertified; E4 implementation is tracked below and E5/E6 remain planned. See the existing Script plan for evidence and limitations._

_2026-10-15 E4 implementation (acceptance open): Script optionally writes versioned `gamma_analytics.json` through existing retained output discovery. Server validation supports explicit metrics, returns, signals and signed hypothetical NAV exposure schedules without imposing any schema on ordinary scripts. Exact run/source/input/artifact hashes bind previews, temporary daily-simple-return opening through existing Strategy Lab analytics, separate explicit saving/reopening and JSON/ZIP exports. Invalid optional output preserves execution truth and standalone logs/files; safe previews cannot hand off. Metrics/signals, log or missing-value returns, other calendars and weight schedules stay standalone with reasons. Composer's gross normalization/static weights and Risk's aggregate/per-leg-history requirements prevent a faithful weight-only handoff; that acceptance item remains open. Deterministic backend/browser/eval evidence is tracked in the existing Script plan, separately from live execution. The configured runtime is `mock_safe_preview` with `executes_source=false`; the opt-in E4 live test skips without changing runtime/model/limits. E4 is not complete, E3 remains open, and E5/E6 remain separate._

_2026-10-15 live configuration follow-up: at the user's explicit request, the local Script runtime now selects OpenAI Code Interpreter, preserving `gpt-5.6-luna`, disabled network and all limits. The bounded E4 supplied-file journey passed with actual isolated Python, retained structured metrics/returns, server/current-run validation, owning-service analytical handoff, independent numerical agreement and restart inspection (17.12s). This supersedes the mock-runtime blocker immediately above for that journey. It does not certify live market data or E3 Operator acceptance. E4 remains open for weight handoff. Routine backend tests explicitly pin Script to mock independently of the user's live configuration._

_2026-10-15 Script model correction: the user's explicit `gpt-6.1-sol` selection supersedes the earlier Luna preservation. Local live Script configuration and the example model now use Sol; exact-model capability support follows the current official model documentation. The bounded live E4 execution/retention/validation/handoff/restart test passes on Sol in 19.44s; 36 runtime/store regression tests pass. Network, limits and authority remain unchanged._

_2026-10-15 expanded live Script acceptance: a real yfinance-backed SPY dataset plus supplied JSON/CSV passed three isolated Sol executions covering all optional result kinds, independent numerical/owning-service fidelity, retained outputs, temporary opening, separate save/reopen/export and invalid-output optionality. Live testing found missing stdout; the adapter now explicitly includes Code Interpreter outputs and the corrected journey passes (53.67s), alongside 130 deterministic regressions and 17 Script Operator eval checks. Evidence and precise limits: [live lifecycle audit](docs/audits/script_e4_live_lifecycle_2026-10-15.md). E3's full Operator gate, cross-domain provider certification and the E4 weight handoff remain open._

_2026-10-16 E3 complete: three live journeys on the configured isolated `openai` runtime passed: exact SPY/QQQ catalog acquisition into a bundle with a supplied file, a staged reviewed candidate, user acceptance, isolated Python execution, and synthesis from actual outputs. Values were independently recomputed. Fixes made on the way: attached-Script access across sessions; data-explicit acquisition permission; Operator-only reviewed-bundle binding; observation fitting under the provider budget; Script-only limits (180 s, 4 provider calls, discover counted); prepared-bundle context; and the attached `script_state` actually reaching the model. Also: a 25,000-token Script output ceiling, a bounded change summary, a non-aborting usage audit, and normalized wrapper hashes. The staged-review boundary is unchanged. Follow-ups: the `equity_history` lookback is not honored, runs retain noise outputs, and a stale planner warning remains. Only the yfinance listed path is live-certified. See `docs/audits/script_e3_live_closure_2026-10-16.md`._

_2026-10-20 E4 closed, E5 started: a dated weight schedule now opens in Strategy Lab only as a Gamma-computed causal weight book, and only when the same analytical file supplies each weighted instrument's daily simple returns. A decision applies from a later period (lag 1-5, never 0); holdings drift; residual cash earns 0%; costs are charged per unit of turnover; exposures are never normalized. Lag and cost are bound by the preview hash and revalidated on save. Risk stays out of scope because its research-book legs are static and gross-normalized. E5 adds run parameters as a hashed `gamma_parameters.json` separate from the source, immutable sweeps of up to 24 points over one revision and one input bundle, an unranked in-sample comparison that counts every trial, and walk-forward validation that selects with training data only and leads with the out-of-sample result. The in-sample optimum is labeled "not validation". Evidence: 67 new backend tests (338 passed in the Script/API/Research/Risk/Operator regression), 520 frontend tests, and Playwright E4+E5 browser runs at 1440/1000/390 px. The opt-in live gate passed at the user's request (two real Code Interpreter executions on `gpt-6.1-sol`, 34.92s); Operator tools do not use parameters yet. Details: the Script plan's 2026-10-20 section._

_2026-11-26 Script model correction (GUA-20261124-10): `gpt-6.1-sol` now always inspects the container before Gamma's wrapper, so with one allowed call the exact-source gate correctly withholds every run. With the same adapter and gate, `gpt-5.6-luna` completed a run, a three-point sweep, the E5 walk-forward and an Ideas weights signal live on 2026-11-25. At the owner's request the example Script model is now `gpt-5.6-luna`; Copilot keeps `gpt-6.1-sol`. Merged into main on 2026-11-26 (merge commit b46041f)._

_Completion date: 2026-08-31 for the original Slices 1-5 pass. The E1-E6 expansion gates above are separate. Gamma remains the authority for permissions, hashes, persistence, terminal states, retention, and audit._

### Why this workstream matters

Gamma's typed analytics should remain the default, but some strategy research is naturally expressed as inspectable code. The user should be able to describe a research strategy in natural language, have Copilot Operator draft the analysis, inspect and edit the exact Python source, run it in a bounded sandbox, and receive logs, tables, images, metrics, and downloadable files inside Gamma.

This is not a generic terminal or local development environment. It is a transparent research-computation workflow whose inputs, source revision, runtime, outputs, warnings, and provenance are all inspectable.

### Product placement

The feature belongs in Strategy Lab as a visible `Script` mode alongside `Composer`, `Backtest / Analyze`, `Regime / Stress`, `Imports`, and `Saved Runs`. It does not justify a new top-level tab because it is a distinct strategy-research task inside an existing durable domain.

The natural-language entry point remains Copilot Operator. Operator may create a session-ephemeral script draft, acquire authorized read-only inputs through Gamma tools, and materialize the draft into Strategy Lab. The Script mode owns editing, running, run history, output inspection, and explicit saving.

### Hard authority boundary

The Script runtime must never receive:

- access to the Gamma process, host filesystem, local shell, environment variables, or desktop APIs;
- IBKR/TWS sessions, account identifiers, broker SDK authority, order routes, or portfolio-mutation capabilities;
- wallet connections, signing capabilities, account cookies, or provider credentials;
- implicit access to Gamma's local API or `localhost`;
- outbound network access in the first version;
- a package manager, interactive terminal, debugger, or arbitrary multi-file project surface in the first version.

Gamma supplies copied, read-only data files plus a provenance manifest. The runtime returns bounded output objects. Typed provider adapters remain the preferred path for app and external data.

### First product contract

The first complete workflow should be:

1. The user describes a strategy in Operator mode.
2. Operator resolves supported entities and gathers authorized Gamma/provider data.
3. Operator creates a temporary Python draft and a versioned input manifest.
4. Gamma materializes the draft into `Strategy Lab / Script` without silently saving a durable strategy.
5. The user can inspect and edit the canonical source.
6. `Run` executes the visible revision in an ephemeral sandbox and records the source hash and input snapshot used.
7. Gamma renders stdout/tracebacks, tables, images, metrics, files, warnings, and source references as typed output objects.
8. Container outputs are copied into Gamma-owned storage before the provider container expires.
9. Saving, duplicating, exporting, or asking Operator for a revision remains explicit and auditable.

### Implementation slices

1. **Contracts and mock vertical slice**: add script/run/input/output models, local persistence, bounded API routes, a `Script` mode shell, a basic editor, a mock runtime, and tests. No real code executes in this slice.
2. **Hosted Python runtime**: add a provider adapter for OpenAI Code Interpreter, input-file upload, output parsing/download, cancellation/timeout handling, container-expiry recovery, and exact-source hash verification. Keep network disabled.
3. **Operator drafting and materialization**: add strict registry actions for drafting and explicitly requested execution, extend `copilot.working-analysis.v1`, stage Operator revisions instead of overwriting user source, and preserve the shared run-event/trace contract.
4. **Data bridge and output depth**: export selected Gamma objects and provider-backed datasets through normalized read-only bundles; add table/image/file renderers, provenance inspection, run comparison, and explicit save/export flows.
5. **Hardening and release gate**: add abuse/limit tests, secret/host/network isolation tests, restart recovery, expired-container recovery, accessibility/responsive checks, provider-disabled behavior, cost/usage diagnostics, and representative end-to-end evals.

### Completion gate

This workstream is not complete until:

- the executed source revision and input snapshot are provably associated with every run;
- a malicious script cannot reach Gamma, TWS/IBKR, accounts, wallets, credentials, the host filesystem, localhost, or outbound network;
- provider containers are treated as ephemeral and all retained outputs live in Gamma-owned storage;
- Operator-created and Operator-revised code is visibly staged, while canonical post-materialization edits remain user-controlled;
- typed outputs survive restart and remain distinguishable as generated, derived, failed, cancelled, expired, or unavailable;
- the normal non-code Strategy Lab paths continue to work without loading or invoking the runtime;
- tests cover the happy path, syntax/runtime failure, timeout, cancellation, oversized input/output, provider unavailable, container expiry, stale revision, failed artifact download, and attempted authority escape;
- no trading, order, rebalance, account, wallet, or host-execution capability exists anywhere in the script or Operator registries.

### Deliverable

At the end of Workstream 2A, Gamma should offer a focused internal research workbench: natural-language strategy intent becomes transparent, user-editable Python; the code runs only in an isolated ephemeral environment over copied read-only data; and the results return as inspectable research objects without creating any execution surface.

---

## Workstream 3 - Macro V2

_Status: In progress (~75%, re-based on 2026-12-02 to the mean of the mode breakdown below; it read ~86%)_
_Dependency marker: Parallelizable_
_Parallelization note: Most Macro workstream scope can proceed independently, but provider foundation helps EU/global expansion and cross-tab handoffs._
_Recent progress: Macro is now a six-mode workspace with Snapshot, Cross-Asset, Rates & Policy, Events / Regimes, Trade Partners, and Country Compare; FRED, Treasury, DB.nomics, Census trade-partner, IBKR FX proxy, and US event adapters; ranked divergence/coherence and lead-lag interpretation; linked prediction-market context; policy-path and meeting-ladder proxies; event-study framing; an official bilateral trade network (IMF IMTS: 12-month flows, mirror reports, partner macro context, flags and per-relationship tooltips; 2026-12-14); a live official country-comparison matrix (IMF WEO, OECD, BIS, Eurostat; 2026-12-14); deep-link style mode navigation; and Copilot drilldown tools. Per-series loading now isolates FRED, comparison, and IBKR FX failures, preserves the remaining snapshot, and emits safe provider/reference-specific warnings._

#### Completion snapshot

- `Snapshot mode`: ~84% complete. The mode has region/timeframe/theme context, focus items, metric cards, why-now framing, linked prediction markets, comparison histories, FX context, and deep links into other Macro modes. Remaining work: broader non-US coverage, stronger freshness labels per card, and cleaner cross-tab links into Commodities and Sealanes.
- `Cross-Asset mode`: ~80% complete. Ranked divergences, driver/counter-signal framing, comparison overlays, linked contracts, coherence profiles, and lead/lag caveats are implemented. Remaining work: broader theme taxonomy, credit/stress proxies, provider-backed commodity links, and more explicit score component displays.
- `Rates & Policy mode`: ~90% complete (it read ~88% before the 2026-12-01 ladder, calendar and Treasury work). Curve nodes, front-end/path proxies, real-yield/breakeven style interpretation where series exist, linked policy contracts, meeting-ladder proxies, and event-aware context are live. Remaining work: deeper EU/ECB coverage, better official policy calendar breadth, and clearer methodology for path proxies. On 2026-12-01 the meeting ladder became tenor-consistent (GUA-20261105-6): the gap is spread over every meeting inside the front-end tenor from the full calendar, with a basis-sensitivity metric and a withheld state. The FOMC parser was fixed for the Fed's new page markup, which had merged every year into one. Treasury curve source (2026-12-01): home.treasury.gov retired the documented `pages/xml?data=…&field_tdr_date_value=…` query and the `daily-treasury-rates.csv` export (HTTP 404), which made US and Global `POST /macro/snapshot` fail with a 500 and left Rates & Policy on "Rates context loading". The adapter now reads (branch `claude/angry-dubinsky-01c202`, merged into main on 2026-12-01) the annual archives that Treasury's own TextView page now uses (`daily-treasury-rate-archives/par-yield-curve-rates-<year>.xml` and `par-real-yield-curve-rates-<year>.xml`, same OData schema, listed in `/api/rates/manifest.json`), and degrades instead of failing: a failed year serves the cached copy for up to 14 days, otherwise the curve is empty, each case with a named `Treasury curve:` warning shown in the curve panel. Open item: the developer notice still documents the retired query, so the archive path is official but undocumented; `GAMMA_RUN_LIVE_TREASURY_CURVE=true` runs a live check that catches the next change.
- `Events / Regimes mode`: ~82% complete. Public event coverage, event windows, event-study summaries, pre/post-event coherence, and regime framing are implemented. Remaining work: richer official calendars, EU/global breadth, saved event studies, and real cross-tab event handoffs.
- `Trade Partners mode`: ~74% complete. Since 2026-12-14 it reads IMF IMTS monthly bilateral goods trade (no key) for 16 reporters plus the EU (extra-EU) and the world: 12-month exports, imports, balance, share, year-on-year change (only with full windows), share of GDP (IMF WEO), concentration (HHI, top-5), the partner's own mirror report, and Country Compare macro context per partner. The view draws a radial network with drawn SVG flags, export/import ribbons sized by trade, a per-relationship tooltip, a pinned relationship panel, a partner table with 24-month sparklines, and sources/method. The snapshot summary uses the same service with Census as the US fallback; the curated fixture rows are gone. Remaining work: services trade (IMF/OECD BaTIS), revisions, commodity drilldowns (HS chapters), country-group views beyond the EU, and direct links into Commodities, Sealanes and Country Compare. Since 2026-12-14 Copilot reads the network through the read-only tool `inspect_goods_partner_network`. It returns compact totals, top partners and one bilateral relationship in detail (prior window, change, mirror gap, partner macro context), with goods-only, CIF/FOB, unadjusted-mirror and partner-sum-total caveats.
- `Country Compare mode`: ~78% complete (it read ~45% before 2026-12-14). Country Compare V2 replaced the hard-coded fixture rows with live official data for 15 economies plus the IMF World aggregate: BIS policy rates (daily, with the Fed's target-range midpoint), OECD CPI, harmonised unemployment and quarterly real GDP growth, Eurostat HICP for the euro area and its members, a Gamma-derived ex post real policy rate, and an IMF WEO block (growth, inflation, unemployment, current account, fiscal balance, gross debt) for a chosen year, labelled as estimate or projection against the WEO edition. The matrix (`POST /macro/country-compare`) ranks each column within the selected basket, shows a print's period when it is older than the column's newest, leaves prints more than six months old out of the median and ranks, counts the ECB rate once and treats the euro area as an aggregate when members are in the basket, and never derives a real rate from a stale print. A detail panel gives basket statistics, ranked bars, a history chart (`GET /macro/country-compare/history`, IMF projections dashed) and a sources and methodology panel. Sources are cached with stale fallbacks and a 15-minute failure backoff, and calls are recorded in the provider usage ledger. The old EU-versus-US pair summary in the snapshot now delegates to the same service and shows no values when the sources are unavailable. Remaining work: CPI gaps in OECD DF_PRICES_ALL (Japan ends 2021-06, Mexico 2024-07, Switzerland 2025-12 at the 2026-12-14 check) need another official source; reserves and BIS credit context; WEO revision tracking between editions; links back into Cross-Asset and Events / Regimes; and a live usability pass. Since 2026-12-14 Copilot reads the matrix through the read-only tool `inspect_country_compare`. It returns compact ranked cells, with indicator detail and history on request, and never substitutes a WEO year. The OpenAI-docs review required by AGENTS.md is recorded in `docs/copilot_v2_tab_plan.md`.
- `Macro coherence engine`: ~80% complete. The engine is service-owned and produces transparent heuristic divergence, agreement/disagreement, lead/lag, and source warning context. Remaining work: reusable cross-domain extraction, stronger validation, and avoiding over-interpretation as causal inference.
- `Copilot integration`: ~82% complete (it read ~78% before 2026-12-14). Macro context and read-only drilldown tools are exposed to Copilot. Since 2026-12-14 two more strict, read-only tools cover the cross-country modes: `inspect_country_compare` (official IMF/OECD/BIS/Eurostat matrix) and `inspect_goods_partner_network` (IMF IMTS goods partners and one bilateral relationship). Prompts such as "why did US–China goods trade fall?" plan the intent `macro_cross_country_research`, with external context when the prompt asks for causes. The visible Country Compare basket or Trade Partners selection reaches the Operator as attached context. Every result carries source ids that navigate back to the Macro mode, plus explicit caveats. Remaining work: richer source-citation paths, saved memo/context linkage, services-trade and HS-chapter tools once those datasets exist, and a live paid-model acceptance run of the cross-country prompts.

### Why this workstream matters

Macro already exists as a strong first-pass workspace. V2 should make it more complete, more global, and more connected to other tabs.

The current Macro workspace has:

- `Snapshot`
- `Cross-Asset`
- `Rates & Policy`
- `Events / Regimes`
- `Trade Partners`
- `Country Compare`

V2 should deepen these modes rather than add a large number of new pages. If Commodities becomes a top-level tab, Macro should link into it instead of trying to duplicate a full commodity research desk internally.

### Goal of the workspace

Macro V2 should improve Gamma's ability to interpret cross-asset expectations, policy pricing, event windows, and regime shifts.

It should help answer:

- What changed across the macro landscape?
- Which markets are agreeing or disagreeing?
- Is the divergence driven by rates, growth, inflation, commodities, credit, FX, or prediction markets?
- Which region is leading the move?
- What upcoming event could confirm or invalidate the current regime framing?

### Product structure

Macro should retain a compact mode structure:

- `Snapshot`
- `Cross-Asset`
- `Rates & Policy`
- `Events / Regimes`
- `Trade Partners`
- `Country Compare`

The main V2 expansion should be better US depth, meaningfully improved EU coverage, clearer Global comparisons, stronger event coverage, trade-partner and country-comparison depth, better coherence/lead-lag interpretation, and richer cross-tab links into Commodities, Sealanes, and Prediction Markets.

#### 1. Snapshot V2

Snapshot should remain the fast situational-awareness mode.

V2 improvements:

- richer regional summary cards,
- clearer "what changed" grouping,
- stronger stale/missing-data handling,
- better comparison between US and EU lenses,
- linked commodities signals where relevant,
- linked prediction-market signals where relevant,
- more explicit provider and freshness labels,
- compact Copilot-ready context summary.

The mode should answer:

**What matters right now, and which deeper mode should I open next?**

#### 2. Cross-Asset V2

Cross-Asset should remain Macro's signature analytical mode.

V2 improvements:

- deeper divergence ranking,
- clearer driver/counter-signal attribution,
- cross-region comparison,
- richer theme taxonomy,
- more explicit lead/lag caveats,
- linked Prediction Markets context,
- linked Commodities context,
- eventual credit/stress proxies where reliable data exists.

The mode should continue to avoid pretending to be a causal factor model. It should present structured interpretation and transparent heuristics.

Potential theme groups:

- growth,
- inflation,
- policy,
- recession risk,
- risk appetite,
- dollar/liquidity,
- geopolitics,
- commodity shock.

#### 3. Rates & Policy V2

Rates & Policy should deepen from a first-pass rates surface into a more mature policy-expectations workspace.

V2 improvements:

- clearer curve family selection,
- better US Treasury curve history,
- deeper EU rates and ECB context where data allows,
- meeting-ladder improvements,
- better policy-path proxy methodology,
- inflation breakeven and real-yield interpretation,
- more explicit central-bank event windows,
- prediction-market links where policy contracts exist.

The mode should support front-end changes, curve slope changes, real yield changes, breakeven changes, policy meeting context, pre/post event repricing summaries, and visual comparison of market-implied and official-policy context where data quality permits.

#### 4. Events / Regimes V2

Events / Regimes should become a stronger interpretation layer.

V2 improvements:

- broader official event calendars,
- better EU event coverage,
- richer pre-event setup windows,
- richer post-event reaction windows,
- event history by type,
- clearer regime labels,
- cross-tab links to commodities and prediction markets,
- saved event studies.

Event categories can include inflation releases, labor releases, growth releases, central-bank meetings, Treasury/refunding events where relevant, major geopolitical catalysts, and commodity inventory releases where linked to Commodities.

#### 5. Trade Partners V2

Trade Partners should explain how external demand, supply chains, imports, exports, FX, and commodity exposure shape a region's macro sensitivity.

V2 improvements:

- official partner-trade adapters beyond the first US Census goods slice (done 2026-12-14: IMF IMTS for 16 reporters, the EU and the world),
- clearer country-group handling (EU extra-EU done; other groups open),
- services-trade and revisions context where available,
- commodity-linked trade drilldowns,
- partner concentration and trade-balance interpretation (HHI, top-5 share, balance, mirror gaps done 2026-12-14),
- links into Commodities, Sealanes, and country comparison context.

This mode should answer:

**Which bilateral trade links could explain or pressure the current macro view?**

#### 6. Country Compare V2

Country Compare should make cross-country macro context explicit instead of hiding it inside regional labels.

V2 improvements:

- IMF/OECD/Eurostat-backed indicator rows,
- harmonized units and frequencies,
- vintage/revision caveats where providers expose them,
- clearer comparison-region controls,
- external-balance, growth, inflation, labor, policy, and reserves context,
- links back into Cross-Asset and Events / Regimes.

This mode should answer:

**Is the current region-specific signal actually local, or part of a broader country divergence?**

Status (2026-12-14): the first five items are in place, merged into main as 3dc824c together with Trade Partners V2 (adapters in `src/services/country_macro_adapters.py`, service in `src/application/macro_country_compare.py`, matrix in `frontend/src/components/MacroCountryCompare.svelte`). Reserves context and the links back into Cross-Asset and Events / Regimes remain open; see the completion snapshot above.

#### 7. Macro coherence engine V2

The coherence engine should become a reusable service rather than tab-local logic.

It should support:

- ranked divergences,
- signal agreement/disagreement,
- lead/lag annotations,
- timeframe coherence,
- source warnings,
- comparison overlays,
- explainable scoring components.

The engine should still be transparent and heuristic unless a later statistical model is explicitly designed and validated.

### Data requirements

Macro V2 needs macro time series, yield-curve histories, real-yield and breakeven histories, FX and dollar proxies, credit/stress proxies where available, official event calendars, trade-partner and country-comparison datasets, linked prediction-market metadata, linked commodity-market context, region and concept mappings, and provenance for every transformed series.

### Data sources / APIs

Potential sources include:

- `FRED`,
- `ALFRED` where revision-aware history matters,
- `US Treasury`,
- `BLS`,
- `BEA`,
- `EIA`,
- `ECB`,
- `Eurostat`,
- `Fed` public releases,
- `IBKR / TWS` for entitled market proxies,
- Prediction Markets adapters,
- future Commodities adapters.

### Progression notes

Suggested progression:

1. Improve series registry and provenance.
2. Deepen US Snapshot and Rates & Policy quality.
3. Expand EU coverage where concept mappings are clean.
4. Improve official event coverage.
5. Refine coherence/lead-lag methodology.
6. Add explicit Macro to Commodities and Macro to Prediction Markets handoffs.

### Deliverable

At the end of Macro V2, Gamma should have a more globally useful macro workspace with stronger event interpretation, better rates/policy depth, richer cross-asset coherence, explicit trade/country comparison context, and cleaner links to commodities, sealanes, and prediction markets.

---

## Workstream 4 - IV V2

_2026-10-06 snapshot milestone: Surface mode now captures the exact displayed payload into immutable, atomic local records under `PORTFOLIO_HISTORY_DIR/options_snapshots`. Captures preserve observations, fitted grids, provider/freshness labels, quality, warnings, contracts, and pricing assumptions across runtime restarts. Two retained captures can compare the observed IV term structure and put/call wing skew at common expiry dates, using exact baseline reference strikes; unavailable observations produce N/A rather than fitted deltas. Capture evidence is inspectable in the workspace. Verification: six snapshot API/storage tests including a full mock-runtime restart, 11 surface-engine tests, 42 API/runtime regressions, 47 frontend analytics tests, four browser checks at 1440/1000/390px, TypeScript and production build. This is prospective, manual capture history, not backfilled provider history or IV rank/percentile coverage. The same-day live TWS follow-up passed two real SPY captures, exact replay after runtime reconstruction, and the production comparison helper: four common expiries, two exact observed ATM-reference comparisons, and explicit N/A for missing observations. Evidence: [`Options snapshot live acceptance`](docs/audits/usability/options_snapshot_live_acceptance_2026-10-06.md). The overall ~76% marker is unchanged._

_Status: In progress (~68%, re-based on 2026-12-02 to the mean of the mode breakdown below; it read ~76%)_
_Dependency marker: Parallelizable, but dependent on IBKR / options data quality_
_Parallelization note: UI and analytics can progress incrementally, but live coverage depends on options entitlements and provider behavior._
_Recent progress: The June 5 options pass moved IV V2 from a surface viewer toward a usable volatility lab. Options now has registered modes for Overview, Chain, Surface, Realized vs IV, Implied Distribution, and Strategies; `/iv/surface`, `/iv/session`, start/stop session routes; live/mock surface collection; market-data mode/depth controls; selectable line/spline/SSVI display-grid fitting with fit/fallback metadata; option-contract, pair, quality, expiry-analytics, model-metadata, and pricing-assumption models; frontend derived surface paths, skew rows, term-structure rows, realized-volatility comparisons, local implied-probability density slices with selectable probability mass, a chain-driven strategy builder with mark-to-model payoff matrix, Gamma-owned Black-Scholes chain and strategy Greeks, and Copilot IV surface/session tools. A July 12 reliability pass restricted adaptive polling to the active Options view with failure backoff, stopped idle session checks from repeatedly fetching underlying history without a real surface, persisted the visible input symbol at the app boundary, scoped IV errors so polling cannot erase them, and added explicit disconnected/collecting/entitlement/no-snapshot states. A follow-up visual pass made applied/partial parametric fits analytically honest: SSVI renders the fitted grid as the 3D surface and the actual blended option-pair IV cells as discrete observations, while smile and term visuals use fitted lines with observed markers; linear and spline interpolation views retain their simpler presentation._

#### Completion snapshot

- `Overview and Chain modes`: ~72% complete. The workspace can orient around a selected underlying, expose the front expiry chain, summarize ATM/skew/term context, show front-expiry smile/payoff context, and send priced chain rows into the strategy builder. Remaining work: better expiry/strike filtering, moneyness controls, more explicit source quality, and richer chain diagnostics.
- `Surface mode`: ~82% complete. The mode can request live/mock surfaces, display surface statistics, render heatmap/3D-style paths, expose provider/session/source warnings, and let the user choose line interpolation, spline interpolation, or SSVI for the display grid while preserving observed chain rows. Manual observed-surface comparison landed on October 6. Live-provider capture acceptance passed the same day. Remaining work: richer 3D interaction, broader history use, and better moneyness normalization.
- `Skew and term-structure modules`: ~67% complete. Derived term structure, front smile, and wing-skew rows are live from the current surface, but they are currently modules inside the registered workspace rather than standalone history-aware views. Remaining work: persistent skew history, richer smile diagnostics, event annotations, and cross-symbol comparison.
- `Realized vs IV mode`: ~55% complete. Realized-volatility windows and front-IV spreads can be derived when price history is available. Remaining work: more durable underlying history sourcing, configurable windows, IV percentile/rank history, and regime/event overlays.
- `Implied Distribution mode`: ~64% complete. A local lognormal probability-density surface is derived across expiries and strikes from the fitted IV grid, with selectable probability mass on the expiry slice. Remaining work: clearer methodology labeling, skew-aware/risk-neutral density methods beyond the local proxy, snapshot comparison, and stronger sparse-data warnings.
- `Strategies mode`: ~62% complete. Selected chain rows can build multi-leg long/short call/put structures, show net premium, max profit/loss, breakevens, net Greeks, and a mark-to-model payoff matrix by underlying price and remaining DTE. Remaining work: reusable templates, editable quantities/leg parameters, scenario/event context, saved strategies, and clearer read-only/non-execution labeling.
- `Greeks / source quality`: ~72% complete. Backend models carry provider and Gamma-derived Greeks, pricing assumptions, quality metrics, contract selection metadata, and market-data line pressure; the frontend now shows Gamma-owned chain Greeks and strategy Greek summaries. Remaining work: fuller source-vs-derived inspection, assumptions drilldown, possible Greeks-specific mode only if useful, and broader entitlement/session diagnostics.
- `Copilot integration`: ~72% complete. Copilot can inspect IV surface context and session status. Remaining work: deeper skew/term/realized/probability/strategy drilldowns and cross-tab handoffs from Research/Fundamentals.

### Why this workstream matters

The current IV tab is now a first-pass volatility research workspace, but it still needs reliability, history, source transparency, and handoff hardening before IV V2 can be called complete for now.

V2 should make IV more analytical by adding richer surface views, skew and term-structure analysis, Greeks context, realized-versus-implied comparison, implied distribution work, and cross-tab handoffs.

### Goal of the workspace

IV V2 should help the user inspect options-implied expectations without turning Gamma into an options execution tool.

It should answer:

- What does the surface look like?
- Where is skew concentrated?
- How has implied volatility moved versus realized volatility?
- What does the market imply about the distribution of future prices?
- Are upcoming events visible in the term structure?
- How does the selected equity or research scope connect to volatility context?

### Product structure

Current registered modes:

- `Overview`
- `Chain`
- `Surface`
- `Realized vs IV`
- `Implied Distribution`
- `Strategies`

Earlier second-pass planning treated `Skew & Term`, `Source`, `Greeks`, and `Events / Cross-Tab` as possible standalone modes. The current implementation keeps skew, term, Greeks, and source quality inside the registered workspace modules for now, and leaves event/cross-tab behavior as future handoff work rather than a separate mode. `Implied Distribution` is the shipped label because the current implementation is a local density/probability-mass inspection surface, not a fully vendor-grade risk-neutral-distribution engine.

#### 1. Surface mode

This mode has evolved the original heatmap into a richer volatility-surface explorer.

Implemented first-pass behavior:

- 3D surface visualization,
- expiry/strike heatmap,
- selected expiry slices,
- selected strike slices,
- spot-relative annotations,
- surface freshness and entitlement warnings,
- mock-surface parity for development.
- selectable display-grid model: line interpolation, spline interpolation, or SSVI,
- fit status and fallback notes carried in the surface payload.

Remaining work should prioritize historical comparison, moneyness normalization, and interaction quality over more complex model fitting.

#### 2. Skew and term-structure modules

These modules should focus on structure.

It should show ATM term structure, put skew by expiry, call skew by expiry, selected delta/moneyness slices, skew change versus prior snapshot where available, term-structure slope, and event-related kinks.

This mode should help answer:

**Where is the market paying for asymmetry or event risk?**

#### 3. Greeks and source-quality inspection

This inspection layer adds basic options sensitivity context without requiring a standalone mode yet.

Current outputs:

- delta by strike/expiry,
- gamma by strike/expiry,
- vega by strike/expiry,
- theta by strike/expiry,
- rho by strike/expiry,
- aggregate strategy Greeks for selected multi-leg structures,
- provider/derived Greek counts in quality metadata,
- pricing assumptions and methodology notes in the backend payload.

This layer remains research context, not a position-management or execution surface.

Remaining work is to make provider-returned fields, Gamma-derived estimates, and their assumptions more directly inspectable in the UI.

#### 4. Realized vs IV mode

This mode should compare market-implied volatility against realized behavior.

It can include realized volatility windows, implied volatility at selected tenor, IV percentile/rank where history exists, volatility spread, rolling realized/IV comparison, and event-window realized move versus implied move.

Data limitations should be explicit because IV history may be provider-constrained.

#### 5. Implied Distribution mode

This mode explores implied probability and risk-neutral-distribution ideas at a first-pass level.

Current behavior:

- local lognormal density surface derived from the fitted IV grid,
- implied probability mass by price bucket,
- comparison across expiries,
- selected expiry slice,
- selectable strike range with probability mass readout,
- visible methodology assumptions.

Remaining work is to add skew-aware density methods, distribution shifts across snapshots, stronger sparse-data caveats, and clearer separation between local proxy and full RND methodology.

#### 6. Events / Cross-Tab mode

This mode should connect IV to the rest of Gamma.

Potential handoffs:

- Research single ticker to IV,
- Fundamentals company to IV,
- IV event risk to Copilot,
- earnings or macro event windows to IV,
- IV selected underlying to Risk or Research.

This mode should help answer:

**What does options pricing add to the broader research context?**

### Data requirements

IV V2 needs option chains, implied volatility by strike/expiry, underlying spot, historical underlying prices, risk-free rate inputs, dividend/corporate-action context where available, option Greeks where provider-returned or Gamma-derived, IV history if available, and event dates for selected underlyings.

### Data sources / APIs

Potential sources include:

- `IBKR / TWS` as the main live options source,
- internal historical price adapters,
- `FRED` or Treasury series for rate assumptions where needed,
- Fundamentals adapters for company/event links,
- future optional options-data providers if IBKR history is insufficient.

### Progression notes

Suggested progression:

1. Run and document live/mock smoke coverage for the June 5 Options flows: surface model switching, implied probabilities, strategy payoff matrix, and Gamma-owned Greeks.
2. Improve expiry/strike and moneyness controls without expanding the mode list.
3. Make source, quality, provider-vs-derived Greeks, and pricing assumptions easier to inspect from the UI.
4. Make underlying history sourcing durable enough for Realized vs IV to be reliable across normal research symbols.
5. Extend the October 6 manual IV/skew/surface capture comparison into Realized vs IV and Implied Distribution where useful; build on the verified live-provider capture and define sufficient coverage before adding IV rank/percentile statistics.
6. Add saved strategy templates/quantities only as read-only research artifacts, with explicit non-execution framing.
7. Deepen handoffs to Research, Fundamentals, and Copilot after the current Options state is stable.

#### Complete-for-now blockers

IV V2 can be called complete for now once the current shipped workspace is stable and honest rather than exhaustive. The remaining blockers are:

- live-provider smoke coverage for `/iv/surface`, `/iv/session`, model switching, probability slices, payoff matrices, and Greeks on at least one liquid underlying with TWS connected and one mock-mode path (the live half passed on SPY on 2026-12-02; the mock-mode path is still to run);
- a clearer source/quality inspection path that shows observed cells, interpolated cells, provider Greeks, Gamma-derived Greeks, fit status, pricing assumptions, market-data mode, and entitlement/session warnings in one place;
- durable underlying price-history sourcing for Realized vs IV, with explicit unavailable/degraded labels when history cannot be loaded;
- enough expiry/strike/moneyness controls to make max-depth snapshots usable without asking the user to infer which contracts were selected;
- October 6 manual IV/skew/surface persistence and basic before/after comparison: deterministic browser, mock-runtime restart, live TWS capture, and fresh-runtime replay are verified; broader history coverage remains future deepening;
- explicit read-only/non-execution language in the Strategies flow and docs, since Gamma now calculates payoff and Greeks but still does not place or route orders;
- Copilot/Research/Fundamentals handoffs that preserve selected symbol, expiry, surface model, and warnings well enough for normal research use.

### Deliverable

At the end of IV V2, Gamma should have a volatility lab that can inspect chains, surfaces, skew, term structure, realized-versus-IV context, strategy payoffs, Greeks/source quality, and implied probabilities while remaining read-only. The current implementation has crossed the feature-shape line for that lab; the remaining work is reliability, history, source transparency, and handoff polish.

---

## Workstream 5 - Crypto V2

_Status: In progress (~58%, the mean of the mode breakdown below; ~68% without the Derivatives mode, which is later work; it read ~74% before 2026-12-02). The first usability audit, on 2026-12-02, found that the inputs match their sources but the layer and narrative classification was wrong; its three P1s were fixed the same day, and its P2s and P3 on 2026-12-03: [findings](./docs/audits/usability/gamma_usability_findings_2026-12-02-crypto.md)._
_Dependency marker: Parallelizable_
_Parallelization note: Wallet/on-chain work can progress independently, but provider selection affects depth and reliability._
_Recent progress: Crypto operates as a multi-mode workspace with Overview, Deep Dive, and Flows & Liquidity; CoinGecko and GeckoTerminal adapters; token detail/history/liquidity/flow/comparison routes; layer treemaps; narrative baskets; synthetic portfolio analysis; DEX liquidity tables; first-pass flow proxies; market-cap/liquidity/turnover/momentum screening; and Copilot crypto context/tools._

#### Completion snapshot

- `Overview mode`: ~82% complete (lowered from ~82% to ~72% on 2026-12-02 for GUA-20261202-1, -4 and -6; the layer fix, -1, raised it to ~76% the same day, and the price-format and stablecoin fixes, -4 and -6, back to ~82% on 2026-12-03). Cross-sectional screening, sorting, layer treemaps, narrative buckets, market-cap/liquidity/turnover/momentum diagnostics, and fallback basket classification are live. Remaining work: saved filters, stronger on-chain factors, and curated Gamma narrative definitions.
- `Token Deep Dive`: ~78% complete. Token detail, price history, supply/FDV context, liquidity context, comparison views, and warnings are implemented. Remaining work: unlock/supply schedule context, richer contract mapping, and more durable peer selection.
- `Narratives & Baskets`: ~68% complete (lowered from ~74% to ~55% on 2026-12-02 for GUA-20261202-2 and -3, both fixed the same day: membership comes from each category's member list, two new lists per screen load without a CoinGecko key, and keywords match whole words. Basket-relative comparisons still aggregate only each basket's top three names). Provider category baskets, fallback layer baskets, synthetic portfolios, token-versus-basket comparison, and basket exposure summaries are live. Remaining work: persistent curated baskets, basket-versus-basket depth, and saved narrative research sets.
- `Wallets & Flows`: ~30% complete. Flow interpretation exists through DEX-derived proxies, concentration labels, and liquidity/turnover style summaries. Remaining work: actual wallet balances, transfers, counterparty/exchange labels, holder changes, and provider confidence metadata.
- `DEX Liquidity`: ~72% complete. GeckoTerminal-backed liquidity, pool matching, pool tables with the token's own price per pool (GUA-20261202-8, 2026-12-03), concentration and flow summaries are live. Search-matched pools count only when one side is exactly the token's symbol and the price is within 10% of the aggregate; the others are shown apart with the reason (GUA-20261203-1, 2026-12-10). Remaining work: pool monitoring over time, transaction-level drilldowns, suspicious liquidity changes, and stronger slippage models.
- `Derivatives`: ~0% complete. Funding, basis, open interest, and exchange derivatives overlays remain later work.
- `Copilot integration`: ~78% complete. Crypto context, price/liquidity/comparison tools, and provenance-aware summaries are available. Remaining work: wallet-aware tools and saved crypto research sessions.

### Why this workstream matters

Crypto V1 established a useful token, basket, liquidity, and comparison surface. V2 should make it more on-chain aware.

The main gap is flow. Crypto becomes much more valuable when Gamma can connect price, liquidity, wallet behavior, pool activity, and narrative movement.

### Goal of the workspace

Crypto V2 should support token, basket, wallet, and liquidity research in a read-only environment.

It should answer:

- Which tokens or narratives are attracting attention?
- Are price moves supported by liquidity and flow?
- Are large wallets accumulating or distributing?
- Which pools are changing meaningfully?
- How does on-chain behavior compare to market behavior?
- Are derivatives/funding signals confirming or contradicting spot/on-chain signals?

### Product structure

Current registered modes:

- `Overview`
- `Deep Dive`
- `Flows & Liquidity`

The current UI consolidates narratives, baskets, synthetic portfolios, DEX liquidity, and flow proxies inside these three modes rather than exposing a longer mode bar. Future wallet/on-chain depth may justify a dedicated `Wallets & Flows` mode, and derivatives remain a later extension.

#### 1. Overview mode

Overview should continue to be the entry point.

V2 improvements:

- stronger cross-sectional screening,
- on-chain-aware factors,
- clearer narrative grouping,
- better layer/category taxonomy,
- stronger market-cap/liquidity/turnover diagnostics,
- saved filters,
- Copilot-ready overview context.

This mode should answer:

**Where should I look first?**

#### 2. Token Deep Dive mode

This mode should deepen token-level research.

V2 improvements:

- richer price and volume history,
- supply and unlock context where available,
- token contract mapping,
- chain-specific identifiers,
- narrative/basket membership,
- liquidity and pool context,
- wallet activity summary,
- peer comparison,
- warnings for thin or unreliable data.

#### 3. Narratives & Baskets mode

This mode should make narratives first-class research objects.

It should support provider category baskets, Gamma-curated baskets, synthetic baskets, basket-versus-basket comparisons, token-versus-basket comparisons, relative strength, turnover and liquidity comparison, basket breadth, and narrative concentration.

The goal is to study crypto themes as baskets, not only as single tokens.

#### 4. Wallets & Flows mode

This is the highest-value V2 expansion.

It should support:

- wallet balances,
- transfer history,
- large inflows/outflows,
- exchange interaction,
- whale or large-holder movement,
- counterparty patterns,
- token-specific flow summaries,
- flow versus price comparison,
- concentration and holder-change metrics.

This mode should be careful about interpretation. Wallet labels and inferred flows should carry confidence and source warnings.

#### 5. DEX Liquidity mode

This mode should deepen current GeckoTerminal-backed pool work.

V2 improvements:

- pool monitoring over time,
- liquidity changes,
- volume/liquidity ratios,
- pool concentration,
- transaction-level drilldowns where provider support exists,
- slippage-style proxies,
- suspicious liquidity changes,
- pool-to-token comparison.

#### 6. Derivatives mode

This should remain a later V2 extension.

Potential features:

- funding rates,
- open interest,
- basis,
- perpetual futures overlays,
- exchange-level comparison,
- spot versus derivatives divergence.

This should only be added after the token/on-chain/liquidity foundation is stronger.

### Data requirements

Crypto V2 needs token metadata, price and volume history, supply metrics, token contracts, chain IDs, DEX pool data, wallet balances, transfers, holder concentration, large transactions, narrative/category mappings, and derivatives metrics if added.

### Data sources / APIs

Potential sources include:

- `CoinGecko`,
- `GeckoTerminal`,
- `Alchemy`,
- `Dune`,
- `DefiLlama` as a possible supplemental source,
- chain-specific explorers where needed,
- optional derivatives data providers later.

### Progression notes

Suggested progression:

1. Improve token and basket provenance.
2. Add Gamma-curated basket definitions.
3. Add wallet/transfer provider adapter.
4. Add Wallets & Flows mode.
5. Deepen DEX Liquidity mode with monitoring and transaction context.
6. Improve comparative analytics.
7. Add derivatives overlays only after core on-chain work is stable.

### Deliverable

At the end of Crypto V2, Gamma should provide a flow-aware crypto research workspace that connects token behavior, narrative baskets, wallets, pools, and liquidity conditions.

---

## Workstream 6 - Fundamentals V2

_Status: Complete (100% current pass)_
_Dependency marker: Parallelizable_
_Parallelization note: US SEC improvements can progress independently; European/international expansion depends on provider and normalization choices._
_Completion note: Fundamentals V2 now has first-class Overview, Financials, Peers, DCF, Reverse Valuation, and Reference / Filings modes; raw-versus-normalized SEC inspection; service-owned implied-expectation solves; peer diagnostics; DCF snapshots; sector-aware sanity checks; exact-ticker focus continuity; explicit unsupported ETF/fund/non-US states; keyboard-, automation-, and browser-drivable search; reusable company/scenario/peer context handoffs into Strategy Lab and Copilot; selected-company continuation into Equity Research, Risk, and Options; YoY/QoQ statement changes; amendment chronology; terminal-value multiple framing; section-level degraded-state warnings; and browser/reliability coverage. Broader regional/provider expansion is future depth outside the current completion boundary._

### Why this workstream matters

Fundamentals V1 established a real company-analysis workspace with SEC-native data, peer baskets, and persistent DCF scenarios. V2 should deepen the analytical layer and improve market-implied expectation work.

The highest-value additions are:

- reverse valuation,
- raw-versus-normalized inspection,
- peer/reference depth,
- better market-price context,
- broader regional support where data quality allows.

### Goal of the workspace

Fundamentals V2 should help the user understand businesses, financial statements, valuation assumptions, and market-implied expectations.

It should answer:

- What does this business look like financially?
- What changed across statements and ratios?
- How does the company compare to peers?
- What assumptions does the current price imply?
- What would need to be true for the stock to be undervalued or overvalued?
- How reliable are the underlying filing and market-data inputs?

### Product structure

Suggested modes:

- `Overview`
- `Financials`
- `Peers`
- `DCF`
- `Reverse Valuation`
- `Reference / Filings`

#### 1. Overview V2

Overview should become a stronger orientation surface.

V2 improvements:

- clearer source separation between filing-derived, market-derived, and Gamma-derived metrics,
- better headline KPI selection,
- improved market-price context,
- peer basket summary,
- valuation summary,
- warning cards for missing or stale market data,
- Copilot context summary.

#### 2. Financials V2

Financials should improve statement inspection.

V2 improvements:

- raw-versus-normalized toggles,
- richer statement row provenance,
- restatement/amendment indicators,
- trend overlays,
- YoY and QoQ change views,
- margin and ratio overlays,
- better handling of sparse or irregular company facts.

The mode should help the user understand both the normalized output and the original filing trail behind it.

#### 3. Peers mode

Peers should become a fuller comparison layer.

It should support persistent peer baskets, peer heatmaps, margin comparison, growth comparison, capital efficiency comparison, valuation multiple comparison, implied expectation comparison where available, and peer basket handoff to Research.

The peer layer should be explicit when peer data is incomplete or market-dependent.

#### 4. DCF V2

DCF should build on the existing Bear / Base / Bull workbench.

V2 improvements:

- better assumption ergonomics,
- clearer projection-driver views,
- scenario comparison,
- sensitivity matrix improvements,
- optional terminal multiple framing,
- better market-price context,
- saved model snapshots,
- Copilot memo generation from selected scenario.

The DCF should remain a research model, not a recommendation engine.

#### 5. Reverse Valuation mode

This should be the flagship V2 addition.

Reverse Valuation should estimate what assumptions are implied by the current market price.

Potential outputs:

- implied revenue CAGR,
- implied margin path,
- implied terminal assumptions,
- implied reinvestment needs,
- implied FCF trajectory,
- scenario gap versus user's Base case,
- sensitivity of implied assumptions to WACC or terminal growth.

This mode aligns especially well with Gamma because it turns market price into a research question:

**What would have to be true?**

#### 6. Reference / Filings mode

This mode should make provenance easier to inspect.

It can include filing history, filing links, amendment markers, statement source trace, company facts coverage, missing taxonomy warnings, and temporary identity/config warnings where relevant.

### Data requirements

Fundamentals V2 needs company metadata, filing chronology, annual and quarterly statements, company facts, normalized statement rows, ratio calculations, market prices, share counts, debt/cash context, peer definitions, DCF assumptions, reverse-valuation outputs, and provenance metadata.

### Data sources / APIs

Potential sources include:

- `SEC EDGAR / data.sec.gov via EdgarTools`,
- `IBKR / TWS` for market-price context where available,
- optional market/reference providers such as `Financial Modeling Prep`, `EODHD`, or similar if validated,
- later European filings/reference providers if international expansion becomes a V2 priority.

### Progression notes

Suggested progression:

1. Improve source/provenance separation in Overview.
2. Add raw-versus-normalized statement inspection.
3. Improve peer comparison depth.
4. Add Reverse Valuation mode.
5. Improve DCF scenario persistence and snapshots.
6. Add Fundamentals-specific Copilot grounding.
7. Explore European equities only after provider and normalization quality are clear.

### Deliverable

At the end of Fundamentals V2, Gamma should support deeper company research, peer comparison, DCF analysis, and reverse-valuation work with clear filing and market-data provenance.

---

## Workstream 7 - Copilot V2

_Status: In progress (~94% toward the clarified end state; Checkpoint 8 complete on 2026-09-06; Checkpoint 9 verified on 2026-10-04. Checkpoint 10 has partial live acceptance through 2026-10-06 and remains open). See [Checkpoint 8 completion](docs/audits/copilot_checkpoint8_completion_2026-09-06.md), [Checkpoint 9 acceptance](docs/audits/copilot_checkpoint9_acceptance_2026-10-04.md), [Checkpoint 10 acceptance](docs/audits/copilot_checkpoint10_acceptance_2026-10-05.md), and [October 6 follow-up](docs/audits/copilot_checkpoint10_followup_2026-10-06.md)._

Checkpoint 10 now has real provider/model evidence for LMT valuation, exact hypothetical portfolio and shocks, degraded adaptation, oil, Agent reviews, Options continuity, Stop/Retry/reconnect and same-run DCF approval/rejection. October 6 additionally passes unloaded market-open Options computation using IBKR underlying 30-day historical volatility, with explicit forward-horizon/estimator/partial-quote limitations. Provider fixes separate oil delivery from expiration and compute inventory changes chronologically; metering now covers every Responses consumer when enabled. The remaining certification gate is native screen-reader acceptance. Account exports match completed usage, recover the filing-summary token residual by subtraction, and reconcile actual spend of $0.3617906 exactly: default Sol calls plus the container, with other usage on incentivized-tier. No cancellation residual remains in this snapshot. Preserve `gpt-6.1-sol`, Gamma's read-only tools and server-owned authority. See [October 6 evidence](docs/audits/copilot_checkpoint10_followup_2026-10-06.md); no framework promotion or percentage increase follows partial acceptance.
_Dependency marker: Parallelizable, but quality depends on tab-owned context builders_
_Parallelization note: Streaming and session persistence can be built early. Deep domain reasoning improves as each tab exposes better context and tools._
_Recent progress: The dedicated Copilot tab was rebuilt in June 2026 as a standard chat interface with session search/archive/new-chat, a pinned composer, Agent/Operator controls, and multi-select context scope. On July 14, the Agent path gained provider-native Responses streaming behind one Gamma NDJSON run-event contract. On July 15, finalized Agent results gained a discriminated transcript-block model and the dedicated tab reached parity with the shelf for all current ResearchCard fields and evidence. On July 17, checkpoint 1 replaced raw `urllib` transport with the supported OpenAI SDK, made runs server-owned with bounded cursor replay across disconnects, added completed function-argument and provider-error events, moved shelf Agent and custom-loop Operator work onto the shared run/reducer contract, added safe-boundary Operator cancellation, and verified idempotent single-terminal persistence across cancellation, timeout, refusal, incomplete output, provider failure, duplicate/stale/post-terminal events, and reconnect. On July 24, checkpoint 2 unified cards, plans, Operator steps/results, reports, confirmations, diffs, artifacts, and typed non-success states behind one transcript renderer; normalized claim evidence before return, persistence, and legacy reads; and added claim-level `CrossTabHandoffEnvelope` navigation that preserves supported entity, mode, timeframe, and lens context. On July 25, checkpoint 3 completed the typed session lifecycle, schema-v3 migration and non-destructive recovery policy, complete turn/restart replay, and the dedicated in-tab memo/report workflow with source-turn selection, templates, autosave, preview, duplicate/delete, and provenance-preserving Markdown export. The focused post-checkpoint pass then closed New Chat, composer-clear, running-session, and storage-recovery regressions. Also on July 25, checkpoint 4 productionized the Research Operator: one validated registry now owns automatic, draft, and confirmed-mutation permissions; context/session/proposal-bound tokens are single-use and expire durably; explicit DCF edits create persisted inline proposals with exact diffs and pre-change snapshot policy, survive restart, and reconcile apply/reject state into replayed turns; the Agents SDK path uses `Runner.run_streamed`, emits live provider/tool progress, and cancels with `after_turn`; and durable mutations stay in Gamma's deterministic authority path even when SDK orchestration is enabled. The custom loop remains the default because the retained offline comparison shows permission/trace parity but no new live quality or latency advantage that justifies switching. Checkpoint evidence is 104 backend/eval tests and 309 frontend tests plus typecheck, production build, and desktop check. A bounded live SDK smoke reached the real Responses API and emitted provider progress, but the configured OpenAI account returned quota exhaustion before any tool call; this is recorded as external live-provider evidence, not a successful research run. The detailed engineering spec remains [`docs/copilot_v2_tab_plan.md`](./docs/copilot_v2_tab_plan.md); the milestone sequence and percentage gates below are the authoritative roadmap path to 100%._

On July 25, checkpoint 5 completed the context and tool-coverage gate. Every selectable scope now emits a typed `copilot.context.v2` contract with canonical fingerprints, freshness/source-version inputs, explicit per-scope and 96 KB aggregate budgets, deterministic compaction, omission disclosure, sensitive-key redaction, and replay-safe diagnostics. Plans and results persist concise selected/omitted-domain reasons. Maritime and item-level news are first-class bounded read-only contexts, and focused IV structure, commodity curve/fundamentals, and equity-research drilldowns run only through Gamma services and the validated action registry. Evidence navigation now carries supported instrument, contract, route, chokepoint, and news-item context; unsafe or unknown references are not retained as citations. The gate passed 209 focused backend tests, the full 461-test backend suite, 315 frontend tests, typecheck, production build, desktop check, and 22/22 deterministic representative eval outcomes. The eval used explicitly configured sample maritime/commodities/news providers and a mock Copilot provider; no new live-provider success is claimed. The prior OpenAI quota limitation remains external evidence only. The deterministic custom loop therefore remains the default.

Also on July 25, checkpoint 6 completed continuity, model policy, retention, observability, and diagnostics. `Open in Copilot` now promotes the exact persisted shelf session by immutable turn/snapshot references, is retry-idempotent, reports typed incomplete/stale/unavailable/already-promoted states, and survives process restart without duplicating user or assistant turns. One server-owned `copilot.model-policy.v1` contract resolves Auto, Quick, Standard, and Deep into provider/model/reasoning/orchestration/capability/storage state, while `copilot.provider-storage.v1` distinguishes Gamma-local replay from provider response storage. OpenAI `store: false` omits response-id continuation and reconstructs bounded continuation from the local structured transcript. Schema v4 preserves routing, available usage/cache/latency/call/cancellation metrics, and safe provider errors while keeping unavailable metrics null and dropping raw provider usage payloads. Settings and the run inspector expose capability/storage/routing state, actionable guidance, and copyable `cp6.<category>.<hash>` diagnostics without stack traces, credentials, authorization values, raw prompts, or provider payloads. The supported deterministic eval CLI passed 31/31 scored outcomes across 11 retained cases and five profile/orchestrator variants (average 0.9093); it recorded no live-provider evidence and therefore retained the GPT-5.5 baseline and deterministic custom Operator. Gate evidence: 125 focused Copilot/Agents/eval tests, 50 affected runtime/provider tests, the full 468-test backend suite, 320 frontend tests, typecheck, production build, and desktop check.

On July 26, the target was clarified and the overall percentage was rebaselined from 97% to approximately 72%. The earlier figure measured the narrower chat, persistence, evidence, and bounded-workflow foundation; no completed checkpoint was invalidated. The desired end state now explicitly separates a context-bounded `Research Agent` from a `Research Operator` that can acquire unloaded entities, create temporary working analyses, translate user parameters into strict tool inputs, execute a bounded model-tool-model loop, inspect results and adapt, synthesize the requested conclusion, materialize work in the owning Gamma surface, and pause/resume the same run around durable-state approvals. The Operator still has no trading, order-routing, account, wallet, portfolio-rebalancing, or arbitrary-code authority. The detailed contract, official OpenAI guidance review, and acceptance cases live in [`docs/copilot_v2_tab_plan.md`](./docs/copilot_v2_tab_plan.md).

On July 30, checkpoint 7 completed the closed-loop Operator core and advanced the clarified end state to approximately 82%. Capable-provider custom orchestration now runs a bounded Responses model-tool-model loop; the Agents SDK variant exposes the same strict per-action schemas. Gamma independently re-authorizes and validates model-produced arguments without hidden defaults, returns bounded observations to the next model turn, enforces typed budgets/stopping reasons, and requires a substantive model final card grounded in actual observations. Retained traces cover exact scenario parameters, validation correction, forbidden-action rejection, budget stops, cancellation/provider failures, incompatible-model no-fallback behavior, and runtime/eval generic-summary rejection. Evidence: 31 focused Operator tests, 8 Checkpoint 7 contract tests, 2 SDK smoke tests, the full 542-test backend suite, 368 frontend tests, typecheck, and production build. An authorized live Responses smoke reached the provider but hit quota exhaustion before a tool call; the typed error boundary passed, but no successful live loop is claimed.

On August 25, Checkpoints 8A-8C advanced the clarified end state to approximately 85%. The Operator can acquire unloaded public-company identity, persist reverse valuation as temporary Fundamentals state, and now carry an explicit hypothetical portfolio into the existing Risk engine without tab preloading. The Checkpoint 8C acceptance preserves `60% AAPL / 40% TLT`, `+100 bps`, and `-10% equity` across strict tool arguments, merges comparison and scenario observations into one `copilot.working-analysis.v1` record, survives restart, materializes through the existing Risk / Scenarios mode, discards cleanly, rejects reopening, and leaves the live account snapshot unchanged. Its two-tool workflow receives a bounded 60-second elapsed guard so model observation turns are not starved by the generic single-surface limit. Evidence: all 139 Copilot backend tests and 375 frontend tests, TypeScript typecheck, and production frontend build passed; the full backend run reached 544 passes with the same six current-date commodities fixtures and one SITREP serialization failure already present before 8C. Remaining Checkpoint 8 work is Options, Strategy Lab, and other tab-owned temporary analyses.

On September 1, Checkpoint 8D advanced the clarified end state to approximately 87%. An explicit Options realized-versus-implied Operator request now retains exact strict inputs, complete expiry comparisons, quality/collection metadata, warnings, sources, and provider provenance in one seven-day session-ephemeral record. The run inspector can materialize it non-durably into the existing Options / Realized vs IV mode, where a compact `TEMPORARY` module remains separate from the freshly hydrated surrounding surface and exposes no save/order/trading authority. Working-state creation is gated to explicit Options intent so a supporting IV tool in another workflow does not create an unrelated object. Restart replay, materialize/discard/reopen rejection, exact arguments, frontend target resolution, component rendering, and cross-symbol session-poll precedence are covered. Evidence: three focused backend tests, all 392 frontend tests, TypeScript typecheck, production build, and mock browser checks at 1440/1024/640 pixels passed. No live-provider/model-tool-model acceptance is claimed. Remaining Checkpoint 8 work is option-set drafts, Strategy Lab inputs, temporary assumptions, and other owning surfaces.

On September 4, Checkpoint 8E advanced the clarified end state to approximately 88%. An explicit option-set draft now preserves exact symbol, contract count, leg side/right/expiry/strike/ratio, provider display price, collection/quality metadata, pricing assumptions, warnings, and provenance in one seven-day session-ephemeral record. Missing contracts remain explicit incomplete legs; Gamma never substitutes nearby strikes or expiries. The existing Options / Strategies mode owns a compact `TEMPORARY` module and hydrates the exact draft into its analysis controls without saving an option set or exposing order, staging, or trading authority. Restart replay, typed materialization, discard/reopen rejection, strict action metadata, exact arguments, frontend target resolution, and component/view-model coverage are retained. Evidence: all 143 Copilot backend tests, all 427 frontend tests, TypeScript typecheck, production build, and mock browser checks at 1440/1024/640 pixels passed. A bounded configured live diagnostic selected the new tool, preserved the exact SPY legs, and created the correct temporary state before final synthesis exposed a shared stateless-continuation defect: an output-only `status` field was replayed as create input. Gamma now strips that field while retaining encrypted reasoning, with regression coverage; the corrected path was not intentionally rerun live, so no successful live-provider/model-tool-model acceptance is claimed. Remaining Checkpoint 8 work is Strategy Lab inputs, temporary assumptions, and other owning surfaces.

Later on September 4, Checkpoint 8F advanced the clarified end state to approximately 90%. A new strict read-only Strategy Lab portfolio action preserves exact signed listed identifiers and weights, benchmark, lookback, and minimum-overlap inputs; runs the established gross-normalized composition analytics; and retains metrics, alignment, contributions, bounded Risk-leg summaries, warnings, provenance, and explicit zero-cost/no-slippage/no-rebalancing assumptions. The seven-day working record materializes into the existing Strategy Lab / Composer mode, where a compact `TEMPORARY` module and the editable draft retain `QQQ=+0.60`, `IWM=-0.40`, `SPY`, 504 days, and 100 minimum observations without saving, rebalancing, or trading. Deterministic acceptance covers exact provider calls, restart replay, materialize/discard/reopen rejection, invalid-input refusal, frontend target resolution, hydration, component rendering, and validation-assumption staleness. Evidence: the focused backend tests, all 431 frontend tests, TypeScript typecheck, production build, and a mock end-to-end browser handoff at desktop, 1024-pixel, and 640-pixel widths passed without viewport overflow or application console errors. No live API call was required or claimed, and the configured key remained unchanged. Remaining Checkpoint 8 work is the other representative tab-owned analyses.

On September 5, Checkpoint 8G added exact Prediction Markets comparison working analyses. Operator can compare two to six explicit venue-prefixed IDs over a requested range and resolution without preloading a contract or adding the selected contract. The existing comparison service supplies the analytics; Gamma retains bounded charts, full-observation statistics, missing-contract warnings, coverage and provenance in seven-day working state. Compare opens that evidence as a visibly temporary snapshot, with no recompute or saved-basket mutation. Compact model observations retain statistics without chart geometry, preserving useful evidence within both runner budgets. Acceptance covers deterministic execution, simulated Responses continuation, restart/materialize/discard, frontend rendering and responsive browser handoff. The overall estimate stays approximately 90%; live provider acceptance and other representative analyses remain open. See [Checkpoint 8G acceptance](docs/audits/copilot_checkpoint8g_2026-09-05.md), including eight reproduced pre-existing backend test failures. A subsequent September 5 routing fix repairs those eight cases: multi-leg portfolio and imported Strategy Lab workflows bypass single-company preflight, while plain macro/news requests avoid speculative SEC resolution. Named-company validation remains intact. See [domain routing acceptance](docs/audits/copilot_domain_routing_2026-09-05.md).

### Why this workstream matters

Copilot already spans a quick shell shelf and a dedicated workspace. The remaining work is to turn those implemented surfaces into one reliable, replayable, source-resolved research system rather than two partially overlapping interfaces.

The goal is not to create a generic chatbot. The goal is to create an AI-assisted research layer grounded in Gamma's internal state.

### Goal of the workspace

Copilot V2 should help the user move from data to structured research output.

It should answer:

- What does the current context suggest?
- What app-native research workflow should Gamma run to answer a goal?
- What hypothesis should be tested?
- Which tabs should be compared?
- What data is missing?
- What memo can be drafted from this session?
- What are the caveats and source limitations?

The dedicated workspace exposes two authority levels:

- `Research Agent` interprets the surface/context supplied to the turn and returns grounded text or artifacts. It does not load missing entities, run analytical workflows, or change app working state.
- `Research Operator` operates Gamma's research capabilities. It may resolve an unloaded entity, construct an explicit temporary portfolio/model/scenario, call typed tab-owned tools, observe their results, revise its plan or parameters, and synthesize the final answer. Temporary work may run automatically; changes to existing durable research state pause for confirmation and resume the same run.

The selected role is an authority ceiling. Agent must not silently escalate into Operator. Neither role may trade, rebalance, route orders, mutate accounts/wallets, or execute unrestricted code. Operator may draft and explicitly run Python only through the approved Workstream 2A Research Script Workspace, whose isolated runtime has no Gamma, host, credential, broker, wallet, or execution authority.

### Product structure

Copilot should have two surfaces:

- shell-level Copilot shelf for quick contextual research cards,
- dedicated Copilot workspace for persistent sessions, synthesis, workflow planning, and memos.

Current and target dedicated workspace structure:

- no global mode bar,
- a compact focus selector for `Synthesis` versus `Active Tab`,
- a role selector for `Research Agent` versus `Research Operator`,
- a composer grounded in Gamma context,
- an Operator Plan / Run Operator path for ordered app-native tests and confirmed local research-state workflows,
- session/thread history,
- artifact creation, editing, preview, duplication, deletion, and Markdown export from persisted turns,
- scope controls for cross-domain synthesis.

Earlier drafts considered `Ask`, `Synthesize`, `Plan`, `Memo`, `Sessions`, and later `Voice` as separate modes. The implemented direction intentionally keeps Copilot closer to the SITREP pattern: a dedicated workspace with internal focus controls rather than a durable tab-level mode bar. This keeps Copilot from becoming another multi-mode analytical domain while still giving it persistent sessions and memo output.

#### Completion snapshot

- `Shell shelf`: checkpoint 6 continuity complete. The contextual card remains concise and live across supported tabs with read-only grounding, multi-select scope, full ResearchCard detail, provider warnings, and the shared streaming loader/reducer. `Open in Copilot` reopens the exact persisted session/context/evidence instead of copying turns.
- `Dedicated workspace`: approximately 82% toward the clarified end state. The typed chat/session/artifact, context/model-policy, exact shelf promotion, retention/routing observability, diagnostics, narrow Operator confirmation, closed-loop model-tool-model core, and public-company name-to-ticker preflight are verified. The main remaining work is cross-asset and multi-entity acquisition, generalized working state, app materialization, approval/resume, and the end-state acceptance gate.
- `Streaming and run lifecycle`: checkpoint 1 complete, with Checkpoint 3 restart replay complete. The supported OpenAI SDK consumes typed Responses events; Agent and custom-loop Operator runs use one server-owned Gamma event contract with monotonic ids, completed function arguments, tools, warnings, confirmations, refusal/incomplete/provider-error/usage states, cancellation, timeout, bounded replay, disconnect survival, exactly one persisted terminal, and faithful restart reconstruction of retained run/session state. UI deltas remain provisional memory state rather than durable truth.
- `Session persistence`: checkpoint 3 complete. Schema-v3 local persistence stores and replays sessions, turns, context snapshots, role/effort/scope, provider/model resolution, plans, events, confirmations, usage, traces, warnings, source registries, and artifact links. Rename, archive, restore, delete, legacy migration, unsupported-future-version handling, interrupted writes, and non-destructive corrupted-record recovery have focused coverage.
- `Artifacts, memos, and reports`: checkpoint 3 complete. The dedicated workspace exposes selected-session memos/reports with source-turn selection, concise/full templates, editable title/body, debounced autosave state, canonical evidence preview, duplication, delete confirmation, overwrite confirmation, stable selection, and provenance-preserving Markdown export.
- `Read-only tools and grounding`: checkpoint 5 complete. Copilot has versioned, budgeted context builders across every selectable scope plus bounded tools for Portfolio, Research, Strategy Lab, Risk, IV, Macro, Commodities, Prediction Markets, Crypto, Fundamentals, Sealanes, item-level news, and synthesis. The priority IV, commodity-curve/fundamentals, and equity-research drilldowns preserve provider-native identifiers, assumptions, warnings, freshness, and honest navigation support. Coverage is measured against the domain contracts that existed at checkpoint 5. The prediction-market tools were re-checked against this gate on 2026-07-27 and now expose windowed history with requested-versus-effective range and resolution, per-outcome series, bounded multi-contract comparison, and lead-time calibration, each carrying its provider-limit warnings and method note. A domain that gains new contracts should be re-checked against this gate rather than assumed still covered.
- `Research Operator core`: checkpoint 7 complete. Capable providers now use the Gamma-owned adaptive custom Responses loop by default, with the feature-flagged Agents SDK path implementing the same registry, strict-argument, observation, budget, stop, and final-synthesis contract. Deterministic execution remains a fallback/test primitive. Public-company names now resolve through a strict model proposal plus SEC validation, while remaining Operator gaps are cross-asset/multi-entity acquisition, active-context-independent working analyses, typed app materialization, generalized same-run approval/recovery, and later release/live evidence.
- `Diagnostics, routing, and release evidence`: checkpoint 6 foundations remain complete. Versioned model/storage policy, resolved routing/usage/latency/call/cancellation replay, explicit unavailable metrics, safe diagnostic ids, and Settings/run-inspector guidance are implemented. End-state release evidence follows completion of the Operator work, then accessibility/focus/reduced-motion, narrow-layout, first-run, and representative live validation.
- `Voice and optional external deep research`: excluded from Copilot V2 100%. They remain later opt-in extensions after the text workspace passes its release gate.

#### 1. Ask mode

Ask mode is the focused assistant interface.

It should support:

- streaming responses,
- active context display,
- selected domain grounding,
- follow-up turns,
- source and warning panels,
- clear reset behavior when grounding changes.

This mode should remain read-only and grounded in Gamma context.

#### 2. Synthesize mode

Synthesize mode should compare loaded contexts across tabs.

Examples:

- Macro inflation divergence plus Commodities energy curve,
- Prediction Markets geopolitical contract plus oil and Maritime chokepoint context,
- Fundamentals company valuation plus IV event risk,
- Research strategy returns plus Macro regime context,
- Crypto wallet flows plus token price and liquidity context.

The output should separate agreements, contradictions, missing data, possible hypotheses, and next research steps.

#### 3. Plan mode

Plan mode should convert ideas into research workflows.

It should produce:

- testable hypothesis,
- required data,
- proposed metrics,
- confounders,
- tabs to inspect,
- invalidation conditions,
- next steps.

This is especially useful when a market observation needs to become a structured research process.

#### 4. Memo mode

Memo mode should generate saved research outputs.

Potential memo types:

- short research note,
- cross-tab synthesis brief,
- company memo,
- macro event note,
- strategy review,
- commodity curve note,
- maritime disruption note.

Memos should carry source contexts, timestamp, warnings, assumptions, and inferred versus source-backed claims.

#### 5. Sessions mode

Sessions mode should manage continuity.

It can include:

- saved threads,
- saved memos,
- linked tabs,
- saved research cards,
- follow-up tasks,
- reopened context bundles.

This turns Copilot from a one-off drawer into a research memory layer.

#### 6. Voice mode

Voice should be a later V2 or V3-style extension.

Possible features:

- speech-to-text prompts,
- spoken summaries,
- hands-free navigation prompts,
- session dictation.

Voice should not be added before the text/session/memo workflows are reliable.

### Data requirements

Copilot V2 needs tab context payloads, tool schemas, source refs, warning records, session storage, memo storage, selected contexts, model/provider metadata, and response provenance.

### APIs / model layer

Potential infrastructure includes:

- OpenAI model/provider boundary,
- streaming response support,
- structured output schemas,
- read-only internal tools,
- local session persistence,
- optional later provider abstraction.

### Path from 82% to 100%

The earlier 97% was a legitimate verification mark for the narrower checkpoints 1-6 foundation, but it is not the completion percentage for the clarified Operator product. The historical approximately 72% baseline credited that delivered foundation while recognizing that adaptive app operation was a material part of the target. Checkpoint 7 closed the model-tool-model core and advanced the clarified end state to approximately 82%; Checkpoint 8 advanced it to approximately 92%, and verified Checkpoint 9 now places the current end-state estimate at approximately 94%. Percentage should advance only when a checkpoint's exit criteria are implemented and verified; it is a product-outcome gate, not a code-volume estimate.

| Checkpoint | Target | Required delivery | Exit criteria |
| --- | ---: | --- | --- |
| Historical clarified baseline | **~72% (2026-07-26)** | Preserve checkpoints 1-6: shared streaming/run/transcript/session/artifact contracts, context and evidence, action registry and narrow DCF approval, typed read-only tools, exact shelf continuity, model/storage policy, observability, and diagnostics. | Existing verification remains valid. At this dated baseline, documentation and evals identified that the default Operator was mostly deterministic, argument/entity handling was shallow, working state and same-run resume were narrow, and final synthesis was not consistently coupled to tool results. |
| 7. Closed-loop Operator core — **complete 2026-07-30** | **82%** | Implemented a bounded model-tool-model loop; strict model-produced tool arguments with deterministic validation; observation-driven next-step selection; explicit budgets/stopping states; final synthesis from actual outputs. | Retained traces preserve explicit `+75 bps`, `-12%`, and `7.5 year` scenario inputs, feed observations into the next turn, correct rejected arguments, block unapproved actions, enforce budgets, and require model final synthesis. Generic step-count summaries fail the eval gate. The registry remains authoritative in both custom Responses and Agents SDK variants. |
| 8. Entity acquisition and working-analysis state — **complete 2026-09-06** | **92%** | Entity-addressable research plus session-ephemeral portfolios, valuation outputs, risk scenarios, option sets, Strategy Lab/Script inputs and results, prediction comparisons, equity baskets, Macro/Crypto analyses and commodity evidence; typed owning-tab materialization and retained cross-tool reads. | Representative exact-input, restart, expiry/discard, partial/unavailable, non-durable materialization and cross-tool observation cases pass in automated acceptance. In-app visual verification was explicitly deferred; successful live-provider/release certification remains Checkpoint 10. |
| 9. Interruptions, recovery, and authority transitions — **verified 2026-10-04** | **94%** | Gamma-owned persisted interruptions and same-run approve/reject/restart continuation; retained observations/budgets/cursor; bounded read retry and permission-constrained remaining-plan revisions; shared shelf/tab lifecycle and explicit Operator selection. Existing DCF remains the mutation consumer. | Original run/turn/context identity and committed-effect idempotency pass. Stale context, cancellation before/after commit, exhausted retry, rejection and restart are typed/tested. Thirty recovery tests and affected desktop/narrow keyboard journeys pass; see the acceptance report. Live/provider release evidence remains Checkpoint 10. |
| 10. End-state acceptance and release gate | **100%** | Add trace-level deterministic and intentionally authorized live acceptance tests; finish first-run, accessibility, focus, reduced-motion, desktop/narrow responsive behavior, provider degradation guidance, docs, and validation commands. | Representative unloaded-entity DCF, specified portfolio/risk, options, cross-domain replanning, and approval-resume cases pass. Final answers are grounded in tool results; happy and non-success states are visible; no trading/order/account/wallet/rebalance/arbitrary-code capability or hidden sample fallback crosses the boundary. |

Historical checkpoints 1-6 and their dated 76/80/86/91/94/97% marks remain implementation history in [`docs/copilot_v2_tab_plan.md`](./docs/copilot_v2_tab_plan.md). They should not be used as the current overall percentage.

### Sequencing and dependency rules

1. Historical checkpoints 1 through 6 are complete. Their shared run-event, transcript/evidence, session/replay, artifact, permission, confirmed-mutation, context-budget, domain-routing, source-navigation, model-policy, and observability contracts are the required foundation for all later work.
2. ~~Resolve the focused post-Checkpoint 3 New Chat, composer-clear, and storage-warning regressions before beginning broad Checkpoint 4 UI work.~~ Completed 2026-07-25; the checkpoint percentage is unchanged because this was regression hardening, not new checkpoint scope.
3. Checkpoint 4 established the reusable mutation authority. New durable mutation families still require separate product value, typed diffs, rollback policy, persistence/replay coverage, and permission tests; none should be inferred from DCF support alone.
4. ~~Checkpoint 5 should add backend context/tool contracts before large UI additions; source ids, freshness, fingerprints, and navigation mappings are part of each tool's definition of done.~~ Completed 2026-07-25 with versioned context contracts and bounded registry-owned drilldowns.
5. Checkpoint 6 model routing must remain eval-backed. Do not advance completion by changing model strings alone.
6. Build the closed-loop harness before broadening the tool catalog. Entity-addressable inputs and working-analysis state should follow the representative LMT and hypothetical-portfolio workflows rather than speculative tool count.
7. Generalize approval interruption and recovery before adding new durable mutation families. Checkpoint 9 verifies the reusable same-run contract with DCF; future consumers must preserve its authority, persistence and idempotency invariants.
8. The final release gate follows the Operator outcome checkpoints. Passing unit tests without representative live-provider, trace, restart-resume, accessibility, and permission-boundary evidence is not 100%.
9. Before material Copilot architecture, harness, tool, approval, state, model-routing, or documentation work, refresh the current official OpenAI developer guidance and record the review and its architectural effect in the detailed Copilot plan.

Current model candidates and OpenAI-specific implementation details remain documented in [`docs/copilot_v2_tab_plan.md`](./docs/copilot_v2_tab_plan.md). The roadmap requirement is stable: routing must be capability-aware, versioned, observable, and supported by comparative eval evidence.

### Explicit non-goals for Copilot V2 100%

The following do not block 100%:

- voice input or spoken output,
- unrestricted web browsing,
- default long-running external deep research,
- unrestricted, host-integrated, or non-Script-Workspace code execution,
- trading, order routing, account mutation, portfolio rebalancing, wallet connection/signing, or wallet transactions,
- adding every conceivable domain tool after the representative cross-domain research workflows pass.

Optional external deep research may be added later only as an explicit background job with provider/data-retention disclosure, citations, cancellation, and hard spend/tool limits. Voice remains a later extension after the text workspace is complete.

### Deliverable

At 100%, Gamma should have one coherent Copilot research system across the shelf and dedicated workspace. Research Agent should interpret attached/current context without operating the app. Research Operator should resolve supported unloaded entities, create explicit ephemeral working analyses, run bounded app-native tools in a model-tool-model loop, preserve the user's parameters, react to observations, and synthesize the requested conclusion from actual outputs. Relevant work should materialize in owning Gamma surfaces; durable research-state changes should pause for a visible diff and resume the same run after approve/reject. Sessions must preserve context, working state, observations, trace, artifacts, approvals, provider/model/usage metadata, and warnings across recovery. Trading, order, account, wallet, portfolio-rebalancing, host-code, and unrestricted-code authority remain structurally absent; the separately tracked Script Workspace may expose only its isolated, no-authority research-computation contract.

---

## Workstream 8 - Commodities Tab

_Status: In progress (~68%, re-based on 2026-12-02 to the mean of the mode breakdown below; it read ~75%)_
_Dependency marker: First-pass sample/EIA/IBKR vertical slice is live; vendor-grade futures-chain history, continuous front-month mapping, real metals warehouse feeds, physical-flow data, and full cross-domain handoffs remain data-provider dependent._
_Parallelization note: The current tab can be hardened independently across UI, analytics, Copilot grounding, and sample/EIA coverage, but deeper curve history, provider-validated crack spreads, true seasonal inventory models, real warehouse stocks, and maritime links need stronger futures and physical-flow data._
_Recent progress: Commodities now exists as a first-pass research tab with `Overview`, `Energy`, `Metals`, `Curves & Spreads`, `Inventories & Fundamentals`, and `Events / Cross-Domain` modes; normalized commodity/futures/inventory/event models; `/commodities/*` API routes; a sample provider; optional EIA official energy inventories, storage, production, crude trade, refinery, and product-demand fundamentals with FRED spot/proxy history enrichment; optional IBKR/TWS read-only futures-curve construction from discovered `FUT` contracts; Gamma-owned curve/spread/inventory/overview analytics; expanded sample metals coverage for platinum, aluminum, and zinc; sample COMEX/LME warehouse-stock proxies; Energy crack-spread matrix, term-structure heatmap, inventory seasonality cloud, vessel/flow proxy modules, EIA fundamental stack chart, and fundamental tape with sparklines; Metals macro-driver correlation, precious-ratio gauges, warehouse-stock, and copper/aluminum substitution-spread modules; frontend matrix/chart/ranking/detail panels; mode shortcuts/navigation registration; provider capability metadata; read-only warnings; tests; and Commodities Copilot context._

#### Completion snapshot

- `Tab shell and mode navigation`: ~78% complete. Commodities is a top-level Research workspace tab with the intended six-mode structure, shared selected-instrument state, refresh behavior, mode shortcut registration, and Copilot shelf integration. Remaining work: durable deep links, richer state persistence, real cross-tab handoff actions, and saved commodity watchlists.
- `Domain models and API surface`: ~76% complete. Gamma now has normalized instruments, price histories, futures contracts, curve nodes, spreads, inventories/fundamentals, overview analytics, events, cross-domain links, coverage metadata, Pydantic schemas, and `/commodities/*` routes. Recent work added composite crack-spread and substitution-spread definitions without changing the read-only API boundary. Remaining work: durable spread/watchlist entities, a first-class historical curve-snapshot contract, explicit front-month/continuous-futures mapping, richer event-source models, and stronger provider-quality metadata. Since 2026-10-06 displayed curves can be retained as immutable local captures with exact calendar-spread history ([evidence](docs/audits/usability/commodity_curve_captures_2026-10-06.md)); that is prospective capture, not a provider-backed historical curve contract.
- `Provider layer`: ~68% complete. The tab has an offline sample provider, optional EIA official US energy inventory/storage/production/import/export/refinery/demand enrichment, optional FRED spot/proxy price histories, optional IBKR/TWS futures curves built from read-only contract discovery, market-data snapshots, front-contract history, and local daily curve observations, plus expanded sample platinum/aluminum/zinc and COMEX/LME warehouse-stock proxy rows. Remaining work: vendor-grade futures-chain history, exchange calendar handling, continuous/roll-adjusted histories, regional/PADD-level energy depth, real metals warehouse feeds, and provider quality scoring.
- `Overview mode`: ~73% complete. The workspace has market breadth, a commodity matrix with dated prior-close `% CHG` (the stale-cached-curve P0 was fixed and verified live), per-row daily price references, price-basis reconciliation, selected term-structure stack, momentum/roll scatter, ranked backwardation/contango/inventory/spread/mover panels, event highlights, and cross-domain notes. Fresh-to-cached drill retention was fixed and verified live (see the tab table). Remaining work: richer "what changed" windows, stored historical curve-stack comparisons, true inventory-surprise context, unit-normalized basis checks, alert/watchlist behavior, and cleaner click-through handoffs.
- `Energy mode`: ~82% complete. WTI, Brent, Henry Hub, gasoline, and heating oil have first-pass summaries, curves, adjacent calendar-spread heatmap, 1-1/2-1-1/3-2-1 crack-spread matrix, selected EIA inventory/storage/production/trade/refinery/demand fundamentals, indexed fundamental-stack charting, fundamental tape sparklines, inventory seasonality-cloud rendering, sample event context, vessel/flow handoff proxy, and optional IBKR roots. Remaining work: provider-validated crack-spread methodology, true seasonal surprise models, better Brent/global handling, regional/PADD-level energy detail, real tanker/floating-storage feeds, and optional LNG/electricity proxies.
- `Metals mode`: ~60% complete. Gold, silver, platinum, copper, aluminum, and zinc now have first-pass sample/FRED/IBKR-compatible coverage where configured, price histories, curves, gold/silver and gold/platinum ratios, copper/gold and copper/aluminum relative-value spreads, Macro USD/real-yield correlation rendering, and sample COMEX/LME warehouse-stock proxy rows. Remaining work: real exchange/warehouse inventory coverage, stronger China/global demand context, richer industrial-metals breadth, and provider-backed macro/warehouse data-quality labels.
- `Curves & Spreads mode`: ~68% complete. Current curve charts/tables, contango/backwardation labels, front/M1-M6 spreads, inter-commodity ratios, composite crack proxies, substitution spreads, z-scores, and percentiles exist where history is available. Remaining work: historical futures-curve stacks, provider-backed spread history, curve-change-by-date views, roll calendar handling, seasonality-aware spreads, and saved spread watchlists.
- `Inventories & Fundamentals mode`: ~64% complete. Sample inventory/fundamental series, selected official EIA weekly energy inventories/storage/production/trade/refinery/demand series, inventory cloud rendering, indexed fundamental-stack charting, compact fundamental tape sparklines, panel-level history sparklines, and sample COMEX/LME warehouse rows feed latest value, change, percentile, and interpretation panels. Remaining work: real surprise models, true 5-year seasonal ranges, real metals inventories, regional coverage, and tighter price-versus-inventory comparison modules.
- `Events / Cross-Domain mode`: ~40% complete. Sample EIA release events, Red Sea/Suez watch items, and heuristic Macro, Maritime, Prediction Markets, and Copilot links are live. Remaining work: real event calendar ingestion, actual `CrossTabHandoffEnvelope` flows, prediction-market retrieval, Sealanes route/chokepoint context, weather/geopolitical event sources, and saved commodity notes.
- `Copilot and test coverage`: ~71% complete. Commodities has a compact Copilot context helper, mock Copilot tool/card support, backend tests for sample/EIA/IBKR/API/Copilot behavior including broader EIA fundamentals, and frontend render coverage for the workspace shell, degraded provider notices, Energy deep-flow/fundamental modules, and Metals macro modules. Remaining work: richer drilldown tools, source-citation drill paths, live-provider smoke coverage, and broader interactive UI tests.

### Why this tab deserves to exist

Commodities can be more than a Macro sub-mode. A deep Commodities surface has its own data model, curves, spreads, inventories, seasonality, and supply-demand context.

It deserves a top-level tab if Gamma treats it as a commodity research desk rather than a quote board.

The tab should cover:

- energy,
- precious metals,
- industrial metals,
- selected agricultural markets later,
- futures curves,
- calendar spreads,
- inter-commodity spreads,
- inventories,
- macro and geopolitical links,
- maritime/trade-flow links.

### Goal of the tab

The Commodities tab should help the user understand commodity price behavior through curves, spreads, supply-demand indicators, and cross-domain context.

It should answer:

- What is the curve shape?
- Is the market in contango or backwardation?
- Which calendar spreads are moving?
- Are inventories confirming the price move?
- Which commodities are pricing inflation, scarcity, growth, or geopolitical risk?
- Are shipping disruptions relevant?
- How does this connect to Macro and Prediction Markets?

### Product structure

Suggested modes:

- `Overview`
- `Energy`
- `Metals`
- `Curves & Spreads`
- `Inventories & Fundamentals`
- `Events / Cross-Domain`

Agriculture can be a later extension if provider coverage and product focus justify it.

#### 1. Overview mode

Overview should provide a commodity market snapshot.

It can include:

- energy price cards,
- metals price cards,
- curve-state summaries,
- largest movers,
- spread movers,
- inventory surprises,
- macro-linked signals,
- maritime-linked signals,
- event and release calendar highlights.

This mode should answer:

**Which commodity markets deserve attention right now?**

#### 2. Energy mode

Energy should likely be the first deep commodity vertical.

Initial markets can include:

- WTI crude,
- Brent crude if provider support exists,
- Henry Hub natural gas,
- gasoline,
- heating oil / diesel,
- selected electricity or LNG proxies later.

Core features:

- spot/front-month history,
- futures curve,
- curve change over time,
- calendar spreads,
- crack spreads where data allows,
- inventories,
- production,
- imports/exports,
- refinery utilization,
- seasonal context,
- EIA release/event overlays.

Energy should link naturally to Macro inflation mode, Maritime tanker/chokepoint context, geopolitical prediction markets, and Copilot synthesis.

#### 3. Metals mode

Metals should cover both macro-sensitive and industrial commodities.

Initial markets can include:

- gold,
- silver,
- copper,
- platinum/palladium if useful,
- iron ore or aluminum later if provider coverage is strong.

Core features:

- futures or proxy price history,
- curve shape where available,
- gold versus real yields,
- copper versus growth proxies,
- gold/silver ratio,
- copper/gold ratio,
- inventory/warehouse data where available,
- China/global growth links where data exists.

The mode should avoid pretending all metals have equal data quality. COMEX data and LME-style data may have different provider constraints.

#### 4. Curves & Spreads mode

This should be the analytical center of the tab.

It should support:

- futures-curve table,
- curve chart by contract month,
- curve change by date,
- contango/backwardation labeling,
- front spread,
- selected calendar spreads,
- roll yield proxy,
- inter-commodity spreads,
- spread z-scores or percentile where history exists,
- saved spread watchlist.

Examples include crude M1-M2, crude M1-M6, natural gas summer/winter spreads, gold/silver ratio, copper/gold ratio, gasoline/crude crack, and heating oil/crude crack.

This mode should answer:

**What is the market saying through term structure rather than headline price?**

#### 5. Inventories & Fundamentals mode

This mode should connect prices to physical/fundamental context.

Potential modules:

- EIA crude inventories,
- product inventories,
- natural gas storage,
- production,
- refinery runs,
- imports/exports,
- demand proxies,
- seasonal ranges,
- inventory surprise overlays,
- inventory versus spread comparison.

For metals, this mode can later include exchange warehouse stocks, production/consumption indicators, China/import proxies, and industrial activity overlays.

#### 6. Events / Cross-Domain mode

This mode should connect Commodities to the rest of Gamma.

Potential links:

- Macro inflation and growth themes,
- Maritime chokepoint disruptions,
- geopolitical prediction markets,
- policy events,
- weather or seasonal events where data exists,
- Copilot-generated commodity notes.

This mode should help answer:

**Is this commodity move isolated, or is it part of a broader macro/geopolitical flow?**

### Data requirements

Commodities needs commodity instrument metadata, futures contract metadata, futures price history, front-month mapping, curve snapshots, settlement history, spread definitions, inventory series, production/demand series, event calendars, cross-tab links to Macro, Maritime Intelligence, and Prediction Markets, plus provenance and freshness metadata.

### Data sources / APIs

Potential sources include:

- `IBKR / TWS` for entitled futures market data,
- `EIA` for energy inventory, production, storage, and demand data,
- `FRED` for selected commodity and macro-sensitive series,
- `Nasdaq Data Link` for selected public or premium commodity datasets,
- `Databento` for deeper futures history if needed,
- direct exchange/vendor sources later if the tab becomes data-intensive,
- future Maritime Intelligence adapters for shipping context.

### Progression notes

Current progression:

1. First-pass commodity instrument, futures-curve, inventory, event, spread, and overview schemas are live; next schema work should focus on historical curve snapshots, continuous/front-month mapping, saved spread/watchlist entities, and provider-quality metadata.
2. IBKR/TWS can provide a usable read-only first pass for discovered futures curves and front-contract history when TWS is connected and entitled; next work should validate pacing, entitlement behavior, root mappings, exchange calendars, and whether IBKR is enough for stored historical curve analytics.
3. Energy mode is the strongest vertical and should be hardened next with deeper EIA fundamentals, true 5-year seasonal ranges, provider-validated crack-spread framing, real flow data, and clearer global/Brent caveats.
4. Curves & Spreads should move from current-snapshot analytics toward stored historical curve stacks, curve-change views, spread watchlists, and provider-backed spread histories.
5. Metals mode has a stronger sample/proxy research surface after the macro-correlation, precious-ratio, warehouse-stock, and substitution-spread pass, but should remain careful until provider coverage for real futures, warehouse stocks, and macro overlays is stronger.
6. Cross-domain links to Macro, Prediction Markets, and Copilot are currently heuristic notes; they should become real handoff flows once the shared handoff layer has domain-specific target behavior.
7. Maritime Intelligence links should wait for stronger route/chokepoint and commodity-flow context from the Sealanes workstream.
8. Deeper paid futures data should be evaluated only if IBKR/TWS proves insufficient for historical curve storage, spread analytics, and reliable multi-contract coverage.

### Deliverable

At the end of Commodities V2, Gamma should have a full commodity research workspace with curves, spreads, inventories, energy/metals context, and cross-domain links into Macro, Maritime Intelligence, Prediction Markets, and Copilot.

---

## Workstream 9 - Maritime Intelligence Tab

_Status: Paused (~41%, re-based on 2026-12-02 to the mean of the mode breakdown below, excluding Risk Signals, which is out of scope by design; it read ~45%)_
_Pause note: Workstream 9 is paused at the current Sealanes prototype because the next meaningful step is data-dependent, not UI-dependent. Gamma now has the internal models, provider boundaries, sample/static context, AISstream viewport prototype, and map-overlay workspace needed to evaluate maritime research workflows, but richer chokepoint analytics, trade-flow interpretation, event replay, and fleet monitoring require better historical AIS, port-call/cargo context, or a stronger validated AIS provider._
_Dependency marker: Further progress is blocked by AIS/provider evaluation for live global coverage and by historical AIS/port-call data for replay, baselines, route-change detection, and commodity-flow inference._
_Parallelization note: Useful follow-on work should focus on provider evaluation, historical dataset ingestion, durable AIS caching, and data-quality measurement. Additional UI polish is lower leverage until Gamma has more complete vessel metadata, route history, and coverage confidence._
_Recent progress: The Research workspace now exposes the maritime surface as `Sealanes`, with normalized maritime domain models, sample provider coverage, provenance-rich payloads, AISstream backend websocket proxying that keeps the API key server-side, live viewport subscriptions at zoom 4+, contextual major sealanes, static major port references, heading-aware vessel chevrons where AIS fields support them, map-native overlay controls for chokepoints / trade flows / fleet / event replay, a right-side detail drawer pattern, event replay degradation when historical tracks are unavailable, and display settings for ports and vessel-type filtering._

#### Completion snapshot

- `Domain models and provider boundary`: ~64% complete. MMSI/IMO identity, AIS positions, vessel static records, ports, chokepoints, tracks, event windows, fleet watchlists, coverage metadata, and provenance fields now exist, with sample and AISstream provider paths separated. Remaining work: richer historical track storage, fuller vessel metadata enrichment, provider quality scoring, and durable cache/persistence beyond the current in-memory/live sample layer.
- `Live Map mode`: ~62% complete. A real Sealanes live map now exists with MapLibre, dark maritime styling, static major shipping lanes, major port reference points, zoom-gated AISstream live streaming, debounced viewport subscriptions, heading-aware chevrons, coverage status, map-native overlay controls, display settings, port visibility, and vessel-type filtering. Remaining work: stronger clustering, longer track tails, viewport health diagnostics, and better handling of sparse AISstream coverage.
- `AISstream prototype`: ~47% complete. The app can proxy AISstream over the backend, keep credentials out of the browser, subscribe by viewport, and ingest dynamic plus static AIS message types for heading and high-level AIS ship-type codes. Remaining work: provider quality evaluation, reconnection/backoff hardening, message-volume controls, static/dynamic message joining quality, durable buffering, and explicit limits around AIS type codes versus actual cargo class.
- `Chokepoints mode`: ~37% complete. Sample chokepoint definitions, map overlay boxes, hover context, click-through details, and first-pass density summaries exist, but the counts are still sample/partial and not operational congestion measurements. Historical baselines, dwell/transit time, and validated chokepoint polygons remain open.
- `Trade Flows mode`: ~25% complete. Gamma can show explicit sample flow proxies by vessel class and route context with cargo-inference caveats. Real cargo-flow interpretation remains blocked on stronger vessel metadata, route/port-call history, and commodity data links.
- `Fleet / Vessel Monitoring mode`: ~32% complete. Sample vessel registry and watchlist structures exist, vessel chevrons can open detail drawers, and vessel-type display filters are live, with no risk/sanctions labels. Live watchlists, owner/operator enrichment, and durable vessel histories remain open.
- `Event Replay mode`: ~22% complete. Sample event windows and track snippets exist to exercise the workflow where sample tracks are present, and the UI now degrades explicitly when live AISstream coverage has no historical tracks. Historical AIS replay is not implemented. NOAA/MarineCadastre or another historical dataset remains the likely next dependency.
- `Risk Signals mode`: 0% complete by design. Suspicious-behavior, sanctions, dark-activity, and shadow-fleet labels remain intentionally out of scope until the base data model, historical context, and methodology are validated.

### Why this tab deserves to exist

The initial idea was an AIS map. The stronger product framing is **Maritime Intelligence**.

The tab should not simply plot vessels. It should help interpret shipping flows, chokepoints, disruptions, route changes, and commodity-linked trade movement.

This is a distinct research domain because it has vessel entities, AIS positions, routes, ports, chokepoints, fleet classifications, event replay, commodity-flow links, and potential risk/shadow-fleet analytics.

### Goal of the tab

Maritime Intelligence should help the user understand what shipping behavior implies for markets and geopolitics.

It should answer:

- Where are vessels clustering?
- Are chokepoints congested or disrupted?
- Are routes changing?
- Which commodity flows are affected?
- Are tankers, LNG carriers, bulkers, or container ships behaving differently?
- Is there a market or geopolitical event connected to this movement?
- Which signals should be handed to Commodities, Macro, or Copilot?

### Product structure

Suggested modes:

- `Live Map`
- `Chokepoints`
- `Trade Flows`
- `Fleet / Vessel Monitoring`
- `Event Replay`
- `Risk Signals` later

#### 1. Live Map mode

Live Map should be the orientation surface.

It should show:

- vessel positions where provider coverage allows,
- vessel type filters,
- route or track snippets,
- selected vessel detail,
- map clustering,
- port/chokepoint labels,
- freshness and provider status,
- warnings for incomplete coverage.

The map should not imply full global truth if the provider only supplies partial coverage.

#### 2. Chokepoints mode

This mode should focus on strategic maritime bottlenecks.

Potential chokepoints:

- Strait of Hormuz,
- Suez Canal,
- Bab el-Mandeb,
- Turkish Straits,
- Panama Canal,
- Strait of Malacca,
- Danish Straits,
- Cape of Good Hope rerouting context.

Metrics can include vessel count by type, congestion proxy, transit changes, dwell time where data permits, route deviation, recent versus historical comparison, and linked commodity relevance.

This mode should answer:

**Is a maritime bottleneck showing stress that matters for markets?**

#### 3. Trade Flows mode

Trade Flows should connect vessel movement to market interpretation.

Initial flow categories:

- crude tankers,
- product tankers,
- LNG carriers,
- dry bulk,
- container ships later.

Potential modules:

- flow by route,
- flow by region,
- flow by vessel class,
- port call summaries,
- inferred route changes,
- commodity-linked movement,
- export/import proxies where reliable.

This mode should be built carefully. AIS does not automatically identify cargo. Cargo inference should be labeled as inferred and confidence-scored where used.

#### 4. Fleet / Vessel Monitoring mode

This mode should allow research on vessel groups.

It can support selected vessels, fleet watchlists, vessel metadata, flag, owner/operator where available, vessel class, last known position, recent route history, and suspicious behavior flags where data supports them.

The mode should be useful before shadow-fleet ML exists, but designed so that later ML probabilities can slot in cleanly.

#### 5. Event Replay mode

Event Replay should allow historical study.

Potential workflows:

- replay vessel traffic around a chokepoint disruption,
- compare route patterns before and after an event,
- study port congestion during a supply shock,
- inspect maritime reaction to geopolitical events,
- save event windows for Copilot memos.

This mode can start from historical datasets before live global AIS is solved.

#### 6. Risk Signals mode

This should be a later extension.

Potential risk signals:

- AIS gaps,
- unusual loitering,
- flag changes,
- route anomalies,
- sanctioned vessel proximity,
- dark activity proxies,
- shadow-fleet probability from an external ML project.

This should not be rushed. Risk labeling has higher false-positive and reputational risk, so the tab should carry confidence and methodology caveats.

### Data requirements

Maritime Intelligence needs AIS position records, vessel static metadata, vessel type/class, MMSI/IMO identifiers, port and terminal metadata, chokepoint polygons, route definitions, historical track points, event windows, fleet/watchlist definitions, optional sanctions/risk metadata, optional ML probability outputs later, and provider/freshness coverage metadata.

### Data sources / APIs

Potential sources include:

- `AISstream` for prototype live AIS streaming,
- `NOAA / MarineCadastre` for US historical AIS data,
- `Global Fishing Watch` for non-commercial vessel/event-style analysis where terms fit,
- `AISHub` if membership/participation requirements are practical,
- paid providers such as `MarineTraffic`, `Spire`, or `VesselFinder` if reliable global coverage becomes necessary,
- user-owned shadow-fleet ML outputs in a later roadmap.

### Progression notes

Suggested progression:

1. Define vessel, position, route, port, and chokepoint schemas.
2. Build a mock/historical map using a limited dataset.
3. Prototype AISstream or another low-cost live feed.
4. Add Chokepoints mode using normalized regions.
5. Add Event Replay using historical AIS.
6. Add basic commodity-flow links to Commodities.
7. Evaluate paid AIS providers only after the product shape proves useful.
8. Add shadow-fleet/risk analytics later, likely V3, once the base maritime data model is stable.

### Deliverable

At the end of Maritime Intelligence V2, Gamma should provide a credible maritime research surface that can inspect vessel movement, chokepoints, route changes, event windows, and commodity-flow links with clear source and coverage caveats.

---

## Workstream 10 - Prediction Markets V2

_Status: In progress (~95%)_
_Dependency marker: Parallelizable_
_Parallelization note: The remaining gaps are provider- and Sealanes-shaped rather than self-contained. Deepening related-market matching for commodity and maritime events is better done alongside Commodities Events / Cross-Domain and a resumed Workstream 9._
_Current implementation snapshot: Prediction Markets is a four-mode workspace with Polymarket and Kalshi adapters, screener with full filter exposure, windowed probability history with derived statistics, per-outcome history, multi-contract comparison analytics, event-level books with completeness reporting, read-only order-book depth, outward cross-domain handoffs, backend-persisted watchlists and named comparison sets, lead-time calibration, wallet summary, related-market matching, venue status, canonicalization, freshness labels, research ranking, and Copilot history/outcome/comparison/calibration tools._

_This workstream was previously scoped as opportunistic hardening. That framing is retired: the second pass showed the tab has enough of its own analytical surface to justify direct work, and it surfaced one correctness problem that should not wait for another tab to request it._

_Second pass completed 2026-07-26 - history depth, multi-contract comparison, and mode navigation:_

- _`Windowed history`: `GET /prediction-markets/markets/{id}/history` accepts `range` (`1d|1w|1m|3m|6m|1y|max`), `resolution` (1-1440 minutes), and `outcome_id`. The response carries requested-versus-effective range and resolution, window and coverage bounds, a windowing label, and derived stats (change, high/low, range width, percentile within range, largest move and its timestamp, daily probability volatility, share of the window above 50%, and observation gaps)._
- _`Provider limits are encoded, not assumed`: a live probe on 2026-07-26 established that the Polymarket CLOB rejects explicit `startTs`/`endTs` spans beyond roughly 14 days and only accepts named lookbacks up to `1m`. Longer windows now request the shortest covering named interval and clip locally, reporting `provider_full`. The same probe showed the CLOB caps bars per full-history response, so a fine fidelity reaches back far less far than a coarse one; an automatic `max` request is therefore widened to daily bars, which took one verified contract from 30 days of history to 384. An explicit user resolution is always honored. Kalshi clamps to its supported 1/60/1440-minute candlesticks, guards the 5000-period request cap, and reports both adjustments._
- _`Per-outcome history`: `GET /prediction-markets/markets/{id}/outcome-history` returns one series per outcome that exposes a provider token, so multi-outcome books are chartable instead of YES-only._
- _`Multi-contract comparison`: `POST /prediction-markets/compare` aligns up to six contracts onto a shared last-observation-carried-forward grid and returns per-leg stats, pairwise spread level/mean/min/max/volatility/percentile, correlation of probability changes rather than levels, a bounded spread series, and a basket summary. The probability sum is presented as descriptive context and explicitly not asserted to be a book overround._
- _`Mode navigation`: `prediction_markets` is now a registered mode-bearing tab (`Screener`, `Contract`, `Compare`, `Calibration`) with `Shift+N` mode switching, `/prediction/<mode>` command navigation, persisted mode state, and inbound handoffs landing on `Contract`._
- _`Frontend`: the screener exposes the previously backend-only volume, liquidity, probability-band, days-to-resolution, and repricing filters; contract mode has range and resolution controls, an outcome ladder with overlay charting, and `[`/`]` stepping through screener results; watchlists and comparison baskets persist locally._
- _`Verification`: 39 prediction-market backend tests inside a 488-test suite, 338 frontend tests, typecheck, production build, desktop check, and a live browser pass against Polymarket and Kalshi covering all four modes, range switching, comparison analytics, and watchlist persistence across reload, with no console errors._

_Third pass completed 2026-07-27 - the six remaining items, all verified against live Polymarket and Kalshi:_

- _`Calibration rebuilt on lead time`: the adapter path used to bucket each resolved market by its settlement-converged last trade, which asked "when the venue said 97%, did it happen?" using a price that only said 97% because it already had. `PredictionMarketService.build_venue_calibration` now reads each resolved contract's own history at fixed lead times (`6h|24h|72h|168h`, default T-1d and T-7d) through a bounded window ending at that contract's resolution, and buckets on that value. The lead time is part of the bucket's identity. A curve is withheld unless it clears 20 contracts, two buckets of at least 5, and a 6-hour settlement span; per-bucket counts are shown regardless so the shortfall is visible. The response states method, validation status, lead times, sample period, venue, research-category composition, and Brier score. The settlement print survives only as a convergence diagnostic, and the last-trade path is retained solely as a labeled non-predictive fallback for when no lead-time observation exists._
- _`Calibration measures what it claims, live`: a Kalshi run on 2026-07-27 (120 sampled contracts, 1181 considered) produced a drawn T-7d curve over 29 observations, 100% research-category, spanning 55 hours - the 0-10% bucket priced 1.2% and realized 0%, the 90-100% bucket priced 97.7% and realized 100%, Brier 0.031. The same run's convergence diagnostic shows why the old measurement flattered the venue: settlement prints sat a mean 1.8 probability points from the realized outcome, 94% of them within five points. A Polymarket run made the point more directly still - one sampled contract was quoted 19.5% seven days out, printed 99.9% at settlement, and resolved YES._
- _`Copilot reaches the current contracts`: `get_prediction_market_history_summary` now takes `range`, `resolution_minutes`, and `outcome_id` and returns the full windowed contract including the windowing label and provider-limit warnings; `get_prediction_market_outcome_series`, `compare_prediction_markets`, and `get_prediction_market_calibration` were added as bounded read-only registry actions. Out-of-range arguments are clamped rather than passed through. The comparison method note travels with any spread or correlation output, and calibration output carries `method`, `is_validated`, and per-curve `is_plottable` so a thin or fallback result cannot be described as a validated calibration._
- _`Event-level books`: `GET /prediction-markets/markets/{id}/event-book` resolves a venue's sibling contracts, sums them, and reports completeness as `complete`, `truncated`, `partial_pricing`, or `unavailable`. The sum is only presented as an overround when the book is complete, every leg is priced, and the venue's own grouping indicates mutually exclusive candidates - exclusivity is read from structure (one distinct group-item label per leg under one event), never inferred from prices. Siblings whose resolution wording or timing diverges from the book are flagged. A live 2028 US presidential-winner book returned 128 complete legs summing to 93.7%, a -6.3% overround. The ad hoc six-leg comparison basket keeps its deliberately hedged descriptive sum._
- _`Saved research on the server`: `PredictionResearchStore` persists watchlists and named comparison sets as versioned JSON under the data directory, following the SITREP follow-up store layout, with caps of 60 entries and 24 sets and a record written by a newer schema skipped and reported rather than reinterpreted. The browser's `gamma.predictionMarkets.watchlist.v1` and `gamma.predictionMarkets.compareBasket.v1` records are imported once, with the migration flag written only after the server confirms the import. The working basket is stored as a reserved named set so it survives a browser change too._
- _`Outward cross-domain handoffs`: `prediction_market_taxonomy.build_cross_domain_handoffs` maps a contract's own text against Gamma's registered commodity instruments, Sealanes chokepoints, and macro region/theme vocabularies, and emits a `CrossTabHandoffEnvelope` only when the target resolves. Each envelope carries the entity, the target mode, and the contract's event window as the lens; a match found only in resolution text rather than the headline is flagged. Sealanes gained a `focusChokepointId` path so an inbound handoff opens the named waterway instead of dropping the entity._
- _`Depth behind every spread`: `GET /prediction-markets/markets/{id}/depth` returns read-only resting size - Polymarket CLOB levels directly, Kalshi's Yes ask side derived from its No bid book as one minus price - with notional within five probability points of the touch, book imbalance, and the slippage a $1,000 clip would pay. A book that cannot absorb the reference clip returns null and says so, because a spread that looks tradable on a two-level book is not. The contract spread KPI now reads as a width plus what backs it. This is market data only; no order path was added._
- _`Provider behavior corrected along the way`: two live findings on 2026-07-27. Polymarket's `/markets?closed=true` defaults to oldest-first, returning 2020-era contracts that predate the CLOB and have no history at all, and it caps a page at 100 rows whatever limit is requested - closed discovery now orders by settlement time and pages. Settled outcome prices are also not always exact integers; older settlements report `0.9999989...` for the winning side, so the outcome resolver reads near-integer values tolerantly, but only for markets the venue already marks closed._
- _`Verification`: 64 prediction-market backend tests inside a 534-test suite, 372 frontend tests, typecheck, production build, desktop check, and a live browser pass on port 5174 against a verification backend on 8010 covering all four modes - server-side watchlist toggles, working-basket and named-set persistence, the 128-leg event book, the depth ladder, the Send To panel, and both a withheld and a drawn calibration curve - with no console errors._

### Remaining work

#### 1. Polymarket calibration has no research-category sample to measure

The measurement is correct and the venue reports honestly, but the number a research user wants is currently only obtainable from Kalshi. Polymarket settles high-frequency sports contracts continuously, so the most recent several hundred settlements contain no research-category markets, and the market list pages 100 rows at a time. Gamma withholds the curve and states the composition and settlement span rather than presenting a sports-book snapshot as venue calibration.

- reach research-category settlements without paging thousands of rows, which likely means a tag- or category-filtered closed-market query rather than deeper pagination,
- consider caching lead-time observations across runs so a sample can accumulate over days instead of being rebuilt from one snapshot,
- revisit whether a venue-level calibration label is the right frame at all, or whether the honest unit is per-category.

#### 2. Related-market matching for commodity and maritime events

The outward handoff taxonomy now resolves commodity instruments and chokepoints from contract text, but `_describe_related_market` was not taught the same vocabulary. A crude-oil contract and a Strait of Hormuz contract are related in a way lexical overlap will not find.

#### 3. Sealanes receives focus, not a full analytical handoff

The maritime envelope carries a chokepoint id, and Sealanes now has registered Live Map, Chokepoints, Trade Flows, Fleet / Vessel, and Event Replay modes. The inbound path can open the named chokepoint in the current map/detail surface, but it does not yet materialize mode-specific historical traffic, congestion, flow, or event-replay analysis. The limitation is analytical state and provider depth, not missing navigation metadata; it unblocks when Workstream 9 resumes with stronger historical AIS and port/cargo context.

### Progression notes

The correctness work is done; what remains is data reach rather than product surface. Item 1 is the one that matters for trust, and it is a provider-access problem rather than a modeling one. Items 2 and 3 should be sequenced against Commodities Events / Cross-Domain and a resumed Workstream 9 respectively.

### Deliverable

Prediction Markets should become a workspace whose analytics can be trusted without caveat: a calibration curve measured at a stated lead time, Copilot able to reason over the same history and comparison contracts the UI uses, event books that sum honestly, saved research that survives a browser, and depth context behind every spread reading.

All of that is now built and live-verified. The remaining distance to "without caveat" is that one venue cannot currently supply a research-category calibration sample, which Gamma reports rather than papers over. A number that is missing and says so is the acceptable end state here; a number that is wrong is not.

---

## Workstream 11 - Beta Readiness

_Status: In progress (~52%) since 2026-11-28. It was paused at ~45% on 2026-10-20 and resumed for the trusted-tester beta minimum._

_Checkpoint 2026-10-20, by area: Installer ~70% (reproducible NSIS build, per-user install, reinstall and uninstall verified on a clean CI runner; open: code signing, upgrade from an older version, auto-update). First-run setup ~65% (open: in-app key entry, Copilot provider choice, automatic backend restart on a demo/live switch, link to diagnostics). Tutorial 0%. Mock/demo data ~35% (explicit and labeled, but samples not expanded; demo still needs the network for public providers and Copilot needs a key). Diagnostics and error states ~55% (open: a one-click diagnostic export for testers). Feedback loop ~5%. Steps 7-8 (friend/family testing, hardening) not started._
_Checkpoint 2026-12-02, by area: Installer ~70% (unchanged; code signing, upgrade from an older version and auto-update are open). First-run setup ~80% (in-app key entry and in-app restart shipped; a Copilot provider choice and keychain-backed key storage are open). Tutorial ~25% (a five-workflow Getting started guide; the workflow tutorial is open). Mock/demo data ~35% (unchanged; no offline demo). Diagnostics and error states ~75% (Report a problem builds a sanitized local report, and the backend stops cleanly when Gamma closes). Feedback loop ~25% (testers copy or save the report and send it themselves; no structured collection). The mean is ~52%. Steps 7-8 (friend/family testing and the hardening pass) have not started._

_Minimum for a first trusted-tester beta (everything else can follow tester feedback): (1) an in-app "Report a problem" action that attaches a privacy-safe diagnostic (version, mode, provider health, recent errors; never keys, positions or SEC identity); (2) a short getting-started guide with three or four workflows instead of the full tutorial; (3) a digestible key setup, either clear instructions for the `.env` in `%APPDATA%/com.gamma.shell/runtime` or in-app entry plus restart; (4) a plain privacy note saying what Gamma stores locally (SEC identity, optional keys) and that uninstalling keeps it. Accounts with an external identity provider were considered and parked; revisit only for beta gating, Copilot without per-tester keys, or tester-linked feedback._
_2026-11-28 beta minimum built (all four items, decided by the owner: report = copy and save, never sent by Gamma; keys entered in the app; guide and privacy note inside the app): (1) `Settings` > `Help` > `Report a problem` shows a local, sanitized diagnostic report (version, platform, modes, IBKR status without the account, Copilot status, key presence, provider health with sanitized errors, active tab, last error, tester note) that the tester copies or saves to `logs/reports` and sends themselves; (2) `Getting started` (Settings and landing page) has five workflows; (3) the Setup `Data sources` step has masked key fields that write the `.env` read at startup and show `Restart to apply`; (4) a `Privacy` tab states what stays local, what leaves the computer and that uninstalling keeps the app-data folder. API: `POST /system/setup/keys`, `POST /system/diagnostic-report/preview`, `POST /system/diagnostic-report`. Evidence: backend suite, frontend unit tests, `frontend/e2e/beta-help.spec.ts` (5 browser tests) and a browser pass against an isolated demo backend at desktop width and 375 px. Still open from this workstream: code signing, upgrade from an older version, in-app restart after a demo/live switch or a key change, keychain-backed key storage instead of the plain-text `.env`, structured feedback collection, native screen-reader pass, and friend/family testing itself._
_2026-11-28 in-app restart (branch `claude/in-app-restart-dc6670`, commit 2f8c4e1, fast-forwarded into `main` on 2026-11-28 and pushed to origin on 2026-11-30): Setup offers `Restart now` after `Save key` (and whenever a saved key still shows `Restart to apply`) and on the `Setup saved` screen after a demo/live switch or while saved keys are not loaded yet; `Finish setup` no longer closes straight away in that case. In the desktop app the Tauri command `restart_backend` closes the backend's stdin; the backend (`GAMMA_SHUTDOWN_ON_STDIN_CLOSE=1`, set by the shell) then leaves through uvicorn's normal shutdown, waiting at most 5 s for open requests and running `runtime.shutdown()`. The shell waits up to 20 s (then ends it by force), waits for the port to be free, starts it again with the same launch settings, port and session token, and waits for `/health`; the page then checks `/system/status` and reloads. If the backend does not come back, an overlay shows the shell's diagnostics (exit status, failure report or stderr tail), the `logs` folder and `Try again`; the detail is also written to `logs/shell-restart-failure.txt`. A plain browser shows no button and says the backend must be restarted by hand. Side effect: if the shell process dies, the backend sees end-of-file on stdin and shuts down cleanly instead of staying orphaned. Evidence: the backend suite, 10 `cargo test` shell tests with real child processes (clean stop, forced stop, restart on the same port with the same token, failure with log paths), 784 frontend unit tests, `tsc`, `vite build`, `desktop:check`, Playwright `backend-restart.spec.ts` (3 tests, shell stubbed) with `beta-help.spec.ts`, a browser pass of the manual path against an isolated demo backend, and a real `tauri dev` run driven through WebView2 with app data and `.env` in a scratch folder: `Save key` → `Restart now` stopped the backend in 0.16 s, the new process served the same port and token and the key was loaded after the reload (8.2 s in total); a deliberately broken `.env` line produced the failure overlay with the traceback, and `Try again` recovered once the line was removed; killing the shell process stopped the backend cleanly. Not verified: the packaged PyInstaller backend and the installed app, which use the same code path. Still open from this workstream: code signing, upgrade from an older version, keychain-backed key storage, structured feedback collection, native screen-reader pass and friend/family testing. ~~Closing Gamma still ends the backend by force; it could use the same clean-stop channel.~~ Closed on 2026-12-02. Closing the app now sends the same clean stop: the shell closes the backend's stdin, waits up to 8 s, forces the process only after that, and writes the result to `logs/shell-last-exit.txt`. Before, it killed the process, which in development hit only the venv launcher and could orphan the real interpreter holding the port. Checked in two real `tauri dev` runs with scratch app data. With the repository backend, the window closed in 1.2 s and the record read `graceful after 1103 ms`; uvicorn logged application shutdown, and the launcher and the interpreter both exited. With a March bundle under `target/debug/resources` that predates the stdin channel, the record read `forced after 8051 ms` and nothing stayed running. A debug build prefers that stale bundle whenever it exists._
_Dependency marker: Parallelizable, but final release polish depends on product stability_
_Parallelization note: Installer and tutorial planning can begin early; final beta packaging should wait until core workflows are stable._
_Recent progress: Gamma has mock/demo defaults, system health/status routes, `/diagnostics` and `/diagnostics/run`, `/system/provider-usage`, provider capability metadata, provider usage summaries and activation-aware health labels in Settings, read-only boundary metadata, market-data mode and base-currency controls, account-subscribe diagnostics helpers, local persistence stores for portfolio history/research/fundamentals/Copilot, and clearer provider warnings across several V2 tabs. A recurring live-IBKR usability audit loop (June-September 2026 runs under `docs/audits/usability/`) is now feeding structured findings into hardening passes, and several beta-facing empty/error states and honest cached-vs-fresh labels came out of it. Gamma is still not packaged as an installer and does not yet have a guided tutorial._

_2026-10-19 first-run setup and intentional demo mode (not committed at the time of writing; ~25% → ~35%): a first-run setup dialog opens automatically until it is completed or skipped, and can be reopened from the landing page and Settings. It chooses demo or live data, base currency and market-data mode, shows the TWS connection steps and status, renders a per-tab source map (sample, public, IBKR, mixed, model or unavailable) for both modes so the choice is made before the restart, lists optional provider keys and the Copilot provider without ever returning key values, and saves the user's own SEC EDGAR identity. Choices persist in a versioned `data/setup/setup.json` (corrupt files are quarantined, newer schemas are never overwritten) and apply at startup with the precedence environment / `.env` > saved setup > defaults; values fixed by the environment are shown as locked. Base currency and market-data mode now also persist when changed in Settings, which closes the restart-reverts-currency gap. The topbar and landing page say `Demo` instead of `Mock`. API: `GET/POST /system/setup`. Evidence: 15 backend setup tests and the full backend suite (985 passed, 3 opt-in live skips), 503 frontend tests, typecheck, production build, and a browser pass against an isolated no-`.env` backend covering the live-path steps, a saved demo run, validation, persistence across reload, Settings re-entry, keyboard containment and 375-pixel layout. Open: switching demo/live still needs a manual app restart (no in-app backend restart yet); API keys are still configured only through environment variables (no secure key entry); demo sample depth was not expanded beyond the existing sample providers; the hard-coded development SEC identity fallback was removed the same day (without an identity Gamma makes no sec.gov request; Fundamentals answers HTTP 428 with a `Set SEC identity` action, and Copilot company lookup, Script Fundamentals exports and the SEC press-release feed report the missing identity; 991 backend and 507 frontend tests pass); no native screen-reader pass was run._

### Why this workstream matters

Gamma cannot be tested by friends and family until setup, onboarding, diagnostics, and error states are understandable without developer intervention.

This workstream turns Gamma from a personal research app into something that can be installed, explored, and tested by external users.

### Goal of the workstream

Prepare Gamma for a controlled beta with non-developer users.

It should answer:

- Can someone install the app?
- Can someone run it in mock/demo mode?
- Can someone understand which providers are optional or required?
- Can someone recover from missing IBKR/TWS, API keys, or provider entitlements?
- Can someone learn the main workflows without reading the code?
- Can beta feedback be collected in a structured way?

### Functionality

#### 1. Installer

The installer should provide:

- packaged desktop app,
- backend runtime packaging,
- clear environment/config expectations,
- mock/demo mode support,
- user-facing setup path,
- upgrade/uninstall expectations.

The installer should not require the user to understand the repo layout.

_Status 2026-10-20: a local NSIS installer (`Gamma_0.1.0_x64-setup.exe`, ~78 MB) now builds and its release shell is smoke-tested in installed mode. The validation found that the packaged path had never worked: Tauri keeps the `resources/` prefix, so the shell never found the bundled backend; PyInstaller 6 puts `sample_data` under `_internal`, so the shell aborted before starting it; and release builds silently fell back to the repository backend through a compiled-in developer path. All three are fixed. The release shell now only uses the bundled backend (the repository fallback needs a debug build or `GAMMA_REPO_ROOT`), and startup failures are also written to `logs/shell-startup-failure.txt`. The backend package dropped the unused Qt client (PySide6, matplotlib, plotly) and is 222 MB. An installed app reads its optional `.env` from `%APPDATA%/com.gamma.shell/runtime`. Commands and smoke tests (`backend:package`, `backend:smoke`, `tauri:build`, `desktop:smoke:bundle`) are in the README. Open: the installer was not installed or uninstalled on a clean account, so upgrade and uninstall behavior is unverified; it is unsigned, so SmartScreen warns on other machines; the EdgarTools path was not exercised in the packaged build, because that needs a real SEC identity and network access._

#### 2. First-run setup

First-run setup should guide the user through:

- mock/demo mode,
- IBKR/TWS connection status,
- optional provider keys,
- base currency,
- SEC identity/config where relevant,
- Copilot provider configuration if used,
- diagnostics page.

The app should be usable in a limited mode even without every provider configured.

_Status 2026-10-19: first pass shipped (see Recent progress). Remaining: in-app restart after a demo/live switch, secure API-key entry (for example OS keychain-backed) instead of environment-only configuration, Copilot provider selection in the dialog, and a link to diagnostics._

_2026-11-28: in-app key entry shipped with the beta minimum (plain-text `.env`, not keychain-backed), and `Restart now` now restarts the backend from Setup in the desktop app (see the Workstream 11 notes above). The other items in this list were not re-checked._

#### 3. Tutorial

The tutorial should introduce:

- Portfolio workspace,
- Research workspace,
- navigation and keybindings,
- Research scopes,
- Macro modes,
- Prediction Markets workflow,
- Crypto workflow,
- Fundamentals workflow,
- IV workflow,
- Copilot usage,
- provenance/warnings.

The tutorial should be workflow-based, not feature-list based.

Example tutorials:

- analyze a single stock,
- build a synthetic research scope,
- inspect macro divergences,
- compare a prediction market to macro context,
- inspect a crypto token and its liquidity,
- build a basic DCF scenario,
- ask Copilot for a structured research plan.

#### 4. Mock/demo data

Mock mode should become more intentional.

It should include:

- realistic portfolio sample,
- research sample,
- macro sample,
- prediction-market sample,
- crypto sample,
- fundamentals sample,
- IV sample,
- later commodities/maritime samples.

The goal is for a tester to understand the app before connecting real providers.

_Status 2026-10-19: demo mode is now an explicit, persisted choice with `Demo` labeling and a per-tab source map. The sample datasets themselves were not expanded: research history is synthetic, and Macro, Prediction Markets, Crypto and Fundamentals rely on free public providers rather than offline samples, so a fully offline demo is not available yet._

#### 5. Diagnostics and error states

Beta users need understandable diagnostics.

Gamma should surface:

- backend status,
- frontend/API connection,
- IBKR/TWS status,
- provider key status,
- entitlement warnings,
- cache status,
- stale data warnings,
- mock/live mode labels,
- recent error logs where safe.

Provider failures should produce actionable messages, not silent blank panels.

#### 6. Feedback loop

Beta testing should produce structured feedback.

Potential feedback categories:

- install friction,
- provider setup friction,
- confusing UI states,
- unclear warnings,
- slow workflows,
- broken data paths,
- missing tutorial context,
- high-value feature requests.

### Progression notes

Suggested progression:

1. Keep README run commands accurate.
2. Define first-run setup requirements.
3. Improve mock/demo data coverage.
4. Build or document installer path.
5. Add tutorial flows.
6. Add diagnostics and error-state polish.
7. Run controlled friend/family testing.
8. Feed findings into a beta hardening pass.

### Deliverable

At the end of Beta Readiness, Gamma should be installable and testable by trusted external users with clear setup, tutorial, mock mode, diagnostics, and feedback loops.

---

## Workstream 12 - Ideas

_Status: In progress. I1 (2026-11-14) and I2 (2026-11-15) merged into main on 2026-11-21 after review. Spec approved on 2026-11-14: [`docs/idea_workspace_spec.md`](./docs/idea_workspace_spec.md). I3 is split into I3a-I3d; I3a (hypothetical forward tracking with segments, the canonical daily series and the per-asset-class cost model), I3b (close with a required review, reopen, Review mode), I3c (test and risk snapshots of the legs) and I3d (the TWS intraday layer: IBKR marks for the legs, labelled live, delayed or frozen, with explicit gaps and no effect on the daily series) were merged into main on 2026-11-22; a live check on real data and TWS is recorded in the spec, with a weekday re-check of the intraday layer still pending. I4 was split on 2026-11-23 into I4a and I4c; I4a (signals from Script runs and CSV imports, E5 walk-forward validation snapshots, an append-only trial ledger shown beside every performance figure, per-leg costs, schema v6 and signal-driven tracking with rebalancing costs) was merged into main on 2026-11-23. I4b (a read-only Python client in `clients/python/` with one write path, signal import) and I4c ("Attach to idea" from Strategy Lab and Risk results, and a Script run picker) were merged into main on 2026-11-23. I5 (Copilot: an Ideas context, read-only `review_idea` and `explain_criterion_state`, and `draft_idea_from_context`, a draft the user accepts under the confirmation flow) was merged into main on 2026-11-23. On 2026-11-24, on branch `claude/ideas-closeout` (its first commit, 2311430, merged into main on 2026-11-26 together with the Script runtime completion, merge commit b46041f; the three later close-out commits were merged into main on 2026-11-28): the weekday I3d re-check passed with four defects fixed (marks that repeated the previous pass, close rules triggered by an in-progress bar, short disconnections without a gap, a strip that stopped after a disconnection); the I5 live acceptance met drafting, validation and the proposal card, while the review path answered from context without calling the read-only tools, which the owner accepted on 2026-11-25, and, since 2026-11-25, the Research Operator reaches the selected idea and drafted legs are named by their ticker (GUA-20261124-9); I6 ran both persona audits: retail accepted after one P0 fix (Polymarket headline probability), quant not accepted because Script runs on the configured runtime never complete. That P0 (GUA-20261124-10) was resolved by pinning `gpt-5.6-luna` for Script and merged into main on 2026-11-26 (b46041f). On 2026-12-02, on branch `claude/ideas-quant-rescore-157783` (merged into main the same day, merge commit 790fa36), the quant audit was re-scored in the UI with TWS and met I6's bar: the Script run, sweep, walk-forward and signal attach, attach from Strategy Lab and Risk, the Python client and activation all passed. The branch also fixes the Script run picker (GUA-20261124-11), and two new P2 findings are open (GUA-20261202-20, -21). See the spec's live check, I5 live acceptance and I6 sections._
_Dependency marker: Foundation for cross-tab workflow; builds on the handoff envelope, provenance records, Saved Research, Strategy Lab, Risk and the Copilot context contract_
_Parallelization note: I1 (the object, evidence pins, journal and the Ideas tab) can start now; criteria, tracking and the quant layer follow in order; the Copilot checkpoint needs the Copilot plan and a dated OpenAI guidance review first._

### Why this workstream matters

Gamma's tabs are broad, but a thesis still lives in fragments: Sitrep follow-ups, saved research items, prediction watchlists, Copilot memos, Strategy Lab runs and Risk replays. The 2026-11-05 live audit scored cross-tab workflow and speed to insight lowest (6/10) while data breadth and tooling scored 7. An Idea is the one object that joins them: a written thesis, evidence pinned from any tab with its provenance frozen, criteria stated in advance (what would prove it wrong), tests and risk snapshots, an honest hypothetical forward record, a journal and a closing review.

### Goal of the workstream

- One **Ideas** tab in Research (Board, Idea, Review), with "Pin to idea" from every panel and "Promote to idea" from Sitrep follow-ups.
- Criteria evaluated read-only over a registry of observables; missing data is `unavailable`, never `holding`. In-app notifications and a Sitrep "Your ideas" section; evaluation runs only while Gamma runs.
- Forward tracking that never backfills: a canonical daily series for statistics, plus an intraday layer while TWS is connected, with per-asset-class costs shown.
- A quant layer (Script or imported signals, out-of-sample validation, trial count) and, after it, a read-only Python client in `clients/python/`.
- The reference retail user has any broker and no TWS; IBKR-backed observables are enhancements.

The product boundary is unchanged: no orders, staging, broker alerts or automated deployment; Copilot may draft an idea only with the user's confirmation.

### Deliverable

Checkpoints I1-I6 in the spec, ending with two persona audits (retail without TWS, and quant) with no P0/P1 finding and at least 8/10 on cross-tab workflow and speed to insight.

---

## Data Provider Strategy

This roadmap should use multiple provider classes rather than search for one universal provider.

### Broker/listed-market provider

`IBKR / TWS` should remain first-class for:

- Portfolio,
- IV,
- high-fidelity listed-market context when explicitly requested or needed as fallback,
- options,
- futures where subscriptions make sense,
- global equities and ETFs where entitled.

The adapter should remain read-only.

IBKR/TWS capacity should be treated as scarce. The working budget model is: `critical_live` for IV/active portfolio/selected commodity curves, `broker_state` for account/positions/FX, `public_refresh` for SITREP and Research Overview through yfinance/AKShare-like providers, `official_slow` for FRED/Treasury/EIA/SEC/DB.nomics, and `manual_heavy` for broad IBKR history loads, full curve refreshes, or deep options scans.

### Official and public data providers

Official/free providers should remain the preferred backbone for macro, energy, economic, and filing-backed data.

Important providers:

- `FRED`,
- `ALFRED` where revision history matters,
- `BLS`,
- `BEA`,
- `EIA`,
- `US Treasury`,
- `ECB`,
- `Eurostat`,
- `SEC EDGAR / data.sec.gov`.

These providers are especially useful because they are stable, source-transparent, and provenance-friendly.

### Free-first provider backlog

Gamma should push as far as possible with free or public data before depending on paid vendor contracts. Paid providers remain valid later if a research surface proves valuable and public data cannot support the needed depth, but V2 provider expansion should first prefer sources that are official, public, no-key, or free-key.

The following backlog came from reviewing FinceptTerminal's provider surface and filtering out sources Gamma already uses directly or sources that are mostly redundant with current adapters.

| Provider | What it is for | Implementation notes / user requirements | Likely Gamma repo areas |
| --- | --- | --- | --- |
| `CFTC` | Commitment of Traders positioning for commodities, rates, FX, equity-index futures, and crowding/context overlays. | Usually no API key. Start with weekly COT reports, normalize report type, contract, commercial/non-commercial buckets, publication date, and futures root mapping. Treat as positioning context, not a signal. | `src/services/commodities_adapters.py`, `src/application/commodities_service.py`, `src/models/commodities.py`, `frontend/src/views/CommoditiesView.svelte`, later `src/application/macro_service.py` for rates/FX positioning context. |
| `OpenFIGI` | Instrument identity mapping across ticker, FIGI, ISIN, CUSIP, SEDOL, exchange, and asset class. Useful platform foundation before adding more global market data. | No key is required for low-volume use; optional free API key improves rate limits. Add a small adapter with request batching, cache mappings aggressively, and keep mapping confidence/warnings. | `src/application/instrument_identity.py`, `src/models/instruments.py`, `src/application/provider_capability_registry.py`, Research/Fundamentals handoffs. |
| `IMF` | Global macro, WEO/IFS/BOP-style country comparisons, external balances, inflation, GDP, rates, reserves, and macro regime context. | Implemented 2026-12-14 for Country Compare: six WEO indicators through the public DataMapper API, with the WEO edition as vintage (`src/services/country_macro_adapters.py`). IFS/BOP and reserves remain open. Usually no key. Main work is schema normalization: country codes, dataset codes, frequency, units, vintages where exposed, and uneven update cadence. Prefer curated series sets before a general browser. | `src/services/macro_adapters.py`, `src/application/macro_service.py`, `src/models/macro.py`, `frontend/src/views/MacroView.svelte`, Copilot macro context. |
| `OECD` | Cross-country leading indicators, labor, productivity, confidence, inflation, and country comparison data. | Implemented 2026-12-14 for Country Compare: CPI, harmonised unemployment and quarterly real GDP growth through SDMX (`src/services/country_macro_adapters.py`). Leading indicators remain open. Usually no key. Normalize SDMX-style dimensions and cache by dataset/query. Start with a curated CLI/composite indicator set rather than full dataset discovery. | `src/services/macro_adapters.py`, `src/application/macro_service.py`, Macro Cross-Asset and Events / Regimes modes. |
| `BIS` | Credit, banking, debt, cross-border finance, liquidity and leverage regime context. | Central bank policy rates (WS_CBPOL) implemented 2026-12-14 for Country Compare (`src/services/country_macro_adapters.py`). Credit and liquidity datasets remain open. Usually no key. Requires careful unit/frequency metadata and country/instrument dimensions. Best as a Macro credit/liquidity layer, not a broad UI first. | `src/services/macro_adapters.py`, `src/application/macro_service.py`, Macro Cross-Asset, Copilot context. |
| `UN Comtrade` | Trade flows by commodity, reporting country, partner country, and period. Useful for commodity demand, sealanes, supply-chain, and geopolitical research. | Free registration/API key may be needed for practical limits. Normalize HS/SITC commodity codes, country codes, flow direction, quantity/value units, and revision timestamps. Start with selected commodities and route-relevant country pairs. | `src/services/commodities_adapters.py`, `src/application/commodities_service.py`, `src/application/maritime_service.py`, `src/models/handoff.py`, `frontend/src/views/CommoditiesView.svelte`, `frontend/src/views/MaritimeView.svelte`. |
| `WTO` | Trade policy, tariffs, goods/services trade statistics, and policy-friction context. | Public access varies by endpoint; may need API registration for some datasets. Useful after UN Comtrade schemas exist so WTO can be a policy/tariff overlay. | Macro Events / Regimes, Commodities Events, Maritime chokepoint/event context, Copilot synthesis. |
| `ILOSTAT` | International labor-market data beyond the US/EU first pass. | Usually no key. Normalize country, sex/age/sector dimensions and avoid overloading the first UI with too many cuts. | Macro growth/labor comparisons, Copilot country context. |
| `ONS` | UK official macro/statistics for a UK country lens. | Usually no key. Implement only if Gamma adds country-specific lenses beyond US/EU/Global; preserve dataset IDs and release/frequency metadata. | Macro country comparison, Rates & Policy, Events / Regimes. |
| `StatCan` | Canadian macro/statistics for a Canada country lens. | Usually no key. Same pattern as ONS: curated series first, provider-native IDs preserved, country lens later. | Macro country comparison, Rates & Policy, Events / Regimes. |
| `BCB` | Brazil central bank rates, FX, inflation, credit, and macro series. | Usually no key. Useful if LATAM macro becomes relevant; normalize series IDs, currency/rate units, and local calendar conventions. | Macro country comparison, FX/rates context. |
| `ADB` | Asia development and macro data, especially useful for regional context around China/Asia supply chains. | Usually no key. Treat as lower priority unless Asia macro or sealanes work needs regional context. | Macro country/regional comparison, Maritime/Commodities regional context. |
| `AkShare` | China/Asia equities, macro, rates, funds, and calendars. Useful for China-specific research where Western APIs have gaps. | Usually no API key, but it adds a Python dependency and relies on upstream web/API shapes that can change. Keep behind an optional adapter with strong error handling and provenance warnings. | New `src/services/akshare_adapters.py` or Macro/Research adapters, Macro country lens, Research market overview, possibly Commodities if China demand indicators are useful. |
| `Yahoo Finance / yfinance` | Free public live-ish historical prices across equities, ETFs, indices, FX, and crypto for low-impact overview surfaces and fallback coverage. | No key, but unofficial and subject to breakage/rate limits. It is now the default first provider for Research Overview and SITREP listed boards, cached around 5 minutes, and must not be treated as institutional quote truth. | `src/services/research_market_data.py`, `src/services/data_providers.py`, Research Overview/SITREP provider policy, mock/demo workflows. |
| `RSS news feeds` | Lightweight macro, company, commodity, and geopolitical news/event context for research surfaces and Copilot grounding. | Usually no key. Normalize feed source, URL, publication time, detected tickers/entities, tags, and summary snippets. Avoid pretending RSS is comprehensive or real-time institutional news. | New news adapter/service, Macro Events / Regimes, Fundamentals, Commodities Events, Copilot context, possibly `frontend/src/components/CopilotResearchCard.svelte`. |

Implementation rule:
- Each provider should start as a backend adapter plus normalized model/test coverage before any large UI build.
- Every response should carry `source_provider`, provider-native identifiers, `retrieved_at`, source timestamp where available, and a transformation note.
- Public/no-key providers should still be represented in `/system/provider-capabilities` so setup, diagnostics, and Copilot can distinguish active, optional free-key, planned, and unavailable sources.
- Paid alternatives should remain documented as later escalation paths only after a free-first implementation proves the workflow is worth deeper coverage.

### Research market-data providers

Research should support a provider-neutral market-data layer.

Potential providers:

- `IBKR / TWS`,
- `Polygon`,
- `Twelve Data`,
- `Financial Modeling Prep`,
- `EODHD`,
- other validated sources later.

The choice should depend on coverage, cost, quality, historical depth, and terms.

### Commodities providers

Commodities may use:

- `IBKR / TWS` for entitled live futures data,
- `EIA` for energy fundamentals,
- `FRED` for selected commodity/macroeconomic series,
- `Nasdaq Data Link` for public or paid commodity datasets,
- `Databento` or exchange/vendor data if full futures-curve history becomes necessary.

### Maritime providers

Maritime Intelligence may use:

- `AISstream` for prototype live AIS,
- `NOAA / MarineCadastre` for historical US AIS,
- `Global Fishing Watch` for non-commercial vessel/event-style research where terms fit,
- `AISHub` if participation is practical,
- paid AIS vendors if the tab needs reliable global coverage.

### Crypto providers

Crypto should continue to build from:

- `CoinGecko`,
- `GeckoTerminal`,
- `Alchemy`,
- `Dune`,
- optional chain/explorer/derivatives providers later.

### AI provider

Copilot should continue to use a provider boundary.

The model provider should be swappable in architecture, but the product behavior should remain:

- read-only,
- context-grounded,
- provenance-aware,
- structured where possible.

---

## Suggested V2 Implementation Gravity

This is not a strict sequence, but it describes the most sensible order of pressure.

### Early foundation

Highest-leverage early work:

- provider capability registry,
- IBKR read-only market-data boundary,
- mode-level keybindings,
- cross-tab handoff payloads,
- Copilot context-builder contract,
- README/docs alignment.

### First existing-tab hardening pass

Likely early wins:

- SITREP locked home and cross-domain triage hardening,
- Research multi-mode shell,
- Research saved scopes,
- Macro EU/global/event refinements,
- Fundamentals raw-versus-normalized inspection,
- Copilot run-lifecycle/session persistence hardening,
- IV source transparency, history, and handoff hardening.

### First new-domain prototypes

Commodities and Sealanes have both crossed the first-prototype line. New-domain work should now focus less on creating shells and more on validating provider quality, persistence, and handoffs:

- Commodities IBKR futures-chain and EIA/FRED provider hardening,
- Commodities historical curve/spread storage and provider-quality measurement,
- Sealanes AISstream provider evaluation,
- Sealanes historical track/cache feasibility,
- Sealanes vessel/route/chokepoint quality scoring.

### Deep V2 buildout

After data shapes are proven:

- Strategy Lab saved/reuse hardening,
- Market Overview provider breadth,
- Commodities historical curves/provider hardening and Metals/Events deepening,
- IV history, source/Greeks inspection, and Realized vs IV hardening,
- Crypto Wallets & Flows,
- Copilot same-run approvals/recovery and end-state release validation,
- Sealanes Chokepoints and Event Replay.

### Beta readiness

As soon as the app has stable representative workflows:

- installer,
- first-run setup,
- tutorial,
- mock/demo data,
- diagnostics,
- friend/family beta loop.

---

## Summary Of Workstreams

### Workstream 1 - Cross-Cutting Platform Foundation

Build provider, provenance, cache, mode-navigation, cross-tab handoff, diagnostics, persistence, and Copilot-context infrastructure.

### Workstream 1A - SITREP

Keep the Research workspace home as a dense cross-asset situation report with news/events, live media, equities, FX, yields, commodities, provider caveats, and drilldowns into deeper tabs.

### Workstream 2 - Research V2

Deepen the shipped Equity Research and Strategy Lab tabs across provider breadth, saved/reusable objects, comparisons, regime analysis, and cross-tab handoffs.

On October 6, the manual Strategy Lab → Risk saved-experiment milestone closed: direct composition now reports results or actionable errors; versioned saves retain exact signed inputs, resolved leg/benchmark histories, alignment and provenance; reopening restores the editable book; Risk uses retained benchmark data; and Saved Runs compares revised assumptions over a shared observation window. Browser acceptance composed QQQ minus SPY from 289 IBKR observations, restarted the backend, then reopened, ran Risk and compared revised weights with TWS disconnected. This does not close the broader research-depth or Risk workstreams. See [saved experiment acceptance](docs/audits/usability/strategy_lab_experiments_2026-10-06.md).

### Workstream 2A - Research Script Workspace

Complete for this pass. Maintain the Strategy Lab `Script` mode where Copilot Operator can draft transparent Python, the user controls the canonical source, and an ephemeral isolated runtime executes only against copied read-only data with typed outputs and no Gamma, host, credential, broker, wallet, network, or execution authority.

### Workstream 3 - Macro V2

Deepen the six-mode Macro workspace with better EU/global coverage, Trade Partners and Country Compare data, event interpretation, source citations, and cross-domain links.

### Workstream 4 - IV V2

Harden the live Options workspace into a complete-for-now volatility lab with selectable surface models, skew/term, Greeks/source quality, realized-versus-implied, Implied Distribution, and strategy-payoff work.

### Workstream 5 - Crypto V2

Deepen the live Crypto workspace with wallet/on-chain analytics, richer pool monitoring, better narrative/basket comparisons, and later derivatives overlays.

### Workstream 6 - Fundamentals V2

Complete for the current pass. Preserve raw-versus-normalized inspection, peer/DCF/reverse-valuation workflows, and handoffs; treat broader non-US and consensus-estimate coverage as optional future depth.

### Workstream 7 - Copilot V2

Finish the coherent shelf plus dedicated no-mode-bar Copilot system through a context-bounded Research Agent and a closed-loop Research Operator. Checkpoints 8 and 9 are verified: exact-input acquisition, temporary working state, owning-tab snapshots, retained reads and same-run approvals/recovery cover the representative research contract. Next is Checkpoint 10's end-state live/provider and broader release gate. Voice and optional external deep research remain later extensions.

On September 6, Copilot Checkpoint 8H added exact Research basket working analyses. Explicit weights, benchmark and lookback run through ResearchService without a loaded scope. The retained result opens in Equity Research / Scope with bounded charts, full-history statistics, provenance and expiry; it does not update the live draft or saved research. Missing constituents prevent partial-basket materialization. See [8H acceptance](docs/audits/copilot_checkpoint8h_2026-09-06.md).

### Workstream 8 - Commodities

Deepen the live first-pass commodity research tab into a fuller workspace with better historical curves, spreads, inventories, metals coverage, events, and cross-domain handoffs.

On October 6, manual historical-curve retention and exact calendar-spread tracking shipped in Curves & Spreads. Immutable captures preserve contract IDs, timestamps, units and quote quality; comparisons align exact identities; saved spreads retain the original pair and expose missing, expired or incompatible observations as gaps. Earlier compatible captures also feed Overview term structure. Live WTI browser acceptance captured six IBKR contracts, restarted the backend and replayed the saved curves and spread with TWS disconnected. These are manually captured observations, not backfilled settlement or continuous-contract history. See [commodity curve acceptance](docs/audits/usability/commodity_curve_captures_2026-10-06.md).

### Workstream 9 - Maritime Intelligence

Harden the paused Sealanes prototype around AIS, vessels, chokepoints, routes, event replay, trade-flow interpretation, and later shadow-fleet/risk analytics.

### Workstream 10 - Prediction Markets V2

Close the calibration correctness gap, give Copilot the tab's current contracts, and add the event-book, saved-research, cross-domain-handoff, and depth surfaces. Done as of 2026-07-27; what is left is provider data reach rather than product surface.

### Workstream 11 - Beta Readiness

Prepare Gamma for external testing by turning the existing mock/demo, diagnostics, provider metadata, and warning foundations into installer, tutorial, first-run setup, and feedback-loop workflows.

### Workstream 12 - Ideas

In progress: I1 and I2 merged into main on 2026-11-21; I3a (forward tracking), I3b (close and review), I3c (test and risk snapshots) and I3d (TWS intraday layer) merged on 2026-11-22; I4a (quant signals, validation, trial count, signal-driven tracking) merged on 2026-11-23; I4b (Python client) and I4c (attach from results) merged on 2026-11-23; I5 (Copilot) merged on 2026-11-23; on 2026-11-24 (branch `claude/ideas-closeout`) the I3d weekday re-check passed with four fixes, the I5 live acceptance passed (context-grounded reviews accepted by the owner, the Research Operator routed to the selected idea and drafted legs named by their ticker, on 2026-11-25; merged into main on 2026-11-28), and I6 accepted the retail audit and not the quant audit (Script runtime P0, resolved and merged into main on 2026-11-26 with that day's commit); on 2026-12-02 the quant audit was re-scored in the UI with TWS and met I6's bar, with the Script run picker fixed (branch `claude/ideas-quant-rescore-157783`, merged into main as 790fa36). Join the tabs into one research workflow around an Idea: thesis, pinned evidence with frozen provenance, criteria stated in advance, tests and risk, honest hypothetical forward tracking, journal and review, for retail and quant users at different depths. Spec: [`docs/idea_workspace_spec.md`](./docs/idea_workspace_spec.md).

---

## End State Vision

If this roadmap is executed well, Gamma becomes a deeper read-only research platform where the user can:

- inspect portfolios and risk,
- start from a cross-asset situation report,
- build and compare research scopes,
- import strategy returns without requiring code,
- optionally inspect, edit, and run isolated research scripts over copied read-only data,
- study market overview maps,
- interpret macro regimes,
- compare prediction markets to traditional market context,
- inspect company fundamentals and reverse valuation,
- analyze crypto tokens, wallets, baskets, and liquidity,
- study volatility surfaces and implied distributions,
- analyze commodity curves, spreads, and inventories,
- monitor maritime flows and chokepoints,
- ask Copilot to synthesize grounded context across domains,
- ask Copilot Operator to acquire inputs and run authorized Gamma research workflows without manually preloading every tab,
- save research sessions and memos,
- turn a thesis into an Idea with evidence, criteria stated in advance, tests, risk and an honest forward record, and review it when it closes,
- onboard trusted testers through a real installer and tutorial.

The desired end state is not a generic terminal clone. It is a focused, transparent, read-only research environment where every major feature is backed by data models, provider boundaries, reusable analytics, provenance, and cross-domain reasoning.
