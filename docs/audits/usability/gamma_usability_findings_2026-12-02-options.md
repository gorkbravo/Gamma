# Gamma Usability Findings — 2026-12-02 (Options, live session)

Date: 2026-12-02, 21:40–22:00 Europe/Madrid (CET, UTC+1), the last twenty minutes of the US regular session<br>
Audience: future AI agents and contributors improving Gamma<br>
Mode: focused live smoke test of one surface (Options). It answers the roadmap blocker "live-provider smoke coverage for `/iv/surface`, `/iv/session`, model switching, probability slices, payoff matrices, and Greeks on at least one liquid underlying with TWS connected", and the coverage ledger's "retest Net Theta and templates on the next in-session run".<br>
Data: IBKR `Auto` market data through TWS (127.0.0.1:7496, a separate client ID), yfinance daily history for realized volatility. No orders were placed or staged.

## Audit Setup

- `main` at b0e3baa. Backend `uvicorn src.api.main:app` on 127.0.0.1:8011 with the repo `.env`, `MOCK_DATA=false` and no TWS auto-connect, connected through `POST /system/connection`; Vite on 127.0.0.1:5174, driven in the in-app browser at 1440×900.
- Underlying: SPY, Max depth, first with the linear display model, then SSVI.
- Modes exercised: Overview, Chain (7D, 14D, 119D), Surface (model switch), Realized vs IV, Implied Probabilities, Strategies (Straddle template).
- Outside tools: direct reads of `/iv/session`, `/iv/surface` and `/iv/underlying-history`, and a recomputation of realized volatility and the straddle breakevens. No independent options quote source was read, so option prices, IVs and Greeks are checked for internal consistency only.
- Not exercised: Options' Copilot context (it spends API credit), snapshot capture, the light theme, a mock-mode path.

## What Works

- **Max surface, live.** Load Max Surface returned a live IBKR surface: 8 expiries (0D to 119D) by 13 strikes (652 to 828), 57 of 104 cells observed on the first load and 58 after the reload, 209 of 240 market-data lines, source "Live · ibkr". The headline expiry skips the 0D and uses the 7D (ATM IV 13.7%, then 13.8%).
- **Model switch.** Choosing SSVI reloads the surface and says what happened: "SSVI fitted 5/8 expiry slices", with linear fallback for 3 sparse slices. A fitted 7D wing far outside its observations is flagged ("2 fitted cells disagree with same-expiry observations: 20261209 652 fitted 30.4% vs observed 9.6%–26.6%…"), and the chain keeps showing those strikes as N/A rather than the fitted value.
- **Strategies.** The strategy expiry defaults to the first expiry of at least 30 days (2027/01/15, 44D). The Straddle template at 740 gives net premium −30.64, breakevens 709.36 and 770.64 (740 ∓ 30.64, consistent), Net Theta −0.344 per day, Net Vega +2.049, Net Gamma +0.0210, Net Delta +0.023. The panel reads "Research sizing only. Gamma does not route, place, or stage orders." The roadmap's note that this wording was missing is out of date.
- **Implied Probabilities.** The 7D slice from 711.9 to 768.3 holds 87.08% (local lognormal proxy). A flat 13.7% lognormal gives about 95.5% for the same range, so the lower figure reflects the higher downside-wing IVs the proxy uses; it was not checked against a risk-neutral density.
- **Realized vs IV.** Realized volatility reads 20D 32.2%, 60D 20.3%, 120D 16.7%. Recomputed from the history Gamma serves (yfinance adjusted closes, 320 sessions to 2026-12-02), the three figures match exactly. The 20D figure is driven by three large November moves in that history (−4.51% on 11-05, −3.71% on 11-20, +4.60% on 11-23), which were not checked against a second source.
- **Session route.** `GET /iv/session` reads the session without stopping it. A one-shot `GET /iv/surface` stops a running stream by design and says so in its warnings. Its default 2.5-second wait returned no Max snapshot for SPY; the UI asks for 60 seconds and Copilot for 20, so this affects direct API callers only.

## Findings

1. **P2 — GUA-20261202-11: a sparse expiry's flat strike extension becomes the Term headline and the chain Greeks.**
   - At 119D (2027/03/31), only two strikes were observed, both deep in the downside wing: 652 (−11.9%, call IV 22.9%, put 23.4%) and 672 (−9.2%, 22.5% and 21.7%). The grid carries 22.1% flat from 672 to every strike up to 828, so the slice has no skew and its "ATM" value is a downside-wing level. The header's Term KPI, +8.3% under SSVI, is that 22.1% minus the 7D ATM 13.8%. Under the linear model on the first load it read +13.8% (a 27.5% back value); the observed strikes behind that load were not retained.
   - At 14D (2026/12/16), only the 740 pair was observed (14.3%), and 14.3% is carried flat from 652 to 828. The Gamma-Owned Greeks table prices every strike of the slice from it (652 call delta +1.000, 828 put delta −1.000) and shows the same 14.3% in its IV column.
   - The grid records these cells as "Extended from the nearest observed strike", and the Surface panel's Back ATM IV adds "· fitted" for any non-observed cell. The header Term KPI and the Gamma-Owned Greeks table carry no marker, so the extension reads as an observation. Root cause: `deriveSurfaceStats` (`frontend/src/lib/view-models/iv.ts`) takes the back ATM value from the last grid row whatever its lineage, and the strike pass in `src/services/iv_surface_engine.py` (`np.interp` clamps outside the observed hull) extends flat.
   - Why only the two wing strikes priced at 119D was not established (line budget, contract selection or quote timing).
   - Acceptance: a slice with no observation inside the strike hull around the money does not feed the Term headline (N/A with the reason, or the term measured to the last expiry with an observed or interpolated ATM cell); extended cells are marked wherever their values appear, including the owned-Greeks rows.

## Coverage Against The Roadmap Blocker

| Blocker item | Result |
| --- | --- |
| `/iv/surface` live | Passed through the UI (Max, 60 s wait); the API default wait is too short for Max |
| `/iv/session` live | Read without side effects; the streaming start path was exercised earlier the same evening |
| Model switching | Passed (linear → SSVI, fit and fallback reported) |
| Probability slices | Passed (7D slice, internally consistent) |
| Payoff matrices and Greeks | Passed for the Straddle template; Net Theta present in session |
| Mock-mode path | Not run in this session |

## Suggested Order

Fix GUA-20261202-11 first: it makes the headline term structure and part of the chain Greeks read as observed when they are not. Then rerun this check earlier in the session with a second underlying, and run the mock-mode path to close the roadmap blocker.
