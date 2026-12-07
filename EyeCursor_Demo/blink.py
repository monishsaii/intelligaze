"""Double-blink click detection, plus per-person blink training.

Runs in parallel with the direction state machine in controller.Controller, on
the same 5-sample-averaged signal. It CANNOT live inside Controller.classify:
that observes a fixed 450 ms window and then sits in RECOVERY for >=150 ms,
whereas a double blink spans ~400-900 ms, so the second blink would either
straddle the window boundary or land in RECOVERY and be discarded.

A blink is a near-contiguous BIPHASIC spike on A1 (close-open, no plateau). A
deliberate look-and-return holds gaze between its two transitions, so the GAP
between the two lobes is the discriminator; lobe duration and amplitude are only
sanity bounds.

CROSSTALK. A blink also leaks into the horizontal channel. Measured on the live
session of 2026-12-07: ordinary blinks leak 0.1-0.25x of their A1 amplitude into
A0, but firm, deliberate blinks (A1 300-470 counts) leaked 0.36-0.81x -- enough
to cross the LEFT/RIGHT thresholds. The old absolute limit (A0 < 65) therefore
rejected exactly the blinks a user makes when trying to click, while the
direction detector read their leakage as RIGHT/LEFT. Real horizontal gestures
have the opposite ratio: A0 is 2.3-10x A1. So a blink is accepted when A0 is
small OR when A0 <= XTALK x A1, and fit_blink() learns XTALK per person.

Single blinks are deliberately NOT actionable: spontaneous blink rate is
15-20/min, so a single-blink click would fire every few seconds.
"""
import numpy as np
from engine import RATE, filtered

SCREEN = 35          # ADC counts; the same lowered screen the bipolar veto uses
MIN_LOBE_MS = 28     # each lobe must be sustained at least this long
MAX_GAP_MS = 80      # plateau longer than this => look-and-hold, not a blink
MAX_LOBE_MS = 240    # a lobe longer than this is a sustained gesture
MAX_SPAN_MS = 400    # the whole blink must complete inside this
MIN_PEAK = 60        # ADC counts; rejects low-amplitude wobble
MAX_A0 = 65          # A0 below this is always acceptable
XTALK = 0.75         # ...and above it, A0 may be at most this fraction of A1
XCORR = 0.75         # controller: A0 counts as blink leak only if it tracks A1 this well

DOUBLE_MS = 600      # second blink must arrive within this of the first
MIN_SEP_MS = 100     # ...but not sooner than this (guards double-counting)
COOLDOWN_MS = 1500   # no further click until this has elapsed

DETECTOR_KEYS = ('screen', 'min_lobe_ms', 'max_gap_ms', 'max_lobe_ms', 'max_span_ms',
                 'min_peak', 'max_a0', 'xtalk')


def _samples(ms):
    return max(1, round(ms * RATE / 1000))


def _ms(n):
    return round(n * 1000 / RATE)


class BlinkDetector:
    """Single-blink morphology detector: lobe -> gap -> opposite lobe."""

    def __init__(self, screen=SCREEN, min_lobe_ms=MIN_LOBE_MS, max_gap_ms=MAX_GAP_MS,
                 max_lobe_ms=MAX_LOBE_MS, max_span_ms=MAX_SPAN_MS,
                 min_peak=MIN_PEAK, max_a0=MAX_A0, xtalk=XTALK):
        self.screen = screen
        self.min_lobe = _samples(min_lobe_ms)
        self.max_gap = _samples(max_gap_ms)
        self.max_lobe = _samples(max_lobe_ms)
        self.max_span = _samples(max_span_ms)
        self.min_peak = min_peak
        self.max_a0 = max_a0
        self.xtalk = xtalk
        self.rejected = None      # why the last candidate failed, for diagnostics
        self.reset()

    def reset(self):
        self.state = 'IDLE'
        self.sign = 0
        self.lobe = 0
        self.lobe1 = 0
        self.gap = 0
        self.peak = 0.0
        self.peak2 = 0.0
        self.a0peak = 0.0
        self.start = 0

    def _fail(self, why):
        self.rejected = why
        self.reset()
        return None

    def feed(self, index, d_vert, d_horiz):
        """One averaged sample; d_* are deviations from the tracked baseline.

        Returns a dict describing a completed single blink, else None.
        """
        sign = 1 if d_vert >= self.screen else -1 if d_vert <= -self.screen else 0

        if self.state != 'IDLE':
            self.a0peak = max(self.a0peak, abs(d_horiz))
            if index - self.start > self.max_span:
                return self._fail('span longer than %d ms' % _ms(self.max_span))

        if self.state == 'IDLE':
            if sign:
                self.state = 'LOBE1'
                self.sign = sign
                self.lobe = 1
                self.peak = abs(d_vert)
                self.a0peak = abs(d_horiz)
                self.start = index
            return None

        if self.state == 'LOBE1':
            if sign == self.sign:
                self.lobe += 1
                self.peak = max(self.peak, abs(d_vert))
                if self.lobe > self.max_lobe:
                    return self._fail('first lobe longer than %d ms' % _ms(self.max_lobe))
                return None
            if self.lobe < self.min_lobe:
                return self._fail('first lobe shorter than %d ms' % _ms(self.min_lobe))
            self.lobe1 = self.lobe
            if sign == -self.sign:        # straight into the opposite lobe, no plateau
                self.state = 'LOBE2'
                self.lobe = 1
                self.gap = 0
                self.peak2 = abs(d_vert)
            else:
                self.state = 'GAP'
                self.gap = 1
            return None

        if self.state == 'GAP':
            self.gap += 1
            if sign == -self.sign:
                self.state = 'LOBE2'
                self.lobe = 1
                self.peak2 = abs(d_vert)
                return None
            if sign == self.sign:
                if self.gap <= 3:         # momentary dip below the screen: same lobe
                    self.state = 'LOBE1'
                    self.lobe = self.lobe1 + self.gap
                    return None
                return self._fail('second excursion in the same direction')
            if self.gap > self.max_gap:
                return self._fail('gap longer than %d ms (look-and-hold)' % _ms(self.max_gap))
            return None

        if self.state == 'LOBE2':
            if sign == -self.sign:
                self.lobe += 1
                self.peak2 = max(self.peak2, abs(d_vert))
                if self.lobe > self.max_lobe:
                    return self._fail('second lobe longer than %d ms' % _ms(self.max_lobe))
                return None
            lobe2 = self.lobe
            peak = max(self.peak, self.peak2)
            ratio = self.a0peak / max(peak, 1e-9)
            if lobe2 < self.min_lobe:
                return self._fail('second lobe shorter than %d ms' % _ms(self.min_lobe))
            if peak < self.min_peak:
                return self._fail('peak %.0f below %.0f' % (peak, self.min_peak))
            if self.a0peak >= self.max_a0 and ratio > self.xtalk:
                return self._fail('A0 %.0f is %.2fx of A1 (limit %.2fx): horizontal movement'
                                  % (self.a0peak, ratio, self.xtalk))
            out = dict(index=index, first_sign=self.sign,
                       lobe1_ms=_ms(self.lobe1), lobe2_ms=_ms(lobe2),
                       gap_ms=_ms(self.gap), span_ms=_ms(index - self.start),
                       peak=round(peak, 1), a0_peak=round(self.a0peak, 1),
                       ratio=round(ratio, 2))
            self.rejected = None
            self.reset()
            return out

        return None


class ClickArbiter:
    """Turns two blinks inside DOUBLE_MS into one click, with a cooldown."""

    def __init__(self, double_ms=DOUBLE_MS, min_sep_ms=MIN_SEP_MS,
                 cooldown_ms=COOLDOWN_MS, **detector_kw):
        self.double = _samples(double_ms)
        self.min_sep = _samples(min_sep_ms)
        self.cool = _samples(cooldown_ms)
        self.detector = BlinkDetector(**{k: v for k, v in detector_kw.items()
                                         if k in DETECTOR_KEYS})
        self.first = None
        self.ready_at = 0

    def pending(self, index):
        """True while a blink is in progress or a first blink awaits its second."""
        return (self.detector.state != 'IDLE'
                or (self.first is not None and index - self.first <= self.double))

    def feed(self, index, d_vert, d_horiz):
        blink = self.detector.feed(index, d_vert, d_horiz)
        if blink is None:
            return None
        if index < self.ready_at:
            return dict(kind='blink', click=False,
                        reason='Blink ignored: click cooldown active', **blink)
        if self.first is not None and self.min_sep <= index - self.first <= self.double:
            interval = _ms(index - self.first)
            self.first = None
            self.ready_at = index + self.cool
            return dict(kind='blink', click=True, interval_ms=interval,
                        reason='Double blink confirmed (%d ms apart)' % interval, **blink)
        self.first = index
        return dict(kind='blink', click=False,
                    reason='Single blink: awaiting second', **blink)


# ---------------------------------------------------------------- training
MEASURE_SCREEN = 30      # low, fixed screen used only to measure training blinks
MEASURE_GAP_MS = 200     # generous: measure the gap, do not judge it here


def _deviations(record, part='raw'):
    """Filtered deviations of one capture of a training record, from the rest baseline."""
    rest = np.asarray(record['rest'], float)
    x = np.asarray(record[part], float)
    base = [float(np.median(filtered(rest[:, ch])[-250:])) for ch in (0, 1)]
    noise = [float(np.percentile(np.abs(filtered(rest[:, ch])[-250:] - base[ch]), 95))
             for ch in (0, 1)]
    d = np.stack([filtered(x[:, ch]) - base[ch] for ch in (0, 1)], axis=1)
    return d, noise


def count_clicks(settings, d):
    """Clicks a ClickArbiter with these settings emits over deviation array d."""
    arb = ClickArbiter(**{k: v for k, v in settings.items() if k != 'trials'})
    n = 0
    for i, (h, v) in enumerate(d.tolist()):
        b = arb.feed(i, v, h)
        if b and b['click']:
            n += 1
    return n


def measure(record):
    """Every blink-like A1 event in a training capture, with its morphology.

    Deliberately permissive: it measures shapes so fit_blink() can set limits; it
    does not decide what counts as a blink.
    """
    d, noise = _deviations(record)
    screen = max(MEASURE_SCREEN, 3 * noise[1])
    v = d[:, 1]
    runs = []
    for i, x in enumerate(v):
        s = 1 if x >= screen else -1 if x <= -screen else 0
        if not s:
            continue
        if runs and runs[-1]['sign'] == s and i - runs[-1]['end'] <= 3:
            r = runs[-1]
            r['end'] = i
            r['peak'] = max(r['peak'], abs(x))
        else:
            runs.append(dict(sign=s, start=i, end=i, peak=abs(x)))
    runs = [r for r in runs if r['end'] - r['start'] + 1 >= 3]

    out, i = [], 0
    max_gap = _samples(MEASURE_GAP_MS)
    while i < len(runs):
        a = runs[i]
        b = runs[i + 1] if i + 1 < len(runs) else None
        if b and b['sign'] == -a['sign'] and b['start'] - a['end'] - 1 <= max_gap:
            lo, hi = a['start'], b['end']
            peak = max(a['peak'], b['peak'])
            a0 = float(np.max(np.abs(d[lo:hi + 1, 0])))
            out.append(dict(shape='bi', first_sign=a['sign'], start=lo, end=hi,
                            lobe1_ms=_ms(a['end'] - a['start'] + 1),
                            lobe2_ms=_ms(b['end'] - b['start'] + 1),
                            gap_ms=_ms(max(0, b['start'] - a['end'] - 1)),
                            span_ms=_ms(hi - lo), peak=peak, a0_peak=a0,
                            ratio=a0 / max(peak, 1e-9)))
            i += 2
        else:
            lo, hi = a['start'], a['end']
            a0 = float(np.max(np.abs(d[lo:hi + 1, 0])))
            out.append(dict(shape='mono', first_sign=a['sign'], start=lo, end=hi,
                            lobe1_ms=_ms(hi - lo + 1), lobe2_ms=0, gap_ms=0,
                            span_ms=_ms(hi - lo), peak=a['peak'], a0_peak=a0,
                            ratio=a0 / max(a['peak'], 1e-9)))
            i += 1
    # ignore tiny wobble: keep events at least 35% of the capture's largest
    if out:
        big = max(e['peak'] for e in out)
        out = [e for e in out if e['peak'] >= .35 * big]
    return out


def _clamp(x, lo, hi):
    return float(min(hi, max(lo, x)))


def fit_blink(records, negatives=()):
    """Learn one person's blink profile from 'BLINK' (double-blink) training trials.

    Returns (profile or None, report lines). The profile holds BlinkDetector and
    ClickArbiter keyword arguments, plus 'xtalk', the largest A0/A1 ratio a
    blink may show before it is treated as a horizontal movement.

    negatives: the person's other training records (CENTER and directions). Both
    of their captures are replayed to count false clicks, and the double-blink
    window and minimum amplitude are chosen to keep true clicks while avoiding
    those -- people blink twice while looking straight more often than expected.
    """
    lines = []
    good, blinks, intervals = 0, [], []
    mono = 0
    for n, r in enumerate(records, 1):
        ev = measure(r)
        bi = [e for e in ev if e['shape'] == 'bi']
        mono += sum(1 for e in ev if e['shape'] == 'mono')
        if len(bi) >= 2:
            pair = bi[:2]
            good += 1
            blinks.extend(pair)
            intervals.append(_ms(pair[1]['end'] - pair[0]['end']))
            lines.append('  trial %d: 2 blinks, %d ms apart, peaks %.0f/%.0f, '
                         'A0 leak %.2fx/%.2fx' % (n, intervals[-1], pair[0]['peak'],
                                                  pair[1]['peak'], pair[0]['ratio'],
                                                  pair[1]['ratio']))
        elif len(bi) == 1:
            lines.append('  trial %d: only ONE blink found - blink twice, quickly' % n)
        elif ev:
            lines.append('  trial %d: excursion was not blink-shaped (no up-down spike)' % n)
        else:
            lines.append('  trial %d: no blink seen - blink firmly' % n)

    if good < 3:
        lines.insert(0, 'BLINK TRAINING: only %d of %d trials had a clean double blink '
                        '(need 3). Profile NOT changed.' % (good, len(records)))
        if mono > good:
            lines.append('  !! Blinks look one-sided. Check the vertical electrodes '
                         '(above and below the eye).')
        return None, lines

    peaks = [b['peak'] for b in blinks]
    lobes = [b['lobe1_ms'] for b in blinks] + [b['lobe2_ms'] for b in blinks]
    gaps = [b['gap_ms'] for b in blinks]
    spans = [b['span_ms'] for b in blinks]
    ratios = [b['ratio'] for b in blinks]

    profile = dict(
        screen=round(_clamp(.25 * min(peaks), 30, 60)),
        min_lobe_ms=round(_clamp(.5 * min(lobes), 12, 40)),
        max_lobe_ms=round(_clamp(1.5 * max(lobes), 160, 500)),
        max_gap_ms=round(_clamp(1.5 * max(gaps) + 20, 40, 160)),
        max_span_ms=round(_clamp(1.4 * max(spans), 300, 900)),
        min_peak=round(_clamp(.5 * min(peaks), 50, 300)),
        max_a0=MAX_A0,
        xtalk=round(_clamp(1.3 * max(ratios), .35, .9), 2),
        double_ms=int(round(_clamp(1.3 * max(intervals) + 60, 400, 1500), -1)),
        min_sep_ms=round(_clamp(.5 * min(intervals), 80, 300)),
        trials=good,
    )

    # Choose the double-blink window and the amplitude floor by replaying the
    # person's own recordings: positives must click, negatives must not.
    pos = [_deviations(r)[0] for r in records]
    neg = [_deviations(r, part)[0] for r in negatives for part in ('rest', 'raw')]
    best = None
    for dscale in (1.15, 1.4):
        for pk in (.5, .7, .85):
            cand = dict(profile,
                        double_ms=int(round(_clamp(dscale * max(intervals) + 60, 400, 1500), -1)),
                        min_peak=round(_clamp(pk * min(peaks), 50, 400)))
            hit = sum(1 for d in pos if count_clicks(cand, d) >= 1)
            false = sum(count_clicks(cand, d) for d in neg)
            key = (hit - 2 * false, dscale, -pk)      # ties: the more tolerant setting
            if best is None or key > best[0]:
                best = (key, cand, hit, false)
    _, profile, hit, false = best
    profile['recognised'] = hit
    profile['false_clicks'] = false
    lines.insert(0, 'BLINK TRAINING: %d of %d trials usable' % (good, len(records)))
    lines.append('  blink peak %.0f-%.0f, lobes %d-%d ms, gap %d-%d ms, span %d-%d ms'
                 % (min(peaks), max(peaks), min(lobes), max(lobes), min(gaps), max(gaps),
                    min(spans), max(spans)))
    lines.append('  blinks leak %.2f-%.2fx into A0 -> horizontal moves smaller than %.2fx '
                 'of a blink are treated as blink crosstalk'
                 % (min(ratios), max(ratios), profile['xtalk']))
    lines.append('  blinks %d-%d ms apart -> double-blink window %d ms, minimum blink '
                 'size %d' % (min(intervals), max(intervals), profile['double_ms'],
                              profile['min_peak']))
    lines.append('  SELF-TEST: double blink recognised in %d/%d training trials; '
                 '%d false click(s) in %d other recordings (%d s of signal)'
                 % (hit, len(records), false, len(negatives), 6 * len(negatives)))
    if hit < len(records):
        lines.append('  -> retrain BLINK if this is low: blink twice, firmly, about '
                     'half a second apart.')
    if false:
        lines.append('  -> false clicks come from natural double blinks while looking '
                     'straight; a longer cooldown or firmer deliberate blinks reduce them.')
    if max(ratios) > .7:
        lines.append('  !! Blinks leak strongly into the horizontal channel. Re-seat the '
                     'horizontal electrodes level with the eyes, away from the eyelids.')
    return profile, lines
