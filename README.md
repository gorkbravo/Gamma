# Gamma

For future product expansion work, start with [`roadmap.md`](./roadmap.md). It is the single active source of truth for current product direction, historical phase checkpoints, next hardening work, extension work, and new-domain planning.

Gamma is a read-only market research application built as a FastAPI backend, a Svelte frontend, and a Tauri desktop shell. Tauri is the primary desktop path today, while the older PySide client still exists as an explicit fallback; its dependencies (PySide6, matplotlib, plotly, kaleido) are the optional `legacy-desktop` extra (`pip install -e ".[legacy-desktop]"`), which `.[dev]` includes. In practice, the product currently combines two things:

- an existing IBKR-connected portfolio, risk, and implied-volatility workstation
- a newer research workspace centered on macro, prediction-market, crypto, fundamentals, commodities, and AI-assisted analysis

The app is designed to help the user inspect data, compare signals, and understand the calculations behind the screens. It is not designed to place trades or to hide its analytics behind unexplained scores.

For the documentation map, see [`docs/README.md`](./docs/README.md). Dated audits live in [`docs/audits/`](./docs/audits/README.md), and historical migration/handoff material lives in [`docs/archive/`](./docs/archive/README.md).

## What Gamma Does

Gamma currently lets a user:

- connect to IBKR or run in mock mode
- monitor a live or sample portfolio in a chosen base currency
- study portfolio performance, exposures, and local history
- open a dense SITREP surface for cross-asset situation awareness
- keep research ideas: a written thesis, evidence pinned from other tabs, criteria stated in advance, hypothetical forward tracking, a journal, and a closing review
- build single-name or synthetic research scopes
- forward research scopes into Risk and IV
- explore a multi-mode Macro workspace
- screen and inspect prediction markets across Polymarket and Kalshi
- screen and inspect crypto tokens with narrative baskets, DEX liquidity context, and comparative analytics
- inspect company fundamentals, financial statements, peer context, and persistent DCF scenarios
- research commodities across energy, metals, curves, spreads, inventories, events, and cross-domain handoffs
- inspect implied-volatility surfaces, implied probability slices, strategy payoffs, and Gamma-owned options Greeks through the Options / IV explorer
- generate Copilot research cards, synthesis, operator plans, and memos from loaded Gamma state through both the shell shelf and the dedicated Copilot workspace
- navigate the app as a desktop product with reorderable tabs and keyboard shortcuts

## What Gamma Does Not Do

Gamma does not:

- place orders or execute strategies
- act as a trading bot or portfolio rebalancer
- run unrestricted or host-integrated user strategy code; the shipped Strategy Lab `Script` mode runs only in an isolated ephemeral runtime with no Gamma, host, credential, broker, wallet, network, or execution authority
- support IB Gateway yet; the live path is Trader Workstation
- treat heuristic macro interpretation layers as causal models
- treat commodity curve, roll-yield, spread, or inventory heuristics as execution signals
- treat incomplete risk coverage as exact portfolio-wide truth
- present prediction-market freshness, relatedness, or research rank as objective ground truth

That boundary is intentional and roadmap-aligned: Gamma is a research environment, not an execution platform.

## Product Shape

Gamma opens on a landing screen that shows connection state and lets the user enter one of two workspaces:

1. `Portfolio View`
2. `Research View`

Within each workspace, tabs can be reordered in the sidebar. The default layout is:

- `Portfolio View`: `PORTFOLIO`, `RISK`, `OPTIONS`
- `Research View`: `SITREP`, `IDEAS`, `EQUITY RESEARCH`, `STRATEGY LAB`, `MACRO`, `PREDICTION MARKETS`, `CRYPTO`, `FUNDAMENTALS`, `COMMODITIES`, `SEALANES`, `COPILOT`, `RISK`, `OPTIONS`

The current desktop navigation model is part of the product, not an afterthought:

- `Ctrl+1` ... `Ctrl+N` switches tabs in the user-defined order
- `Ctrl+Left` / `Ctrl+Right` moves to the previous or next tab
- `Shift+1` ... `Shift+N` switches registered modes inside the active tab
- `Shift+Left` / `Shift+Right` moves to the previous or next registered mode
- `Ctrl+Shift+P` switches to the Portfolio workspace
- `Ctrl+Shift+R` switches to the Research workspace
- `Ctrl+B` or backtick toggles the sidebar
- `Ctrl+R` or `F5` refreshes the active surface
- `Ctrl+,` opens settings
- `Esc` dismisses sidebar and light overlays

## How Gamma Is Built

At a high level, the stack is:

- `frontend/`: Svelte application that renders the desktop and browser UI
- `src/api/`: FastAPI route layer
- `src/application/`: service layer where most product logic lives
- `src/services/`: adapters, market-data access, caches, FX conversion, IBKR integration
- `src/analytics/`: reusable return, risk, and VaR math
- `frontend/src-tauri/`: Tauri desktop shell

The architecture follows a fairly clean pattern:

1. The frontend calls FastAPI endpoints.
2. Routes stay thin and delegate to application services.
3. Services call provider adapters and reusable analytics helpers.
4. Responses return both values and metadata such as source provider, retrieval time, origin, and transformation notes where available.

The current API surface is grouped by workspace:

- `/health`: liveness check, the only route that does not need the session token
- `/system/*`: runtime status, connection state, market-data mode, base currency, first-run setup, provider capability and usage metadata, read-only boundary
- `/diagnostics`: diagnostics report and on-demand checks
- `/portfolio/*`: snapshot, local history, performance
- `/research/*`: Equity Research (overview, single-name and synthetic-scope analysis, comparables and scenarios, saved research), Strategy Lab (analyze, compose, handoffs) and the Script workspace (scripts, revisions, inputs, runs, outputs, datasets, parameter sweeps, walk-forward)
- `/sitrep/*`: aggregated SITREP workspace and backend-persisted follow-ups
- `/news/latest`: news and event feed
- `/ideas/*`: ideas, pinned evidence, criteria and observables, evaluation notifications, hypothetical tracking (daily and intraday), test and risk snapshots, signals, review, and history
- `/macro/*`: snapshot payload, divergences, event feed, series history
- `/commodities/*`: workspace payload, market summaries, price history, curves, spreads, inventories, events, cross-domain links, saved curve captures, and calendar spreads
- `/prediction-markets/*`: screener, detail, windowed probability history (`?range=&resolution=&outcome_id=`), per-outcome history, multi-contract comparison, wallet summary, related markets, calibration, order-book depth, event books, cross-domain handoffs, and saved watchlists and comparison sets
- `/crypto/*`: workspace screener, token detail, price history, DEX liquidity, flow, comparison, synthetic portfolios
- `/fundamentals/*`: company search, overview, financials, peer baskets, DCF model and snapshots, reverse valuation, filing reference
- `/maritime/*`: Sealanes workspace (the `mode` parameter selects live map, chokepoints, flows, fleet, or event-window content), vessel tracks, and the live AIS relay WebSocket `/maritime/live/ws`
- `/copilot/*`: research cards, synthesis, and Operator plans and runs (NDJSON streaming, cancellation, approval decisions, recovery), sessions, artifacts, memos, draft changes, and temporary working analyses
- `/risk/*`: risk computation and historical stress replay
- `/iv/*`: IV surface and session loop, underlying history, and saved manual surface captures

### Paid Research Acceptance And Accounting

For paid Copilot/Script acceptance, set `GAMMA_OPENAI_USAGE_AUDIT_DIR` to an ignored local directory before starting the backend (for example `output/openai-usage`). This enables atomic per-attempt records for Copilot Responses, Fundamentals filing summaries, Script Responses and Script container creation. The records retain provider usage, response identity, service tier and runtime session metadata without prompts or credentials. Missing terminal usage remains an unknown charge; these records are not an invoiced billing total. Fundamentals summaries additionally persist their model usage with the cached summary. SDK transport retries are disabled so Gamma's bounded retries stay visible.

Options Operator compares ATM IV against IBKR's underlying-stock 30-day historical-volatility field when supplied. The output states the backward/forward horizon mismatch and missing provider estimator/dates; missing IV or HV remains unavailable. Current Checkpoint 10 evidence and remaining native-reader/billing requirements are in the [October 6 follow-up](docs/audits/copilot_checkpoint10_followup_2026-10-06.md).

### Request Size And Compute Limits

Gamma's local API rejects oversized or obviously invalid request payloads before they reach provider adapters or analytics engines. These limits are separate from external provider rate limits; they are local safety bounds for memory, CPU, cache-key size, and accidental refresh bursts.

The shared constants live in `src/application/request_limits.py`. Current public request caps include:

- Risk: Monte Carlo simulations are capped at `20,000`, Monte Carlo horizon and VaR horizon at `252` trading days, VaR lookback at `2,520` trading days, and beta window at `756` trading days.
- Strategy Lab: imported return streams are capped at `10,000` rows, with bounded column counts and text field lengths.
- Crypto: workspace search text is capped at `128` characters, workspace results at `100`, and synthetic portfolio positions at `100`.
- Prediction Markets: screener text is capped at `256` characters, venues at `20`, and result limit at `100`.

Oversized API requests return FastAPI/Pydantic `422` validation errors. Normal UI presets stay under these ceilings, and the Risk service also clamps direct in-process callers before Monte Carlo arrays are allocated.

## Data Sources And Provenance

Gamma mixes broker, public-market, public-macro, on-chain, and filing data. The product expectation is provider-backed data wherever the needed public endpoint, API key, entitlement, or TWS session is available. Mock and sample providers are useful for development, demos, offline fallback, and explicit degraded states, but they are not the success criterion for a completed feature when a real provider path exists.

- `IBKR`: portfolio snapshots, security history when explicitly configured or needed as fallback, FX spot/history, IV surfaces, fundamentals market-price context, and commodity futures curves where the user has entitlements
- `Yahoo Finance / yfinance`: default public live-ish listed-market history for Research Overview and SITREP boards; unofficial and not institutional quote truth
- `FRED`: macro time series; configure `FRED_API_KEY` for uncached API requests. Macro snapshots preserve the remaining series and return an explicit warning when an individual FRED series is unavailable.
- `US Census`: optional live US trade-partner rows for Macro when `CENSUS_API_KEY` is configured
- `EIA`: optional selected official US energy fundamentals for the Commodities tab when `EIA_API_KEY` is configured
- `US Treasury`: Treasury curve snapshots for the US rates view
- official macro event adapters: policy and macro calendar coverage used in `Events / Regimes`
- planned macro depth providers: `BLS`, `BEA`, `ECB`, `Eurostat`, `IMF`, `OECD`, `UN Comtrade`, and `WTO` are represented in provider capability metadata for country comparison and trade-partner adapter work; the first UI pass uses explicit curated placeholders until live adapters are added
- `Polymarket`: Gamma API, Data API, and CLOB history endpoints
- `Kalshi`: public market, event, history, and trade endpoints
- `CoinGecko`: broad token market coverage, token metadata, categories, and price history
- `GeckoTerminal`: DEX network metadata, pool search, token-pool lookup, and liquidity context
- `SEC EDGAR / data.sec.gov via EdgarTools`: company resolution, filing chronology, company facts, and statement inputs
- `OpenAI`: optional Copilot model provider behind Gamma's AI service boundary
- `sample_data/` and generated sample providers: local offline development, demos, and explicit fallback/degraded behavior when `MOCK_DATA=true` or a domain provider is not configured

A lot of the app's trust model depends on provenance. Many returned entities carry:

- `source_provider`
- `retrieved_at`
- `origin`
- `transformation_note`

That metadata is especially important in Macro, Prediction Markets, Crypto, and Commodities, where Gamma is often transforming raw public data into normalized metrics or heuristic interpretations.

The backend exposes shared Workstream 1 metadata through `/system/*` routes:

- `/system/provider-capabilities`: read-only provider capability metadata so future services, UI surfaces, and Copilot context builders can distinguish active, optional, sample, and planned providers without making provider calls
- `/system/read-only-boundary`: Gamma's platform-level read-only contract, including the TWS API read-only operator lock note and the app-side no-execution boundary

Shared backend primitives now cover provenance, freshness labels, cache freshness policy assessment, generic cross-tab handoff envelopes, and future Copilot context contracts. These are foundation contracts for new providers and roadmap builders, not a big-bang retrofit requirement for every legacy response.

For current roadmap planning, the intended provider stance is:

- keep `IBKR / TWS` first-class for Portfolio, IV/options, FX, fundamentals price context, selected commodity futures curves, and explicit high-fidelity research workflows
- keep Research Overview and SITREP listed-market boards behind provider policy so they can prefer public providers such as `yfinance` first, with IBKR fallback only when configured
- use official/free sources such as `FRED`, `BLS`, `BEA`, `EIA`, `ECB`, `Eurostat`, `US Treasury`, and `SEC EDGAR` for macro, energy, economic, and filing-backed datasets
- consider specialist providers only where they add a structurally different surface, such as AIS/maritime data, deeper futures history, or on-chain analytics
- keep every provider path read-only; market-data access must not imply order placement or execution features
- treat sample-only behavior as degraded or incomplete when the relevant live/provider-backed path is configured and expected to work

The current listed-market policy is configured server-side:

- `RESEARCH_MARKET_DATA_PROVIDERS=yfinance,ibkr` for Research Overview
- `SITREP_MARKET_DATA_PROVIDERS=yfinance` for SITREP listed-market boards
- `RESEARCH_OVERVIEW_CACHE_SECONDS=300` and `SITREP_MARKET_DATA_CACHE_SECONDS=300` for the 5-minute live-ish overview cache

yfinance is treated as an unofficial, rate-limited provider. Gamma performs at most two bounded retries by default with exponential backoff and jitter, opens a short circuit after repeated rate limits, preserves stale history when available, and continues to the next configured provider for symbols that remain unresolved. Tune this with `YFINANCE_MAX_RETRIES`, `YFINANCE_BACKOFF_SECONDS`, `YFINANCE_MAX_BACKOFF_SECONDS`, `YFINANCE_CIRCUIT_THRESHOLD`, and `YFINANCE_CIRCUIT_COOLDOWN_SECONDS`. SITREP cash-index symbols remain on their own provider policy because public Yahoo symbols do not map generically to IBKR index contracts.

`AKShare` is documented and recognized as a future China/Asia provider hook, but Gamma does not ship a live AKShare adapter yet.

## Currency, Caching, And State

Gamma is base-currency aware. That matters across Portfolio, Research, and Risk:

- positions carry native currency and base-currency market value
- historical price series are converted into the selected base currency when possible
- Gamma prefers historical FX history
- when historical FX is unavailable, it falls back to spot FX and emits explicit warnings

There are also multiple persistence layers:

- a local portfolio-history store for portfolio value snapshots
- a research history cache for symbol histories used repeatedly in research flows
- a general cache for provider payloads such as macro series and prediction-market API responses

Changing the base currency starts a new currency-specific portfolio-history trail. When a prior
trail exists, Gamma moves the active CSV into the local portfolio-history archive instead of
deleting it.

## Workspace Guide

### Portfolio Workspace

#### Portfolio tab

This is Gamma's portfolio monitor. It has no secondary mode bar; it combines broker snapshot fields, local history, and normalized historical returns in one surface.

Main outputs:

- net liquidation, day P&L, gross exposure, net exposure, cash weight
- local portfolio history with `Value`, `Growth`, and `Drawdown` views
- benchmark-relative performance
- position table with native and base-currency values
- allocation and concentration side panels
- broker/runtime messages and diagnostics

Provider and quality behavior:

- mock mode is always labeled `MOCK / DEMO`; Gamma never silently substitutes sample positions
  for an unavailable live provider
- snapshot, local-history, and performance requests have independent loading, ready, partial,
  empty, unavailable, recovered/degraded, and failed states as applicable
- a refresh retains the last successful section data while the replacement request is running or
  when it fails
- snapshot provenance reports provider, retrieval time, quote and market-data modes, freshness,
  requested/quoted/missing position counts, and cached or delayed quote coverage
- performance provenance reports constituent-history, FX, and benchmark coverage; an unavailable
  requested benchmark uses an explicit Gamma-derived `Cash 0%` fallback instead of pretending the
  benchmark loaded
- Portfolio readiness summarizes TWS connection, account-subscription availability without
  displaying the account identifier, market-data mode, quote coverage, local-history health,
  benchmark coverage, and the last successful refresh/failure
- account resubscription is a read-only diagnostic action; connection requests use a desired-state
  API so a stale toggle cannot disconnect a session that just connected

Under the hood:

- position weights are `base_market_value / total base market value`
- price histories are aligned on the common date intersection, then converted with `pct_change()`
- portfolio return series is the weighted sum of constituent returns
- cumulative performance is `(1 + returns).cumprod()`, rebased to `1.0`
- benchmark series is also rebased to `1.0`
- max drawdown is computed from the cumulative series as `(cumulative / cumulative.cummax()) - 1`
- if account-level day P&L is missing, Gamma estimates it from the latest two daily bars plus FX conversion

Important caveats:

- the local history store is not a broker backfill; it is one locally observed snapshot per day
- performance quality depends on overlapping history and FX availability
- cash legs are modeled as zero-return series
- the live and mock trails are separate CSV files under Gamma's configured data directory
- set `PORTFOLIO_HISTORY_DIR` to an isolated directory for smoke tests or beta evaluation that
  must not touch the normal local trail
- history writes use same-directory atomic replacement; malformed rows are excluded with typed
  health warnings, unreadable files are quarantined, and interrupted complete writes can be
  recovered on restart
- mixed base currencies are rejected rather than merged; changing the base currency or confirming
  `Clear History` archives the previous active trail when one exists
- clearing history requires an explicit confirmation in the Portfolio UI; cancelling leaves the
  trail unchanged

#### Risk tab

The cross-listed Risk tab uses the same backend engine in both workspaces. Portfolio mode analyzes the active account snapshot; Research can analyze a selected synthetic book or a Strategy Lab handoff, and the rendered source identity follows the result that was actually computed.

Its registered modes are:

- `Overview`
- `Exposures`
- `Drawdowns`
- `Correlation`
- `Scenarios`
- `Optimization`

It provides:

- historical VaR and CVaR
- parametric VaR
- Monte Carlo VaR and CVaR
- annualized volatility and drawdown
- rolling beta and rolling correlation views
- Jensen alpha when the base currency is USD and the risk-free series is available
- benchmark beta, correlation, and alpha from the same provider chain as the positions (Yahoo Finance without TWS), with IBKR as the last resort
- contribution-to-risk tables and rankings
- risk coverage diagnostics and excluded assets
- research-book handoff with idempotent automatic computation when Strategy Lab supplies a valid book
- Script results opened in Strategy Lab can also go to Risk; because their weights change daily, Risk uses only the aggregate daily return stream and states that per-leg contributions, the correlation network, and the efficient frontier are not computed

Under the hood:

- historical VaR is the negative lower-tail quantile of portfolio returns at `1 - alpha`
- historical CVaR is the negative mean of returns in that tail
- parametric VaR is `z(alpha) * sigma`, where `sigma` comes from the weighted covariance matrix
- multi-day parametric VaR scales by `sqrt(time)`
- Monte Carlo supports:
  - `Gaussian`: multivariate normal draws using a nearest-positive-semidefinite covariance matrix
  - `Bootstrap`: resampling historical aligned return rows
- Monte Carlo paths are compounded into cumulative paths, terminal return distributions, and percentile fans
- variance contribution is `w_i * (Sigma w)_i / (w' Sigma w)`
- marginal contribution to risk is `(Sigma w)_i / sigma_p`
- component VaR is `w_i * MCTR_i * z(alpha)`, scaled into currency terms

Important caveats:

- the engine is history-based and linear in spirit; it is not a full nonlinear scenario engine
- Monte Carlo v1 only supports long-only, unlevered books
- headline total VaR can be a scaled estimate when only part of the book has usable history
- Gamma warns when coverage is incomplete or observations are thin

#### IV tab

In `Options → Surface`, use **Capture displayed surface** to save the currently loaded surface without making another provider request. Capture again later, then select **Baseline** and **Comparison** to inspect observed IV by expiry and put/call wing-skew changes. Captures survive application restarts in `PORTFOLIO_HISTORY_DIR/options_snapshots` (default `data/options_snapshots`). History begins with your first manual capture; it is not backfilled or collected automatically.

Comparisons hold the baseline's near-ATM reference strike and outer observed wing strikes fixed at common expiry dates. Changes are percentage points; missing exact observations show `N/A`, and fitted cells are excluded from changes. Expand **Capture evidence and pricing assumptions** for capture/surface times, provider and freshness labels at capture, collection mode/depth, observed/fitted coverage, Greeks counts, rates, dividends, and retained warnings. Partial surfaces preserve unavailable grid cells. Storage uses atomic, checksummed records and retains unreadable originals with visible warnings; it is bounded to 1,000 captures and 8 MB per capture.

The IV explorer is a surface and scenario-inspection tool, not a broker pricer or execution surface.

It provides:

- max-depth IV surface snapshots as the primary UI workflow
- a Python-owned session loop for explicit repeated refreshes
- backend depth presets that trade expiry count and strike width against TWS market-data-line usage; the UI favors the `Max` preset so line budget goes toward strike breadth
- registered modes for `Overview`, `Chain`, `Surface`, `Realized vs IV`, `Implied Distribution`, and `Strategies`
- expiry/strike heatmap
- selected expiry slice
- ATM term structure
- selectable display-grid fitting for the 3D surface: line interpolation, spline interpolation, or SSVI
- front-expiry IV smile, wing-skew rows, and term-structure rows derived from the current surface
- local realized-volatility comparisons when underlying price history is available
- local implied-probability density slices with selectable strike-range probability mass
- a chain-driven strategy builder with selected long/short call/put legs, net premium, breakevens, max profit/loss, and payoff matrix by price and remaining DTE
- Gamma-owned Black-Scholes Greeks for chain rows and aggregate selected strategies

Under the hood:

- live mode requests an IV surface snapshot from the backend IV engine over IBKR
- `Compact`, `Standard`, `Deep`, `Front Deep`, and `Max` presets tune the backend's expiry count, strike band, contract cap, and line budget; the default max surface keeps expiries tight so calls and puts can cover more strikes
- the backend preserves observed option-chain rows and applies the selected model only to the display IV grid, with fit/fallback metadata returned in the surface payload
- provider-returned Greeks are preserved when IBKR supplies them, while Gamma can derive fallback Greeks from provider IV or solved IV using zero-rate/zero-dividend Black-Scholes assumptions
- the frontend highlights the strike nearest to spot and uses that strike to derive ATM term structure
- the implied-probability surface is a local lognormal density proxy derived from the fitted IV grid, not a vendor-grade risk-neutral-density feed
- the strategy payoff matrix marks selected legs to model values across remaining DTE; it is research math only and does not imply order routing or broker valuation authority
- in mock mode, Gamma generates a synthetic surface with a simple skew/term-structure shape so the UI remains testable

Important caveats:

- this tab shows returned surface data, contract rows, display-grid fit, local Greeks, implied probability proxies, and payoff scenarios; it does not route orders or manage option positions
- Gamma-owned Greeks and payoff matrices depend on the current fitted IV grid, selected chain rows, and simplified Black-Scholes assumptions
- broader use of the live-verified manual IV/skew captures, deeper source inspection, richer expiry/strike controls, and durable Realized vs IV history remain current-roadmap hardening work
- if IBKR is disconnected, the live surface path is unavailable

### Research Workspace

#### SITREP tab

SITREP is the pinned Research home and cross-domain triage surface. It has no secondary mode bar; one backend-owned workspace request composes the current operating picture from Equity Research, Macro, Commodities, Prediction Markets, News, provider status, and the Bloomberg Television embed.

It provides:

- cross-domain change triage, equities, FX, yields, commodities, events, prediction markets, and news panels
- per-section freshness, provenance, age, warnings, and independent degraded states
- backend-persisted follow-ups with notes and open/resolved state
- entity-, lens-, timeframe-, and market-preserving handoffs into the owning research tabs
- a compact grounded Copilot context built from the same aggregate payload

SITREP is intentionally an orientation layer rather than a replacement for specialist tabs. Paid/institutional news breadth and fresher provider coverage can expand later, while the current first-pass product contract is complete.

#### Ideas tab

Ideas (roadmap Workstream 12; spec in [`docs/idea_workspace_spec.md`](./docs/idea_workspace_spec.md)) joins a thesis that otherwise lives in fragments across tabs. Its registered modes are:

- `Board`
- `Idea`
- `Review`

It provides:

- ideas with a written thesis and evidence pinned with its provenance frozen from Commodities, Equity Research, Fundamentals, Options, Prediction Markets, and SITREP; Strategy Lab and Risk results attached to an idea; SITREP follow-ups promoted to ideas
- criteria stated in advance and evaluated read-only over a registry of observables: equity close, macro series and events, prediction-market probability, crypto price, commodity price and spread, calendar date, Script signal, ATM IV, and skew. Missing data is `unavailable`, never `holding`
- in-app notifications and a "Your ideas" section in SITREP
- hypothetical forward tracking that never backfills: a canonical daily series rebuilt from provider closes with per-asset-class costs, plus an intraday layer of IBKR marks while TWS is connected
- test and risk snapshots of the legs, signals from Script runs or CSV imports with walk-forward validation and a trial count, a journal, and a closing review
- Copilot drafts that become ideas only after the user accepts them

Under the hood:

- a background scheduler evaluates criteria shortly after start, once per US session after 16:20 New York time, and every five minutes while TWS is connected and an intraday criterion exists; it runs only while Gamma runs, and `GAMMA_IDEAS_EVALUATION=off` turns it off
- ideas are stored under `<PORTFOLIO_HISTORY_DIR>/ideas`
- the read-only Python client in [`clients/python/`](./clients/python/README.md) reads ideas, tracking, and macro history; its only write is a signal import

An idea never places orders, stages trades, or sets broker alerts.

#### Equity Research tab

This tab owns equity market overview, scope analysis, comparables, scenario/context framing, and saved equity research. Its modes are:

- `Overview`
- `Scope Analysis`
- `Comparables`
- `Scenario / Context`
- `Saved Equity Research`

The scope builder analyzes either:

- a `single_ticker` scope
- a `synthetic_portfolio` scope

Synthetic scopes are normalized to a notional portfolio of `100` base-currency units before analysis.

Main outputs:

- total return, annualized return, annualized volatility, max drawdown
- benchmark beta and correlation
- weight structure, HHI, effective positions, top-weight concentration
- constituent-level return, volatility, and drawdown
- scope preview before execution
- handoff actions into `Risk` and `IV`
- handoff actions into `Strategy Lab` for read-only object composition

Under the hood:

- single-name scopes become one synthetic position with weight `1.0`
- synthetic text inputs are parsed line by line and renormalized to sum to `1.0`
- historical returns are computed from aligned base-currency price histories
- portfolio performance is again a weighted return stream
- total return is the terminal value of cumulative returns minus `1`
- annualized return is `cumulative^(252 / n) - 1`
- annualized volatility is `std(daily_returns) * sqrt(252)`
- benchmark beta is `cov(portfolio, benchmark) / var(benchmark)`
- correlation is computed on aligned portfolio and benchmark returns
- concentration HHI is `sum(w_i^2)` on absolute normalized weights
- effective positions is `1 / HHI`

Important caveats:

- research scopes are synthetic analysis contexts, not broker portfolios
- missing symbols and incomplete overlap reduce the number of aligned observations
- only single-name research can forward directly into IV

#### Strategy Lab tab

This tab owns read-only strategy-object work. Its modes are:

- `Composer`
- `Script`
- `Backtest / Analyze`
- `Regime / Stress`
- `Imports`
- `Saved Runs`

Current Strategy Lab flows can import CSV return streams, analyze normalized performance, compose return-bearing Gamma objects, inspect drawdown and rolling-risk stress windows, and reload saved normalized runs. It does not connect to broker execution or persist raw uploaded CSV rows by default.

The completed `Script` mode adds transparent, bounded Python research computation without turning Gamma into a local IDE. Copilot Operator may draft and materialize a temporary script, the user controls the canonical source after materialization, and only an ephemeral no-network Code Interpreter or mock runtime can run the visible immutable revision over copied read-only Gamma exports. Gamma retains typed logs, tables, images, files, hashes, provenance, usage, and lifecycle state; shell access, package installation, local files, credentials, Gamma APIs, TWS/IBKR, accounts, wallets, and order authority remain unavailable. The full contract and verification evidence are in [`docs/research_script_workspace_plan.md`](./docs/research_script_workspace_plan.md).

#### Macro tab

Macro is paused at the roadmap's first-pass checkpoint and is the densest research workspace in the app. It is a multi-mode surface with shared context:

- `Snapshot`
- `Cross-Asset`
- `Rates & Policy`
- `Events / Regimes`
- `Trade Partners`
- `Country Compare`

Shared context:

- region: `US`, `EU`, `Global`
- timeframe: `1M`, `3M`, `6M`, `1Y`
- theme: `all`, `growth`, `inflation`, `policy`, `recession_risk`
- optional comparison region for US/EU concept matching

What is sourced directly:

- raw FRED series
- derived YoY series from index levels
- derived spread series such as `10Y - 2Y`, scaled into basis points
- IBKR midpoint FX histories for the FX strip
- Treasury XML curve nodes for the US curve view
- official event calendars used in event studies

What Gamma adds on top:

- snapshot cards with level, active-timeframe change, and `why now` text
- cross-asset divergence scoring
- coherence labels
- lead/lag annotations
- linked prediction-market context
- policy-path and meeting-ladder proxies
- bilateral trade-partner rows for US/EU first, with Global kept as a lighter context lens
- country comparison rows across growth, inflation, labor, policy, and trade-balance metrics

The key Macro math is heuristic and transparent:

- each metric's active-timeframe move is `latest - prior_timeframe_point`
- each themed signal is scaled as `clamp((delta / scale) * factor, -3, 3)`
- `factor` encodes whether a series supports or opposes a theme
- `scale` normalizes different series into a shared rough signal range
- divergence score is `strongest positive signal - strongest negative signal`
- divergence labels are currently:
  - `high` for score `>= 2.4`
  - `moderate` for score `>= 1.2`
  - `low` otherwise

The coherence and lead/lag layer is explicitly heuristic:

- Gamma infers the dominant theme direction from the sign of the aggregate signal set
- it then labels signals as supporting, opposing, or neutral
- for timeframe coherence, Gamma asks when each supportive series reached roughly `60%` of its current themed move
- the earliest series becomes the provisional leader and the latest supportive series becomes the laggard
- coherence is labeled `coherent`, `narrow`, or `fractured` based on agreement and lag span

For event studies:

- Gamma compares curated proxies around official event windows
- recent studies look at post-event reactions
- upcoming studies look at pre-event setup windows
- event lead/lag is again heuristic and especially noisy for monthly or quarterly series

Important caveats:

- Macro is not a statistical factor model
- comparison overlays only exist where Gamma has curated counterpart mappings
- `Global` is a lighter comparative lens, not a fully independent region stack
- EU coverage is now a first-class target for trade and country-compare context, while some underlying live adapters remain planned
- US trade-partner rows use live Census country goods-trade data when `CENSUS_API_KEY` is configured and fall back to curated rows; EU/global trade-partner and country-compare rows remain read-only scaffolds until Eurostat, IMF/OECD, UN Comtrade, WTO, BEA, and BLS adapter paths replace the placeholders

#### Commodities tab

Commodities is a current-roadmap Workstream 8 first pass. It is a research workspace, not a trading terminal.

Modes:

- `Overview`
- `Energy`
- `Metals`
- `Curves & Spreads`
- `Inventories & Fundamentals`
- `Events / Cross-Domain`

Main surfaces:

- commodity universe selector across energy and metals
- KPI strip for latest price, curve shape, front spread, roll-yield proxy, inventory signal, and provider coverage
- price-history and curve charts using the shared time-series chart
- market snapshot tables for energy and metals
- curve node tables
- calendar spreads, inter-commodity ratios, and product-crack proxies
- inventory and fundamental panels
- event notes and heuristic links into Macro, Prediction Markets, and Sealanes

Provider behavior:

- default `COMMODITIES_PROVIDER=sample` uses generated offline sample prices, curves, inventories, and events in demo mode; in live mode sample data is disabled and the tab reports the provider as unavailable
- `COMMODITIES_PROVIDER=eia` enables selected EIA official energy fundamentals when `EIA_API_KEY` is present
- optional `FRED_API_KEY` lets the EIA provider enrich selected spot/proxy price histories through existing FRED client infrastructure, including broad monthly metal proxies for aluminum, zinc, nickel, lead, tin, iron ore, uranium, and configured precious/industrial metals
- `COMMODITIES_PROVIDER=ibkr` builds read-only futures curves from individual IBKR/TWS `FUT` contract details and market-data snapshots when TWS is connected and the account has the needed futures market-data entitlements
- IBKR futures curves use `IBKR_COMMODITIES_ENABLED`, `IBKR_COMMODITIES_STARTUP_ENABLED`, `IBKR_COMMODITIES_BREADTH_ENABLED`, `IBKR_COMMODITIES_ON_DEMAND`, `IBKR_COMMODITIES_SELECTED_CACHE_SECONDS`, `IBKR_COMMODITIES_CONTRACT_DEPTH`, `IBKR_COMMODITIES_BREADTH_CONTRACT_DEPTH`, `IBKR_COMMODITIES_HISTORY_DAYS`, `IBKR_COMMODITIES_QUOTE_TIMEOUT_SECONDS`, `IBKR_COMMODITIES_CONTRACT_TIMEOUT_SECONDS`, `IBKR_COMMODITIES_QUOTE_BATCH_SIZE`, and optional `IBKR_COMMODITIES_ROOT_OVERRIDES` to tune roots, depth, and request behavior
- when `COMMODITIES_PROVIDER=ibkr` and `EIA_API_KEY` is present, Gamma uses EIA/FRED as the low-cost SITREP reference layer and overlays shallow IBKR breadth curves plus deeper selected-root coverage; EIA product spot defaults cover RBOB gasoline and heating oil via `EIA_RBOB_GASOLINE_PRICE_SERIES_ID` and `EIA_HEATING_OIL_PRICE_SERIES_ID`
- IBKR futures rows carry either a usable daily reference history (`IBKR` front-contract bars, `FRED`/`EIA` spot proxies, or another continuous/spot proxy) or an explicit no-daily-reference placeholder with a warning; Gamma does not silently validate futures rows with sample histories
- if IBKR contract discovery, quotes, or entitlements are unavailable, Gamma keeps the EIA/FRED fallback payload (the sample payload in demo mode) and returns explicit coverage warnings; in live mode without `EIA_API_KEY` the fallback is the instrument list without prices

What Gamma computes:

- contango / backwardation / flat curve labels
- headline price change from a dated prior close/reference when available; otherwise `N/A`
- front spread, M1-M6 spread, curve slope, and a simple front-spread roll-yield proxy
- spread change, z-score, and percentile when enough history exists
- latest inventory change and simple percentile context
- commodity-linked macro, maritime, and prediction-market handoff notes

Important caveats:

- sample data is illustrative and explicitly marked as sample or proxy coverage
- EIA coverage is official but partial, US-energy-focused, and release-lagged
- FRED price histories are spot or proxy series, not futures chains
- IBKR curves are constructed by Gamma from discovered futures contracts; live, delayed, cached, or missing quote status depends on TWS connectivity, exchange subscriptions, and market-data mode
- IBKR front-contract histories are not back-adjusted continuous futures; cached local curve snapshots are never used as prior settlements for headline `% CHG`
- local daily curve snapshots accumulate only after Gamma observes the curve and are treated as curve-history context, not as unknown-vintage daily closes
- roll-yield, spread z-scores, seasonal inventory context, and cross-domain links are Gamma heuristics
- Commodities remains read-only and does not expose order placement, strategy execution, or trading automation

#### Prediction Markets tab

This is Gamma's first roadmap tab completed at a first-pass level. It is multi-venue by design and currently supports Polymarket and Kalshi.

Modes:

- `Screener`
- `Contract`
- `Compare`
- `Calibration`

Main surfaces:

- a screener
- market detail and probability history
- wallet or flow summary
- related-market consistency view
- first-pass historical calibration

What Gamma normalizes:

- venue-specific market metadata into a common market record
- probability histories into a primary-outcome probability stream
- related-market records across venues
- freshness and integrity status
- wallet or flow summaries into a shared structure

Research rank in the screener is not a model output from the venues. Gamma computes it:

- with query: it emphasizes query relevance, then signal, recency, and resolution timing
- without query: it emphasizes market signal, resolution window, recency, and recent repricing
- signal itself is a weighted log-scaled mix of volume, liquidity, total volume, and open interest
- freshness penalties lower the score for delayed, stale, or broken markets

Freshness is also Gamma-defined:

- `fresh`, `delayed`, `stale`, `broken`, or `closed`
- broken means venue metadata conflicts with market integrity, such as an "open" contract with a passed end time
- history lag thresholds tighten as resolution approaches

Related-market linking is heuristic:

- same-event sibling detection inside a venue
- cross-venue analogs via lexical similarity, threshold extraction, and resolution-date proximity
- relationship labels include `cross_venue_analog`, `adjacent_threshold`, `conditional_consistency`, `same_event`, and `topic_similarity`

Wallet and calibration notes:

- the headline probability is the order-book midpoint, or the last trade when the spread is wider than 0.10, for both venues: this is Polymarket's published rule, and Gamma applies it to Kalshi, which publishes none
- venue responses are cached for 60 seconds (quotes, books, trades, events), 5 minutes (live price history), 15 minutes (series metadata), 1 hour (settled-market lists), and 24 hours (settled history)
- Polymarket can expose participant-level flow summaries from public data
- Kalshi public endpoints do not expose wallet identities, so Gamma shows aggregate taker-flow style rows instead
- participant `current_edge` is current normalized probability minus average paid price for buys, and the inverse for sells
- calibration buckets compare average pre-resolution probability against realized frequency on resolved markets

Important caveats:

- Gamma filters out non-research categories on purpose
- freshness, relatedness, and research rank are Gamma heuristics
- calibration coverage is still thin and venue dependent

#### Crypto tab

Crypto is paused at the roadmap's first-pass checkpoint. The current pass is a research-first vertical slice, not a trading terminal.

Modes:

- `Overview`
- `Deep Dive`
- `Flows & Liquidity`

Main surfaces:

- token screener with query, narrative, chain, market-cap, volume, and turnover filters
- normalized token profile with market cap, FDV, supply, category tags, and provenance
- price history with market-cap and volume context
- narrative and sector baskets mapped from CoinGecko categories
- DEX liquidity summary with top matched pools from GeckoTerminal
- default relative comparison versus a narrative basket or fallback token benchmark

What Gamma normalizes:

- CoinGecko token and category payloads into shared token and basket records
- 24H turnover as `volume / market_cap`
- a Gamma screen score across size, liquidity, turnover, momentum, and FDV premium
- GeckoTerminal network and pool payloads into a shared liquidity view
- token-versus-token and token-versus-basket comparisons into a common comparison record

Important caveats:

- screen score, narrative mapping, and basket comparisons are Gamma-defined heuristics
- DEX lookup can fall back to heuristic pool search when exact contract lookup is unavailable
- wallet-level or deeper on-chain analytics are not in this first pass yet

#### Fundamentals tab

Fundamentals is complete for the current roadmap pass. It is a company-analysis workspace built around SEC-native data, Gamma-owned calculations, explicit provenance, and local model state.

Modes:

- `Overview`
- `Financials`
- `Peers`
- `DCF`
- `Reverse Valuation`
- `Reference / Filings`

Main surfaces:

- exact-ticker company focus, keyboard/browser-drivable search, and explicit unsupported ETF/fund/non-US states
- overview with company profile, headline KPIs, filing provenance, peer basket, and peer heatmap
- financial statement views across income statement, balance sheet, cash flow, and ratios, with YoY/QoQ comparisons and amendment context
- annual and quarterly statement basis toggles
- Gamma-owned ratio and operating metric views
- DCF workbench with Bear / Base / Bull scenarios, sensitivity, terminal-value multiple framing, snapshots, and local persistence
- reverse valuation and raw-versus-normalized filing inspection
- context-preserving handoffs to Strategy Lab, Copilot, Equity Research, Risk, and Options
- section-level degradation warnings that retain successful payloads when one Fundamentals endpoint is unavailable

What Gamma normalizes:

- SEC company facts and filing chronology into a company workspace record
- annual and quarterly statement rows into a shared financial-statement structure
- ratio and valuation fields into Gamma-derived metrics with source/provenance separation
- peer baskets and DCF assumptions into local workspace state

Important caveats:

- Fundamentals is currently strongest for US SEC filers
- market-price-aware fields depend on available market context
- broader non-US filing/reference providers and consensus-estimate depth are optional future expansion rather than blockers for the current completion boundary

#### Sealanes tab

Sealanes is a paused maritime-intelligence prototype with five registered modes:

- `Live Map`
- `Chokepoints`
- `Trade Flows`
- `Fleet / Vessel`
- `Event Replay`

The current surface includes normalized vessel, position, port, chokepoint, track, event-window, and fleet-watchlist models; sample/static context; a MapLibre live map; a server-side AISstream websocket proxy that keeps credentials out of the browser; zoom-gated viewport subscriptions; route, port, chokepoint, fleet, and replay overlays; vessel detail; and explicit degradation when live or historical data is unavailable.

The mode registry and navigation are shipped, but analytical depth is uneven. Live Map is the strongest mode. Chokepoint counts, trade-flow proxies, fleet context, and event replay remain limited by partial live AIS coverage and the absence of durable historical AIS, port-call, cargo, and enriched vessel data. Risk, sanctions, dark-activity, and shadow-fleet labels remain deliberately out of scope until their methodology and data quality are validated.

#### Copilot layer

Copilot now exists in two places: a shell shelf for quick active-context research cards, and a dedicated Research workspace tab for synthesis, active-tab focus, operator plans, session history, and memo-oriented workflows. Copilot has no secondary mode bar; its visible authority control selects either the context-bounded `Research Agent` or the app-operating, still research-only `Research Operator`.

Current behavior:

- adapts its grounding to the active tab and selected entity
- preserves lightweight per-domain thread history
- forwards compatible follow-up turns through the provider boundary
- exposes scope, provenance, warnings, and tool traces in generated outputs
- supports first-pass cross-context synthesis across loaded Gamma domains
- stores local sessions, turns, context snapshots, and first-pass memos
- creates each `New chat` as an authoritative empty session through `POST /copilot/sessions`, so a new conversation is selectable even while other conversations exist and survives refresh, search, and restart
- distinguishes selected, inactive, running, and archived conversations; switching away from a streaming run does not cancel it
- clears the composer once a submission is accepted and keeps the draft when it is rejected before acceptance, with Retry driven by the persisted turn
- reports non-destructive storage recovery in an in-flow, dismissible status strip that stays rediscoverable from the workspace `Storage` control
- runs the Research Operator on Gamma's own Responses loop by default; `GAMMA_COPILOT_OPERATOR_ORCHESTRATOR=agents_sdk` switches to the feature-flagged Agents SDK path with the same registry and budgets (runs with drafts or resumed approvals stay on Gamma's loop)
- lets Research Operator resolve supported unloaded companies and create visibly temporary Fundamentals, hypothetical Portfolio/Risk, and Options realized-versus-implied working analyses through strict Gamma-owned tools
- materializes supported temporary analyses into their owning tabs without silently saving durable user state

Important caveats:

- Research Agent interprets the selected context and may call that domain's read-only tools, including its `run_*` analyses, which can fetch provider data the tab has not loaded; it can draft an idea that applies only after the user accepts it, but it does not plan, resolve new companies by name, create working analyses, use Script, or apply changes
- OpenAI response storage (`store`) is on by default, as in the OpenAI API, which keeps stored responses for 30 days; set `GAMMA_COPILOT_STORE_RESPONSES=false` to turn it off, and Gamma then rebuilds follow-up turns from its local session record. Script runs never store responses
- Research Operator can acquire supported inputs and run authorized app-native research tools, but Gamma's server owns schemas, permissions, budgets, state, approvals, persistence, and terminal truth
- Checkpoint 8 (entity acquisition and working analyses, including option-set drafts, Strategy Lab inputs, and temporary assumptions) and Checkpoint 9 (same-run approval, resume, and recovery) are complete; the Checkpoint 10 acceptance and release gate is partially verified, with native screen-reader acceptance and full release certification still open (see `roadmap.md`, Workstream 7)
- voice and opt-in long-running external deep research remain later extensions, not current completion blockers

## Current Roadmap Position

Per [`roadmap.md`](./roadmap.md), Gamma's current roadmap state is:

- `Phase 1 - Prediction Markets`: complete at a first-pass level
- `Phase 2 - Macro`: paused around 84% in the archived phase roadmap, with Snapshot, Cross-Asset, Rates & Policy, and Events / Regimes as the first-pass checkpoint; the current roadmap has since expanded the live tab to include Trade Partners and Country Compare
- `Phase 3 - Keyboard Navigation & Workspace Customization`: complete
- `Phase 4 - AI Copilot`: paused around 70% in the archived phase roadmap; current Workstream 7 is now approximately 94% toward the clarified end state, with the dedicated workspace, provider streaming, local sessions and artifacts, a closed-loop Operator, temporary working analyses, and same-run approval and recovery complete through Checkpoint 9; the Checkpoint 10 release gate is partially verified
- `Phase 5 - Crypto`: paused around 73%, with a first-pass token explorer, screener, narrative baskets, DEX liquidity view, comparative context, and Copilot support now live
- `Phase 6 - Fundamentals`: archived phase checkpoint paused around 83%; current-roadmap Fundamentals V2 is complete for this pass with six modes, filing inspection, peer/DCF/reverse-valuation workflows, cross-tab handoffs, and reliability coverage
- `Workstream 1A - SITREP`: first-pass locked research-home tab live with cross-domain triage, Bloomberg Television YouTube embed, equities/FX/yields/commodities tables, and explicit provider caveats
- `Workstream 2A - Research Script Workspace`: complete for this pass with a no-network isolated runtime, immutable source/input binding, retained typed outputs, Copilot drafting/materialization, and verified mock/live/disabled paths
- `Workstream 8 - Commodities`: first-pass vertical slice live with sample fallback, optional EIA energy fundamentals, IBKR-built futures curves, curves/spreads/inventory analytics, UI tab, API surface, and Copilot context
- `Workstream 9 - Maritime Intelligence`: paused around 41% (re-based on 2026-12-02; it read 45%) with all five Sealanes modes registered; Live Map and provider boundaries exist, while historical AIS and richer vessel/port/cargo data block deeper analysis
- `Workstream 12 - Ideas`: checkpoints I1-I5 merged (the Idea object and tab, criteria, forward tracking, the quant layer and Python client, Copilot drafts); of the I6 persona audits, retail passed and the quant audit awaits a UI re-score after the Script runtime fix of 2026-11-26

That means the app already has meaningful portfolio/risk/options capabilities, a complete-for-this-pass SITREP entry surface, specialist research surfaces across Equity Research, Strategy Lab, Macro, Prediction Markets, Crypto, Fundamentals, Commodities, and the paused Sealanes prototype, plus an Ideas workspace that ties evidence from those tabs to a written thesis, and a live Copilot workspace and shell layer. Remaining deepening work is tracked as current-roadmap scope.

## Current Roadmap Direction

The current roadmap is organized as parallel workstreams rather than a strict sequence. The intent is to distinguish real dependencies from work that can proceed independently.

The main roadmap buckets are:

- cross-cutting platform work: provider adapters, read-only market-data boundaries, mode-level keybindings, shared cache/provenance behavior, and stronger cross-tab handoffs
- existing-tab hardening passes: Equity Research, Strategy Lab, Macro, IV, Crypto, Fundamentals, and Copilot hardening / extension work
- research-surface deepening: strengthen the existing Commodities and Sealanes workspaces instead of adding another broad domain
- beta readiness: installer, tutorial, first-run setup, mock/demo flows, diagnostics, and friend/family testing polish

The likely feature direction is:

- `Equity Research` and `Strategy Lab`: deepen market overview / tree-map views, scope analysis, comparables, saved equity research, imported return-stream analytics, weighted Gamma object compositions, comparison workflows, and saved/reusable runs while preserving the completed Script isolation boundary
- `Macro`: finish EU/global depth, official-event breadth, policy-path interpretation, and coherence / lead-lag refinement
- `IV`: harden the shipped volatility lab around selectable surface models, skew / term views, Gamma-owned Greeks, realized-vs-implied overlays, Implied Distribution slices, strategy payoff flow, source transparency, history, and cross-tab handoffs
- `Crypto`: add real wallet analytics, stronger pool / transaction monitoring, richer peer and basket comparisons, and later derivatives overlays
- `Fundamentals`: preserve the complete current pass and treat broader non-US filing/reference coverage and consensus-estimate depth as optional expansion
- `Copilot`: finish the Checkpoint 10 acceptance and release gate (native screen-reader acceptance and full release certification are still open); keep voice as a later extension
- `Ideas`: re-score the quant persona audit in the UI now that Script runs complete, then close checkpoint I6
- `Commodities`: deepen the shipped full research tab with historical futures curves, continuous/roll-adjusted mapping, provider-backed spread history, real metals warehouse data, seasonal inventory models, and cross-domain handoffs
- `Maritime Intelligence`: deepen the shipped Sealanes prototype only after historical AIS, port-call/cargo context, durable caching, and provider-quality evidence are available

The important boundary does not change: Gamma can study strategies, market data, vessels, commodities, wallets, options, and companies, and may run isolated research scripts over copied data, but it remains a read-only research environment with no trading, broker/account/wallet mutation, host-code, credential, or unrestricted execution authority.

## Practical Limitations

- IB Gateway is not supported yet
- some live IBKR data paths still depend on entitlements and symbol availability
- TWS market data is useful but session-based, entitlement-dependent, and not a bulk historical warehouse
- portfolio and research analytics depend on overlapping daily histories
- historical FX gaps can force spot-FX fallback
- Macro interpretation is intentionally heuristic and should be read as structured research assistance, not inference certainty
- Prediction Markets currently go deepest on discovery, normalization, and first-pass comparative analysis, not exhaustive microstructure backtesting
- Crypto is currently strongest on token discovery, normalization, and liquidity-aware first-pass comparison, not deep wallet analytics or derivatives overlays
- Fundamentals is strongest on US SEC-native coverage; broader international equities remain future work
- Commodities has a practical first pass with sample curves, optional EIA fundamentals, and IBKR-built futures curves; deeper vendor-grade historical curve storage remains future work
- IV is now a usable volatility-lab first pass, but it is not a full options analytics suite; historical IV/skew storage, richer source/Greek inspection, stronger Realized vs IV history, and broader handoffs remain current-roadmap work

## Running Gamma

The README is no longer mainly an install tutorial, but the basic operator paths still matter.

Setup:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -e .[dev]
copy .env.example .env
```

First-run setup and demo mode:

- On first launch Gamma opens a setup dialog. It can be reopened from `Run setup` on the landing page and from `Settings`. The dialog chooses `Demo` or `Live data`, base currency and (for live data) market-data mode, shows which source each tab will use in each mode, lists optional provider keys and saves the user's SEC EDGAR identity.
- Choices are saved in `<PORTFOLIO_HISTORY_DIR>/setup/setup.json` (default `data/setup/setup.json`; the desktop app uses its app-data directory). API keys are never stored there; they stay in environment variables or `.env`.
- API keys can be typed in the `Data sources` step. Each optional key (Copilot `OPENAI_API_KEY` and the provider keys) has a masked field, and `Save key` writes only the fields that were filled to the `.env` Gamma reads at startup: `GAMMA_ENV_FILE` if set, else `%APPDATA%\com.gamma.shell\runtime\.env` in the installed app, else the repository `.env`. Comments, order and other lines are kept, a repeated assignment of the same name is dropped, and the write is atomic. The value is never shown again or returned by the API; the row shows `Restart to apply` until a restart loads it, and `Restart now` appears below the keys (see In-app restart). Values must be 1-512 visible characters without spaces, quotes, `#`, `$` or backslashes, so `python-dotenv` reads them literally. A system environment variable with the same name still wins over the file. The `.env` is plain text, protected only by the Windows account.
- Precedence is environment or `.env` (`MOCK_DATA`, `BASE_CURRENCY`, `IB_MARKET_DATA_MODE`, `GAMMA_SEC_USER_NAME` / `GAMMA_SEC_USER_EMAIL`) > saved setup > defaults (demo, EUR, delayed). Values fixed by the environment are shown as locked in the dialog. Unset `MOCK_DATA` to let the saved choice decide.
- Switching between demo and live data takes effect after a restart, because the IBKR client and providers are built for one mode. Base currency and market-data mode apply immediately; changing them in `Settings` is now saved too.
- In-app restart: in the desktop app, Setup offers `Restart now` after `Save key` (and whenever a saved key still shows `Restart to apply`) and on the `Setup saved` screen after a demo/live switch or while saved keys are not loaded yet. The Tauri shell closes the backend's stdin; the backend (started with `GAMMA_SHUTDOWN_ON_STDIN_CLOSE=1`) leaves through uvicorn's normal shutdown, giving open requests up to 5 s and running `runtime.shutdown()`. The shell waits up to 20 s before ending it by force, waits for the port to be free, starts it again with the same settings, port and session token, and waits for `/health`; the page then checks `/system/status` and reloads, so every view reads the new backend. If the backend does not come back, a notice shows the exit status and the failure report or stderr tail, the `logs` folder in the app-data folder and `Try again`; the same detail is written to `logs\shell-restart-failure.txt`. Gamma in a plain browser (`npm run dev`) cannot restart its backend: Setup shows no button and says to restart the backend process by hand and reload the page. If the shell process itself dies, the backend sees end-of-file on stdin and shuts down cleanly instead of staying orphaned.
- Demo mode means a sample account, synthetic prices and option surfaces, and sample commodities, maritime and news data. Free public sources (FRED, US Treasury, DB.nomics, Polymarket, Kalshi, CoinGecko, GeckoTerminal, SEC EDGAR) stay live when the network is reachable. Copilot still needs `OPENAI_API_KEY`, or `GAMMA_COPILOT_PROVIDER=mock` for canned demo answers. Listed-market provider lists set in the environment also apply in demo mode: `.env.example` sets `RESEARCH_MARKET_DATA_PROVIDERS=yfinance,ibkr` and `SITREP_MARKET_DATA_PROVIDERS=yfinance`, so Research and SITREP still request Yahoo Finance in demo. Remove those two lines for sample-only histories.
- SEC EDGAR asks automated tools to identify the requester, so Gamma has no default SEC identity. Until the user saves a name and email in Setup (or sets both `GAMMA_SEC_USER_NAME` and `GAMMA_SEC_USER_EMAIL`), Gamma makes no request to sec.gov: Fundamentals routes answer HTTP 428 with `code: sec_identity_missing` and the tab shows a `Set SEC identity` action that opens Setup on that step; Copilot company-name lookup, Script Fundamentals discovery/preview and the SEC press-release RSS feed report the same missing identity instead of failing generically. The identity is sent only in the User-Agent header, to sec.gov and to bls.gov for the Macro release calendar, which blocks automated requests without contact details.
- API: `GET /system/setup` returns the readiness report (key presence only, never key values); `POST /system/setup` saves choices; `POST /system/setup/keys` saves or (with an empty value) removes optional keys in the `.env` and rejects any other variable with 422.

Beta testers:

- `Settings` > `Help` and the landing page open `Getting started`: five short workflows (choosing demo or live data; Sitrep to `Pin to idea`; Fundamentals to Risk through the top-bar ticker; Strategy Lab `Compose Portfolio` to `Open In Risk` to `Attach to idea`; Copilot contexts with Agent and Operator) and a `Privacy` tab.
- `Privacy` says what stays on the computer (preferences and SEC identity, keys in the plain-text `.env`, ideas, research, Copilot conversations, history, caches and saved problem reports in the app-data folder, which uninstalling keeps unless the user chooses to delete application data) and what leaves it (provider requests with the looked-up symbols and that provider's key, the SEC identity to sec.gov and bls.gov only, TWS on the same computer in read-only mode, Copilot prompts and selected context to OpenAI with response storage on by default). Gamma has no accounts, analytics or crash reporting.
- `Settings` > `Help` > `Report a problem` builds a diagnostic report locally (`src/application/diagnostic_report.py`, schema `gamma.diagnostic-report.v1`). It shows the whole JSON before anything else; the tester then copies it or saves it and sends it themselves, because Gamma sends nothing. It contains the app version, platform, data and market-data mode, base currency, IBKR connection status (never the account), Copilot status, which optional keys are set (yes or no), whether an SEC identity exists, per-provider health and call counts, the active tab, the user agent, the last on-screen error and the tester's note. Error messages are cut to 200 characters and stripped of URLs, emails, account ids, key-like values and long numbers; IBKR messages are left out because they can name portfolio contracts. The note keeps its words but loses recognizable keys and tokens. Keys, account ids, positions, portfolio values, the SEC identity and research content are never included. Saved reports go to `<GAMMA_LOG_DIR>/reports` (installed app: `%APPDATA%\com.gamma.shell\runtime\logs\reports`), else `<PORTFOLIO_HISTORY_DIR>/diagnostic_reports` (`data/diagnostic_reports` in development, ignored by git). API: `POST /system/diagnostic-report/preview` and `POST /system/diagnostic-report`.
- The version in reports is `src/version.py`; a test keeps it equal to `pyproject.toml`.

Backend:

```powershell
$env:MOCK_DATA="true"
$env:GAMMA_SESSION_TOKEN="<dev-only random token>"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

Optional live FRED-backed Macro series:

```powershell
$env:FRED_API_KEY="<your key>"
$env:GAMMA_SESSION_TOKEN="<dev-only random token>"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

If one FRED or IBKR FX series fails, Macro skips that series, keeps the remaining snapshot, and returns a provider/reference-specific warning. Provider exception text and credentials are not copied into the user-facing warning.

Optional Commodities EIA enrichment:

```powershell
$env:COMMODITIES_PROVIDER="eia"
$env:EIA_API_KEY="<your key>"
$env:GAMMA_SESSION_TOKEN="<dev-only random token>"
# Optional: set FRED_API_KEY to enrich selected spot/proxy price histories.
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

Without `EIA_API_KEY`, Commodities falls back to the sample provider in demo mode; in live mode it reports the provider as unavailable instead of loading sample data. Provider credentials stay server-side.

Optional Commodities IBKR futures curves:

```powershell
$env:COMMODITIES_PROVIDER="ibkr"
$env:IB_MARKET_DATA_MODE="delayed"
$env:IBKR_COMMODITIES_ENABLED="wti,henry_hub,gold,copper"
$env:IBKR_COMMODITIES_STARTUP_ENABLED="wti"
$env:IBKR_COMMODITIES_BREADTH_ENABLED="__enabled__"
$env:IBKR_COMMODITIES_ON_DEMAND="true"
$env:IBKR_COMMODITIES_CONTRACT_DEPTH="12"
$env:IBKR_COMMODITIES_BREADTH_CONTRACT_DEPTH="2"
$env:GAMMA_SESSION_TOKEN="<dev-only random token>"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

This path requires a running TWS session and futures market-data permissions. Gamma treats `IBKR_COMMODITIES_ENABLED` as the allowed universe, fetches shallow breadth curves for `IBKR_COMMODITIES_BREADTH_ENABLED` roots on the Commodities workspace, and deepens the selected enabled root to `IBKR_COMMODITIES_CONTRACT_DEPTH`. Set `IBKR_COMMODITIES_BREADTH_ENABLED=__enabled__` to request thin curves for every enabled root, or provide a comma-separated subset to reduce market-data-line pressure. Cached selected curves default to 300 seconds, contract discovery defaults to a longer cache, and fallback sample or EIA/FRED records remain visible when IBKR is disconnected, entitlement-limited, stale, or not selected.

Optional Maritime AISstream prototype:

```powershell
$env:MARITIME_PROVIDER="aisstream"
$env:AISSTREAM_API_KEY="<your key>"
$env:AISSTREAM_SAMPLE_SECONDS="6"
$env:GAMMA_SESSION_TOKEN="<dev-only random token>"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

AISstream is treated as partial live AIS only. Gamma samples configured chokepoint bounding boxes, keeps the key server-side, and does not infer cargo, risk, sanctions, routing, or operational labels from the live stream. The live relay `/maritime/live/ws` requires the same session token as the HTTP API (browsers send it as the WebSocket subprotocol `gamma.session.token.<base64url>`, other clients as the `X-Gamma-Session` header) and rejects browser origins other than the Vite and Tauri origins. The relay is off in demo mode and when `MARITIME_PROVIDER` is not `aisstream`.

Frontend:

```powershell
cd frontend
npm install
$env:VITE_API_BASE="http://127.0.0.1:8000"
$env:VITE_GAMMA_SESSION_TOKEN="<same dev-only random token>"
npm run dev -- --host 127.0.0.1 --port 5173
```

Desktop:

```powershell
$env:MOCK_DATA="true"
.\.venv\Scripts\python.exe -m src.desktop_launcher
```

Tauri development:

```powershell
cd frontend
npm install
$env:MOCK_DATA="true"
npm run tauri:dev
```

In development (`npm run tauri:dev` and `src.desktop_launcher`) the shell always starts the repository backend (`.venv` + `python -m src.api.desktop_entry`), even when a packaged backend is left in `src-tauri/target/debug/resources/backend/`. To try the PyInstaller package with `tauri dev`, set `$env:GAMMA_USE_BUNDLED_BACKEND="1"` (the shell reports an error if the package is missing). Release builds always use the packaged backend.

Windows installer (local build, nothing is published):

Requirements: the repository `.venv` with `pip install pyinstaller`, Node dependencies in `frontend/`, and a Rust toolchain (`cargo`). The first release build compiles the Rust shell and takes several minutes.

```powershell
cd frontend
# 1. Package the FastAPI backend with PyInstaller into src-tauri/resources/backend/gamma-backend
npm run backend:package
# 2. Smoke-test the packaged backend: demo mode, temporary folders, and authenticated routes that load
#    the lazily imported modules (portfolio, IV surface, Copilot, Script, Fundamentals 428 without an SEC identity)
npm run backend:smoke -- --skip-build
# 3. Build the NSIS installer (repackages the backend first unless GAMMA_SKIP_BACKEND_PACKAGE=true)
$env:GAMMA_SKIP_BACKEND_PACKAGE="true"
npm run tauri:build
# 4. Smoke-test the release shell without installing it: it must start the packaged backend,
#    load the main window and exit (a release build never falls back to the repository backend)
npm run desktop:smoke:bundle
```

If the splash reports a startup failure, the reason is also written to `logs\shell-startup-failure.txt` in the app-data folder below, next to `backend-failure.txt` and `backend-stderr.log`. A failed in-app restart writes `logs\shell-restart-failure.txt` there. `gamma.log` in the same folder is appended across restarts and records each clean stop (`Gamma desktop backend stopped`); the stdout and stderr logs are rewritten by each start.

`frontend/scripts/installer-lifecycle.ps1` installs the built installer silently, starts the installed app, reinstalls over it (checking that app data survives) and uninstalls it. It changes the machine it runs on, so use it only on a disposable machine. The `Installer smoke (Windows)` workflow (`.github/workflows/installer-smoke.yml`) runs the whole pipeline plus that script on a clean GitHub-hosted Windows runner when a `claude/installer-ci-*` branch is pushed (or manually once the workflow is on the default branch). It uploads only logs and a summary, never the installer.

The installer is written to `frontend/src-tauri/target/release/bundle/nsis/`. The installed app keeps its data, logs and an optional `.env` in `%APPDATA%\com.gamma.shell\runtime`; it never reads the repository `.env`. A tester types API keys in Setup (or sets them as Windows environment variables or in that `.env`; the setup dialog shows the exact path), then uses `Restart now` in Setup or restarts Gamma. Test installs on a separate Windows user account or a virtual machine so the developer `.env` and app data do not leak into the result.

## Validation

Backend:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The backend suite is hermetic: the result depends only on the checked-out tree, so it is the same in the main checkout, in a clean `git worktree` or on a CI runner, and it runs in a few minutes. `tests/conftest.py` enforces this before any application module is imported:

- **No local configuration.** `.env` loading is disabled (`PYTHON_DOTENV_DISABLED=1`, which needs `python-dotenv>=1.2`; subprocesses inherit it), and Gamma settings and credentials exported in the shell (`GAMMA_*`, `IB_*`, `*_API_KEY`, `OPENAI_*`, ...) are removed. The suite then pins an explicit baseline: mock listed-market providers (with a deterministic SPY benchmark derived from the bundled sample histories), mock portfolio and Copilot providers, sample news, maritime and commodities, `BASE_CURRENCY=USD` and `IB_MARKET_DATA_MODE=auto`. A test that needs another value sets it with `monkeypatch`.
- **No local state.** `CACHE_DIR`, `PORTFOLIO_HISTORY_DIR` and edgartools' `EDGAR_LOCAL_DATA_DIR` point to a temporary directory that is deleted after the run, and runtimes built in tests use `tmp_path`. Nothing reads or writes `cache/`, `data/` or `~/.edgar`.
- **No network.** A guard blocks every non-loopback connection (sockets, asyncio, and curl_cffi for yfinance) plus the TWS/IB Gateway ports on loopback. A blocked attempt fails the test with the host it tried, even if the code swallowed the error. The external adapters that mock mode does not replace (FRED, Treasury, Fed/BLS/BEA calendars, DBnomics, Census, EIA, CoinGecko, Polymarket, Kalshi, RSS, SEC EDGAR, the fundamentals summary model) fail immediately, as in a provider outage. A test that needs provider data injects it: a fake fetcher, a stub service, or the deterministic prediction venues and Treasury curve in `tests/offline_fixtures.py`.

Run it with `python -m pytest` from the root of the tree you want to test. `pythonpath = ["."]` in `pyproject.toml` makes `src` import from that tree, even from a worktree that reuses the main checkout's virtual environment:

```powershell
# From a worktree, using the main checkout's virtual environment
C:\path\to\Gamma\.venv\Scripts\python.exe -m pytest
```

Live checks are opt-in. They are marked `@pytest.mark.live_network`, which restores network access, `.env` loading and the shell configuration for that test only:

```powershell
$env:GAMMA_RUN_LIVE_RESEARCH_SCRIPT_SMOKE="true"   # OpenAI Code Interpreter smoke
$env:GAMMA_RUN_LIVE_SCRIPT_E4="true"               # configured Script runtime gate
$env:GAMMA_RUN_LIVE_SCRIPT_E4_LIFECYCLE="true"     # full Script lifecycle with live providers
.\.venv\Scripts\python.exe -m pytest -m live_network
```

Frontend and desktop checks:

```powershell
cd frontend
npm run check
npm run typecheck
npm run test
npm run build
npm run desktop:check
npm run backend:smoke
npm run desktop:smoke
```

`npm run check` runs `svelte-check --threshold error` over the `.svelte` and `.ts` files, tests and Playwright harnesses included, and must report 0 errors. `npm run typecheck` (`tsc --noEmit`) does not read `.svelte` files, so it cannot replace it. Types that other files import from a component go in its module script (`<script module lang="ts">`), not in the instance script.

The Rust shell has unit tests for the in-app restart (clean stop, forced stop, restart on the same port with the same token, failure with log paths). They start real child processes by re-running the test binary:

```powershell
cd frontend
cargo test --manifest-path src-tauri/Cargo.toml
```

`frontend/e2e/backend-restart.spec.ts` covers `Restart now` in the browser with the desktop shell stubbed.

The supported desktop compile validation path remains:

```powershell
cd frontend
npm run desktop:check
```
