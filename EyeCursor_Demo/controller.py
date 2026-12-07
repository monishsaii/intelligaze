"""Sample-clock gesture gate. Independent direction rules; shared action arbitration.

Two detectors consume the same 5-sample-averaged stream:

  * the direction state machine (WARMUP/RECOVERY/IDLE/RECORDING) with its fixed
    450 ms observation window;
  * an optional double-blink click detector (blink.py), which must run in
    parallel because a double blink outlasts one observation window.

VETO SCOPE FIX. A bipolar excursion on A1 now suppresses only the VERTICAL
candidate. It previously set a global veto that discarded every candidate, so a
valid LEFT/RIGHT command was thrown away whenever a blink coincided with a
horizontal gesture. Measured over the 399 banked live events, that hit 27 of the
174 bipolar vetoes (15.5%, i.e. 6.8% of all events), because horizontal gestures
bleed into A1 routinely: accepted LEFT/RIGHT events show a median A1 deviation of
52.8 counts against the 35-count screening level, and 70% of them raise a
sustained A1 lobe at that level.

BLINK CROSSTALK. The reverse leak matters too: a firm blink puts 0.36-0.81x of
its A1 amplitude onto A0, which crossed the LEFT/RIGHT thresholds and turned
deliberate double blinks into RIGHT/LEFT. When a blink is in the window, a
horizontal candidate whose A0 peak is within `xtalk` x the A1 peak is now
discarded as crosstalk (genuine horizontal gestures measure 2.3-10x the other
way round). `xtalk` is learned per person by blink training.

CLICK PRIORITY. With blink clicking on, a direction decided while a blink is in
progress (or a first blink awaits its second) is held until that resolves. If
the blinks complete a double blink, the held direction is dropped and only the
click is emitted.
"""
from collections import deque
import numpy as np
from engine import RATE, GROUPS, crossings
from blink import ClickArbiter, XTALK, XCORR

DEFAULTS = {'LEFT': 65, 'RIGHT': 65, 'UP': 65, 'DOWN': 55}
SCREEN = 35          # lowered screening level for bipolar detection
MARGIN = 1.35        # winner must beat the runner-up by this factor


class Controller:
    def __init__(self, rules, thresholds=None, min_ms=60, window_ms=450, quiet_ms=150,
                 lock_ms=300, reject_bipolar=True, return_ms=1500,
                 blink_click=False, blink_settings=None,
                 return_motion=True, blink_gap_ms=80, hold_ms=140, xtalk=None):
        self.rules = rules
        self.thresholds = thresholds or DEFAULTS.copy()
        self.minimum = max(2, round(min_ms * RATE / 1000))
        self.window = round(window_ms * RATE / 1000)
        self.quiet_needed = round(quiet_ms * RATE / 1000)
        self.lock_needed = round(lock_ms * RATE / 1000)
        self.return_samples = round(return_ms * RATE / 1000)
        self.reject_bipolar = reject_bipolar
        self.return_motion = return_motion
        self.blink_gap = blink_gap_ms
        self.hold = max(self.minimum, round(hold_ms * RATE / 1000))

        self.buf = deque(maxlen=5)
        self.warm = []
        self.base = None
        self.state = 'WARMUP'
        self.quiet = 0
        self.lock = 0
        self.event = []
        self.raw = []
        self.index = 0
        self.blocked_until = {k: 0 for k in DEFAULTS}

        self.axis = [{r['sign']: self.thresholds[k] for k, r in rules.items()
                      if k in GROUPS[ch]} for ch in (0, 1)]
        self.axis = [{s: a.get(s, 1e9) for s in (-1, 1)} for a in self.axis]
        self.neutral = [min(min(a.values()) * .4, 20) for a in self.axis]

        bs = dict(blink_settings or {})
        self.xtalk = float(xtalk if xtalk is not None else bs.get('xtalk', XTALK))
        bs.setdefault('xtalk', self.xtalk)
        self.arbiter = ClickArbiter(**bs) if blink_click else None
        self.last_blink = None
        self.last_blink_at = -10**9
        self.blink_count = 0
        self.click_count = 0
        self.deferred = None
        self.deferred_until = 0
        self.outbox = deque()

    # ------------------------------------------------------------------ feed
    def feed(self, pair):
        """One raw (A0, A1) sample. Returns at most one result, in order."""
        out = self._step(pair)
        if out is not None:
            self.outbox.append(out)
        if self.deferred is not None and (self.index >= self.deferred_until
                                          or not self.arbiter.pending(self.index)):
            held, self.deferred = self.deferred, None
            self.outbox.append(self._finalize(held))
        return self.outbox.popleft() if self.outbox else None

    def clear_guards(self):
        """Forget direction guards and any held decision (used by guided tests)."""
        self.blocked_until = {k: 0 for k in self.blocked_until}
        self.deferred = None
        self.outbox.clear()
        self.state = 'RECOVERY'; self.quiet = 0; self.lock = 0
        self.event = []; self.raw = []

    def _step(self, pair):
        self.index += 1
        if any(v <= 0 or v >= 1023 for v in pair):
            self.buf.clear(); self.warm = []; self.base = None
            self.state = 'WARMUP'; self.quiet = 0; self.event = []; self.raw = []
            if self.arbiter:
                self.arbiter.detector.reset()
            return None

        self.buf.append(pair)
        if len(self.buf) < 5:
            return None
        v = np.mean(self.buf, axis=0)

        if self.base is None:
            self.warm.append(v)
            if len(self.warm) >= RATE:
                self.base = np.median(self.warm, axis=0)
                self.state = 'RECOVERY'; self.lock = 0; self.quiet = 0
            return None

        d = v - self.base

        # --- parallel blink / click path, not gated by the observation window
        if self.arbiter is not None:
            blink = self.arbiter.feed(self.index, float(d[1]), float(d[0]))
            if blink is not None:
                self.last_blink = blink
                self.last_blink_at = self.index
                self.blink_count += 1
                if blink['click']:
                    self.click_count += 1
                    # a confirmed double blink abandons any in-flight direction
                    # event AND any direction held back waiting for this outcome
                    dropped = self.deferred['label'] if self.deferred else None
                    self.deferred = None
                    self.state = 'RECOVERY'; self.lock = 0; self.quiet = 0
                    self.event = []; self.raw = []
                    return dict(kind='click', label='CLICK', accepted=True,
                                reason=blink['reason'] + (f' (held {dropped} dropped)'
                                                          if dropped else ''),
                                blink=blink, dropped=dropped,
                                sample_index=self.index,
                                baseline=self.base.tolist(),
                                crossings=[], candidates=[])

        neutral = all(abs(d[ch]) < self.neutral[ch] for ch in (0, 1))

        if self.state == 'RECOVERY':
            self.lock = max(0, self.lock - 1)
            self.quiet = self.quiet + 1 if neutral else 0
            if neutral:
                self.base += .002 * d
            if not self.lock and self.quiet >= self.quiet_needed:
                self.state = 'IDLE'
            return None

        if self.state == 'IDLE':
            hit = any(d[ch] >= self.axis[ch][1] or d[ch] <= -self.axis[ch][-1]
                      for ch in (0, 1))
            if not hit:
                if neutral:
                    self.base += .004 * d
                return None
            self.state = 'RECORDING'; self.event = []; self.raw = []

        self.event.append(v.tolist())
        self.raw.append(list(pair))
        if len(self.event) < self.window:
            return None

        onset = self.index - len(self.event) + 1
        blink_seen = self.arbiter is not None and self.last_blink_at >= onset
        result = self.classify(self.event, self.base, blink_seen=blink_seen)
        result.update(sample_index=self.index, baseline=self.base.tolist(),
                      raw=self.raw, filtered=self.event, onset=onset)
        self.state = 'RECOVERY'; self.lock = 0; self.quiet = 0
        self.event = []; self.raw = []

        if self.deferred is not None:          # an older held decision goes first
            held, self.deferred = self.deferred, None
            self.outbox.append(self._finalize(held))
        if (result['label'] and self.arbiter is not None
                and self.arbiter.pending(self.index)):
            # A blink is under way: this may be the start of a double blink.
            self.deferred = result
            self.deferred_until = self.index + self.arbiter.double
            return None
        return self._finalize(result)

    def _finalize(self, result):
        """Apply direction lockouts and arm the guards; called at emission time."""
        opposite = {'LEFT': 'RIGHT', 'RIGHT': 'LEFT', 'UP': 'DOWN', 'DOWN': 'UP'}
        label = result['label']
        if label and result['onset'] < self.blocked_until[label]:
            result.update(label=None, accepted=False,
                          reason=f'{label}: direction lockout')
        if result['label']:
            self.blocked_until[label] = self.index + self.lock_needed
            other = opposite[label]
            self.blocked_until[other] = max(self.blocked_until[other],
                                            self.index + self.return_samples)
        return result

    # -------------------------------------------------------------- classify
    def classify(self, event, base, blink_seen=False):
        a = np.asarray(event)
        candidates = []
        all_runs = []
        reasons = []
        vertical_veto = False
        blink_like = blink_seen

        for ch in (0, 1):
            runs = crossings(a[:, ch], base[ch], self.axis[ch])
            all_runs.append(runs)
            valid = [r for r in runs if r['count'] >= self.minimum]

            # A bipolar vertical excursion is ambiguous, not a confirmed blink.
            # Screen at a lower level to catch substantial opposite lobes, but
            # suppress ONLY this channel -- see the module docstring.
            if ch == 1 and self.reject_bipolar:
                screen = crossings(a[:, ch], base[ch],
                                   {s: min(self.axis[ch][s], SCREEN) for s in (-1, 1)})
                lobes = [r for r in screen if r['count'] >= max(5, self.minimum // 2)]
                if len({r['sign'] for r in lobes}) == 2:
                    # The GAP between the two lobes separates the populations.
                    # A blink is a near-contiguous biphasic spike (median 52 ms
                    # measured over the banked events). A deliberate
                    # look-and-return holds gaze at the new level between its two
                    # transitions, giving a much longer plateau (p90 212 ms).
                    gap = (lobes[1]['start'] - lobes[0]['end']) * 1000.0 / RATE
                    if gap <= self.blink_gap or not self.return_motion or blink_seen:
                        vertical_veto = True
                        blink_like = True
                        reasons.append('A1 bipolar, %.0f ms gap: blink%s, vertical '
                                       'suppressed' % (gap, ' (blink detector agrees)'
                                                       if blink_seen else ''))
                        continue
                    # A deliberate look-and-return HOLDS the new gaze position, so
                    # its first lobe is sustained. Measured on labelled training
                    # trials: true gestures hold a median 252 ms, whereas resting
                    # artifacts that also show a long gap peak at 132 ms. Requiring
                    # a real hold keeps the gestures and rejects the artifacts.
                    first = lobes[0]
                    label = next((k for k, r in self.rules.items()
                                  if k in GROUPS[ch] and r['sign'] == first['sign']), None)
                    if label and first['count'] >= self.hold:
                        score = (abs(first['value']) / self.thresholds[label]
                                 * min(first['count'] / self.minimum, 3) ** .5)
                        candidates.append(dict(label=label, score=float(score),
                                               channel=ch, excursion=first,
                                               via='return-motion'))
                        reasons.append('A1 bipolar, %.0f ms gap: look-and-return, '
                                       'first lobe honoured' % gap)
                    else:
                        vertical_veto = True
                        reasons.append('A1 bipolar, %.0f ms gap: first lobe held '
                                       'only %.0f ms, not a look-and-return'
                                       % (gap, first['count'] * 1000.0 / RATE))
                    continue

            if not valid:
                continue
            last = valid[-1]
            label = next((k for k, r in self.rules.items()
                          if k in GROUPS[ch] and r['sign'] == last['sign']), None)
            if label:
                score = (abs(last['value']) / self.thresholds[label]
                         * min(last['count'] / self.minimum, 3) ** .5)
                candidates.append(dict(label=label, score=float(score),
                                       channel=ch, excursion=last))

        # A blink leaks into A0. If the horizontal deflection is no bigger than
        # this person's blink leak ratio, it is crosstalk, not a gaze movement.
        if blink_like and self.reject_bipolar:
            p0 = float(np.max(np.abs(a[:, 0] - base[0])))
            p1 = float(np.max(np.abs(a[:, 1] - base[1])))
            # Leakage is a scaled copy of the A1 waveform, so it also CORRELATES
            # with it (|r| 0.80-0.97 measured). A real gaze shift made during a
            # blink has its own timing (a RIGHT training trial with a hard blink:
            # r = -0.49) and is kept.
            d0, d1 = a[:, 0] - base[0], a[:, 1] - base[1]
            r = (float(np.corrcoef(d0, d1)[0, 1])
                 if d0.std() > 1e-6 and d1.std() > 1e-6 else 0.0)
            if (p0 <= self.xtalk * p1 and abs(r) >= XCORR
                    and any(c['channel'] == 0 for c in candidates)):
                candidates = [c for c in candidates if c['channel'] != 0]
                reasons.append('A0 %.0f is blink crosstalk (%.2fx of A1 %.0f, r %.2f): '
                               'horizontal suppressed' % (p0, p0 / p1, p1, r))

        candidates.sort(key=lambda c: c['score'], reverse=True)
        label = None
        if len(candidates) > 1 and candidates[0]['score'] < MARGIN * candidates[1]['score']:
            reasons.append('Competing channels: ambiguous')
        elif candidates:
            label = candidates[0]['label']
            reasons.append('Accepted strongest qualified candidate'
                           + (' (horizontal retained despite vertical veto)'
                              if vertical_veto else ''))
        elif vertical_veto:
            reasons.append('No direction: blink only')
        else:
            reasons.append('No sustained threshold excursion')

        return dict(kind='direction', label=label, accepted=label is not None,
                    reason='; '.join(reasons), crossings=all_runs,
                    candidates=candidates, vertical_veto=vertical_veto)
