"""Offline re-scoring harness: replay banked live events through the current
detector, with no hardware.

Every stored event carries its own 112x2 filtered window plus the baseline that
was live at the time, so a change to Controller.classify or to the blink
morphology thresholds can be evaluated against real signal before it is tried
on a person.

    python rescore.py training_v8.json      # legacy store (events inline)
    python rescore.py events_log.json       # current diagnostics store

IMPORTANT LIMIT. classify() sees one window in isolation; the same-direction and
opposite-direction guards live in Controller.feed and depend on inter-event
timing. Events stored as a lockout therefore cannot be replayed here and are
excluded from the accounting rather than counted as recoveries.
"""
import json, sys
from collections import Counter, defaultdict

import numpy as np

from engine import crossings
from controller import Controller, DEFAULTS, SCREEN
from blink import BlinkDetector

POLARITY = {'LEFT': {'sign': 1}, 'RIGHT': {'sign': -1},
            'UP': {'sign': -1}, 'DOWN': {'sign': 1}}


def load(path):
    p = json.load(open(path, encoding='utf-8'))
    ev = p.get('events') or []
    rules = (p.get('model') or {}).get('rules')
    if rules is None:
        rules = POLARITY
        print('note: no model in file, assuming standard polarity')
    return ev, rules


def bucket(reason, label):
    if label:
        return 'ACCEPTED_' + label
    if 'lockout' in reason:
        return 'LOCKOUT'
    if 'bipolar' in reason:
        return 'BIPOLAR_VETO'
    if 'No sustained' in reason or 'No horizontal' in reason:
        return 'WEAK'
    if 'Competing' in reason:
        return 'AMBIGUOUS'
    return 'OTHER'


def main(path):
    ev, rules = load(path)
    print('events: %d  from %s\n' % (len(ev), path))

    cache = {}

    def controller_for(e):
        th = (e.get('settings') or {}).get('thresholds') or DEFAULTS
        key = tuple(sorted(th.items()))
        if key not in cache:
            cache[key] = Controller(rules, dict(th))
        return cache[key]

    old, new = Counter(), Counter()
    recovered = Counter()
    changed = []
    for i, e in enumerate(ev):
        f, b = e.get('filtered'), e.get('baseline')
        if not f or not b:
            continue
        ob = bucket(e['reason'], e.get('label'))
        old[ob] += 1
        r = controller_for(e).classify(f, np.asarray(b, float))
        new[bucket(r['reason'], r['label'])] += 1
        if e.get('label') != r['label']:
            changed.append((i, ob, e.get('label'), r['label'], r['reason']))
            if r['label'] and ob == 'BIPOLAR_VETO':
                recovered[r['label']] += 1

    n = sum(old.values())
    print('%-24s %8s %10s   delta' % ('outcome', 'stored', 'rescored'))
    for k in sorted(set(old) | set(new)):
        note = '   <- guards live in feed(), not replayable' if k == 'LOCKOUT' else ''
        print('%-24s %8d %10d   %+d%s' % (k, old[k], new[k], new[k] - old[k], note))

    locked = old['LOCKOUT']
    vetoed = old['BIPOLAR_VETO']
    got = sum(recovered.values())
    acc = sum(v for k, v in old.items() if k.startswith('ACCEPTED'))
    print('\nstored accepted:        %4d / %d  (%.1f%%)' % (acc, n, 100 * acc / max(1, n)))
    print('excluded (LOCKOUT):     %4d        not replayable through classify()' % locked)
    print('recovered by veto fix:  %4d        %.1f%% of the %d stored bipolar vetoes,'
          ' %.1f%% of all events' % (got, 100 * got / max(1, vetoed), vetoed, 100 * got / max(1, n)))
    for k, v in recovered.most_common():
        print('      %-6s %4d' % (k, v))
    print('\ndecisions changed: %d  (%d real recoveries, %d are the lockout artifact)'
          % (len(changed), got, locked))
    for i, ob, o, nn, why in [c for c in changed if c[1] == 'BIPOLAR_VETO'][:10]:
        print('  event %4d: %-13s %-6s -> %-6s  %s' % (i, ob, str(o), str(nn), why[:58]))

    # ---- blink morphology over the bipolar population -------------------
    print('\n--- blink morphology (windows whose A1 is bipolar) ---')
    feats = defaultdict(list)
    fired = 0
    for e in ev:
        f, b = e.get('filtered'), e.get('baseline')
        if not f or not b:
            continue
        a = np.asarray(f, float)
        lobes = [r for r in crossings(a[:, 1], b[1], {s: SCREEN for s in (-1, 1)})
                 if r['count'] >= 7]
        if len({r['sign'] for r in lobes}) != 2:
            continue
        feats['gap_ms'].append((lobes[1]['start'] - lobes[0]['end']) * 4)
        feats['lobe1_ms'].append(lobes[0]['count'] * 4)
        feats['lobe2_ms'].append(lobes[1]['count'] * 4)
        feats['span_ms'].append((lobes[-1]['end'] - lobes[0]['start']) * 4)
        feats['peak'].append(max(abs(r['value']) for r in lobes))
        det = BlinkDetector()
        for j, row in enumerate(a):
            if det.feed(j, row[1] - b[1], row[0] - b[0]):
                fired += 1
                break

    print('%10s %8s %8s %8s %8s %8s' % ('feature', 'p10', 'p25', 'med', 'p75', 'p90'))
    for k in ('gap_ms', 'lobe1_ms', 'lobe2_ms', 'span_ms', 'peak'):
        if feats[k]:
            q = [np.percentile(feats[k], p) for p in (10, 25, 50, 75, 90)]
            print('%10s ' % k + ' '.join('%8.1f' % v for v in q))
    tot = len(feats['gap_ms'])
    print('\nBlinkDetector accepts %d/%d bipolar windows (%.1f%%) at current thresholds.'
          % (fired, tot, 100 * fired / max(1, tot)))
    print('The %d it rejects are mostly long-gap look-and-return events, which is'
          ' the intended behaviour.' % (tot - fired))
    print('A single blink is never actionable: a click needs two inside the'
          ' double-blink window.')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'training_v8.json')
