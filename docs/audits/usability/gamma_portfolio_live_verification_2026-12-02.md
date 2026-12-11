# Gamma Portfolio Live Verification and Risk Source Re-check — 2026-12-02

Date: 2026-12-02, 22:24–22:50 Europe/Madrid (CET, UTC+1), 16:24–16:50 New York: after the US close, with after-hours trading under way<br>
Audience: future AI agents and contributors improving Gamma<br>
Mode: the read-only live TWS smoke gate that [`gamma_portfolio_verification_2026-07-27.md`](./gamma_portfolio_verification_2026-07-27.md) left open, plus the live re-verification of the Risk research-book / live-account mix (GUA-20260708-4, reopened as GUA-20260903-7, closed 2026-09-03 with unit and browser tests) and the coverage ledger's Portfolio retest (multi-session history, restart persistence, historical attribution).<br>
Data: the user's IBKR account through TWS (127.0.0.1:7496), `Auto` market data. No order was placed, previewed, staged or routed, and no OpenAI or Copilot request was made.

Privacy: this note names no account identifier, balance, position, size or P&L figure. Reconciliations are described qualitatively. The only symbols named in the Risk section are the research book's own legs and Gamma's fixed reference universe.

## Setup

- `main` at 6c8061c. Backend `uvicorn src.api.main:app` on 127.0.0.1:8011 with the repo `.env` plus process overrides: `MOCK_DATA=false`, `IB_AUTO_CONNECT=false`, a dedicated `IB_CLIENT_ID`, an empty `OPENAI_API_KEY`, the Ideas scheduler off, and isolated `PORTFOLIO_HISTORY_DIR` and `CACHE_DIR` directories (the cache started cold). Connected with `POST /system/connection`. Vite on 127.0.0.1:5174, driven in the in-app browser at 1440×900.
- Multi-session history: the isolated history directory was seeded with a copy of the desktop app's own local trail (53 daily points from 2026-03-11 to 2026-10-06, all labelled USD). Neither the desktop trail nor the repository `data/` trail was written to.
- Independent reference: a second read-only API client with its own client ID (`reqAccountSummary`, `reqPositions`, `reqPnL`, `reqPnLSingle` and a snapshot of IDEALPRO EUR.USD). This reads TWS's own values without going through Gamma's code. TWS's account window was not read visually.
- The IBKR account's base currency is EUR; Gamma reports in USD.

## Outcome

The live gate passed after two same-evening fixes. Snapshot, local history, performance, provenance, refresh, disconnect and reconnect, and restart persistence work against live TWS. The check found that every EUR→USD conversion used the prior session's EUR.USD close instead of the current rate (GUA-20261202-12), and that the local-history headline presented an account-value change, including an external cash movement, as a return (GUA-20261202-14). Both were fixed and re-verified live.

The Risk re-verification passed. Switching between the live account and a Strategy Lab research book never put holdings under the wrong header in any of the six Risk modes, and every computed result followed the computed source. The same check found that the live account's dependency network paired every instrument with a duplicate of itself (GUA-20261202-13, fixed and re-verified live).

Four P3 findings were left open (GUA-20261202-15 to -18). All four were fixed on 2026-12-11 on branch `claude/ideas-portfolio-followups` and merged into main on 2026-12-11 (merge commit 7475fe9); -15 still needs its live retest during the regular session.

## Portfolio: What Was Checked Against TWS

| Check | Result |
| --- | --- |
| Net liquidation | The account-currency (EUR) value in Gamma's account summary matches TWS to the cent. |
| Positions | 3 of 3 equity positions reconcile on quantity and average cost to the cent. Two match TWS's market value and unrealized P&L to the cent. The third differed by less than 0.1% per share because it was trading after hours and the two reads were seconds apart. |
| Cash | Gamma's two per-currency cash balances, converted at TWS's ledger rate, add up to TWS's total cash value to the cent. Gamma's USD cash total is their sum at the FX rate Gamma uses. |
| FX conversion | Before the fix: Gamma converted at 1.0858, the `close` tick (the prior session's close), while the IDEALPRO midpoint was 1.083715 and TWS's ledger rate about 1.0838. USD net liquidation read about 0.19% above the account value converted at TWS's ledger rate. After the fix: Gamma converts at 1.083715 (ledger 1.08374) and USD net liquidation is within 0.002% of that conversion. |
| Day P&L | Gamma labels its figure `Historical Eod` and warns that it is estimated from the latest two daily bars. TWS's own daily P&L (`reqPnL`) marks the after-hours trade, so after hours the two differ by the after-hours move of one holding. The label is honest; see Observations. |
| Benchmarks | SPY and QQQ load from IBKR history (281 aligned daily points to 2026-12-02, 3 of 3 positions covered). An unknown symbol falls back to `Cash 0%` with a warning and a `partial` state. |
| Provenance | Snapshot `ibkr`, history `local_history_store` ("not a broker backfill"), performance `gamma` from `constituent_history`. The account identifier is hidden in the Portfolio UI. |

## Portfolio: History, Refresh and Degraded States

- **Multi-session history.** The copied trail loads as `ready` with 53 points and no malformed or duplicate rows. The first live snapshot appended today's point (54). Every later snapshot that evening, from the UI, the API and after two backend restarts, replaced that day's point rather than adding a row, and the Value view spans the whole trail from March to today.
- **Restart persistence.** After the backend process was stopped and started on the same data directory, the history read was `ready` with 54 points, identical point for point to the read before the stop. The restarted backend stayed disconnected until asked (no auto-connect).
- **Disconnect mid-view.** With the view open, the backend was disconnected and Refresh pressed. The last successful snapshot stayed visible with its time, the warnings read "TWS is disconnected" and "Snapshot refresh failed", Last failure updated, and no history point was written. After reconnecting, one Refresh cleared both warnings and loaded a new snapshot.
- **Cold start disconnected.** Before the first connection the view showed the history section (53 points) next to the unavailable snapshot, with distinct messages. Two wording problems are in GUA-20261202-17.

## Risk: Live Account Versus Research Book

A read-only Strategy Lab book (60% GLD, 40% TLT, QQQ benchmark, 252 trading days; neither leg is held in the account) was composed and sent with Open In Risk. Each step was checked in the header, the Source selector, Contribution Detail, Top Risk Contributors, Largest Movers, Concentration Flags and the provenance block, and the last two steps in all six modes:

| Step | Header and selector | Rows |
| --- | --- | --- |
| Account Compute Core (baseline) | Live account portfolio; selector on the account | Account rows only, 100% modeled coverage |
| Open In Risk | Strategy Lab book; selector moved to the book | Book legs only; Largest Movers and Concentration Flags empty; benchmark QQQ |
| Selector moved to the account, no compute | Still the book, with "Showing … Compute to analyze Live account portfolio." | No account rows |
| Compute Core | Live account portfolio | Account rows only; no book leg |
| Load Strategy Book | Strategy Lab book; selector on the book | Book legs only |
| All six modes with the book | Book header in Overview, Exposures, Drawdowns, Correlation, Scenarios and Optimization | No account symbol anywhere |
| All six modes with the account | Account header in all six | No book leg in any row (see GUA-20261202-13 for GLD and TLT as reference nodes) |
| Back to the Portfolio workspace | Account header and selector | Account rows only |

The account compute after the book inherits the benchmark left in the control (QQQ). That is visible in the control and in "Benchmark used", so it is not a mix.

## Findings

1. **P2 — GUA-20261202-12: every EUR→USD conversion used the prior session's close.**
   - IDEALPRO publishes no `last` for FX, and `MarketDataService._best_price` ranks `close` above the bid/ask midpoint, so `fetch_fx_rate` always returned the `close` tick: the prior session's EUR.USD close. Gamma's USD net liquidation, its EUR cash in USD and any other converted amount were off by the day's EUR.USD move (about 0.19% this evening), with no label saying so.
   - Acceptance: spot conversion uses the current midpoint; a prior close is never presented as a spot rate.
   - Status: Fixed on 2026-12-02. `fetch_fx_rate` passes its own price picker, `_best_fx_price`, which uses the live or delayed bid/ask midpoint and never `close`. Without a spread it returns no price, and `FXService` keeps its existing fallback. Unit tests cover the midpoint, inversion, the close-only case and a delayed spread. Re-verified live: 1.083715 against TWS's ledger 1.08374. Not changed: `FXService`'s own fallback still uses `ticker.marketPrice()`, which falls back to `close` when there is no spread (for example a weekend), and portfolio stock quotes keep their `last > close > mid` order, although a weekend `close` is not the latest session's close (the trap that `src/services/ibkr_marks.py` already avoids).

2. **P2 — GUA-20261202-13: Risk's dependency network paired every instrument with its own duplicate.**
   - The market-data cache stores an OHLCV twin (`ohlcv_<key>`) next to each close series. `_discover_cached_equity_histories` read the twin as a separate symbol (`OHLCV_GLD` next to `GLD`; a holding as `OHLCV_<conId>`, which the numeric-id filter did not catch). For the live account, every cluster in Correlation was one instrument and its twin (density and average correlation 100%), and each holding's strongest "neighbor" was itself. The same twins entered the efficient frontier's cached reference cloud. Present since the OHLCV cache (2026-05-25), so not specific to this account. GLD and TLT also appear as context nodes for the account; that is by design, because they belong to Gamma's fixed reference universe (SPY, QQQ, IWM, EFA, EEM, TLT, IEF, GLD, DBC, HYG), and they carry 0% held weight.
   - Acceptance: one node per instrument; a holding's neighbors are other instruments.
   - Status: Fixed on 2026-12-02. Discovery strips the `OHLCV_` key prefix, so a twin folds into its instrument (or is dropped as a numeric id) through the existing de-duplication. A regression test was added and confirmed to fail without the change. Re-verified live: no `OHLCV_` node, and each holding's neighbors are reference ETFs with partial correlations between about −0.12 and 0.20.

3. **P2 — GUA-20261202-14: the local-history headline presented a change in account value as a return.**
   - "Stored Return" is the latest local snapshot value divided by the first, and "History Max DD" is the peak-to-trough of the same values. The trail records no deposits, withdrawals or transfers. In this trail one mid-2026 interval shows the cash balance falling sharply between two snapshots, consistent with an external transfer rather than a market loss (not confirmed against a broker statement). It dominates both figures, and both showed as large red losses while the holdings were in profit. The known pre-2026-07-10 step, when EUR amounts were recorded as USD, is also still in the desktop trail and moves the same figures.
   - Acceptance: figures built from local snapshots say they are value changes that include flows, or they are flow-adjusted.
   - Status: Labels fixed on 2026-12-02: "Stored Value Change" with the caption "N local snapshots · not flow-adjusted", and "Stored Value Max DD", both with a tooltip saying deposits, withdrawals and transfers are not removed. A unit assertion covers the new wording. Open: flow-adjusted historical attribution needs a cash-flow source that the TWS API snapshot does not provide.

4. **P3 — GUA-20261202-15: live quotes in `Auto` mode are labelled "Unknown".** With 3 of 3 quotes from the live subscription and none delayed or cached, the snapshot freshness and the Market Data readiness row read "Unknown", and each position's Quote reads "Available" ("quote freshness was not classified"). `_apply_snapshot_metadata` only returns `live` when the mode itself is `live` or `frozen`. Acceptance: in `Auto`, quotes that did not fall back to delayed data are classified as live (or as the last trade after hours), and the headline does not read "Unknown" when every quote is usable. Retest during the regular session.
   - Status: Fixed on 2026-12-11, live retest open. In `Auto`, a snapshot whose quotes all arrived, with none delayed, cached or missing, is now `live`, and positions read "Live" ("From the real-time subscription; outside the regular session this is the last trade."). A real-time `close` tick is the previous session's close, not a mark: the IBKR client now warns "Last close used for X", the snapshot lists it in `close_quote_symbols`, the headline reads `stale` and the position reads "Last close". Contract tests cover live, delayed, last-close and missing quotes in `Auto`. Not yet checked against TWS in session.

5. **P3 — GUA-20261202-16: Retry snapshot leaves the history section one write behind.** The snapshot writes the day's history point, but the banner's Retry snapshot refreshes only the snapshot: Local History (53 points), the Value view (ending 2026-10-06) and the stored-value figures stayed on the pre-write trail until the top-bar Refresh. That Refresh loads history concurrently with the snapshot, so its history range also ended at the previous write. Acceptance: after a snapshot that writes a point, the history section reloads or states that it is behind.
   - Status: Fixed on 2026-12-11. The snapshot carries the history store's health after its write; when its point count or last timestamp differs from the history read in parallel, the store reads the history once more before computing performance. A store test covers the reload and the no-reload case. Not exercised against TWS (mock snapshots do not write the trail).

6. **P3 — GUA-20261202-17: degraded-state wording contradicts itself.** After a disconnect, the earlier "Portfolio snapshot refresh completed." status stayed on screen next to "Snapshot refresh failed", and the TWS Connection row read "Disconnected" over "Recent provider requests succeeded." On a cold start with no successful snapshot, the failure banner says "The last successful snapshot remains visible" and Gross Exposure reads "0 USD · Net 0 USD" instead of N/A. Acceptance: one current status message; no success text under a disconnected row; no "remains visible" or zero exposure when no snapshot has succeeded.
   - Status: Fixed on 2026-12-11. A success message is withdrawn when a later snapshot failure arrives; the TWS Connection row shows a failure reason or the connection status under "Disconnected", never a healthy-provider reason; a cold-start failure (the store's only snapshot is the failed response) reads "Portfolio snapshot unavailable" without "remains visible", and Gross Exposure reads N/A with "Snapshot required". View-model and view tests cover the cold start; the disconnect sequence was not replayed live.

7. **P3 — GUA-20261202-18: two weight bases on one screen, neither labelled.** The positions table divides each signed value by net exposure, while Allocation divides absolute values by gross exposure, so the same position shows slightly different weights in the two places and a negative cash balance shows as negative in one and positive in the other. Acceptance: one basis, or each panel names its basis.
   - Status: Fixed on 2026-12-11. Each panel names its basis: the table column is "Net Weight" and Book Diagnostics reads "Largest Net Weight" (signed value over net account value), and Allocation is marked "% of gross" (absolute value over gross exposure); each label has a tooltip with the formula. Checked in the browser in mock mode.

## Observations

- **Day P&L after hours.** The `Historical Eod` estimate compares the latest two daily bars, so after the close it reflects the regular session, while TWS's daily P&L marks the after-hours trade. The label and warning say so. Sourcing Day P&L from `reqPnL` (account currency, then converted) would match TWS; not filed as a defect.
- **Graphical LASSO** is unavailable because scikit-learn is not installed, and the dependency network says it used the shrinkage fallback.
- **Default Strategy Lab composer.** The default three-leg template includes an inline prediction-proxy leg, which had to be removed for a clean two-leg book (already known from earlier audits).

## Coverage Against The Gate

| Gate item | Result |
| --- | --- |
| Snapshot | Passed; reconciled with TWS's own values |
| Local history | Passed; multi-session trail, one point per day |
| Performance | Passed; IBKR benchmarks and constituent history, Cash 0% fallback |
| Provenance / freshness | Passed, except the `Auto` "Unknown" label (GUA-20261202-15) |
| FX handling (EUR account, USD app) | Passed after GUA-20261202-12 |
| Refresh and degraded states | Passed, with wording problems (GUA-20261202-16, -17) |
| Restart persistence | Passed |
| Historical attribution | Labels fixed (GUA-20261202-14); flow-adjusted attribution open |
| Risk account ↔ research book | Passed in all six modes; duplicate nodes fixed (GUA-20261202-13) |
| Not exercised | Risk's Research Scope Snapshot source, regular-session quote classification, Diagnostics actions, Clear Local History against live data, light theme and narrow widths |

## Validation

- Backend: `tests/test_market_data_service.py` (3 new tests) and `tests/test_risk_tab_logic.py` (1 new test, shown to fail without the fix) pass, as do the focused Portfolio, Risk, market-data, IBKR and intraday suites: 121 passed.
- Frontend: `PortfolioView.test.ts` (new assertions) and the view-model tests: 178 passed; `svelte-check` 0 errors (3 pre-existing warnings in Surface3D and IvView).
- Live after the fixes: backend restarted with the changes, FX and dependency network re-checked against TWS, new labels read in the browser.
- The full backend suite, Playwright and the production build were not run in this pass.

## Product-Boundary Confirmation

No order, order preview, execution, rebalance, account modification or arbitrary-code authority was used or added. The reference reads used a separate read-only API client. The backend was disconnected from TWS and stopped at the end, and the isolated runtime directories were removed.
