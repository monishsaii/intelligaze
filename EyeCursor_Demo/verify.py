"""Full-screen guided accuracy test, driven by the App's sample loop.

Prompts the subject for each direction (and, with blink click on, a DOUBLE
BLINK), records what the detector emitted during each prompt window, and scores
it. Scoring is strict: the prompt must produce its own output and nothing else,
so a double blink that also moves the cursor, or a gesture that also clicks,
counts as WRONG. This is the only way to get a real accuracy
figure on a new person: the event log stores decisions but never intent.

Phases, counted in samples at 250 Hz so they follow the data, not the wall clock:
    SETTLE -> (clear guards) -> [ READY -> PROMPT -> REST ] x trials -> DONE
"""
import time
from collections import Counter

import numpy as np
from PyQt5 import QtWidgets as Q, QtCore as C, QtGui as G

from engine import RATE

DIRS = ('LEFT', 'RIGHT', 'UP', 'DOWN')
ARROW = {'LEFT': '←', 'RIGHT': '→', 'UP': '↑', 'DOWN': '↓', 'CLICK': '◉ ◉'}
OFFSET = {'LEFT': (-1, 0), 'RIGHT': (1, 0), 'UP': (0, -1), 'DOWN': (0, 1)}


class Verify(Q.QWidget):
    def __init__(self, stop, reps=3, settle_s=6.0, ready_s=1.5,
                 prompt_s=3.0, rest_s=1.0, clicks=False):
        super().__init__()
        self.setWindowTitle('IntelliGaze Studio - Guided accuracy test')
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.stop = stop
        self.kinds = DIRS + (('CLICK',) if clicks else ())
        self.trials = [d for _ in range(reps) for d in self.kinds]
        self.reps = reps
        self.n_settle = int(settle_s * RATE)
        self.n_ready = int(ready_s * RATE)
        self.n_prompt = int(prompt_s * RATE)
        self.n_rest = int(rest_s * RATE)
        self.phase = 'SETTLE'
        self.count = 0
        self.index = 0
        self.seen = []
        self.axis = None
        self.results = []
        self.note = ''
        self.shortcut = Q.QShortcut(G.QKeySequence('Escape'), self)
        self.shortcut.activated.connect(stop)

    # ---------------------------------------------------------------- driving
    def tick(self, result):
        """One sample consumed. result is the controller event or None.

        Returns None, 'CLEAR_GUARDS' or 'FINISHED'.
        """
        self.count += 1
        if self.phase == 'PROMPT' and result is not None:
            if result.get('kind') == 'click':
                self.seen.append('CLICK')
            elif result.get('label'):
                self.seen.append(result['label'])
                self._axis(result)
            else:
                self.note = result.get('reason', '')[:70]
                self._axis(result)

        if self.phase == 'SETTLE':
            if self.count >= self.n_settle:
                self._to('READY')
                return 'CLEAR_GUARDS'
        elif self.phase == 'READY':
            if self.count >= self.n_ready:
                self._to('PROMPT')
                self.seen = []
                self.axis = None
                self.note = ''
        elif self.phase == 'PROMPT':
            if self.count >= self.n_prompt:
                self._score()
                self._to('REST')
        elif self.phase == 'REST':
            if self.count >= self.n_rest:
                self.index += 1
                if self.index >= len(self.trials):
                    self.phase = 'DONE'
                    self.update()
                    return 'FINISHED'
                self._to('READY')
        return None

    def _to(self, phase):
        self.phase = phase
        self.count = 0
        self.update()

    def _axis(self, result):
        f, b = result.get('filtered'), result.get('baseline')
        if not f or not b:
            return
        a = np.asarray(f, float)
        p0 = float(np.max(np.abs(a[:, 0] - b[0])))
        p1 = float(np.max(np.abs(a[:, 1] - b[1])))
        if self.target() == 'CLICK':
            return
        want, other = ((p0, p1) if self.target() in ('LEFT', 'RIGHT') else (p1, p0))
        self.axis = (p0, p1, want / max(other, 1e-9))

    def _score(self):
        d = self.target()
        extra = [x for x in self.seen if x != d]
        if d in self.seen and not extra:
            v = 'HIT'
        elif d in self.seen:
            v = 'WRONG: also ' + '/'.join(extra)
        elif self.seen:
            v = 'WRONG: ' + '/'.join(self.seen)
        else:
            v = 'MISS'
        self.results.append(dict(intended=d, detected=list(self.seen), verdict=v,
                                 axis=self.axis, note=self.note))

    def target(self):
        return self.trials[min(self.index, len(self.trials) - 1)]

    # ---------------------------------------------------------------- scoring
    def summary(self):
        hit = Counter(); wrong = Counter(); miss = Counter(); conf = Counter()
        diag = 0
        for r in self.results:
            d = r['intended']
            if r['verdict'].startswith('HIT'):
                hit[d] += 1
            elif r['verdict'].startswith('WRONG'):
                wrong[d] += 1
                for l in r['detected']:
                    conf[(d, l)] += 1
            else:
                miss[d] += 1
            if r['axis'] and r['axis'][2] < 1.0:
                diag += 1
        tot = len(self.results)
        return dict(hit=hit, wrong=wrong, miss=miss, conf=conf, diagonal=diag,
                    total=tot, correct=sum(hit.values()),
                    accuracy=100.0 * sum(hit.values()) / max(1, tot))

    def lines(self):
        """Plain-text report for the log pane."""
        s = self.summary()
        out = ['GUIDED ACCURACY TEST  -  %d/%d = %.0f%%'
               % (s['correct'], s['total'], s['accuracy'])]
        for d in self.kinds:
            n = s['hit'][d] + s['wrong'][d] + s['miss'][d]
            if n:
                out.append('  %-6s %d/%d hit, %d wrong, %d missed'
                           % (d, s['hit'][d], n, s['wrong'][d], s['miss'][d]))
        if s['conf']:
            out.append('  confusions: ' + ', '.join('%s->%s x%d' % (a, b, v)
                                                    for (a, b), v in s['conf'].most_common()))
        if s['diagonal']:
            out.append('  AXIS WARNING: %d trial(s) put more signal on the wrong '
                       'channel - diagonal eye movement or electrode placement'
                       % s['diagonal'])
        for r in self.results:
            ax = ('  [A0=%.0f A1=%.0f ratio %.1f:1]' % r['axis']) if r['axis'] else ''
            out.append('    %-6s -> %-14s%s' % (r['intended'], r['verdict'], ax))
        return out

    # ---------------------------------------------------------------- display
    def closeEvent(self, e):
        e.ignore()
        self.stop()

    def paintEvent(self, e):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        p.fillRect(self.rect(), G.QColor('#101827'))
        w, h = self.width(), self.height()

        def text(y, s, size, color='#ffffff', bold=True):
            p.setPen(G.QColor(color))
            f = G.QFont('Segoe UI')
            f.setPixelSize(int(size))
            f.setBold(bold)
            p.setFont(f)
            p.drawText(C.QRect(0, int(y * h), w, int(h * .11)), C.Qt.AlignCenter, s)

        if self.phase == 'DONE':
            s = self.summary()
            ok = s['accuracy'] >= 75 and not s['wrong']
            text(.06, 'ACCURACY  %d / %d  =  %.0f%%'
                 % (s['correct'], s['total'], s['accuracy']), min(64, w // 22),
                 '#4ade80' if ok else '#fbbf24')
            y = .20
            for d in self.kinds:
                n = s['hit'][d] + s['wrong'][d] + s['miss'][d]
                if not n:
                    continue
                col = '#4ade80' if s['hit'][d] == n else ('#f87171' if s['wrong'][d] else '#fbbf24')
                text(y, '%-6s  %d/%d hit    %d wrong    %d missed'
                     % (d, s['hit'][d], n, s['wrong'][d], s['miss'][d]), 30, col)
                y += .095
            if s['diagonal']:
                text(y + .02, 'AXIS WARNING: %d trial(s) loaded the wrong channel'
                     % s['diagonal'], 24, '#f87171')
                text(y + .10, 'Move the eyes along ONE axis only; keep the head still.',
                     20, '#fbbf24', False)
                text(y + .17, 'If it persists, re-site the electrodes - thresholds cannot fix it.',
                     20, '#94a3b8', False)
            else:
                text(y + .04, 'Full per-trial detail is in the log of the main window.',
                     20, '#94a3b8', False)
            text(.90, 'Escape or Stop control to return', 16, '#94a3b8', False)
            return

        if self.phase == 'SETTLE':
            left = max(0, (self.n_settle - self.count) / RATE)
            text(.30, 'LOOK STRAIGHT', min(60, w // 24), '#93c5fd')
            text(.45, 'settling baseline - %.0f s' % left, 26, '#cbd5e1', False)
            text(.58, 'Relax. Blink normally.', 22, '#94a3b8', False)
            text(.90, 'ESC to cancel', 14, '#94a3b8', False)
            return

        d = self.target()
        text(.05, 'trial %d of %d' % (self.index + 1, len(self.trials)), 22, '#93c5fd')
        if self.phase == 'PROMPT':
            text(.18, 'DOUBLE BLINK' if d == 'CLICK' else 'LOOK  ' + d,
                 min(80, w // 18), '#4ade80')
            text(.33, ARROW[d], min(140, w // 10), '#4ade80')
        elif self.phase == 'READY':
            text(.18, 'get ready ...', 40, '#94a3b8')
            text(.33, ARROW[d], min(140, w // 10), '#475569')
        else:
            text(.18, 'return to centre', 36, '#93c5fd')
            if self.results:
                r = self.results[-1]
                col = ('#4ade80' if r['verdict'].startswith('HIT')
                       else '#f87171' if r['verdict'].startswith('WRONG') else '#fbbf24')
                text(.33, r['verdict'], 44, col)

        for name, (x, y) in dict(OFFSET, CLICK=(0, 0)).items():
            if d == 'CLICK' and name != 'CLICK':
                continue                      # only the centre dot for a blink prompt
            on = (name == d and self.phase == 'PROMPT')
            px = int(w * (.5 + .36 * x))
            py = int(h * (.62 + .26 * y))
            p.setPen(C.Qt.NoPen)
            p.setBrush(G.QColor('#4ade80' if on else '#475569'))
            r = 26 if on else 10
            p.drawEllipse(C.QPoint(px, py), r, r)

        done = len(self.results)
        if done:
            s = self.summary()
            text(.84, 'so far: %d/%d correct' % (s['correct'], done), 20, '#93c5fd', False)
        text(.91, ('Look at the centre dot and blink twice, firmly. ESC to cancel'
                   if d == 'CLICK' else
                   'Move only your eyes. Hold for about a second, then return. ESC to cancel'),
             15, '#94a3b8', False)
