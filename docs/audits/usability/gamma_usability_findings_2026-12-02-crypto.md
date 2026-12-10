# Gamma Usability Findings — 2026-12-02 (Crypto)

Date: 2026-12-02, 17:20–17:30 Europe/Madrid (CET, UTC+1)<br>
Audience: future AI agents and contributors improving Gamma<br>
Mode: focused, one surface (Crypto). This is the first usability audit that exercised Crypto; the coverage ledger listed it as unverified.<br>
Data: live public providers, no IBKR (Crypto does not use it). CoinGecko public API without a key for markets, detail and history; GeckoTerminal for DEX pools.<br>
Mission (from the coverage ledger): verify one venue-specific liquidity or relative-performance dislocation with chain and pricing basis.

## Audit Setup

- `main` at 80bee38. Backend `uvicorn src.api.main:app` on 127.0.0.1:8011 with the repo `.env` and `MOCK_DATA=false`, no TWS connection; Vite on 127.0.0.1:5174, driven in the in-app browser at 1440×900.
- Modes exercised: Overview (screen, layer treemap, basket board, flow proxy leaders), Deep Dive (PEPE: price, chart, relative context, profile), Flows & Liquidity (PEPE pool tape, concentration, flow leaderboard), and the synthetic basket (BTC 45% / ETH 35% / SOL 20%, 30 days, benchmark BTC).
- Outside tools: direct reads of Gamma's API (`/crypto/workspace`, `/crypto/tokens/pepe`, `/liquidity`, `/flow`, `/history`, `/crypto/portfolio`) and of the public sources (`api.coingecko.com/api/v3/coins/markets`, `/coins/pepe`, `/coins/{id}/market_chart`; `api.geckoterminal.com/api/v2/networks/eth/tokens/{address}/pools`) within the same few minutes.
- Not exercised: Copilot crypto context (it spends API credit), keybindings, the light theme.

## What Matches Its Source

- **Market data.** For BTC, ETH, SHIB, PEPE, Figure HELOC and NEAR, price, market cap, 24H volume, 24H change and the markets 7D change match CoinGecko's `/coins/markets` within the two minutes between the two reads (for example BTC 59,573 vs 59,519; PEPE 3.44e-06 in both).
- **DEX liquidity.** Pool reserves match GeckoTerminal exactly (PEPE / WETH on Uniswap V2: 22,784,986 USD in both). The derived figures recompute: reserve / 24H DEX volume 35.21x (25.2M / 0.716M), top pool share 90.4%, reserve / market cap 1.7%, DEX share of spot volume 0.3% (0.716M / 251M).
- **Synthetic basket.** 30-day return −23.53% against −23.55% recomputed from CoinGecko daily histories as a buy-and-hold of the stated weights; benchmark BTC −22.38% against −22.43%. Concentration HHI 0.365, effective positions 2.74 and weighted market cap 619B USD follow from the weights.

The numbers Gamma fetches are right. What is wrong is how it classifies tokens, and therefore what its narrative and layer views claim.

## Findings

1. **P1 — GUA-20261202-1: "Layer 1 / 2 / 3" are market-cap tiers, not blockchain layers.**
   - The layer treemap puts USDT, USDC, DAI, XAUT and PAXG (tokenized gold), BUIDL (a tokenized fund), SHIB and PEPE (memes), and UNI and AAVE (DeFi) under "Layer 2". It puts Figure HELOC (a tokenized credit asset), LEO and WBT (exchange tokens) and DOGE under "Layer 1". Deep Dive reads PEPE as "Ethereum / Layer 2", although PEPE is an ERC-20 on Ethereum.
   - On the same screen, the Basket Board's "Layer 2" (CoinGecko's category, 7.3B USD) and the treemap's "Layer 2" group (which contains USDT at 173.2B USD) are two different things with one name.
   - Root cause: `/coins/markets` carries no categories, so `_infer_layer_bucket` (`src/application/crypto_service.py`, lines 1091–1106) falls back to rank and size: rank ≤ 15 is "Layer 1", ≤ 80 "Layer 2", ≤ 180 "Layer 3", and stablecoins above 1B USD are "Layer 2".
   - Acceptance: a layer label comes only from real category or platform data; otherwise the token is unclassified. If size tiers stay, they are named as size tiers.
   - Status: Fixed on 2026-12-02. A layer now comes only from layer data: membership in CoinGecko's Layer 1, Layer 2 or Layer 3 category (its member list), the token's own categories, or Gamma's curated layer list. The rank, size and stablecoin rules are gone, and a token without layer data is unclassified ("Other" in the treemap, "Unclassified" in Deep Dive). The fallback layer baskets, used when CoinGecko's categories fail, follow the same rule. Live after the fix (default screen, 80 tokens): 28 Layer 1, 4 Layer 2 and 48 Other. USDT, USDC, XAUT, PAXG, Figure HELOC, UNI, AAVE, LEO and WBT are unclassified, Mantle and Arbitrum are Layer 2, and PEPE's Deep Dive reads "Ethereum / Unclassified". The classification follows CoinGecko's categories, so DOGE, which runs its own chain but is not in CoinGecko's Layer 1 category, is unclassified too. Table rows no longer fall back to "Unknown chain" or "Cross-sector" when a token has no layer.
2. **P1 — GUA-20261202-2: narrative screens and baskets hold only the top three names of each category.**
   - The "Meme" narrative screen returns DOGE, SHIB and M. PEPE, rank 53 at 1.4B USD and listed in CoinGecko's "Meme" category, is absent, and in the default screen it has no narrative at all.
   - Root cause: membership comes from each basket's `top_tokens` (CoinGecko's top three per category) or from keyword matches against categories, which the markets list does not carry (`_narrative_labels_for_token`).
   - Acceptance: membership from the category's own member list, or the screen says it lists only the category's top three.
   - Status: Fixed on 2026-12-02. Each narrative basket carries its category's member list from `/coins/markets?category=…` (the top 250 by market cap; a full page is marked as capped), and membership checks that list before the top three and the token's own categories. Without a CoinGecko key the public API answered 429 after about five calls in a row, so a screen load fetches at most two new lists, the filtered narrative first and then the layers, and keeps them for 24 hours. Until a list loads, the screen says which narratives still count only their top three names, and a filtered screen says that it lists only three. Detail, comparison and search use stored lists only. With `COINGECKO_API_KEY` set, every list loads at once. Live after the fix: the Meme screen lists 15 tokens instead of 3, including PEPE, BONK, WIF, TRUMP and FLOKI. Basket-relative figures in Deep Dive (7D and 30D gap, market-cap ratio) still aggregate only the basket's top three names.
3. **P1 — GUA-20261202-3: the "AI" narrative matches inside words.**
   - The keyword `"ai"` is tested as a substring of the normalized category text, so "BNB Ch**ai**n Ecosystem" tags any BNB Chain token as AI. PEPE's Deep Dive and Flow Signal therefore compare it with the AI basket ("Pepe is smaller than the AI basket proxy…") instead of Meme.
   - Root cause: `_NARRATIVE_KEYWORDS` and the `keyword in category` test in `src/application/crypto_service.py` (lines 27–36 and 1064). Short keywords such as `"l1"` and `"l2"` share the risk.
   - Acceptance: whole-word or exact category matching.
   - Status: Fixed on 2026-12-02. Each narrative maps to a CoinGecko category by its id (`artificial-intelligence`, `meme-token`, `layer-3-l3`…). Keywords are a fallback for a missing id and, like the keywords tested against a token's categories, match whole words only. Before, the basket choice was right only by market-cap order: "Chain Abstraction" also contains "ai" and ranked just below the AI category. Live after the fix: no BNB Chain token carries the AI label (only NEAR and Bittensor do on the default screen), and PEPE's Deep Dive compares it with the Meme basket ("Pepe is smaller than the Meme basket proxy…").
4. **P2 — GUA-20261202-4: sub-cent prices render as $0.00.** SHIB (3.65e-06), PEPE (3.44e-06) and HTX read "$0.00" in the token table, and PEPE's Deep Dive headline price and 24H range read "$0.00" and "$0.00–$0.00". The price chart's axis shows the same prices correctly (0.000004–0.000005). Acceptance: significant-figure formatting for small prices.
   - Status: Fixed on 2026-12-03. Prices below one cent keep four significant figures ($0.00000344), prices up to 5 USD up to four decimals and higher prices two, in both token tables, Deep Dive's price and its 24H range. No digits are added beyond what CoinGecko sends. Live: PEPE reads $0.0000034 (CoinGecko sends 3.4e-06), SHIB $0.00000356, BONK $0.00000211, and PEPE's 24H range $0.0000031–$0.00000347.
5. **P2 — GUA-20261202-5: two different 7D changes for the same token.** Overview and the screen use CoinGecko markets' `price_change_percentage_7d_in_currency` (PEPE +1.82%). Deep Dive, Flow Signal and Quick Take use the coin detail's `price_change_percentage_7d` (PEPE +3.87%, shown as "+4.0%"), read the same minute. Neither view says which basis it shows. Acceptance: one definition across the tab, or each figure labeled with its basis.
   - Status: Fixed on 2026-12-03 with one definition. The two figures are separate CoinGecko computations. The coin detail's `price_change_percentage_7d` and its `price_change_percentage_7d_in_currency.usd` are the same number, and both differ from the markets list's `price_change_percentage_7d_in_currency` read the same minute (PEPE −2.43% against −2.32% on 2026-12-03), so switching the detail field would not have helped. Deep Dive, the comparisons and the Copilot context now take price, market cap, FDV, volume, the 24H high and low and the 24H/7D/30D changes from the markets-list row the screen loaded in the last 20 minutes. Chain, contract, categories and profile still come from the detail, and the chart footnote says which fields come from where. A token without a recent row keeps the detail's figures, with a footnote naming that basis. Basket members outside the screen load in one markets request instead of one detail request each. Live: PEPE's Deep Dive 7D reads −2.3%, the same value (−2.3228%) as its screen row.
6. **P2 — GUA-20261202-6: flow rankings and the screen score favour stablecoins.** Flow Proxy Leaders, the Flow Leaderboard and "Top Flow Name" are led by USDT, USDC, USD1, U and USDG, and USDT has the highest screen score (85.2). Their turnover measures settlement use, not research flow. Acceptance: stablecoins and tokenized cash or funds are excluded from flow and score rankings, or shown in their own group.
   - Status: Fixed on 2026-12-03, a little wider than the acceptance: tokenized gold and stocks are left out too, since their price follows an off-chain asset.
     - Stablecoins and tokenized assets get no screen score, so a score sort puts them last. They are left out of Flow Proxy Leaders, the Flow Leaderboard and Top Flow Name.
     - Each flow table's header says how many it leaves out. In the token tables these rows read "Stablecoin" or "Tokenized asset", with the score N/A.
     - Membership comes from CoinGecko's Stablecoins and Tokenized Assets member lists, which the screen fetches after the layer lists and keeps for 24 hours. A token's own stablecoin categories count too ("Stablecoin Issuer", which groups governance tokens such as AAVE, does not).
     - Until both lists load, Gamma uses its own list of the largest ones, checked on 2026-12-03, and the header says so.
     - Tokenized Assets covers funds, credit, gold and stocks. It does not include wrapped BTC or ETH (checked on 2026-12-03).
     - Live: the 40-token screen leaves out 9 stablecoins and 5 tokenized assets, and NEAR now leads both flow tables and Top Flow Name.
7. **P2 — GUA-20261202-7: templated prose contradicts itself when flow data is missing.** BTC's Quick Take reads "Bitcoin shows unavailable flow; liquidity looks unknown and unknown; DEX share versus headline spot volume is unclear; buy and sell counts are balanced." Acceptance: when flow is unavailable, say so once, with the reason, and infer nothing else.
   - Status: Fixed on 2026-12-03. With no matched pool, the summary is one sentence with the reason, for example "No DEX flow reading for Bitcoin: it has no token contract for a DEX lookup, and the pool search found no BTC pair." With pools but no trades, it says that instead. Otherwise it lists only the measures it has, and a balanced count states the buy share. The comparison summaries and the screen rationale follow the same rule: a missing figure reads "unavailable", never "similar" or "0.00x". Unit tests cover each case. On 2026-12-03 BTC's pool search did match pools, so the no-pool sentence was not seen live; DOGE read "Dogecoin shows balanced DEX flow; liquidity looks distributed and deep; …; buys are 47.8% of tracked trades, close to balanced."
8. **P2 — GUA-20261202-8: a venue-specific price dislocation cannot be checked (the mission).**
   - The Pool Tape shows reserve, 24H volume and buy/sell counts per pool, but no per-pool price or pricing basis, so the user cannot compare a venue's price with the aggregate.
   - The API's per-pool `base_token_price_usd` is the pool's base token price. For "ARRKY / PEPE" on Uniswap V2, where PEPE is the quote token, it is ARRKY's 4.68e-07, about 86% below PEPE. Any consumer that reads it as PEPE's venue price would see a false dislocation.
   - Acceptance: a per-pool price of the selected token, taken from the side of the pair it is on, with its deviation from the aggregate price.
   - Status: Fixed on 2026-12-03.
     - The Pool Tape has a Price column: the selected token's price in each pool, taken from its side of the pair, with its deviation from CoinGecko's aggregate price.
     - The side comes from the contract address, or from the symbol when the token has no contract. A price matched only by symbol says "symbol match", and a pair with the symbol on both sides gets no price ("pair side unclear").
     - A deviation of 2% or more is marked. It is measured against the screen's markets snapshot, so up to 20 minutes of timing difference is included.
     - GeckoTerminal's per-pool 24H change belongs to the base token, so it is kept only when the selected token is the base. Copilot's pool context carries the same price fields.
     - Live: "ARRKY / PEPE" now reads PEPE's $0.000003275 (−3.4% against the aggregate) instead of ARRKY's 4.45e-07. PEPE's other pools read between −1.8% and +0.9%.
9. **P3 — GUA-20261202-9: Deep Dive's category chips repeat "Meme"** (the narrative label and CoinGecko's category).
   - Status: Fixed on 2026-12-03: a category that repeats a narrative label already shown is dropped, ignoring case. Live: PEPE shows "Meme" once.
10. **P2 — GUA-20261202-10: a CoinGecko rate limit turns Crypto's token requests into HTTP 500.** Found on 2026-12-02 while verifying findings 1–3.
    - Selecting a token sends the detail, history, liquidity, flow and comparison requests at once. Four of them call `get_token_detail`, and nothing shares one in-flight CoinGecko request, so a single selection can spend five or more of the public API's few calls a minute. The comparison also fetches the detail of basket members that are not in the screen.
    - When CoinGecko answers 429 and nothing is cached, the route raises and returns 500 without CORS headers, so the browser reports CORS errors and the panels fail. Seen for DOGE and USDT on 2026-12-02.
    - Acceptance: one detail request per token at a time; a provider 429 becomes a visible rate-limit state that serves the stored value when there is one.
    - Status: Fixed on 2026-12-03.
      - Simultaneous requests for the same item share one provider call: one lock per cache key, in both the CoinGecko and GeckoTerminal adapters.
      - When the provider fails, Gamma serves the stored copy with a note ("CoinGecko is rate-limiting requests (HTTP 429); showing the copy stored at … UTC."), shown in the Crypto header notes.
      - If the detail has no stored copy, Deep Dive falls back to the screen's market row and says which fields are missing.
      - Otherwise every Crypto route answers 503 with a readable reason (and `Retry-After` for a rate limit) instead of a 500 without CORS headers.
      - Live: selecting DOGE sent the five requests at once and made one CoinGecko detail request, where before up to four were made.
      - The 429 path was not provoked live, to avoid spending the public quota on purpose. Unit and API tests cover it, including the CORS header on the 503.
11. **P2 — GUA-20261203-1: BTC's DEX liquidity counts pools of other tokens named BTC.** Found on 2026-12-03 while verifying finding 8.
    - Bitcoin has no contract, so its pools come from GeckoTerminal's search, matched by symbol.
    - The three largest are Solana "BTC / USDC" pools priced 19% to 49% above Bitcoin's aggregate price. They hold about $2.29B of the $2.35B reserve attributed to BTC, and the flow summary calls BTC's DEX liquidity "distributed and deep".
    - The matcher also accepts any pair name containing "BTC /", so "cirBTC / WBTC" and "kBTC / WBTC" count toward BTC. Since finding 8 these show "pair side unclear", because neither side is BTC.
    - Acceptance: a search-matched pool counts toward the totals only when one side of the pair is exactly the token's symbol and its price agrees with the aggregate within a stated tolerance. Excluded pools stay visible with the reason.
    - Status: Fixed on 2026-12-10.
      - A pool from the symbol search counts toward the DEX totals only when one side of the pair is exactly the token's symbol and its price is within 10% of CoinGecko's aggregate. Pools found by contract always count, so a real dislocation in the token's own pools stays visible.
      - Excluded pools are returned apart with their reason: "price more than 10% from the aggregate", "neither side is BTC", "both sides read DOGE", or no price to check. A warning gives the count by reason.
      - The Pool Tape lists them after the counted pools, in the secondary text colour, with "not counted: <reason>" under the network. Its header gives the count ("thorchain | 9 not counted").
      - When every search-matched pool is excluded, the flow summary says the search found no pool that is verifiably the token, instead of reading flow from the excluded ones. Copilot's liquidity context carries the excluded count.
      - Live on 2026-12-10, BTC: 3 pools count ($20.9M reserve, THORChain and Tron). 9 are left out: three Solana "BTC / USDC" pools at +32% to +65% ($2.24B), and six pairs such as "cirBTC / WBTC" with no BTC side. The flow summary now reads "highly concentrated and fragile" instead of "distributed and deep".
      - DOGE: 8 pools count within 1.4% of the aggregate, and "DOGE / DOGE" is left out. PEPE (contract lookup): all 8 count, unchanged.
      - Checked in the dark and light themes.

## Unconfirmed Observation

- In the Portfolio workspace, typing "Crypto" in the tab search and pressing Enter left the Risk tab on screen. Risk was already open from an earlier session, so this may be a silent no-op for a tab that lives in the other workspace rather than a wrong navigation. Not reproduced.

## Mission Result

Partially met. Chain and pricing basis are visible for PEPE: Ethereum, contract `0x6982…1933`, eight matched pools, 90.4% of reserves in one Uniswap V2 pool, DEX volume 0.3% of reported spot volume. All pools in which PEPE is the base token price within about 1% of CoinGecko's aggregate (3.41e-06 to 3.45e-06 against 3.44e-06), so no real dislocation was found. The one apparent outlier is the base-token artefact in finding 8. Relative performance against a narrative basket could not be judged, because PEPE was compared with the AI basket (finding 3) and the Meme basket holds three names (finding 2).

## Suggested Order

Findings 1–3 first: they make the layer treemap, the narrative screens and the relative-context reads wrong while every input number is right. They were fixed on 2026-12-02 (see each status). Findings 4 to 10 were fixed on 2026-12-03. Finding 11, found while verifying 8, was fixed on 2026-12-10: search-matched pools of other tokens named BTC no longer count toward BTC's DEX totals. Crypto's Copilot context should be exercised next, since it carries the same labels, market basis and pool prices.
