# IntelliGaze Studio — Simple

V8 detector with the original direction-only interface plus an optional
double-blink click. Training recordings are included in `training_v8.json` and
loaded automatically. No retraining is required if electrode placement and
signal quality remain consistent.

## Run on Windows
Extract the entire ZIP, close Arduino Serial Monitor, connect Arduino and
double-click `start.bat`. Or install `requirements.txt` in your existing Python
environment and run `python main.py`.

Select the COM port, Connect, **Test gestures**, look straight for a second and
test each direction. Start control only after checking detection. Stop control
or press Esc while the application is focused. The PyAutoGUI corner fail-safe
remains enabled. Use an appropriately isolated body-connected acquisition setup.

## Controls
Train CENTER, LEFT, RIGHT, UP, DOWN, and (for clicking) DOUBLE BLINK. Advanced
sensitivity and timing settings are collapsed by default. Load training accepts
V5–V8 exports. Export JSON writes a single bundle containing training plus the
live event diagnostics.

**New person (clear training)** backs the current file up to
`training_backup_<date>_<time>.json` and clears every recording, the blink
profile and the thresholds, so the next person calibrates from scratch rather
than being averaged with the previous one.

## Calibrating a new person on the spot (no tools needed)
1. Connect, then **New person (clear training)**.
2. **Train CENTER**, then **LEFT, RIGHT, UP, DOWN** (thresholds set themselves).
3. **Train DOUBLE BLINK**: on each GO, look at the centre dot and blink twice,
   firmly, like a double-click. The log reports blinks found per trial.
4. Read the **SELF-TEST** line it prints, e.g. *"double blink recognised in 5/5
   training trials; 0 false clicks in 25 other recordings"*.
5. **Verify accuracy** with "Blink click" ticked: it now prompts DOUBLE BLINK as
   well as the four directions, and scores strictly.

## Blink click
Tick **Blink click (double blink = left click)** on the main window, after
**Train DOUBLE BLINK**. A double blink issues a left click at the cursor. A single
blink never clicks: spontaneous blink rate is 15–20/min.

Why training is needed. On the live session of 2026-12-07 deliberate double
blinks were read as RIGHT/LEFT and only 2 clicks were ever confirmed. Two causes,
both measured from `events_log.json`:
- **Blinks leak into the horizontal channel.** Ordinary blinks put 0.1–0.25x of
  their A1 amplitude onto A0; firm, deliberate blinks (A1 300–470 counts) put
  0.36–0.81x — enough to cross the LEFT/RIGHT thresholds. Genuine horizontal
  gestures are the other way round (A0 is 2.3–10x A1).
- **The blink detector had fixed limits** — A0 under 65 counts, lobes under
  240 ms, whole blink under 400 ms — which a firm blink exceeds, so the very
  blinks made to click were rejected.

What changed:
- The blink detector accepts A0 up to a per-person **leak ratio** x A1.
- During a blink, a LEFT/RIGHT candidate is discarded as **crosstalk** when its
  A0 peak is within that ratio of A1 **and** A0 tracks the A1 waveform
  (|r| >= 0.75). The correlation condition keeps a real gaze shift made during a
  blink: a RIGHT training trial with a hard blink measured r = -0.49 and still
  fires RIGHT. Over the banked session this removes 17 blink-driven LEFT/RIGHT
  outputs; replay of the 90 training trials is unchanged.
- With blink click on, a direction decided while a blink is in progress (or a
  first blink awaits its second) is **held** until that resolves; if it becomes a
  double blink, the held direction is dropped and only the click is sent.
- **Train DOUBLE BLINK** measures the person's blink size, lobe and gap
  durations, leak ratio and blink-to-blink interval, then sets the detector
  limits from them. It replays the person's other recordings to pick the
  double-blink window and minimum blink size that keep true clicks while
  avoiding false ones, and reports the result. The profile is saved in
  `training_v8.json` and reloaded automatically.

In **Test gestures** mode a double blink is logged and shown as
`CLICK (preview)` but **no click is sent**. Advanced: *Double window ms*, *Max
lobe gap ms* (both set by blink training) and *Click cooldown ms* (default
1500 ms).

## Thresholds are set by training, automatically

**"Auto-set thresholds from training" is ticked by default**, on the row under the
Train buttons. After every training batch, and whenever you Load training, each
direction's threshold is derived from the gesture amplitudes just recorded. No
manual tuning and no external tooling is needed. "Calibrate now" re-runs it on
demand; untick the box to hold thresholds by hand.

The **baseline was always automatic** (median of the first 250 samples, then
leaky drift tracking) and is unchanged. Only the thresholds needed wiring up.

Why this was necessary: `learn()` only ever produced `max(35, 2*noise+1)`, which
on a clean signal (measured resting noise ~8-10 counts) pins to its 35 floor for
every direction and carries no information about gesture size -- and
`Controller` never read that value anyway. Training therefore only ever
determined the four polarity **signs**, which is why adding trials appeared to
change nothing. Thresholds now come from `engine.suggest_thresholds`: half of the
20th-percentile peak for that direction, floored at 4x the resting noise, so
nearly every genuine gesture clears it while staying clear of the noise floor.

Measured on a 75-record set: LEFT 77, RIGHT 69, UP 72, DOWN 50, against gesture
peaks of 215/206/187/191 and a resting noise floor of ~9 counts -- a 3x margin.

## Command-line testing: live.py

No GUI, and **no mouse movement unless you ask for it**.

    python live.py --list                 list serial ports
    python live.py                        live monitor, 60 s
    python live.py --trained              use thresholds derived from training
    python live.py --port COM4 --secs 30
    python live.py --mouse                also move the cursor
    python live.py --guided               GUIDED ACCURACY TEST
    python live.py --guided --reps 5

The monitor prints a rolling state/baseline/deviation line and one line per
event, accepted or rejected with its reason, then a summary.

`--guided` prompts for each direction in turn, records what the detector emitted
during each prompt window, and prints a per-direction hit/wrong/miss table with
a confusion matrix. **This is the only way to obtain a true accuracy figure**:
the stored event log holds every decision but never the user's intent, so on its
own it can only ever yield an acceptance rate.

## Processing
Five-sample moving average; independent A0/A1 polarity rules; sustained
threshold excursions; 450 ms observation; competing-channel arbitration at a
1.35× margin; conservative bipolar vertical rejection; 150 ms neutral rearm;
300 ms same-direction and 1500 ms opposite-direction guards; 70 pixel smoothstep
animation over 150 ms. Default thresholds LEFT 65, RIGHT 65, UP 65, DOWN 55 ADC
counts.

The five-sample average at 250 Hz places spectral nulls at exactly **50 Hz and
100 Hz**, which is what makes detection possible: rest-time interference on A1
measures roughly 200 ADC counts peak-to-peak, about three times the detection
threshold. **This ties the design to 50 Hz mains regions**; on 60 Hz mains the
hum is not notched and will swamp the thresholds.

No global timed action lockout. Shared neutral rearm and event observation still
introduce delay. The opposite guard also suppresses intentional quick reversals.
Bipolar rejection may still reject genuine vertical movements and cannot reject
all blinks.

**Bipolar veto scope.** A bipolar A1 excursion suppresses only the *vertical*
candidate. It previously suppressed every candidate, discarding a valid
LEFT/RIGHT command whenever a blink coincided with a horizontal gesture.
Re-scoring the 515 banked live events recovered **28 commands** (17 RIGHT, 11
LEFT) — 14.3% of the 196 stored bipolar vetoes, 5.4% of all events. Horizontal
gestures bleed into A1 routinely: accepted LEFT/RIGHT events show a median A1
deviation of 52.8 counts against the 35-count screening level.

## Storage
`training_v8.json` holds records, model and settings only. Live diagnostics now
go to `events_log.json`, **capped at the 400 most recent events**; they
previously accumulated without limit inside the training file and had grown to
63% of it. Both files are written compactly rather than pretty-printed. Training
is saved **once per gesture batch** instead of once per trial, so serialisation
no longer stalls the UI thread mid-training. Legacy inline events are migrated
to the diagnostics file automatically on first run.

## Verification
Reproduce with the project's own Python environment:

    python -m py_compile main.py controller.py engine.py blink.py rescore.py
    python test_replay.py training_v8.json      # replay regression
    python rescore.py training_v8.json          # offline re-scoring harness

Measured on the current 60-record training set:

- `test_replay.py`: **51/60 pass, 9 failures, 4 extra actions.** The failures
  are **pre-existing** — an A/B replay of the previous global-veto classifier
  against the current one gives byte-identical results on all 60 records. An
  earlier README claimed "5/5 for each, zero extra actions"; that no longer
  describes this training set and should not be quoted.
- These are reused training trials, not an independent accuracy estimate:
  `learn()` was fitted on the same records. There is no held-out set.
- Blink safety replay over all 60 records (6.0 min of signal, containing no
  deliberate double blinks): **0 false clicks**, 2 single blinks detected, and
  **0 direction outcomes changed** by arming blink click.
- `rescore.py` reports the stored-vs-rescored outcome distribution. Lockout
  events are excluded from its accounting because the inter-event guards live in
  `Controller.feed`, not in `classify()`, and cannot be replayed per-window.

**Not yet verified on hardware:** the double-blink hit rate after blink
training. Train DOUBLE BLINK prints a self-test on the person's own recordings,
and Verify accuracy measures it live; synthetic end-to-end tests (blinks shaped
like the logged ones, with 50 Hz hum) give CLICK for trained long, leaky double
blinks that the old fixed limits missed, and leave all four directions intact.
Windows GUI rendering and physical hardware behaviour have not been exercised
in the environment these numbers were produced in.

## Full-screen demonstration
Start control opens a separate full-screen window with live raw and filtered ADC
readings, baseline, deviation, direction indicators, last accepted gesture and
event count. When blink click is armed, a telemetry strip shows blink and click
counts plus the last blink's gap, lobe durations, span and peak. Escape (while
focused) or Stop control returns to the main window. Mouse control is active in
the demonstration. Test gestures remains in the original window.
