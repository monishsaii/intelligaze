# IntelliGaze Studio

**Hands-free mouse control using eye movements, read from the skin with EOG (electrooculography).**

IntelliGaze turns eye movements into cursor commands. Look left, right, up or down to move the cursor; blink twice to click. It reads the small electrical potential the eye produces as it rotates, so it needs no camera, works in the dark, and doesn't depend on lighting or head position.

It uses two low-cost open-source bio-amplifier modules, an Arduino, and a Python desktop app. Every decision the detector makes comes with a human-readable reason.

> ⚠️ **Research prototype, not a medical device.** Electrodes are connected to the body. Power the acquisition hardware from an isolated source, such as a laptop running on battery, and never from mains-connected equipment.

---

## Features

- **Four-direction cursor control**: LEFT, RIGHT, UP, DOWN, each moving the cursor a fixed, smoothly animated step.
- **Double-blink click**: two blinks in quick succession send a left click. A single blink never clicks.
- **Guided on-screen training**: full-screen prompts record each direction and the double blink. Thresholds and blink settings are set automatically from the recordings, with no manual tuning.
- **Per-person calibration in minutes**: *New person* backs up the previous training and starts clean, so the system can be calibrated on the spot for whoever is using it.
- **Built-in accuracy test**: *Verify accuracy* prompts for each gesture and scores what the detector actually did.
- **Explainable decisions**: every accepted or rejected event is logged with its reason, such as *"A0 is blink crosstalk: horizontal suppressed"*.
- **Safe test mode**: *Test gestures* shows detections without moving the mouse or clicking.
- **Blink rejection**: blinks are not mistaken for UP/DOWN movements, and blink leakage into the horizontal channel is not mistaken for LEFT/RIGHT.
- **Headless CLI** (`live.py`) for monitoring and guided testing without the GUI.

---

## How it works

```mermaid
flowchart LR
    E[Skin electrodes] --> P[2 × BioAmp EXG Pill<br/>amplify + band-pass]
    P --> A[Arduino<br/>A0 / A1 · 10-bit · 250 Hz]
    A -->|USB serial 115200| F[5-tap moving average<br/>50 / 100 Hz notch]
    F --> B[Adaptive baseline]
    B --> D[Direction detector<br/>450 ms window]
    B --> K[Double-blink detector]
    D --> X[Arbitration +<br/>blink / crosstalk rejection]
    K --> X
    X --> M[Mouse move / click]
```

1. **Acquisition.** One BioAmp EXG Pill per axis amplifies and band-limits the eye signal: A0 is horizontal, A1 is vertical. The Arduino samples both channels at 250 Hz and streams `A0,A1` lines over USB serial.
2. **Filtering.** A 5-sample moving average at 250 Hz has exact spectral nulls at **50 Hz and 100 Hz**. It removes mains hum, which the analog modules do not notch.
3. **Baseline.** Each channel's resting level is learned during a 1-second warm-up, then tracked slowly while the eyes are still, to absorb electrode drift.
4. **Direction detection.** When a channel crosses its threshold, the detector observes a 450 ms window and looks for a sustained excursion. The sign of the excursion gives the direction. If both channels compete, the winner must be at least 1.35× stronger, otherwise the event is rejected as ambiguous.
5. **Blink handling.** A blink is a short up-down spike on the vertical channel, so it is never reported as UP/DOWN. It also leaks into the horizontal channel. A horizontal deflection that is small relative to the blink and moves in step with it is treated as crosstalk, not as LEFT/RIGHT.
6. **Clicks.** A separate detector runs alongside the direction detector and recognises two blinks within a learned time window. A direction decided mid-blink is held briefly; if the blinks turn out to be a double blink, only the click is sent.
7. **Guards.** Repeated same-direction commands are spaced by at least 300 ms. The opposite direction is briefly blocked so that the eyes returning to centre are not read as a second command.

---

## Hardware

| Part | Qty | Notes |
|---|---|---|
| [BioAmp EXG Pill](https://docs.upsidedownlabs.tech/hardware/bioamp/bioamp-exg-pill/index.html) (Upside Down Labs) | 2 | One per channel. 3-electrode mode (default), 5 V. |
| Arduino Uno / Nano or similar 5 V board | 1 | Needs two analog inputs. |
| Ag/AgCl gel electrodes + snap cables | 5–6 | Two per channel plus reference. |
| USB cable | 1 | Power and data. |

### Wiring

| BioAmp EXG Pill | Arduino |
|---|---|
| Pill #1 (horizontal) `OUT` | `A0` |
| Pill #2 (vertical) `OUT` | `A1` |
| `VCC` (both) | `5V` |
| `GND` (both) | `GND` |

### Electrode placement

- **Horizontal (Pill #1):** one electrode at the outer corner of each eye.
- **Vertical (Pill #2):** one electrode above and one below the same eye.
- **Reference:** a bony spot such as behind the earlobe, as recommended in the BioAmp documentation.

Clean the skin first. Most poor results come from bad contact or electrodes placed off-axis. Use **Check signal** in the app to confirm signal quality.

---

## Getting started

### 1. Flash the Arduino

Open [`Arduino/EOG_Acquisition/EOG_Acquisition.ino`](Arduino/EOG_Acquisition/EOG_Acquisition.ino) in the Arduino IDE and upload it. The sketch samples A0 and A1 every 4 ms and prints `A0,A1` at 115200 baud.

Close the Arduino Serial Monitor before starting the app, because only one program can open the port.

### 2. Install and run

**Windows:** double-click `start.bat`. It creates a virtual environment, installs dependencies and launches the app.

**Any platform** (Python 3.10+):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

On macOS, grant your terminal **Accessibility** permission (System Settings → Privacy & Security) so it can move the mouse.

### 3. Connect

Select the serial port (e.g. `COM3` or `/dev/tty.usbserial-*`) and press **Connect**. The live traces should start scrolling.

---

## Usage

### Calibrate a person (≈5 minutes)

1. **New person (clear training)**: backs up the existing training and starts fresh.
2. **Train CENTER**, then **Train LEFT / RIGHT / UP / DOWN**. For each trial, look straight while the screen says *LOOK STRAIGHT*, then move only your eyes toward the dot on *GO*, and come back. Thresholds are set automatically after each batch.
3. **Train DOUBLE BLINK**: on *GO*, look at the centre dot and blink twice, firmly, like a double-click. The log prints a self-test, for example:
   ```
   SELF-TEST: double blink recognised in 5/5 training trials; 0 false clicks in 25 other recordings
   ```
4. Tick **Blink click (double blink = left click)**.

### Check it

- **Test gestures**: shows what is detected without moving the mouse or clicking.
- **Verify accuracy**: a full-screen guided test. It prompts each direction (and a double blink, if blink click is on), then reports hits, wrong detections and misses. Scoring is strict: a click prompt that also moves the cursor counts as wrong.
- **Check signal**: reports resting noise and saturation per channel.

### Control

- **Start control** runs on your normal desktop. The main window minimises and a small panel appears in the top-right corner, showing the last command, status and click count. The panel never takes keyboard focus and clicks pass straight through it, so you can use any app underneath. Press **Esc** anywhere to stop; this global hotkey is Windows only.
- **Demo view (full screen)** opens a large presentation screen with live readings, the detected direction, the decision reason and counts. The mouse is live here too. Press **Esc** or **Stop control** to return.

The PyAutoGUI fail-safe stays enabled on every platform: moving the mouse into a screen corner aborts control.

### Advanced settings

Collapsed by default; the defaults and trained values are usually right.

| Setting | Default | Effect |
|---|---|---|
| Thresholds (L/R/U/D) | set by training | Minimum deflection, in ADC counts, for a direction |
| Min ms | 60 | Minimum duration of a deliberate movement |
| Same direction guard | 300 ms | Minimum spacing between repeats |
| Opposite guard | 1500 ms | Blocks the return-to-centre movement |
| Cursor step | 70 px | Distance moved per command |
| Double window | set by blink training | Max time between the two blinks of a click |
| Click cooldown | 1500 ms | Minimum time between clicks |

---

## Command-line tool

`live.py` runs the same detector without the GUI. It doesn't move the mouse unless asked.

```bash
python live.py --list              # list serial ports
python live.py                     # live monitor for 60 s
python live.py --port COM4 --secs 30
python live.py --trained           # use thresholds from training
python live.py --guided --reps 5   # guided accuracy test with confusion matrix
python live.py --mouse             # also move the cursor
```

---

## Project structure

```
├── main.py              # PyQt5 app: serial I/O, training, demo view, cursor control
├── controller.py        # Real-time direction detector + click integration
├── blink.py             # Double-blink detector and per-person blink training
├── engine.py            # Filtering, feature extraction, threshold calibration
├── verify.py            # Full-screen guided accuracy test
├── live.py              # Headless CLI monitor / guided test
├── test_replay.py       # Replays training recordings through the detector
├── rescore.py           # Re-scores logged live events offline
├── start.bat            # Windows one-click setup and launch
├── requirements.txt
├── Arduino/
│   └── EOG_Acquisition/EOG_Acquisition.ino
├── training_v8.json     # Saved training, thresholds, blink profile, settings
└── events_log.json      # Diagnostics: last 400 live events with raw windows
```

### Data files

- **`training_v8.json`**: training recordings, learned polarity rules, thresholds, blink profile and UI settings. Loaded automatically at start-up. *Export JSON* and *Load training* move it between machines.
- **`events_log.json`**: the most recent 400 live decisions, each with its raw and filtered signal window and reason. Useful for debugging and offline re-scoring.
- **`training_backup_*.json`**: written by *New person* before clearing.

---

## Testing

```bash
python test_replay.py training_v8.json   # replay recorded training trials through the detector
python rescore.py events_log.json        # re-score logged live events with the current detector
```

Both work offline, with no hardware. Use them to check that a detector change doesn't make previously working gestures fail.

---

## Limitations

- **50 Hz mains only.** The software notch sits at 50/100 Hz. On 60 Hz mains, the filter length must change.
- **Discrete control.** Each gesture moves a fixed step, so crossing a large screen takes many gestures. There is no continuous gaze tracking.
- **Latency.** Each decision waits for a 450 ms observation window.
- **Electrode-dependent.** Accuracy depends heavily on skin contact and placement. Re-run training when electrodes are moved or a different person uses it.
- **Natural double blinks** can occasionally trigger a click. The blink self-test reports how often this happens in the person's own recordings.
- Tested on Windows. macOS and Linux should work but are less exercised.

---

## Built with

- [BioAmp EXG Pill](https://docs.upsidedownlabs.tech/hardware/bioamp/bioamp-exg-pill/index.html): open-source biopotential front-end by Upside Down Labs
- [PyQt5](https://www.riverbankcomputing.com/software/pyqt/) and [pyqtgraph](https://www.pyqtgraph.org/): GUI and live plots
- [NumPy](https://numpy.org/): signal processing
- [pySerial](https://pyserial.readthedocs.io/): serial I/O
- [PyAutoGUI](https://pyautogui.readthedocs.io/): cursor control
