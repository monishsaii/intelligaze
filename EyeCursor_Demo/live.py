"""Headless CLI detector and accuracy tester. No GUI, no mouse by default.

  python live.py                      live monitor on COM3 for 60 s
  python live.py --port COM4 --secs 30
  python live.py --trained            use thresholds calibrated from training
  python live.py --guided             GUIDED ACCURACY TEST (prompts you, scores you)
  python live.py --guided --reps 5
  python live.py --mouse              actually move the cursor (off by default)
  python live.py --list               list serial ports and exit

The guided test prompts for each direction, records what the detector emitted in
that window, and prints a confusion matrix. This is the only way to get a true
accuracy figure: the stored event log records decisions but never intent, so it
can only ever yield an acceptance rate.
"""
import argparse, json, sys, time
from collections import Counter, deque
from pathlib import Path

import serial
from serial.tools import list_ports

from engine import LABELS, learn, reprocess, suggest_thresholds
from controller import Controller, DEFAULTS

ROOT = Path(__file__).resolve().parent
PROFILE = ROOT / 'training_v8.json'
DIRS = ('LEFT', 'RIGHT', 'UP', 'DOWN')


def load_model(use_trained):
    if not PROFILE.exists():
        print('no training_v8.json; using standard polarity and default thresholds')
        return ({'LEFT': {'sign': 1}, 'RIGHT': {'sign': -1},
                 'UP': {'sign': -1}, 'DOWN': {'sign': 1}}, DEFAULTS.copy(), {})
    p = json.loads(PROFILE.read_text())
    recs = [r for r in p['records'] if r['label'] in LABELS]
    model = learn(reprocess(recs))
    rules = model['rules']
    th = dict((p.get('settings') or {}).get('thresholds') or DEFAULTS)
    detail = {}
    if use_trained:
        th2, detail = suggest_thresholds(reprocess(recs))
        th.update(th2)
    return rules, th, detail


class Stream:
    def __init__(self, port):
        try:
            self.ser = serial.Serial(port, 115200, timeout=0)
        except Exception as e:
            print('cannot open %s: %s' % (port, e))
            print('Close the IntelliGaze GUI and the Arduino Serial Monitor first.')
            sys.exit(1)
        time.sleep(.3)
        self.ser.reset_input_buffer()
        self.buf = b''

    def pairs(self):
        w = self.ser.in_waiting
        if not w:
            return
        self.buf += self.ser.read(w)
        lines = self.buf.split(b'\n')
        self.buf = lines.pop()
        if len(self.buf) > 100:
            self.buf = b''
        for ln in lines:
            try:
                a, b = map(int, ln.strip().split(b','))
            except Exception:
                continue
            if 0 <= a <= 1023 and 0 <= b <= 1023:
                yield (a, b)

    def close(self):
        self.ser.close()


def monitor(args, rules, th):
    c = Controller(rules, th, blink_click=True)
    s = Stream(args.port)
    mouse = None
    if args.mouse:
        import pyautogui as mouse
        mouse.FAILSAFE = True
    print('monitoring %s for %.0f s   thresholds=%s' % (args.port, args.secs, th))
    print('look straight for the first second while the baseline settles\n')
    t0 = time.perf_counter()
    last = 0
    outcomes = Counter()
    n = 0
    while time.perf_counter() - t0 < args.secs:
        for pair in s.pairs():
            n += 1
            r = c.feed(pair)
            if not r:
                continue
            t = time.perf_counter() - t0
            if r.get('kind') == 'click':
                outcomes['CLICK'] += 1
                print('\r[%6.2fs] CLICK      %s' % (t, r['reason']))
            elif r['label']:
                outcomes[r['label']] += 1
                print('\r[%6.2fs] %-10s %s' % (t, r['label'], r['reason'][:60]))
            else:
                key = ('bipolar' if 'bipolar' in r['reason'] else
                       'lockout' if 'lockout' in r['reason'] else
                       'weak' if 'No sustained' in r['reason'] else
                       'ambiguous' if 'Competing' in r['reason'] else 'other')
                outcomes['reject:' + key] += 1
                print('\r[%6.2fs] %-10s %s' % (t, '--', r['reason'][:60]))
            if args.mouse and r['label'] in DIRS:
                dx, dy = {'LEFT': (-1, 0), 'RIGHT': (1, 0),
                          'UP': (0, -1), 'DOWN': (0, 1)}[r['label']]
                x, y = mouse.position()
                mouse.moveTo(x + dx * 70, y + dy * 70)
        now = time.perf_counter()
        if now - last > .25 and c.base is not None:
            last = now
            d0 = c.buf and (sum(p[0] for p in c.buf) / len(c.buf) - c.base[0]) or 0
            d1 = c.buf and (sum(p[1] for p in c.buf) / len(c.buf) - c.base[1]) or 0
            sys.stdout.write('\r  %-9s base A0=%6.1f A1=%6.1f   dev A0=%+6.1f A1=%+6.1f   '
                             'blinks=%d  ' % (c.state, c.base[0], c.base[1], d0, d1,
                                              c.blink_count))
            sys.stdout.flush()
        time.sleep(.001)
    s.close()
    print('\n\n--- summary (%d samples, %.0f Hz) ---' % (n, n / args.secs))
    for k, v in outcomes.most_common():
        print('  %-18s %d' % (k, v))
    acc = sum(v for k, v in outcomes.items() if k in DIRS)
    tot = sum(outcomes.values())
    if tot:
        print('  accepted %d/%d (%.1f%%)' % (acc, tot, 100 * acc / tot))


def guided(args, rules, th):
    c = Controller(rules, th, blink_click=False)
    s = Stream(args.port)
    print('=' * 62)
    print(' GUIDED ACCURACY TEST   thresholds=%s' % th)
    print('=' * 62)
    print('\nMove ONLY your eyes. Hold the look for about a second, then return')
    print('to centre. Follow the prompts.\n')

    def pump(secs, collect):
        end = time.perf_counter() + secs
        got = []
        while time.perf_counter() < end:
            for pair in s.pairs():
                r = c.feed(pair)
                if r and collect:
                    got.append(r)
            time.sleep(.001)
        return got

    print('Settling baseline - LOOK STRAIGHT ...', end='', flush=True)
    pump(6.0, False)
    # Anything accepted while settling arms the direction guards, which would
    # silently reject the first real trial as a lockout. Clear them.
    c.blocked_until = {k: 0 for k in c.blocked_until}
    c.state = 'RECOVERY'; c.quiet = 0; c.lock = 0; c.event = []; c.raw = []
    print(' ready\n')

    trials = [(d, i) for i in range(args.reps) for d in DIRS]
    results = []
    trace = []
    for k, (d, i) in enumerate(trials, 1):
        print('  [%2d/%2d] get ready ...' % (k, len(trials)), end='', flush=True)
        pump(1.5, False)
        print('\r  [%2d/%2d]  >>> LOOK %-5s NOW <<<          ' % (k, len(trials), d),
              end='', flush=True)
        got = pump(3.0, True)
        labels = [r['label'] for r in got if r.get('label')]
        reasons = [r['reason'] for r in got if not r.get('label')]
        if labels == [d]:
            verdict = 'HIT'
        elif d in labels:
            verdict = 'HIT+extra %s' % labels
        elif labels:
            verdict = 'WRONG -> %s' % labels
        else:
            verdict = 'MISS (%s)' % (reasons[0][:40] if reasons else 'no event')
        results.append((d, labels, verdict))
        trace.append(dict(intended=d, rep=i, detected=labels, verdict=verdict,
                          events=[{k: v for k, v in r.items()
                                   if k in ('label', 'reason', 'kind', 'baseline',
                                            'filtered', 'raw', 'sample_index')}
                                  for r in got]))
        print('\r  [%2d/%2d]  LOOK %-5s  ->  %-34s' % (k, len(trials), d, verdict))
        pump(1.0, False)
    s.close()

    print('\n' + '=' * 62)
    print(' RESULTS')
    print('=' * 62)
    hit = Counter(); wrong = Counter(); miss = Counter(); conf = Counter()
    for d, labels, v in results:
        if v.startswith('HIT'):
            hit[d] += 1
        elif v.startswith('WRONG'):
            wrong[d] += 1
            for l in labels:
                conf[(d, l)] += 1
        else:
            miss[d] += 1
    print('\n%-7s %6s %6s %6s %6s   %s' % ('dir', 'trials', 'hit', 'wrong', 'miss', 'accuracy'))
    for d in DIRS:
        n = hit[d] + wrong[d] + miss[d]
        if n:
            print('%-7s %6d %6d %6d %6d   %5.0f%%'
                  % (d, n, hit[d], wrong[d], miss[d], 100 * hit[d] / n))
    tot = len(results); h = sum(hit.values())
    print('\nOVERALL ACCURACY: %d/%d = %.1f%%' % (h, tot, 100 * h / max(1, tot)))
    print('  wrong direction: %d   missed entirely: %d'
          % (sum(wrong.values()), sum(miss.values())))
    if conf:
        print('\nconfusions (intended -> detected):')
        for (a, b), v in conf.most_common():
            print('  %-6s -> %-6s  x%d' % (a, b, v))
    print('\nThis IS an accuracy figure: intent was known. Unlike the stored event')
    print('log, which can only give an acceptance rate.')

    out = ROOT / 'live_results.json'
    try:
        out.write_text(json.dumps(dict(
            when=time.strftime('%Y-%m-%dT%H:%M:%S'), thresholds=th, reps=args.reps,
            overall=dict(trials=tot, hit=h, wrong=sum(wrong.values()),
                         miss=sum(miss.values()),
                         accuracy=round(100.0 * h / max(1, tot), 1)),
            per_direction={d: dict(hit=hit[d], wrong=wrong[d], miss=miss[d])
                           for d in DIRS},
            confusions={'%s->%s' % k: v for k, v in conf.items()},
            trials=trace), separators=(',', ':')))
        print('')
        print('saved full results and raw windows to %s' % out)
    except OSError as e:
        print('could not save results: %s' % e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', default='COM3')
    ap.add_argument('--secs', type=float, default=60)
    ap.add_argument('--reps', type=int, default=3)
    ap.add_argument('--guided', action='store_true')
    ap.add_argument('--trained', action='store_true')
    ap.add_argument('--mouse', action='store_true')
    ap.add_argument('--list', action='store_true')
    args = ap.parse_args()

    if args.list:
        for p in list_ports.comports():
            print(p.device, '-', p.description)
        return

    rules, th, detail = load_model(args.trained)
    if not rules:
        print('no trained polarity rules; train at least one direction first')
        sys.exit(1)
    if detail:
        print('calibrated thresholds from training:')
        for k in DIRS:
            d = detail.get(k)
            if d:
                print('  %-6s %d trials, weakest peak %.0f, median %.0f -> %d'
                      % (k, d['trials'], d['weakest'], d['median'], d['threshold']))
        print()
    (guided if args.guided else monitor)(args, rules, th)


if __name__ == '__main__':
    main()
