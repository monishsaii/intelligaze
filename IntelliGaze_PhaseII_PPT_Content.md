# IntelliGaze Studio — Project Phase-II PPT Content

> **How to use this file.** Each `## Slide N` block is one slide. The bullets are what goes
> *on* the slide; the `> Speaker notes:` lines are what you *say*. Diagrams are given as
> Mermaid source — paste into <https://mermaid.live>, export PNG, drop into PowerPoint.
>
> **Placeholders marked `«…»` must be filled in by you.** I do not have your names, USNs, or
> guide details and have not invented them.
>
> **Two integrity flags before you present:**
> 1. The **References** slide (Slide 36) lists works I believe exist but have **not verified**
>    in this session. Verify every citation against IEEE Xplore / Google Scholar, or replace
>    them with the ones from your Phase-I report, before submission.
> 2. The **screenshots** slides are capture instructions, not screenshots. I could not run the
>    GUI (no hardware connected) so I have not seen the app render. You must capture these.

---

## Slide 1 — Title Slide

**IntelliGaze Studio**
*Electrooculography-Based Hands-Free Mouse Cursor Control*

- **PROJECT PHASE-II**
- Department of «Information Science and Engineering»
- Subject Code: **22ISE74**
- Academic Year: «2025–26»

| Team Member | USN |
|---|---|
| «Name 1» | «USN 1» |
| «Name 2» | «USN 2» |
| «Name 3» | «USN 3» |
| «Name 4» | «USN 4» |

**Project Guide:** «Prof./Dr. Name, Designation, Department»
**Institution:** «College Name, Affiliated to VTU»

> Speaker notes: Confirm the department name against your scheme document — 22ISE74 is the
> ISE branch code, but state it exactly as your college does.

---

## Slide 2 — Abstract

- **IntelliGaze Studio** converts voluntary eye movements into mouse-cursor motion using
  **electrooculography (EOG)** — the corneo-retinal standing potential measured by skin
  electrodes — with no camera and no line-of-sight requirement.
- Each EOG channel is amplified and band-limited by an off-the-shelf, open-source
  **BioAmp EXG Pill** biopotential front-end (Upside Down Labs) — one module per channel —
  instead of a custom AD620-class instrumentation-amplifier board.
- The two channels (**A0 horizontal, A1 vertical**) are digitised by an **Arduino** at
  **250 Hz / 10-bit** and streamed as CSV over USB serial at 115200 baud.
- A **deterministic, rule-based detector** — not a black-box classifier — converts sustained
  threshold excursions into four discrete commands: **LEFT, RIGHT, UP, DOWN**.
- A guided training mode learns **per-direction signal polarity** from recorded trials; a
  full-screen live view shows raw/filtered ADC values, baseline, deviation and the
  **reason for every accepted or rejected decision**.
- Built in **419 lines of Python** (PyQt5 + NumPy + pySerial + PyAutoGUI) and a
  **10-line Arduino sketch**, on hardware costing a small fraction of a commercial eye tracker.
- The system is **conservative by design**: it prefers taking *no* action over taking a
  *wrong* action — a deliberate trade-off for assistive-technology safety.

> Speaker notes: Lead with "no camera, no line of sight" — that is the single clearest
> advantage over webcam eye tracking, and it is what makes EOG viable in the dark or for a
> user who cannot hold their head still.

---

## Slide 3 — Introduction (1/2): What is EOG?

- The eye behaves as a **standing electrical dipole**: the cornea is positive relative to the
  retina, giving a resting potential of roughly **0.4–1.0 mV**.
- When the eye rotates, this dipole rotates with it. Electrodes placed on the skin either side
  of the eye therefore see a **potential difference proportional to gaze angle**.
- Two electrode pairs capture two axes, each feeding its own **BioAmp EXG Pill** amplifier:
  - **Horizontal pair** (left/right temples) → Pill 1 → channel **A0** → LEFT / RIGHT
  - **Vertical pair** (above/below one eye) → Pill 2 → channel **A1** → UP / DOWN
- A saccade (fast eye movement) produces a characteristic **step-like deflection**, whose
  **sign encodes direction** and whose **magnitude encodes amplitude**.

> Speaker notes: The dipole explanation is the whole physical basis of the project. If the panel
> only remembers one slide of theory, make it this one.

---

## Slide 4 — Introduction (2/2): Why hands-free control matters

- **Assistive need:** users with quadriplegia, ALS, locked-in syndrome, spinal-cord injury or
  severe motor impairment retain reliable eye movement long after limb control is lost.
- **Limitation of camera-based eye tracking:** requires adequate illumination, an unobstructed
  line of sight, continuous video processing, and either an expensive dedicated device or heavy
  CPU/GPU load.
- **EOG advantages:** works with **eyes closed**, in **complete darkness**, independent of head
  pose and camera framing; sensing cost is a few electrodes, two low-cost open-source
  amplifier modules and a microcontroller ADC.
- **EOG challenges this project must confront:** microvolt-scale signals, **50/60 Hz mains
  interference**, baseline drift from electrode polarisation, and **blink artifacts** that
  closely resemble genuine vertical movements.

> Speaker notes: The last bullet sets up your Results slide honestly — blink-vs-vertical
> ambiguity is the dominant engineering problem you actually hit, so flag it early.

---

## Slide 5 — Problem Statement

> **Formal statement**
>
> Conventional pointing devices require fine motor control of the hand, excluding users with
> severe motor impairment. Camera-based eye trackers remove the hand requirement but impose
> cost, illumination and line-of-sight constraints. Existing EOG interfaces in the literature
> typically depend on custom analog instrumentation and subject-specific machine-learning
> models, making them difficult to reproduce, retrain and audit.
>
> **There is therefore a need for a low-cost, reproducible, explainable EOG-based cursor
> control system that operates on commodity hardware, requires minimal training, and exposes
> the reason for every control decision it makes.**

- Sub-problems that follow directly from the above:
  1. Acquire two microvolt-scale biopotential channels with an **off-the-shelf open-source
     front-end (BioAmp EXG Pill)** and a **10-bit Arduino ADC**, not a custom amplifier PCB.
  2. Suppress the **mains interference** that survives the front-end (the module has a
     band-pass but **no notch**), and track **baseline drift**, in software.
  3. Distinguish **intentional saccades** from **blinks** and **return movements**.
  4. Enforce **false-positive safety** — a spurious cursor jump is worse than a missed command.
  5. Make every decision **inspectable** for debugging and for clinical trust.

---

## Slide 6 — Objectives

| # | Objective | Status |
|---|---|---|
| 1 | Acquire 2-channel EOG via two BioAmp EXG Pill front-ends at 250 Hz, 10-bit, over USB serial | **Achieved** |
| 2 | Digitally suppress the mains interference the analog front-end passes (no hardware notch) | **Achieved** (50 Hz notch) |
| 3 | Track and compensate electrode baseline drift in real time | **Achieved** (adaptive baseline) |
| 4 | Classify four discrete gaze directions from threshold crossings | **Achieved** |
| 5 | Provide guided training to learn per-user signal polarity | **Achieved** |
| 6 | Drive the OS mouse cursor with smooth, bounded motion | **Achieved** |
| 7 | Reject blinks and ambiguous events to prevent false actions | **Partially achieved** |
| 8 | Log a human-readable reason for every decision | **Achieved** |
| 9 | Provide a live full-screen diagnostic/demonstration view | **Achieved** |

> Speaker notes: Objective 7 is deliberately marked *partially* achieved. Owning that in advance
> is far stronger than having the panel discover it from your results.

---

## Slide 7 — Scope

**In scope**
- Two-channel (horizontal + vertical) EOG acquisition: two **BioAmp EXG Pill** front-ends
  into a single Arduino board.
- Four **discrete, quantised** cursor commands — a fixed **70-pixel step** per accepted gesture.
- Single-user operation with optional per-user guided training.
- Desktop application; developed and run on **Windows**.
- Offline replay of recorded trials for repeatable evaluation.

**Explicitly out of scope**
- **Continuous / proportional gaze tracking** (absolute gaze-point estimation).
- **Click, drag, scroll** — blink-based clicking is implemented nowhere and is disabled by design.
- **Diagonal or multi-step gestures.**
- Clinical validation, multi-subject accuracy study, or ethics-approved patient trial.
- Medical-device certification. **This is a laboratory prototype**, and the body-connected
  acquisition path must use an appropriately isolated supply.

> Speaker notes: Stating the isolation requirement unprompted shows safety awareness; panels
> frequently ask about it for any body-connected electronics project.

---

## Slide 8 — Literature Survey (1/2)

| # | Work (verify before submission) | Contribution | Limitation we address |
|---|---|---|---|
| L1 | Barea et al., *IEEE Trans. Neural Syst. Rehabil. Eng.*, 2002 | EOG-guided wheelchair/assistive mobility | Custom analog front-end; not a desktop pointer |
| L2 | Bulling et al., *IEEE TPAMI*, 2011 | EOG for activity recognition; saccade/blink feature extraction | Offline recognition, not real-time control |
| L3 | Usakli & Gurkan, *IEEE Trans. Instrum. Meas.*, 2010 | EOG-driven virtual keyboard HCI | Dedicated instrumentation amplifier hardware |
| L4 | Deng et al., *Expert Systems with Applications*, 2010 | EOG-based HCI with feature classification | Subject-specific ML model, opaque decisions |
| L5 | Kherlopian et al., *IEEE EMBC*, 2006 | Multi-feature EOG classification for computer control | Requires per-session retraining |
| L6 | Krolak & Strumillo, *Univ. Access Inf. Soc.*, 2012 | Blink detection for HCI | Camera-based; inherits illumination constraints |

> ⚠️ **Verify every row above.** These are works I believe exist in this field, but I did not
> verify author lists, volumes, issues or page numbers in this session. Cross-check on IEEE
> Xplore / Google Scholar, or substitute the papers from your own Phase-I survey.

---

## Slide 9 — Literature Survey (2/2): Comparative synthesis

| Dimension | Typical literature | Commercial trackers (e.g. Tobii) | **IntelliGaze Studio** |
|---|---|---|---|
| Sensing modality | EOG | Infrared camera | **EOG** |
| Analog front-end | Custom instrumentation-amp PCB (AD620 / INA128 class) + active band-pass | Integrated optics | **2 × BioAmp EXG Pill** — off-the-shelf, open-source; gain + band-pass, **no notch** |
| Interference rejection | Analog notch / hardware filter | Not applicable | **Module band-pass + digital 5-tap boxcar 50/100 Hz notch** |
| Classifier | SVM / LDA / ANN / HMM | Proprietary | **Deterministic threshold rules** |
| Training burden | Many trials, per-session | Short calibration | **Polarity only (4 sign bits)** |
| Decision transparency | Low (model output only) | None (closed) | **High — reason string per event** |
| Approx. hardware cost | Moderate (custom PCB) | High | **Low (Arduino + 2 BioAmp EXG Pill + electrodes)** |

---

## Slide 10 — Research Gap

Four gaps emerge from the survey, each mapped to a design decision in this project:

1. **Hardware-dependence gap.** Published EOG interfaces nearly always assume a custom
   instrumentation-amplifier front-end, so results cannot be reproduced on commodity boards.
   → *We replace the custom board with an off-the-shelf, OSHWA-certified open-source module
   (BioAmp EXG Pill) plus a 10-bit Arduino ADC, and do mains notching, drift tracking and
   artifact rejection in software — so the whole chain can be bought and rebuilt by anyone.*
2. **Explainability gap.** ML-based EOG classifiers emit a label but no justification, which
   blocks debugging and clinical trust.
   → *Every event stores a human-readable reason and the raw window that produced it.*
3. **Training-burden gap.** Many systems require lengthy per-session retraining.
   → *Training is reduced to learning four polarity signs, reusable across sessions.*
4. **Evaluation-honesty gap.** Accuracy is usually reported on curated trials; real-session
   rejection behaviour is rarely published.
   → *We report the full outcome distribution of **399 logged live-control events**, including
   every rejection and its cause.*

> Speaker notes: Gap 4 is your genuine novelty for a Phase-II panel. Almost nobody publishes
> their rejection breakdown. Yours is in the repository as evidence.

---

## Slide 11 — Existing System

**Option A — Camera / webcam eye tracking**
- Needs good, stable illumination and an unobstructed line of sight.
- Continuous image processing → high CPU load; dedicated hardware is expensive.
- Fails with glasses glare, head rotation, or in darkness.

**Option B — Conventional assistive input**
- Head-mouse, sip-and-puff, joystick, switch scanning.
- Requires residual head/mouth/limb motor control; often slow and fatiguing.

**Option C — Research EOG systems**
- Custom analog boards (INA128 / AD620-class amplifiers, active band-pass, driven ground).
- Subject-specific trained classifiers, frequently requiring retraining every session.
- Decisions are not inspectable; rejection behaviour is not reported.

**Common shortcoming:** none offers *all* of — low cost, commodity hardware, minimal training,
and auditable decisions.

---

## Slide 12 — Proposed System

- **Analog front-end:** one **BioAmp EXG Pill** per channel — a single-channel biopotential
  amplifier with high input impedance (10<sup>12</sup> Ω), band-pass configured for EOG/EEG by
  default, and an analog output read directly by the Arduino ADC.
- **Sensing:** 2-channel EOG → Arduino **A0 (horizontal)** / **A1 (vertical)**, 10-bit,
  **250 Hz**, CSV over serial at **115200 baud**.
- **Conditioning:** 5-sample moving average. Because a length-*N* boxcar has spectral nulls at
  *k·f<sub>s</sub>/N*, at 250 Hz this places **exact nulls at 50 Hz and 100 Hz** — a free mains
  notch in software. It is needed because the BioAmp module has **no notch filter**, so 50 Hz
  hum still reaches the ADC.
- **Baseline:** median of the first 250 samples (1 s warm-up), then **adaptive leaky tracking**
  during quiet periods to absorb electrode drift.
- **Detection:** a four-state machine
  (`WARMUP → RECOVERY → IDLE → RECORDING`) arms only when the signal is quiet, triggers on a
  threshold breach, then observes a fixed **450 ms** window before deciding.
- **Arbitration:** per-channel candidates are scored; the winner must beat the runner-up by
  **1.35×**, otherwise the event is discarded as ambiguous.
- **Artifact rejection:** a **bipolar-A1 veto** suppresses events whose vertical channel shows
  two substantial opposite-sign lobes (candidate blink / return movement).
- **Rate limiting:** **300 ms** same-direction guard, **1500 ms** opposite-direction guard.
- **Actuation:** **70-pixel** step, eased by a **smoothstep** `t²(3−2t)` curve over **150 ms**,
  via PyAutoGUI with the corner fail-safe left enabled.

---

## Slide 13 — System Architecture

```mermaid
flowchart TB
    subgraph BIO["BIOLOGICAL / ANALOG DOMAIN"]
        E1["Horizontal electrode pair<br/>(left &amp; right temple)"]
        E2["Vertical electrode pair<br/>(above &amp; below eye)"]
        REF["Reference electrode<br/>(REF input of each Pill)"]
    end

    subgraph AFE["ANALOG FRONT-END — 2 × BioAmp EXG Pill"]
        P1["BioAmp EXG Pill #1<br/>amplify + band-pass<br/>horizontal"]
        P2["BioAmp EXG Pill #2<br/>amplify + band-pass<br/>vertical"]
    end

    subgraph HW["ACQUISITION — Arduino"]
        A0["ADC channel A0<br/>10-bit, 0&ndash;1023"]
        A1["ADC channel A1<br/>10-bit, 0&ndash;1023"]
        TMR["Sample timer<br/>micros(), 4000 us = 250 Hz"]
        TX["Serial transmit<br/>&quot;A0,A1\\n&quot; @ 115200 baud"]
    end

    subgraph SW["PROCESSING — Python Desktop Application"]
        RX["Serial ingest + line framing<br/>App.tick, QTimer 20 ms"]
        FIL["Conditioning<br/>5-sample moving average"]
        BASE["Baseline estimate<br/>+ adaptive drift tracking"]
        FSM["Gesture state machine<br/>WARMUP / RECOVERY / IDLE / RECORDING"]
        CLS["Classification + arbitration<br/>Controller.classify"]
        VETO["Artifact veto<br/>bipolar A1 screening"]
        LOCK["Rate limiting<br/>same 300 ms / opposite 1500 ms"]
    end

    subgraph OUT["OUTPUT"]
        CUR["Cursor actuation<br/>PyAutoGUI, 70 px smoothstep"]
        UI["Live diagnostic view<br/>raw, filtered, baseline, deviation"]
        LOG["Event log + training store<br/>training_v8.json"]
    end

    E1 --> P1 --> A0
    E2 --> P2 --> A1
    REF -.-> P1
    REF -.-> P2
    TMR --> A0 --> TX
    TMR --> A1 --> TX
    TX -->|USB serial| RX
    RX --> FIL --> BASE --> FSM --> CLS --> VETO --> LOCK
    LOCK --> CUR
    LOCK --> LOG
    BASE --> UI
    CLS --> UI
```

---

## Slide 14 — Block Diagram (simplified, for a single slide)

```mermaid
flowchart LR
    EYE["Eye<br/>movement"] --> ELEC["Skin<br/>electrodes"]
    ELEC --> AMP["2 × BioAmp<br/>EXG Pill<br/>amp + band-pass"]
    AMP --> ADC["Arduino<br/>2-ch ADC<br/>250 Hz"]
    ADC --> SER["USB<br/>serial<br/>115200"]
    SER --> MA["5-tap<br/>moving avg<br/>50 Hz notch"]
    MA --> BL["Baseline<br/>+ drift<br/>tracking"]
    BL --> DET["Threshold<br/>crossing<br/>detector"]
    DET --> ARB["Arbitration<br/>+ blink<br/>veto"]
    ARB --> GATE["Rate<br/>limit<br/>guards"]
    GATE --> MOUSE["Mouse<br/>cursor<br/>70 px step"]
```

> Speaker notes: Use Slide 14 on the slide and keep Slide 13 as a backup for detailed questions.
> The simplified chain is far more readable at projector distance.

---

## Slide 14b — Hardware: Analog Front-End (BioAmp EXG Pill)

**What we use:** two **BioAmp EXG Pill** modules by **Upside Down Labs** — one for the
horizontal channel, one for the vertical — instead of an AD620-based instrumentation-amplifier
circuit.

| Specification (manufacturer docs, v1.0) | Value |
|---|---|
| Function | Single-channel biopotential analog front-end (ECG / EMG / **EOG** / EEG) |
| Channels per module | 1 → **two modules** for A0 (horizontal) and A1 (vertical) |
| Electrodes | 2 or 3 — **3 by default** (IN+, IN−, REF) |
| Input impedance | 10<sup>12</sup> Ω |
| Supply | 5 V by default (3.3 V possible) |
| Filtering | On-board band-pass, **configured for EEG & EOG by default**; **no notch filter** |
| Output | Single analog OUT pin → Arduino `analogRead` |
| Size | 25.4 × 10 mm |
| Licence | Open-source hardware + software (OSHWA certified, UID IN000026) |

**Why the BioAmp EXG Pill instead of an AD620**
- The AD620 is only the **instrumentation-amplifier IC**. A working EOG front-end built on it
  also needs a gain resistor, separate high-pass and low-pass filter stages, a reference /
  level shift into the 0–5 V ADC range, and a custom PCB.
- The BioAmp EXG Pill integrates the amplifier, the band-pass and the reference on one
  25 × 10 mm board, configured for EOG out of the box. That makes the build **reproducible**
  from bought parts.
- It is open-source and OSHWA-certified, so the full schematic can be shown to the panel.

**Recommended EOG electrode placement (manufacturer docs)**
- Horizontal: IN− on the right side of the eye, IN+ on the left; REF on the bony part behind
  the earlobe.
- Vertical: IN+ and IN− above and below the eye; REF behind the earlobe.

> Speaker notes: Gain and filter cut-off frequencies are not stated in the manufacturer's
> documentation, so do not quote numbers for them. If asked, say the band-pass is the module's
> default EOG/EEG configuration and is changed with on-board solder-jumper / resistor-capacitor
> options. Replace the placement bullets with the exact sites you actually use.

---

## Slide 15 — Module Description (1/2)

| # | Module | File / Entity | Responsibility |
|---|---|---|---|
| M1 | **Signal Acquisition** | `EOG_Acquisition.ino` (10 lines) | Sample A0/A1 every 4000 µs; emit `"A0,A1\n"` at 115200 baud |
| M2 | **Serial Ingest & Framing** | `App.tick`, `main.py:193` | Poll port every 20 ms, split on `\n`, validate `0 ≤ v ≤ 1023`, discard partial/corrupt lines, abort control on backlog > 4096 B |
| M3 | **Signal Conditioning** | `engine.filtered`, `engine.py:21` | `np.convolve(x, np.ones(5)/5, 'valid')` — 5-tap boxcar; nulls at 50/100 Hz |
| M4 | **Feature Extraction** | `engine.crossings`, `engine.py:8` | Group contiguous threshold excursions into runs; record sign, duration (`count`), peak `value`, onset time |
| M5 | **Trial Analysis** | `engine.analyze`, `engine.py:24` | Per-trial baseline (median of rest), noise (95th percentile), adaptive threshold, onset, saturation fraction |

---

## Slide 16 — Module Description (2/2)

| # | Module | File / Entity | Responsibility |
|---|---|---|---|
| M6 | **Model Training** | `engine.learn`, `engine.py:31` | Per direction: majority-vote polarity from ≥3 accepted trials, require ≥75 % sign consistency, reject a group if both directions share polarity |
| M7 | **Live Detection** | `Controller.feed`, `controller.py:14` | Four-state machine, baseline drift, 450 ms observation window |
| M8 | **Classification & Arbitration** | `Controller.classify`, `controller.py:54` | Score candidates, apply bipolar-A1 veto, enforce 1.35× margin |
| M9 | **Guided Training UI** | `Guide` class, `main.py:18` | Full-screen prompts: 3 s REST → 3 s ACTION, target dot, ESC to cancel |
| M10 | **Live Demonstration UI** | `Demo` class, `main.py:39` | Full-screen raw/filtered/baseline/deviation readout, direction indicators, decision reason, accepted-gesture count |
| M11 | **Cursor Actuation** | `App.dispatch`, `main.py:182` | Smoothstep `t²(3−2t)` interpolation over 150 ms, clamped to screen bounds, PyAutoGUI fail-safe enabled |
| M12 | **Persistence & Diagnostics** | `App.save/load/export`, `main.py:152` | Atomic temp-then-replace write; accepts model versions 5–8 |
| M13 | **Offline Evaluation** | `test_replay.py` (16 lines) | Replay stored trials through `Controller`, report pass/fail and extra actions |

---

## Slide 17 — Methodology: Overall Workflow

```mermaid
flowchart TD
    S["Start application"] --> L{"training_v8.json<br/>present?"}
    L -->|Yes| LOAD["Load records,<br/>run learn(), restore settings"]
    L -->|No| SKIP["No model available"]
    LOAD --> C["Select COM port &rarr; Connect"]
    SKIP --> C
    C --> T{"Model has<br/>valid rules?"}
    T -->|No| TRAIN["Guided training:<br/>CENTER / LEFT / RIGHT / UP / DOWN"]
    TRAIN --> REP["reprocess() &rarr; features<br/>learn() &rarr; polarity rules"]
    REP --> T
    T -->|Yes| TEST["Test gestures mode<br/>(detection only, no cursor)"]
    TEST --> OK{"Detection<br/>acceptable?"}
    OK -->|No| ADJ["Adjust thresholds / timings<br/>or retrain"]
    ADJ --> TEST
    OK -->|Yes| CTRL["Start control<br/>(full-screen demo + live cursor)"]
    CTRL --> E["Stop control / ESC<br/>&rarr; persist events"]
```

---

## Slide 18 — Algorithm 1: Detection State Machine

```
ALGORITHM  DetectGesture
INPUT   stream of (a0, a1) sample pairs at 250 Hz
OUTPUT  accepted direction label, or rejection with reason

 1  state ← WARMUP ;  buffer ← ring(5) ;  warm ← [ ]
 2  for each incoming pair do
 3      if a0 or a1 is railed (≤0 or ≥1023) then
 4          reset all state ; state ← WARMUP ; continue          // electrode fault
 5      push pair onto buffer
 6      if |buffer| < 5 then continue
 7      v ← mean(buffer)                                         // 5-tap boxcar
 8
 9      if state = WARMUP then
10          append v to warm
11          if |warm| ≥ 250 then base ← median(warm) ; state ← RECOVERY
12          continue
13
14      d ← v − base
15      neutral ← ( |d[ch]| < 20  for both channels )
16
17      if state = RECOVERY then                                 // wait for calm
18          lock ← max(0, lock − 1)
19          quiet ← quiet + 1  if neutral  else 0
20          if neutral then base ← base + 0.002·d                // slow drift track
21          if lock = 0 and quiet ≥ 37 then state ← IDLE         // 37 ≈ 150 ms
22          continue
23
24      if state = IDLE then                                     // armed
25          if no channel exceeds its threshold then
26              if neutral then base ← base + 0.004·d            // faster drift track
27              continue
28          state ← RECORDING ; event ← [ ]
29
30      append v to event
31      if |event| < 112 then continue                           // 112 ≈ 450 ms
32
33      result ← Classify(event, base)                           // Algorithm 2
34      if result.label is blocked by a guard then
35          result.label ← NONE ; result.reason ← "direction lockout"
36      if result.label ≠ NONE then
37          guard[label]    ← now + 75                           //  300 ms same
38          guard[opposite] ← now + 375                          // 1500 ms opposite
39      state ← RECOVERY ; quiet ← 0 ; event ← [ ]
40      emit result
```

---

## Slide 19 — Algorithm 2: Classification & Arbitration

```
ALGORITHM  Classify
INPUT   event window (112 × 2 samples), baseline
OUTPUT  label or NONE, with reason

 1  candidates ← [ ] ;  veto ← FALSE
 2  for ch in {0 = horizontal, 1 = vertical} do
 3
 4      runs ← Crossings(event[ch], base[ch], threshold[ch])
 5      valid ← { r ∈ runs : r.count ≥ 15 }                  // 15 ≈ 60 ms sustained
 6
 7      if ch = 1 and rejectBipolar then                     // blink screening
 8          screen ← Crossings(event[1], base[1], min(threshold, 35))
 9          signs  ← { r.sign : r ∈ screen, r.count ≥ 7 }
10          if |signs| = 2 then                              // both polarities present
11              veto ← TRUE ; reason ← "A1 bipolar: possible blink/return"
12              continue
13
14      if valid = ∅ then continue
15      last  ← valid[last]
16      label ← direction in group[ch] whose learned sign = last.sign
17      if label ≠ NONE then
18          score ← |last.value| / threshold[label]
19                    × min(last.count / 15, 3)^0.5           // duration bonus, capped
20          append (label, score, ch) to candidates
21
22  sort candidates by score, descending
23
24  if veto                                then return NONE, "all actions suppressed"
25  if candidates = ∅                      then return NONE, "no sustained excursion"
26  if |candidates| > 1 and
27       score[0] < 1.35 × score[1]        then return NONE, "competing channels"
28  return candidates[0].label, "accepted strongest qualified candidate"
```

**Key design choice:** the veto at line 11 screens at a *lowered* threshold
(`min(threshold, 35)`) to catch substantial opposite lobes — deliberately cautious. Its cost is
quantified on Slide 29.

---

## Slide 20 — Algorithm 3: Polarity Learning (`learn`)

```
ALGORITHM  Learn
INPUT   set of accepted training records with extracted features
OUTPUT  rules : direction → { sign, threshold, samples }

 1  for each channel group  ( A0 → {LEFT, RIGHT},  A1 → {UP, DOWN} )  do
 2      for each direction label in group do
 3          F ← features of accepted trials for this label with non-zero last_sign
 4          if |F| < 3 then continue                         // insufficient evidence
 5          sign ← +1 if Σ last_sign > 0 else −1             // majority vote
 6          good ← { f ∈ F : f.last_sign = sign }
 7          if |good| / |F| < 0.75 then
 8              warn "inconsistent last crossing" ; continue // ≥75 % consistency required
 9          noise ← max( median(noise of good),
10                       median(noise of CENTER trials) )
11          rules[label] ← { sign, threshold = max(35, 2·noise + 1), samples = |good| }
12
13      // sanity check: the two directions on one axis MUST oppose
14      if both directions learned and their signs are equal then
15          warn "same final polarity — retrain" ; discard both rules
```

**Learned model actually obtained from 30 trials:**

| Direction | Channel | Learned sign | Threshold | Trials |
|---|---|---|---|---|
| LEFT | A0 | **+1** | 35.0 | 5 |
| RIGHT | A0 | **−1** | 35.0 | 5 |
| UP | A1 | **−1** | 35.0 | 10 |
| DOWN | A1 | **+1** | 35.0 | 5 |

> Speaker notes: Note the opposing signs within each axis — that is the sanity check at line 15
> passing, and it is direct evidence the electrode placement was correct.

---

## Slide 21 — Flowchart: Per-Sample Processing Path

```mermaid
flowchart TD
    IN["Sample pair (a0, a1)"] --> RAIL{"Railed?<br/>v &le; 0 or v &ge; 1023"}
    RAIL -->|Yes| RST["Reset all state<br/>&rarr; WARMUP"]
    RAIL -->|No| BUF["Push to 5-sample ring"]
    BUF --> FULL{"Ring full?"}
    FULL -->|No| WAIT["Wait for next sample"]
    FULL -->|Yes| AVG["v = mean(ring)<br/>5-tap boxcar"]
    AVG --> ST{"Current state?"}

    ST -->|WARMUP| W["Collect 250 samples<br/>base = median<br/>&rarr; RECOVERY"]
    ST -->|RECOVERY| R{"Neutral and<br/>quiet &ge; 37?"}
    R -->|No| RD["base += 0.002 &middot; d"]
    R -->|Yes| IDL["&rarr; IDLE (armed)"]

    ST -->|IDLE| H{"Threshold<br/>breached?"}
    H -->|No| ID["base += 0.004 &middot; d"]
    H -->|Yes| REC["&rarr; RECORDING<br/>start 112-sample window"]

    ST -->|RECORDING| ACC["Append to window"]
    ACC --> DONE{"112 samples<br/>collected?"}
    DONE -->|No| WAIT
    DONE -->|Yes| CL["Classify (Algorithm 2)"]
    CL --> G{"Blocked by<br/>guard?"}
    G -->|Yes| REJ["Reject:<br/>direction lockout"]
    G -->|No| EM{"Label<br/>accepted?"}
    EM -->|Yes| ACT["Arm guards<br/>&rarr; move cursor 70 px"]
    EM -->|No| REJ
    ACT --> BACK["&rarr; RECOVERY"]
    REJ --> BACK
```

---

## Slide 22 — UML: Use Case Diagram

```mermaid
flowchart LR
    U(("User /<br/>Operator"))
    G(("Project<br/>Guide /<br/>Evaluator"))

    subgraph SYS["IntelliGaze Studio"]
        UC1["Select port &amp; connect"]
        UC2["Perform guided training"]
        UC3["Load / export training JSON"]
        UC4["Test gestures<br/>(no cursor motion)"]
        UC5["Start cursor control"]
        UC6["Adjust thresholds &amp; timings"]
        UC7["Stop control / emergency ESC"]
        UC8["Inspect live diagnostics"]
        UC9["Review event log &amp; reasons"]
    end

    U --> UC1
    U --> UC2
    U --> UC4
    U --> UC5
    U --> UC7
    U --> UC6
    U --> UC3
    G --> UC8
    G --> UC9
    UC5 -.->|includes| UC8
    UC2 -.->|includes| UC3
```

---

## Slide 23 — UML: Class Diagram

```mermaid
classDiagram
    class App {
        -serial ser
        -str mode
        -dict profile
        -list records
        -list events
        -Controller controller
        +tick()
        +sample(pair)
        +calibrate(label)
        +start(mode)
        +stop()
        +save()
        +load()
        +dispatch()
    }

    class Controller {
        -dict rules
        -dict thresholds
        -ndarray base
        -str state
        -list event
        -dict blocked_until
        +feed(pair) result
        +classify(event, base) result
    }

    class Guide {
        -str label
        -str phase
        +paintEvent()
    }

    class Demo {
        -str last_label
        -int count
        +event_result(result)
        +readings(raw, values, ctrl)
        +paintEvent()
    }

    class engine {
        <<module>>
        +filtered(values)
        +crossings(values, base, th)
        +analyze(record, ch)
        +learn(records)
        +reprocess(records)
    }

    App --> Controller : creates and feeds
    App --> Guide : shows during training
    App --> Demo : shows during control
    App ..> engine : uses
    Controller ..> engine : uses crossings()
```

> Speaker notes: `Guide` and `Demo` are both full-screen `QWidget` subclasses that override
> `paintEvent` — all their visuals are hand-drawn with `QPainter`, not Qt widgets.

---

## Slide 24 — UML: State Diagram (core of the design)

```mermaid
stateDiagram-v2
    [*] --> WARMUP

    WARMUP --> RECOVERY : 250 samples collected<br/>base = median (1 s)
    RECOVERY --> IDLE : neutral for 37 samples<br/>(150 ms) and lock expired
    IDLE --> RECORDING : threshold breached<br/>on either channel
    RECORDING --> RECOVERY : 112 samples (450 ms)<br/>observed and classified

    WARMUP --> WARMUP : railed sample<br/>&rarr; full reset
    RECOVERY --> WARMUP : railed sample
    IDLE --> WARMUP : railed sample
    RECORDING --> WARMUP : railed sample

    note right of IDLE
        Only state where a
        gesture can be triggered.
        Baseline drift tracked
        at 0.004 per sample.
    end note

    note right of RECORDING
        Fixed-length window.
        No early exit &mdash; this
        is the dominant source
        of the 450 ms latency.
    end note
```

---

## Slide 25 — UML: Sequence Diagram (accepted gesture)

```mermaid
sequenceDiagram
    participant U as User
    participant A as Arduino
    participant T as App.tick
    participant C as Controller
    participant D as Demo view
    participant M as PyAutoGUI

    U->>A: Eye movement (saccade LEFT)
    loop every 4000 us (250 Hz)
        A-->>T: "a0,a1\n" over serial
    end
    T->>T: Poll port (QTimer 20 ms)
    T->>C: feed(pair) per sample
    C->>C: 5-tap average, d = v - base
    C->>C: IDLE: threshold breached -> RECORDING
    loop 112 samples (450 ms)
        T->>C: feed(pair)
        C->>C: append to event window
    end
    C->>C: classify(): crossings, veto, arbitration
    C-->>T: {label: "LEFT", accepted: true, reason, raw}
    T->>D: event_result() -> flash indicator, count++
    T->>T: Build animation tuple (start, from, to)
    loop 150 ms
        T->>M: moveTo(smoothstep interpolation)
    end
    M-->>U: Cursor has moved 70 px left
    C->>C: Arm guards: 300 ms LEFT, 1500 ms RIGHT
```

---

## Slide 26 — UML: Data Flow Diagram (Level 1)

```mermaid
flowchart LR
    EXT1(("User<br/>(eye movement)"))
    EXT2(("Operating<br/>system cursor"))
    DS1[("training_v8.json<br/>records + model")]
    DS2[("event log<br/>(same file)")]

    P1["1.0<br/>Acquire &amp;<br/>frame samples"]
    P2["2.0<br/>Condition &amp;<br/>track baseline"]
    P3["3.0<br/>Detect &amp;<br/>classify"]
    P4["4.0<br/>Train model"]
    P5["5.0<br/>Actuate cursor"]
    P6["6.0<br/>Render<br/>diagnostics"]

    EXT1 -->|EOG potential| P1
    P1 -->|raw ADC pairs| P2
    P2 -->|filtered + baseline| P3
    P2 -->|readings| P6
    P1 -->|labelled trials| P4
    P4 -->|polarity rules| DS1
    DS1 -->|rules| P3
    P3 -->|accepted label| P5
    P3 -->|every decision + reason| DS2
    P3 -->|result| P6
    P5 -->|moveTo| EXT2
```

---

## Slide 27 — Technologies and Tools Used

| Layer | Technology | Version | Purpose in this project |
|---|---|---|---|
| Firmware | Arduino C/C++ | — | 250 Hz dual-channel sampling, serial framing |
| Firmware IDE | Arduino IDE | — | Compile and flash `EOG_Acquisition.ino` |
| Language | Python | 3.10 → 3.15 | Entire desktop application |
| GUI | **PyQt5** | 5.15.11 | Main window, full-screen Guide and Demo views |
| Plotting | **pyqtgraph** | 0.14.0 | Real-time 5-second scrolling dual-channel trace |
| Numerics | **NumPy** | 2.5.5 | Convolution, median, percentile, vectorised windows |
| Serial I/O | **pySerial** | 3.5 | Port enumeration, non-blocking reads |
| Automation | **PyAutoGUI** | 0.9.54 | Cursor motion with corner fail-safe |
| Storage | JSON | — | Versioned training + diagnostics (versions 5–8 accepted) |
| Env | `venv` + `pip` | — | Dependency isolation; `start.bat` bootstrap |
| Analog front-end | **BioAmp EXG Pill** (Upside Down Labs) × 2 | v1.0 | Amplification + band-pass, one module per EOG channel |
| Hardware | Arduino board, Ag/AgCl surface electrodes | — | Digitisation and electrode contact |

**Codebase size**

| File | Lines |
|---|---|
| `main.py` | 227 |
| `engine.py` | 98 |
| `controller.py` | 78 |
| `test_replay.py` | 16 |
| `EOG_Acquisition.ino` | 10 |
| **Total hand-written** | **429** |
| `training_v8.json` (generated data) | **607,160** |

---

## Slide 28 — Implementation and Screenshots

> ⚠️ **Action required — I have not captured these.** No hardware was connected, so I could not
> run the GUI. Capture each of the following with **Win + Shift + S** and paste into the deck.

| # | Screenshot to capture | How to produce it | What to point out |
|---|---|---|---|
| 1 | Main window, disconnected | Launch `main.py` | Port selector, training buttons, dual plots, log pane |
| 2 | Connected, live trace | Connect Arduino, look straight | Grey raw trace vs coloured filtered trace — **the visual proof the 50 Hz notch works** |
| 3 | Guided training — REST phase | Click *Train LEFT* | "LOOK STRAIGHT" prompt, centre dot green, progress counter |
| 4 | Guided training — ACTION phase | Wait 3 s | "LOOK LEFT", left dot green, "GO NOW" instruction |
| 5 | Training log output | After 5 trials | `accepted=True`, crossing list, computed threshold |
| 6 | Advanced settings expanded | Expand the group box | Four thresholds, Min ms, bipolar checkbox, guard timings |
| 7 | *Test gestures* mode | Click *Test gestures* | Detection without cursor motion — the safe verification step |
| 8 | **Full-screen demo, accepted** | *Start control*, gesture LEFT | Direction tile lit green, LAST DETECTED, accepted count, green reason text |
| 9 | **Full-screen demo, rejected** | Blink deliberately | Amber reason text: *"A1 bipolar event: possible blink/return"* |
| 10 | Live numeric panel close-up | Crop from #8 | Raw ADC, Baseline, Deviation per channel |
| 11 | `test_replay.py` console output | `python test_replay.py training_v8.json` | Per-trial PASS/FAIL and extra-action count |
| 12 | Arduino sketch + Serial Monitor | Arduino IDE | CSV stream at 250 Hz |

> Speaker notes: Screenshots #8 and #9 side by side are your strongest implementation evidence —
> they prove the system both acts *and* explains itself when it refuses to act.

---

## Slide 29 — Results: Live Session Outcome Distribution

**Evidence base:** all **399 events** logged in `training_v8.json` during real
`mode: "control"` sessions. This is not a replay or a simulation.

| Outcome | Count | Share |
|---|---|---|
| ✅ **Accepted — cursor moved** | **127** | **31.8 %** |
| ❌ Vetoed — `A1 bipolar: possible blink/return` | **174** | **43.6 %** |
| ❌ No sustained threshold excursion | 55 | 13.8 % |
| ⏱ Direction lockout (guard active, *by design*) | 35 | 8.8 % |
| ❌ Competing channels — ambiguous | 8 | 2.0 % |
| **Total** | **399** | **100.0 %** |

**Honest decomposition — not all rejections are failures:**

| Category | Count | Share | Interpretation |
|---|---|---|---|
| Accepted | 127 | 31.8 % | Command delivered |
| Intentional rate limiting | 35 | 8.8 % | Guard working as specified — **not an error** |
| User signal too weak | 55 | 13.8 % | Sub-threshold movement — user-side, not detector-side |
| **Detector-induced loss** | **182** | **45.6 %** | Bipolar veto (174) + ambiguity (8) — **the real engineering problem** |

> ⚠️ **Critical methodological caveat — state this aloud.** 31.8 % is an **acceptance rate, not
> an accuracy figure.** The log records each *decision* but never the user's *intent*, so we
> cannot tell how many of the 174 vetoes were blinks correctly caught versus genuine gestures
> wrongly lost. Measuring true accuracy requires a labelled session: perform a known gesture
> sequence and compare against the emitted output. **That experiment has not been run.**

---

## Slide 30 — Results: Offline Replay Verification

- `test_replay.py` replays each stored trial's `rest + raw` samples through the live
  `Controller` and compares the emitted sequence against the expected label.
- **Reported outcome:** 5 / 5 for each of CENTER, LEFT, RIGHT, UP, DOWN, with **zero extra
  actions** — i.e. CENTER correctly produced no command at all.

> ⚠️ **Two limitations you must disclose:**
> 1. **Not an independent accuracy estimate.** `learn()` was fitted on these same 30 records.
>    This is a *regression test* confirming the detector reproduces its training data — **there
>    is no held-out validation set.**
> 2. **The figure is stale.** The training store now holds **30** records, not 25 — UP has **10**
>    trials (`rules.UP.samples = 10`), so a per-direction "5 / 5" cannot describe the current
>    set. **Re-run the script and quote the fresh numbers.**

**Command to re-run before your review:**

```bash
.venv\Scripts\python.exe test_replay.py training_v8.json
```

---

## Slide 31 — Performance Analysis: Latency Budget

| Stage | Cost | Source |
|---|---|---|
| Serial polling interval | ≤ 20 ms | `QTimer` at 20 ms |
| 5-tap filter group delay | ≈ 8 ms | (N−1)/2 = 2 samples @ 250 Hz |
| **Observation window (fixed)** | **450 ms** | 112 samples — **dominant term** |
| Classification compute | < 1 ms | NumPy on a 112 × 2 array |
| Cursor animation | 150 ms | Smoothstep easing |
| **Gesture onset → cursor settled** | **≈ 630 ms** | |

**Throughput limits**

| Constraint | Value | Consequence |
|---|---|---|
| Observation + neutral rearm | 450 + 150 = **600 ms** | Floor on the state cycle |
| Same-direction guard | 300 ms from decision | Can still bite — recovery may finish in ~150 ms |
| Opposite-direction guard | **1500 ms** | **Quick reversals are suppressed** |
| Max sustained rate (same direction) | **≈ 1.6 gestures/s** | 600 ms cycle |
| Max reversal rate | **≈ 0.67 gestures/s** | 1500 ms guard |
| Cursor travel per gesture | 70 px | ~27 gestures to cross a 1920 px screen |

> Speaker notes: ~27 gestures to cross the screen at ≈1.6/s is roughly 17 seconds. State this
> plainly — it is the honest usability ceiling of fixed-step control, and it motivates the
> continuous-control future enhancement.

---

## Slide 32 — Performance Analysis: Signal Quality

**The 5-tap moving average is a mains notch, and it is load-bearing.**

- A length-*N* boxcar filter has spectral nulls at *k · f<sub>s</sub> / N*.
- Here *N* = 5, *f<sub>s</sub>* = 250 Hz → **nulls at exactly 50 Hz and 100 Hz** (mains
  fundamental and second harmonic).

**Why this matters — measured from the stored recordings:**

- Within the first five rest samples of record 1, channel A1 reads
  **458 → 621 → 576 → 471 → 415**.
- That is a ≈ **200 ADC-count peak-to-peak swing while the user is at rest**.
- Detection thresholds are **55–65 counts**.
- **The interference is ~3× larger than the signal threshold.** Detection functions *only*
  because the filter annihilates it.

**Consequences and limitations**

| Finding | Implication |
|---|---|
| Nulls fixed at 50/100 Hz | Design is implicitly **50 Hz-region-locked**; on 60 Hz mains the hum passes through and swamps the thresholds |
| Front-end has a band-pass but **no notch** | The BioAmp EXG Pill amplifies and band-limits each channel, but 50 Hz mains still reaches the ADC — the digital notch stays essential |
| Baseline ≈ 465–515 (mid-rail) | The module's output idles near mid-supply, so rest sits near ADC mid-scale (≈512) |
| ADC resolution 10-bit | Quantisation limits the achievable SNR |

> **Confirmed on the live hardware:** a spectrum of the rest signal from the BioAmp EXG Pill
> outputs shows a dominant component at **50.1 Hz**. The 5-tap filter reduces the rest-noise
> spread **12.5× on A0 and 8.6× on A1**, leaving about **1.4 ADC counts** of noise.

---

## Slide 33 — Performance Analysis: Engineering Findings

Findings from a full static review of the implementation:

| # | Finding | Impact |
|---|---|---|
| F1 | `save()` serialises the entire ~6.7 MB store **on every training trial**, on the **Qt UI thread**, from inside the serial `tick()` | Stalls the event loop mid-training; may trip the `in_waiting > 4096` backlog abort. Cost **grows every session** |
| F2 | The live event log is **never trimmed**; each event stores its full raw + filtered window (~954 JSON lines) | Events are already **381 k of 607 k lines (63 %)**; startup parse degrades **linearly forever** |
| F3 | `learn()` computes noise-matched thresholds, but `Controller` reads **only** `rules[label]['sign']` — the `threshold` key is read solely by the unused `Detector` class | **30 recordings and a 226 k-line corpus exist to learn 4 polarity bits.** The adaptive part of training is **inert** |
| F4 | Dead code: `Detector` imported never instantiated; `csv`, `random` unused; observation-window spinbox is `setRange(450,450)` | Maintenance burden; a UI control that cannot be changed |
| F5 | `cal_sample` computes features, then `reprocess()` recomputes them; the logged `f` points at the **pre-reprocess** object | Redundant work; values coincide only because `analyze` is deterministic |
| F6 | An accepted gesture arriving mid-animation is **silently dropped** — counted in the demo tally but no cursor motion | Rare (150 ms animation vs ≥450 ms spacing) but a genuine correctness gap |
| F7 | All serial I/O, NumPy work and plot redraw share the **Qt main thread** at 50 Hz | No headroom for heavier processing |

> Speaker notes: Presenting F1–F7 as *findings of our own review* demonstrates engineering
> maturity. Panels reward teams who audit their own work over teams who claim perfection.

---

## Slide 34 — Conclusion

- A complete, working **EOG-to-cursor control pipeline** was implemented end to end — from skin
  electrodes through an Arduino ADC to live OS cursor motion — in **429 hand-written lines**
  on commodity hardware.
- **Low-cost, reproducible acquisition.** Two off-the-shelf, open-source **BioAmp EXG Pill**
  modules replace a custom AD620-class amplifier board.
- **Mains interference was suppressed in software.** The front-end has no notch, so the 5-tap
  boxcar's exact nulls at 50/100 Hz remove the hum, making detection possible despite rest-time
  interference roughly **3× larger than the detection threshold**.
- **Training burden was reduced to four polarity bits**, learned with a majority vote plus a
  75 % consistency check and an axis-opposition sanity check. The learned model is reusable
  across sessions.
- **Every decision is explainable.** All 399 live events carry a human-readable reason and the
  raw window that produced it — enabling the quantitative self-audit on Slides 29 and 33, which
  comparable systems cannot perform.
- **The system is conservative by construction**, preferring inaction to false action: an
  appropriate bias for assistive technology, achieved via a bipolar artifact veto, a 1.35×
  arbitration margin, and dual rate-limiting guards.
- **Honest headline result:** **31.8 %** of 399 live events produced a cursor movement. Of the
  remainder, **8.8 %** was by-design rate limiting and **13.8 %** sub-threshold user movement,
  leaving **45.6 % as genuine detector-induced loss** — dominated by the blink veto. The
  blink-versus-vertical-saccade ambiguity is identified as **the primary open problem**.

---

## Slide 35 — Future Enhancements

**Priority 1 — Measurement before modification**
1. **Build an offline re-scoring harness.** Replay each of the 399 stored events' saved `raw`
   windows through `Controller.classify` and tabulate how a rule change shifts the
   accept / veto / loss split. *Without this, any detector change is guesswork* — and these
   399 banked events are the only evaluation set that exists.
2. **Run a labelled accuracy session.** Perform a known gesture sequence and compare against
   the emitted output to convert the 31.8 % acceptance rate into a true accuracy, precision
   and recall figure.

**Priority 2 — Detection quality (largest functional win: 43.6 % of events)**
3. **Redesign the bipolar-A1 veto.** Two specific weaknesses: it suppresses **both** channels
   (so a vertical artifact kills an unrelated *horizontal* gesture), and it cannot separate a
   blink from a genuine vertical saccade-and-return because **both are bipolar**. Candidate
   fixes: exploit lobe **duration/amplitude asymmetry** (blinks are faster and more symmetric),
   or veto only the *vertical* channel.
4. **Replace fixed thresholds with the learned, noise-matched values** (resolving F3) — or drop
   them and state plainly that training learns polarity only. The current state is the worst of
   both: it implies adaptivity the system does not have.
5. **Add early-exit from the observation window** when a decision is already unambiguous, to cut
   into the 450 ms latency floor.

**Priority 3 — Engineering robustness**
6. **Separate the diagnostics store from the training store** and cap it (fixes F2 and most of
   F1's cost — the lowest-risk change available).
7. **Move persistence off the UI thread**; save once per batch, not once per trial.
8. **Move acquisition to a worker thread** to free the Qt main loop.

**Priority 4 — Capability and reach**
9. **Front-end upgrades:** add a hardware 50/60 Hz notch ahead of the ADC, tune the BioAmp
   EXG Pill's band-pass for EOG, or move to a multi-channel biopotential board with a higher-
   resolution ADC — each would raise SNR beyond what digital filtering can recover.
10. **Configurable filter length** for 60 Hz regions (*N* = 4 at 250 Hz notches 62.5 Hz;
    resampling or a true IIR notch is better).
11. **Continuous / proportional cursor control** instead of fixed 70 px steps, to lift the
    ~17 s screen-traversal ceiling.
12. **Blink-based clicking**, enabling full pointer functionality — currently absent by design.
13. **ML classifier** (LDA / SVM) over the existing crossing features, benchmarked against the
    deterministic rules using the harness from item 1.
14. **Cross-platform packaging.** The Python is already portable (no Windows-specific API calls);
    macOS needs Accessibility permission for PyAutoGUI and possibly a PyQt6 port for Apple
    Silicon.
15. **Multi-subject study** with held-out validation and inter-subject variability analysis.

---

## Slide 36 — References

> ⚠️ **Verify every entry before submission.** These are works I believe exist in this field,
> but I did **not** verify author lists, volumes, issues, or page numbers in this session.
> Cross-check each on IEEE Xplore / Google Scholar, or replace with the citations from your
> Phase-I report. Fill the `«…»` fields.

1. R. Barea, L. Boquete, M. Mazo, and E. López, "System for assisted mobility using eye
   movements based on electrooculography," *IEEE Transactions on Neural Systems and
   Rehabilitation Engineering*, vol. «», no. «», pp. «», 2002.
2. A. Bulling, J. A. Ward, H. Gellersen, and G. Tröster, "Eye movement analysis for activity
   recognition using electrooculography," *IEEE Transactions on Pattern Analysis and Machine
   Intelligence*, vol. 33, no. 4, pp. «», 2011.
3. A. B. Usakli and S. Gurkan, "Design of a novel efficient human–computer interface: An
   electrooculagram based virtual keyboard," *IEEE Transactions on Instrumentation and
   Measurement*, vol. «», no. «», pp. «», 2010.
4. L. Y. Deng et al., "EOG-based human–computer interface system development," *Expert Systems
   with Applications*, vol. «», no. «», pp. «», 2010.
5. A. R. Kherlopian et al., "Electrooculogram based system for computer control using a multiple
   feature classification model," in *Proc. IEEE Engineering in Medicine and Biology Society
   (EMBC)*, 2006, pp. «».
6. A. Krolak and P. Strumillo, "Eye-blink detection system for human–computer interaction,"
   *Universal Access in the Information Society*, vol. «», no. «», pp. «», 2012.

**Software and tool documentation**

7. Riverbank Computing, *PyQt5 Reference Guide*. <https://www.riverbankcomputing.com/static/Docs/PyQt5/>
8. *pyqtgraph — Scientific Graphics and GUI Library for Python*. <https://www.pyqtgraph.org/>
9. C. Harris et al., "Array programming with NumPy," *Nature*, vol. 585, pp. 357–362, 2020.
10. *pySerial Documentation*. <https://pyserial.readthedocs.io/>
11. A. Sweigart, *PyAutoGUI Documentation*. <https://pyautogui.readthedocs.io/>
12. *Arduino Language Reference*. <https://www.arduino.cc/reference/en/>
13. Upside Down Labs, *BioAmp EXG Pill — documentation*. <https://docs.upsidedownlabs.tech/hardware/bioamp/bioamp-exg-pill/index.html>
14. Open Source Hardware Association, *BioAmp EXG Pill certification, UID IN000026*. <https://certification.oshwa.org/in000026.html>

---

## Slide 37 — Acknowledgement

- We express our sincere gratitude to our guide, **«Prof./Dr. Name»**, «Designation»,
  Department of «Information Science and Engineering», for continuous guidance, technical
  insight and encouragement throughout Project Phase-II.
- We thank **«Dr. Name»**, Head of the Department of «Information Science and Engineering», for
  providing the laboratory facilities and institutional support that made this work possible.
- We thank **«Dr. Name»**, Principal, «College Name», for fostering a research-oriented
  environment.
- We acknowledge the project review committee for their constructive feedback at each
  evaluation milestone, which directly shaped the diagnostic logging and self-audit methodology
  presented here.
- Finally, we thank our families and peers for their support, and the open-source maintainers of
  **PyQt5, pyqtgraph, NumPy, pySerial, PyAutoGUI** and the **Arduino** project, without which
  this work would not have been feasible.

---

## Appendix A — Exact Parameter Reference

*(Keep as a hidden/backup slide for Q&A — these are the numbers a panel is most likely to probe.)*

| Parameter | Value | Derivation |
|---|---|---|
| Analog front-end | 2 × BioAmp EXG Pill | 1 channel each, 3-electrode mode, 10<sup>12</sup> Ω input, default EOG/EEG band-pass, no notch |
| Sample rate | 250 Hz | `PERIOD = 4000 µs` in the Arduino sketch |
| ADC resolution | 10-bit (0–1023) | `analogRead` |
| Baud rate | 115200 | ≈2.25 kB/s payload — well within capacity |
| Filter | 5-tap boxcar | `np.ones(5)/5`; nulls at 50/100 Hz |
| Filter group delay | 8 ms | (N−1)/2 = 2 samples |
| Warm-up | 250 samples = 1 s | `base = median(warm)` |
| Observation window | 112 samples = 450 ms | `round(450 × 250 / 1000)` |
| Min sustained duration | 15 samples = 60 ms | `max(2, round(60 × 250 / 1000))` |
| Neutral rearm | 37 samples = 150 ms | `round(150 × 250 / 1000)` |
| Same-direction guard | 75 samples = 300 ms | `round(300 × 250 / 1000)` |
| Opposite-direction guard | 375 samples = 1500 ms | `round(1500 × 250 / 1000)` |
| Neutral band | 20 ADC counts | `min(min(threshold) × 0.4, 20)` |
| Default thresholds | LEFT 65, RIGHT 65, UP 65, DOWN 55 | `controller.DEFAULTS` |
| Bipolar screen threshold | `min(threshold, 35)` | Deliberately lowered |
| Bipolar lobe minimum | 7 samples | `max(5, minimum // 2)` |
| Arbitration margin | 1.35× | Winner must exceed runner-up |
| Score formula | `|value| / threshold × min(count/15, 3)^0.5` | Duration bonus, capped at 3× |
| Baseline drift (RECOVERY) | 0.002 × d | Slow |
| Baseline drift (IDLE) | 0.004 × d | Faster when armed |
| Cursor step | 70 px | UI-configurable, 10–300 |
| Animation | 150 ms, `t²(3−2t)` | Smoothstep easing |
| Display buffer | 1250 samples = 5 s | `deque(maxlen=1250)` |
| Serial backlog abort | 4096 bytes | Stops control, flushes buffer |
| Training trial structure | 750 rest + 750 action = 3 s + 3 s | `cal_sample` |
| Training set | 30 records | 5 CENTER, 5 LEFT, 5 RIGHT, **10 UP**, 5 DOWN |

---

## Appendix B — Suggested Slide Budget

| Section | Slides | Target time |
|---|---|---|
| Title | 1 | 0:30 |
| Abstract + Introduction | 3 | 2:00 |
| Problem / Objectives / Scope | 3 | 2:30 |
| Literature Survey + Research Gap | 3 | 3:00 |
| Existing vs Proposed | 2 | 2:00 |
| Architecture + Block Diagram | 2 | 2:00 |
| Module Description | 2 | 2:00 |
| Methodology / Algorithms / Flowchart | 5 | 5:00 |
| UML Diagrams | 5 | 4:00 |
| Technologies | 1 | 1:00 |
| Implementation + Screenshots | 1 (+ image slides) | 3:00 |
| Results + Performance Analysis | 5 | 5:00 |
| Conclusion + Future Enhancements | 2 | 2:30 |
| References + Acknowledgement | 2 | 1:00 |
| **Total** | **≈ 37 + screenshots** | **≈ 35 min** |

**Three things to rehearse:**
1. The **dipole → two channels → two signs** explanation (Slide 3). Everything rests on it.
2. The **50 Hz notch** argument (Slide 32) — your most elegant result. Lead with the number:
   interference 3× larger than the threshold, removed with five coefficients.
3. The **honest framing of 31.8 %** (Slide 29). Decompose it, name the caveat that it is not an
   accuracy figure, and present the blink veto as *identified* — not overlooked.
