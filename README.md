# Cardio Replacement Planning (Horizon 7.0 AT)

Purpose: This file is a focused planning workspace for replacing cardio.html with a version designed for the new Horizon 7.0 AT treadmill and app-connected workflow.

## Why replacement is needed

The current cardio page worked for the previous budget treadmill, but the new Horizon 7.0 AT adds capabilities and integration patterns that the existing page was not designed around.

## New treadmill and ecosystem context

- Treadmill: Horizon 7.0 AT
- Incline range: up to 15%
- Incline granularity: 0.5% increments
- App integration: @Zone app (currently being tested)
- Standardized ecosystem: can connect to a wider app ecosystem
- Marketing integrations shown on machine: Peloton and Apple GymKit
- Sensor status: chest heart-rate monitor is now in active use
- Current chest monitor: Wahoo chest strap

## Current focus scope

For now, planning and development should focus on @Zone because it is free and currently in active use.

Modes tested so far:

- Pace
- Manual - Time
- Manual - Calories
- THR

## Known @Zone data limitations today

The @Zone visualizations currently show trends but not enough labeled detail for precise time-aligned analysis.

- Incline graph is visible, but there is no clearly labeled time axis
- Incline settings appear visible, but exact time-at-incline is unclear
- Heart-rate graph is present, but there is no labeled time axis
- Speed is not shown as a labeled time series in the graph
- Post-session summary appears to provide aggregate values only:
	- Average speed
	- Distance
	- Total time
	- Calories
	- Average heart rate

Practical impact:

- Cannot reliably calculate exact duration at each incline from graph view alone
- Cannot perform robust time-matched speed/HR/incline analysis without extra capture
- Trend interpretation can become subjective if data quality is not explicitly tracked

## Field validation update (2026-12-26): THR + chest strap

Observed session details:

- Mode: THR in @Zone
- Programmed duration: 30 minutes total
- Warm-up + cool-down structure: 2 minutes each (4 minutes total)
- Effective target-HR block: 26 minutes
- Target heart rate setpoint: 105 bpm
- HR control band observed: speed adjusted to stay within about +/-5 bpm of target
- Incline: manually set to 11% and held for full session
- Max speed cap set before start: 2.6 mph
- Session summary values reported on treadmill/@Zone:
	- Average speed: 2.2 mph
	- Average heart rate: 102 bpm
- Heart-rate source comparison:
	- Chest source: Wahoo chest strap
	- Observation: treadmill HR read lower than chest strap by about 1 to 30 bpm, with variable spread

Design clarity for the upcoming cardio tracking system:

1. Session configuration inputs are required.
	- Store explicit setup fields (total duration, warm-up, cool-down, target HR, target band, incline, speed cap), not only session outcomes.
	- This supports accurate derived metrics like `targetDurationMin` (26 out of 30 in this test).

2. Control signal and physiology signal must be separated.
	- Treadmill/@Zone HR appears to drive speed behavior during THR.
	- Chest strap should be tracked as the preferred physiology reference for analysis.
	- Record both sources without collapsing them into one HR field.

3. Sensor disagreement should be first-class data.
	- A 1-30 bpm difference is large enough to distort zone compliance scoring if not explicitly captured.
	- Add discrepancy fields per session (minimum, maximum, and stability).

4. THR mode requires fixed-load and dynamic-load context together.
	- Incline was fixed at 11% while speed changed under the 2.6 mph cap.
	- Tracking only averages would hide how the control loop behaved.

5. Duration should be split for analysis.
	- Track `totalDurationMin` and `targetDurationMin` separately so warm-up/cool-down does not inflate zone work minutes.

Recommended schema additions (v1.1):

- `modeConfig.totalDurationMin`
- `modeConfig.warmupMin`
- `modeConfig.cooldownMin`
- `modeConfig.targetDurationMin`
- `modeConfig.targetHrBpm`
- `modeConfig.targetBandBpm`
- `modeConfig.inclinePct`
- `modeConfig.speedCapMph`
- `summary.avgSpeedMph`
- `summary.avgHrBpmMachine`
- `summary.avgHrBpmChest`
- `hrComparison.diffMinBpm`
- `hrComparison.diffMaxBpm`
- `hrComparison.stability`
- `hrComparison.notes`

## Input design decision (2026-12-26): THR workflow preference

User workflow update:

- Previous cardio page workflow required manual treadmill HR entry every 2 minutes.
- Current THR workflow in @Zone removes that manual burden because speed is auto-adjusted to keep HR within about +/-5 bpm of target.
- Directional decision: @Zone THR is expected to become the primary treadmill app selection.

Planned input section A: session settings (pre-session)

Required labeled inputs:

- Time (min)
- Target Heart Rate (bpm)
- Max Speed Limit (mph)

Behavior requirement:

- Keep the last entered values and surface them as suggested defaults for the next session.
- User can accept suggestions as-is or overwrite per session.

Planned input section B: post-session summary

Required labeled inputs:

- Total Distance (miles)
- Total Time (min)
	- UI note for this field: includes warm-up and cool-down time (2 minutes each in current THR behavior).
- Total Calories (kcals)
- Completion Percent
- Ave Speed (mph)
- Ave HR (bpm)

Design implication:

- Store both `totalTimeMin` and derived `targetTimeMin` so progression analysis reflects true target-work minutes rather than full program duration.

## Replacement page design goals

1. Build around what is reliably available now.
2. Support optional entry for unavailable but useful values.
3. Keep data model resilient to future app changes or app switching.
4. Prepare now for chest-strap HR quality improvements.
5. Keep daily workflow fast enough to use consistently.

## Proposed data model (v1)

Use a two-layer model for each workout:

- Session summary layer (always available)
- Segment layer (manual or semi-manual until better export/API is available)

### Session summary fields (high confidence)

- Date
- Start time (optional)
- Mode (Pace, Manual - Time, future modes)
- Total duration
- Total distance
- Calories
- Average speed
- Average heart rate
- Notes (sleep, hydration, stress, fasting/fed, etc.)

### Segment fields (best effort)

- Segment order
- Segment duration (if known)
- Incline setting
- Speed setting (if known)
- Heart-rate snapshot/average (if known)
- Data quality flag (exact, estimated, unknown)

### Data quality strategy

Where uncertainty exists, values should be tagged:

- exact: directly observed/recorded
- estimated: inferred from graph/memory
- unknown: unavailable

This prevents false precision while preserving usefulness.

## Chest strap integration plan

Now that chest monitor data is available:

- Track HR source (chest vs machine/app)
- Capture pairing method (machine or app)
- Add quick quality check field: signal stable (yes/no)

Expected benefit:

- Better HR reliability for zone compliance and trend analysis

## Analysis outputs to support first

Prioritize outputs that still work well with summary-only sessions:

- Sessions per week and minutes per week
- Time by mode (Pace, Manual - Time, etc.)
- Session-level trends:
	- Average speed trend
	- Average HR trend
	- Distance trend
- Coarse efficiency indicators:
	- Distance per minute
	- Distance per average HR

When segment quality improves, add:

- Time-at-incline distribution
- Time-at-speed distribution
- HR response by incline block

## UX requirements for replacement page

- Fast logging flow (target: less than 2 minutes per session)
- Explicit data quality indicators
- Clear separation of measured vs estimated values
- Import/export support (JSON first, CSV optional)
- Extensible mode taxonomy for future training modes/apps

## Migration approach

1. Keep cardio.html intact during planning.
2. Build replacement as a separate page first.
3. Backfill a small sample of recent @Zone sessions into new schema.
4. Verify charts remain useful with summary-only data.
5. Add segment logging helpers only after summary workflow is stable.

## Open questions

- Does @Zone expose any export format not yet discovered (CSV/JSON/TCX/FIT)?
- Is there a replay/scrub view with timestamp labels?
- Is speed available anywhere beyond average speed summary?
- Does the treadmill console show per-minute splits that can be copied?
- Will chest-strap pairing expose richer historical HR detail in @Zone?

## Strategy log (agreed so far)

This section records strategies already discussed so decisions are not lost and can be implemented in phases.

### Strategy 1: summary-first tracking is still useful now

Use the app as a planning and medium-quality tracking tool even with current graph limitations.

- Treat summary fields as primary truth (time, distance, calories, avg speed, avg HR).
- Use trend analysis at session level first.
- Avoid over-claiming minute-level findings when timestamps are missing.

### Strategy 2: screenshot-assisted reconstruction

Session screenshots can recover useful values, but only partially replace missing exports.

- Reliable from screenshots: summary metrics and visible endpoint settings.
- Limited from screenshots: precise minute-by-minute timeline.
- Rule: screenshot-derived segment timing should be marked as estimated unless timing is externally controlled.

### Strategy 3: dual-device chest strap capture

If the chest monitor supports simultaneous connections, run two streams at once.

- Stream A: @Zone for treadmill control/session workflow.
- Stream B: a second app/device to capture timestamped HR and export data.

Expected outcome:

- Resolves major HR timeline gap.
- Enables stronger zone-minute, drift, and recovery analysis.

Validation checklist:

1. Pair chest strap to treadmill/@Zone.
2. Pair strap to second logging app/device.
3. Run a 15-minute test session.
4. Confirm export format includes timestamps (CSV/FIT/TCX or equivalent).
5. Compare duration and average HR across both systems.

### Strategy 4: pre-scripted incline timing

Design workouts with incline changes at predefined minute marks to make incline timing known even when @Zone graph axes are unlabeled.

- Use a fixed incline script with exact block times.
- Keep speed constant when testing incline response.
- Keep incline constant when testing speed response.
- Use interval timer alerts to trigger changes precisely.
- Log timing misses when a change is late/early.

Confidence tags for execution quality:

- exact: change made on cue.
- near-exact: within about 15-20 seconds.
- estimated: larger timing drift or uncertain timing.

### Strategy 5: confidence tagging across all uncertain fields

Continue using field-level confidence labels:

- exact
- estimated
- unknown

This protects analysis quality and prevents false precision while preserving useful records.

### Strategy 6: phase implementation order

Priority order based on current constraints:

1. Summary-first logging workflow.
2. Strategy 4 (pre-scripted incline timing) for controlled sessions.
3. Strategy 3 (dual-device chest HR capture) as soon as chest strap is available.
4. Segment-level analytics expansion after data quality improves.

## Current next-step task list

- [ ] Validate one dual-device chest-strap test session (treadmill/@Zone + second HR logging app).
- [ ] Validate one pre-scripted incline session with exact minute-mark changes.
- [ ] After both validations, decide which template fields are stable enough to freeze.

## Future app interoperability

Design schema to allow imports from:

- Horizon-compatible partner apps
- Apple/GymKit-related ecosystems (if device support changes later)
- Other standards-friendly treadmill apps

## Implementation phases

### Phase 0: planning and schema lock

- Finalize fields and quality flags
- Define file format version (cardio_v2)

### Phase 1: minimal replacement page

- Summary-only logging
- Mode selector
- Summary-metric trend charts
- JSON backup/import

### Phase 2: segment-aware logging

- Optional segment rows
- Segment quality tagging
- Incline/speed distribution charts when data is available

### Phase 3: sensor-aware enhancements

- Chest-strap metadata capture
- Improved HR analytics
- Zone compliance scoring

### Phase 4: multi-app readiness

- Adapter/import pipeline for alternate apps
- Unified schema mapping layer

## Implementation update (2026-12-26): THR page reached Phase 4 prep

Shipped in `thr-cardio.html` today:

- JSON backup and restore with import preview (`merge` or `replace`).
- Quick KPI analytics for total sessions, last-7-day volume, and completion behavior.
- Weekly visual trend chart (4-week and 8-week windows) plotting:
	- Target HR
	- Achieved HR from the session summary average HR value
- Weekly trend rows table synced to the 4-week and 8-week chart window.

Later update from same day:

- THR input and logic for separate chest/machine average HR values were removed.
- Reason: treadmill display does not provide machine average heart rate, so those extra fields add friction without reliable source data.

Design clarity gained from this phase:

1. Weekly trend direction is visible from core summary data without extra manual overhead.
2. The workflow stays aligned to data that is consistently visible during/after THR sessions.
3. Current schema changes remain backward compatible with existing saved rows.

What remains for full "multi-app readiness" phase:

- Adapter/import pipeline for external app formats (CSV/FIT/TCX if available).
- Schema mapping layer for cross-app normalization.

## Definition of success

Replacement is successful when:

- Daily logging is easier than current workflow
- Trends are still clear with imperfect source data
- Confidence/uncertainty is explicit
- Chest-strap data fits without schema redesign
- Future app switching does not require historical data rewrite
