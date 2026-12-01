# Macro Policy Path Depth Spec

## Goal

Deepen Phase 2 Macro `Rates & Policy` so it moves beyond a single front-end path proxy into a more explicit policy-expectation layer, while staying within Gamma's current read-only and public-data architecture.

This implementation is intentionally a transparent **meeting ladder proxy**, not a futures-implied policy curve. The roadmap already states that the current Macro layer is proxy-based and that `Rates & Policy` should gain richer policy-expectation depth before new modes are added.

## Scope

This change extends the existing `MacroRatesPolicySummary` payload and `Rates & Policy` UI with:

1. A structured meeting-ladder section derived from:
   - current policy rate / proxy,
   - current front-end rate proxy,
   - current schedule of upcoming policy meetings.
2. Ladder-level metrics:
   - meetings in window,
   - implied cumulative change,
   - average change per meeting,
   - projected terminal policy rate.
3. Per-meeting rows showing:
   - meeting title and date,
   - projected implied policy rate by that meeting,
   - incremental move assigned to that meeting,
   - cumulative move through that meeting.
4. UI copy that states the methodology and limitation clearly.

## Shipped State

The current implementation now includes, in addition to the original meeting-ladder proxy:

1. A policy-expectation overlay derived from linked public prediction-market contracts.
2. Compact expectation metrics covering:
   - linked contract count,
   - qualitative easier/tighter bias,
   - average contract probability,
   - average recent repricing.
3. UI framing that places the linked-contract set beside the front-end path proxy rather than treating it as a substitute for a derivatives curve.
4. Explicit caveat copy that the linked-contract layer is text-mapped and qualitative.

This means `Rates & Policy` now answers two separate but related questions:

- what the current front-end rates proxy implies about the path,
- whether linked public policy contracts are leaning the same way, the other way, or are mixed.

## Non-Goals

- No claim that the ladder is a market-implied OIS or fed-funds-futures curve.
- No new paid market-data dependency.
- No new Macro mode.
- No notebook hooks or AI Copilot work.

## Current Limitations

- The meeting ladder is still a deterministic proxy built from the current front-end gap, not an implied OIS/futures curve.
- The ladder assumes an equal move at every meeting inside the front-end tenor, so it cannot show a front-loaded path. On 2026-12-01 it priced about +9 bps for the December 2026 FOMC, while the linked contracts in the 2026-11-05 audit implied about +20 bps for December.
- It assumes zero term premium and zero basis between the front-end instrument and the overnight policy rate. The `Per 10 bps basis` metric states how far a 10 bps error moves the per-meeting estimate: about ±1 bps on the US 2Y tenor, about ±9 bps on the EU 3M tenor, where Euribor normally trades a few basis points over €STR.
- Linked policy contracts are categorized heuristically from public titles and topics; they are a qualitative overlay, not meeting-specific pricing.
- EU coverage remains lighter than US coverage and currently depends on available public policy-calendar coverage.
- This layer should be interpreted together with the broader Macro coherence and event-study outputs, not as a standalone policy model.

## Method

### Inputs

- Policy-rate series already used by `Rates & Policy`
- Front-end rate series already used by `Rates & Policy`
- Upcoming policy meetings already exposed by the macro events adapter

### Derivation (tenor-consistent, since 2026-12-01)

The first pass spread the whole gap evenly across the next two to four meetings that happened to be visible in the snapshot's first 12 calendar events. With CPI, jobs and GDP releases in between, that was often two FOMC meetings, so a 2Y-versus-Fed-Funds gap of +73 bps was placed entirely on December and January (GUA-20261105-6). A 2Y yield describes the average policy rate over two years, not over two meetings.

1. Read the front-end yield as the average policy rate expected over its tenor `H`: 730 days for the US 2Y Treasury, 91 days for the EU 3M rate.
2. Compute the gap `G = front yield - current policy rate` in basis points.
3. Collect every policy decision inside `(now, now + H]` from the full official calendar, not the snapshot's first 12 events. Two-day ECB meetings (Day 1 and Day 2) count as one decision, dated on the last day. If the published calendar ends before `H`, assume further meetings at eight a year after the last published one. The summary states how many were published and how many were assumed.
4. Assume an equal move `d` at each of those `M` meetings, each held until the end of the tenor. For meeting times `t_k`, the average policy rate over the tenor is the current rate plus `d * W`, where `W = sum_k (1 - t_k / H)`. Setting that equal to the front yield gives `d = G / W`.
5. Rows show the next published meetings, at most four: step `d`, cumulative `k * d`, implied rate `current + k * d`.
6. Metrics: `Meetings to {tenor}` (`M`), `Move / meeting` (`d`), `Per 10 bps basis` (`10 / W`, the shift in `d` from a 10 bps error in the assumed zero basis or term premium) and `Rate at {tenor}` (`current + M * d`).
7. Withhold the ladder with a stated reason when no meeting falls inside the tenor, or when `W < 0.25`, which happens when the only meetings sit at the very end of the tenor and `d` would be many times the gap.
8. Inside the ±25 bps band that the Path Proxy reads as a hold, the headline says so instead of naming a direction.

### Why this method

- It uses existing normalized inputs.
- It is deterministic and easy to explain.
- It is consistent with what the front-end instrument measures: a tenor-long average, so a 2Y gap is spread over about 16 meetings, not over the next two.
- It creates explicit policy-path depth without pretending to have a true derivatives curve.
- It preserves Gamma's current roadmap bias toward reusable analytics and provenance-aware transformations.

## Data Model Changes

Add:

- `MacroPolicyMeetingPathRow`
- `MacroPolicyMeetingPathSummary`

Extend `MacroRatesPolicySummary` with:

- `meeting_path: MacroPolicyMeetingPathSummary | None`

## UI Changes

Inside `Rates & Policy`, add a new `Meeting Ladder` panel below the existing `Path Proxy` block.

Panel contents:

1. Headline and summary
2. Compact metrics row
3. Table of upcoming meetings
4. Research-focus note

Copy should explicitly say the ladder:

- spreads the current front-end gap across upcoming meetings,
- is a research aid,
- should be interpreted alongside linked policy contracts and the curve.

## Region Behavior

- `US`: use Fed Funds, 2Y Treasury, and upcoming FOMC meetings.
- `EU`: use ECB policy proxy, 3M rate proxy, and policy-category events if available.
- `Global`: continue to reuse US-first coverage rules already present in Macro V1.

## Provenance

Each meeting-ladder row should carry:

- `source_provider`
- `retrieved_at`
- `origin`
- `transformation_note`

The transformation note should state that the row is a meeting-ladder proxy derived from the current front-end gap and scheduled policy meetings.

## Testing

Backend:

- snapshot contains `meeting_path`
- ladder metrics are populated
- meeting rows are ordered and cumulative values step correctly
- API serializes the new structure
- the gap is spread over every meeting inside the tenor, including assumed ones, when only two meetings are among the snapshot's 12 events (expected values computed independently)
- two-day ECB meetings collapse into one decision, and nearby dates do not chain into one
- the ladder is withheld with a reason when no meeting, or only a late one, falls inside the tenor
- the FOMC parser keeps each year when the Fed's page splits panels across lines and lists past years between the current and next year

Frontend:

- `Rates & Policy` renders the meeting-ladder section
- metrics and per-meeting rows appear
- research-focus copy is visible

## Follow-On Work

After this lands, the next Macro follow-on should be:

1. denser event windows,
2. better coherence / lead-lag interpretation,
3. later replacement of the proxy ladder with a richer meeting-path source if one is selected.
