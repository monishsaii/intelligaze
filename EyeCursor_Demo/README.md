# EyeCursor Studio — Simple

V8 detector with the original direction-only interface. Your existing 25 training recordings are included in training_v8.json and loaded automatically. No retraining is required if electrode placement and signal quality remain consistent.

## Run on Windows
Extract the entire ZIP, close Arduino Serial Monitor, connect Arduino and double-click start.bat. Or install requirements.txt in your existing Python environment and run python main.py.
Select the COM port, Connect, Test gestures, look straight for a second and test each direction. Start control only after checking detection. Stop control or press Esc while the application is focused. PyAutoGUI corner fail-safe remains enabled. Use an appropriately isolated body-connected acquisition setup.

## Controls
Only CENTER, LEFT, RIGHT, UP and DOWN training buttons are present. Training is optional. Advanced sensitivity and timing settings are collapsed by default. Load training accepts V5–V8 exports. Export JSON saves training and live event diagnostics. No blink clicks or return-motion training.

## Processing
Five-sample moving average; independent A0/A1 polarity rules; sustained threshold excursions; 450 ms observation; competing-channel arbitration; conservative bipolar vertical rejection; 150 ms neutral rearm; 300 ms same-direction and 1500 ms opposite-direction guard; 70 pixel smoothstep animation over 150 ms. Default thresholds LEFT 65, RIGHT 65, UP 65, DOWN 55 ADC counts. No global timed action lockout. Shared neutral rearm and event observation still introduce delay. Opposite guard also suppresses intentional quick reversals. Bipolar rejection may reject genuine movements and cannot reject all blinks.

## Verification
Python syntax checked. test_replay.py training_v8.json returned 5/5 for each of CENTER, LEFT, RIGHT, UP, DOWN, with zero extra actions. These are reused training trials, not independent accuracy estimates. Windows GUI and physical hardware have not been tested in this environment.

## Full-screen demonstration
Start control opens a separate full-screen window with live raw and filtered ADC readings, baseline, deviation, direction indicators, last accepted gesture, and event count. Escape (while focused) or Stop control returns to the main window. Mouse control is active in the demonstration. Test gestures remains in the original window. The existing training and detector are unchanged.
