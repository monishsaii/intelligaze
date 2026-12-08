import sys,time,json
from pathlib import Path
from collections import deque
import numpy as np
import serial
from serial.tools import list_ports
from PyQt5 import QtWidgets as Q, QtCore as C, QtGui as G
import pyqtgraph as pg
import pyautogui as mouse
from controller import Controller, DEFAULTS
from engine import RATE,GROUPS,analyze,learn,LABELS,filtered,reprocess,suggest_thresholds,axis_report
from verify import Verify
from blink import fit_blink, measure
ROOT=Path(__file__).resolve().parent
PROFILE=ROOT/'training_v8.json'
DIAG=ROOT/'events_log.json'          # diagnostics, kept out of the training store
MAX_EVENTS=400                        # hard cap: the log no longer grows forever
DIR={'LEFT':(-1,0),'RIGHT':(1,0),'UP':(0,-1),'DOWN':(0,1)}
mouse.FAILSAFE=True
mouse.PAUSE=0
STATUS={'WARMUP':'Initializing baseline','RECOVERY':'Waiting for signal to settle','IDLE':'Ready for eye movement','RECORDING':'Analyzing movement'}
ARROWS={'LEFT':'←','RIGHT':'→','UP':'↑','DOWN':'↓','CLICK':'◉'}

class GlobalEsc:
    """Esc pressed anywhere on the desktop, not only in this app (Windows).

    Desktop control runs while other apps have keyboard focus, so a Qt
    shortcut never fires. On other platforms this always reports False and the
    PyAutoGUI corner fail-safe remains the way to stop."""
    def __init__(self):
        self.down=False
        try:
            import ctypes;self.user32=ctypes.windll.user32
        except (ImportError,AttributeError):self.user32=None
    @property
    def available(self):return self.user32 is not None
    def pressed(self):
        if self.user32 is None:return False
        now=bool(self.user32.GetAsyncKeyState(0x1B)&0x8000)
        edge=now and not self.down;self.down=now
        return edge
    def reset(self):
        self.down=True if self.user32 is None else bool(self.user32.GetAsyncKeyState(0x1B)&0x8000)

class Guide(Q.QWidget):
    def __init__(self,cancel):
        super().__init__();self.setWindowTitle('Guided training');self.label='CENTER';self.phase='REST';self.detail='';self.progress='';self.cancel=cancel
    def keyPressEvent(self,e):
        if e.key()==C.Qt.Key_Escape:self.cancel()
    def closeEvent(self,e):
        e.ignore();self.cancel()
    def paintEvent(self,e):
        p=G.QPainter(self);p.setRenderHint(G.QPainter.Antialiasing);p.fillRect(self.rect(),G.QColor('#101827'));w,h=self.width(),self.height()
        def text(y,s,size,color='#ffffff'):
            p.setPen(G.QColor(color));p.setFont(G.QFont('Segoe UI',size,G.QFont.Bold));p.drawText(C.QRect(0,int(y*h),w,int(h*.10)),C.Qt.AlignCenter,s)
        text(.04,self.progress,22,'#93c5fd');text(.16,self.detail,24,'#cbd5e1')
        heading='LOOK STRAIGHT' if self.phase=='REST' or self.label=='CENTER' else ('DOUBLE BLINK NOW' if self.label=='BLINK' else 'LOOK '+self.label)
        text(.30,heading, max(24,min(48,w//30)))
        for label,(x,y) in {'CENTER':(0,0),**DIR}.items():
            active=label==('CENTER' if self.phase=='REST' or self.label=='BLINK' else self.label)
            px=int(w*(.5+.43*x));py=int(h*(.52+.40*y));p.setPen(C.Qt.NoPen);p.setBrush(G.QColor('#4ade80' if active else '#475569'));r=22 if active else 8;p.drawEllipse(C.QPoint(px,py),r,r)
        text(.68,'Move only your eyes. Keep your head still.',22)
        text(.79,'Look toward the dot once; return on the next REST instruction.' if self.label in DIR else ('Look at the centre dot. Blink TWICE, firmly, like a double-click. Once only.' if self.label=='BLINK' else 'Keep your gaze centered.'),20,'#93c5fd')
        text(.87,'ESC to cancel',12,'#94a3b8')

class Demo(Q.QWidget):
    """Presentation-only view; no changes to acquisition or classification."""
    def __init__(self,stop):
        super().__init__();self.stop=stop;self.setWindowTitle('IntelliGaze Studio — Live Demonstration')
        self.setFocusPolicy(C.Qt.StrongFocus);self.label=None;self.last_label='NONE';self.flash_until=0;self.reason='Look straight while the system initializes';self.raw=None;self.values=None;self.base=None;self.state='WARMUP';self.count=0;self.setMouseTracking(True)
        self.clicks=0;self.click_flash=0;self.blink=None;self.blink_count=0;self.blink_enabled=False;self.double_ms=600
        self.setStyleSheet('QWidget{background:#101827;color:#f1f5f9} QPushButton{background:#9f303d;color:white;border:1px solid #e06a73;border-radius:8px;padding:12px 22px;font-size:18px;font-weight:bold}')
        self.stop_button=Q.QPushButton('Stop control  ·  Esc',self);self.stop_button.setFocusPolicy(C.Qt.NoFocus);self.stop_button.clicked.connect(stop);self.stop_button.adjustSize()
        self.shortcut=Q.QShortcut(G.QKeySequence('Escape'),self);self.shortcut.activated.connect(stop)
    def resizeEvent(self,e):
        self.stop_button.move(self.width()-self.stop_button.width()-24,22);super().resizeEvent(e)
    def closeEvent(self,e):
        e.ignore();self.stop()
    def event_result(self,result):
        self.label=result['label'];self.reason=result['reason'];self.flash_until=time.monotonic()+.8
        if self.label:self.last_label=self.label;self.count+=1
        self.update()
    def click_result(self,result,sent):
        self.reason=result['reason']+('' if sent else '  (preview — click not sent in Test mode)')
        self.last_label='CLICK';self.clicks+=1;self.click_flash=time.monotonic()+.8;self.label=None
        self.update()
    def readings(self,raw,values,controller):
        self.raw=raw;self.values=values;self.base=controller.base;self.state=controller.state
        self.blink=controller.last_blink;self.blink_count=controller.blink_count
        self.blink_enabled=controller.arbiter is not None
        if controller.arbiter is not None:self.double_ms=round(controller.arbiter.double*1000/RATE)
        self.update()
    def paintEvent(self,e):
        p=G.QPainter(self);p.setRenderHint(G.QPainter.Antialiasing);p.fillRect(self.rect(),G.QColor('#101827'))
        w,h=self.width(),self.height();p.scale(w/1200,h/760)
        def rect(x,y,a,b,color,stroke='#334155'):
            p.setPen(G.QPen(G.QColor(stroke),1.3));p.setBrush(G.QColor(color));p.drawRoundedRect(C.QRectF(x,y,a,b),14,14)
        def text(x,y,a,b,s,size=20,color='#f1f5f9',bold=False,align=C.Qt.AlignCenter):
            f=G.QFont('Segoe UI');f.setPixelSize(size);f.setBold(bold);p.setFont(f);p.setPen(G.QColor(color));p.drawText(C.QRectF(x,y,a,b),int(align),str(s))
        text(30,18,780,42,'IntelliGaze Studio  /  LIVE DEMONSTRATION',27,bold=True,align=C.Qt.AlignVCenter|C.Qt.AlignLeft)
        text(30,61,780,24,'EOG eye movement  •  Independent channels  •  Mouse control active',16,'#93a4bb',align=C.Qt.AlignVCenter|C.Qt.AlignLeft)
        for ch,(x,name,color) in enumerate([(30,'A0  /  HORIZONTAL','#60a5fa'),(610,'A1  /  VERTICAL','#4ade80')]):
            rect(x,105,560,133,'#1a2638');text(x+15,114,530,25,name,17,color,True)
            val='—' if self.values is None else f'{self.values[ch]:.1f}'
            text(x+12,140,250,60,val,48,color,True)
            text(x+12,200,250,25,'FILTERED ADC',14,'#94a3b8')
            raw='—' if self.raw is None else str(self.raw[ch]);base='—' if self.base is None else f'{self.base[ch]:.1f}'
            delta='—' if self.base is None or self.values is None else f'{self.values[ch]-self.base[ch]:+.1f}'
            text(x+268,145,275,25,f'Raw ADC: {raw}',19);text(x+268,175,275,25,f'Baseline: {base}',19);text(x+268,205,275,25,f'Deviation: {delta}',19,color,True)
        active=self.label if time.monotonic()<self.flash_until else None
        for name,x,y,arrow in [('UP',490,252,'↑'),('LEFT',250,375,'←'),('RIGHT',730,375,'→'),('DOWN',490,498,'↓')]:
            on=active==name;rect(x,y,220,110,'#166534' if on else '#1a2638','#4ade80' if on else '#334155');text(x,y+4,220,55,arrow,54,'#ffffff' if on else '#64748b',True);text(x,y+59,220,44,name,29,'#ffffff' if on else '#cbd5e1',True)
        clicking=time.monotonic()<self.click_flash
        rect(490,375,220,110,'#1e3a8a' if clicking else '#172334','#60a5fa' if clicking else '#334155')
        text(490,381,220,28,'LAST DETECTED',14,'#94a3b8');text(490,410,220,48,self.last_label,30,'#60a5fa' if clicking else ('#4ade80' if self.last_label!='NONE' else '#cbd5e1'),True)
        if self.blink_enabled:
            b=self.blink
            rect(30,545,1140,68,'#1a2638')
            detail='—' if not b else f"gap {b['gap_ms']} ms · lobes {b['lobe1_ms']}/{b['lobe2_ms']} ms · span {b['span_ms']} ms · peak {b['peak']}"
            text(48,551,560,26,f'BLINK CLICK ARMED  ·  blinks: {self.blink_count}  ·  clicks: {self.clicks}',16,'#60a5fa',True)
            text(48,578,1104,26,f'last blink: {detail}',15,'#94a3b8')
            text(610,551,560,26,f'Double blink within {self.double_ms} ms = click',16,'#94a3b8',align=C.Qt.AlignRight|C.Qt.AlignVCenter)
        rect(30,625,1140,110,'#1a2638');status={'WARMUP':'Initializing baseline','RECOVERY':'Waiting for signal to settle','IDLE':'Ready for eye movement','RECORDING':'Analyzing movement'}.get(self.state,self.state)
        text(48,630,1104,32,f'{status}   •   Accepted gestures: {self.count}   •   Clicks: {self.clicks}',23,'#93c5fd',True)
        text(48,666,1104,32,self.reason,18,'#60a5fa' if clicking else ('#fbbf24' if self.label is None else '#86efac'))
        text(48,701,1104,25,'Escape or Stop control returns to the main application  •  Blink clicking '+('ARMED — double blink to click' if self.blink_enabled else 'disabled'),14,'#94a3b8')

class Hud(Q.QWidget):
    """Small always-on-top status panel for control on the normal desktop.

    It never takes focus and is transparent to input, so mouse.click() and the
    user's own clicks reach the application underneath it."""
    W,H,MARGIN=300,150,16
    def __init__(self,global_esc):
        super().__init__(None,C.Qt.FramelessWindowHint|C.Qt.WindowStaysOnTopHint|C.Qt.Tool|C.Qt.WindowTransparentForInput|C.Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(C.Qt.WA_TranslucentBackground);self.setAttribute(C.Qt.WA_ShowWithoutActivating)
        self.setWindowTitle('IntelliGaze HUD');self.resize(self.W,self.H);self.global_esc=global_esc
        geo=Q.QApplication.primaryScreen().availableGeometry()
        self.move(geo.right()-self.W-self.MARGIN,geo.top()+self.MARGIN)
        self.last_label='—';self.flash_until=0;self.click=False;self.count=0;self.clicks=0
        self.state='WARMUP';self.armed=False;self.shown=None
    def event_result(self,result):
        if result['label']:
            self.last_label=result['label'];self.count+=1;self.click=False;self.flash_until=time.monotonic()+.8
        self.refresh()
    def click_result(self,result,sent):
        self.last_label='CLICK';self.clicks+=1;self.click=True;self.flash_until=time.monotonic()+.8;self.refresh()
    def readings(self,raw,values,controller):
        self.state=controller.state;self.armed=controller.arbiter is not None;self.refresh()
    def refresh(self):
        key=(self.last_label,self.state,self.count,self.clicks,self.armed,time.monotonic()<self.flash_until)
        if key!=self.shown:self.shown=key;self.update()     # repaint only on change
    def paintEvent(self,e):
        p=G.QPainter(self);p.setRenderHint(G.QPainter.Antialiasing)
        flash=time.monotonic()<self.flash_until
        accent=G.QColor('#60a5fa' if self.click else '#4ade80')
        p.setPen(G.QPen(accent if flash else G.QColor('#334155'),2));p.setBrush(G.QColor(16,24,39,218))
        p.drawRoundedRect(C.QRectF(1,1,self.W-2,self.H-2),14,14)
        def text(x,y,w,h,s,size,color,bold=False,align=C.Qt.AlignLeft|C.Qt.AlignVCenter):
            f=G.QFont('Segoe UI');f.setPixelSize(size);f.setBold(bold);p.setFont(f);p.setPen(G.QColor(color));p.drawText(C.QRectF(x,y,w,h),int(align),s)
        live=self.state not in ('WARMUP',)
        text(16,10,200,24,'IntelliGaze',16,'#f1f5f9',True)
        p.setPen(C.Qt.NoPen);p.setBrush(G.QColor('#4ade80' if live else '#fbbf24'));p.drawEllipse(C.QPointF(124,22),5,5)
        text(134,10,150,24,'LIVE' if live else 'STARTING',12,'#94a3b8',True)
        label=self.last_label;arrow=ARROWS.get(label,'')
        text(16,38,268,50,(arrow+'  '+label).strip(),34,accent.name() if flash else '#cbd5e1',True)
        text(16,90,268,20,STATUS.get(self.state,self.state),13,'#93c5fd')
        text(16,110,268,20,f'moves {self.count}  ·  clicks {self.clicks}'+('  ·  blink click on' if self.armed else ''),12,'#94a3b8')
        text(16,110,268,20,'Esc = stop' if self.global_esc else 'corner = stop',12,'#fbbf24',True,C.Qt.AlignRight|C.Qt.AlignVCenter)

class App(Q.QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('IntelliGaze Studio Simple');self.resize(1050,760);self.ser=None;self.buf=b'';self.last=0;self.mode='idle';self.profile=None;self.records=[];self.guide=None;self.raw=deque(maxlen=1250);self.events=deque(maxlen=MAX_EVENTS);self.animation=None;self.pending=deque(maxlen=2);self.controller=None;self.demo=None;self.verifier=None;self.blink_profile=None;self.esc=GlobalEsc()
        root=Q.QWidget();self.setCentralWidget(root);l=Q.QVBoxLayout(root)
        title=Q.QLabel('IntelliGaze Studio  /  Simple');title.setStyleSheet('font-size:30px;font-weight:700');l.addWidget(title);l.addWidget(Q.QLabel('Independent channels • four directions • threshold crossings • optional double-blink click'))
        row=Q.QHBoxLayout();l.addLayout(row);self.port=Q.QComboBox();self.port.setEditable(True);row.addWidget(self.port);self.refresh();self.button(row,'Refresh ports',self.refresh);self.button(row,'Connect',self.connect);self.status=Q.QLabel('Disconnected');row.addWidget(self.status,1)
        row=Q.QHBoxLayout();l.addLayout(row);self.reps=Q.QSpinBox();self.reps.setRange(5,20);self.reps.setValue(5);row.addWidget(Q.QLabel('Samples / gesture'));row.addWidget(self.reps);self.step=Q.QSpinBox();self.step.setRange(10,300);self.step.setValue(70);row.addWidget(Q.QLabel('Cursor step (px)'));row.addWidget(self.step);self.lockout=Q.QSpinBox();self.lockout.setRange(200,4000);self.lockout.setSingleStep(100);self.lockout.setValue(300);row.addWidget(Q.QLabel('Same direction guard (ms)'));row.addWidget(self.lockout);row.addStretch()
        row=Q.QHBoxLayout();l.addLayout(row)
        for name,fn in [('Load training',self.load),('Export JSON',self.export),('Test gestures',lambda:self.start('test')),('Start control',lambda:self.start('control')),('Demo view (full screen)',lambda:self.start('control','full')),('Stop control',self.stop)]:self.button(row,name,fn)
        for group in (LABELS,):
            row=Q.QHBoxLayout();l.addLayout(row)
            for label in group:self.button(row,'Train '+label,lambda _,g=label:self.calibrate(g))
        row=Q.QHBoxLayout();l.addLayout(row)
        self.blink_click=Q.QCheckBox('Blink click (double blink = left click)');self.blink_click.setChecked(False);row.addWidget(self.blink_click)
        self.blink_click.setToolTip('Train DOUBLE BLINK first: it learns this person\'s blink size, timing and how much it leaks into the horizontal channel, so blinks stop being read as LEFT/RIGHT.')
        self.button(row,'Train DOUBLE BLINK',lambda:self.calibrate('BLINK'))
        self.blink_status=Q.QLabel('Blink: not trained');self.blink_status.setStyleSheet('color:#94a3b8');row.addWidget(self.blink_status)
        row.addStretch();self.button(row,'New person (clear training)',self.new_person)
        row=Q.QHBoxLayout();l.addLayout(row)
        self.auto_cal=Q.QCheckBox('Auto-set thresholds from training (recommended)');self.auto_cal.setChecked(True)
        self.auto_cal.setToolTip('Derive each direction threshold from the gesture amplitudes just recorded. The baseline is always tracked automatically. Untick only to set thresholds by hand.')
        row.addWidget(self.auto_cal);self.button(row,'Calibrate now',self.calibrate_thresholds)
        self.button(row,'Check signal',self.signal_check)
        self.button(row,'Verify accuracy',lambda:self.start('verify'))
        self.verify_reps=Q.QSpinBox();self.verify_reps.setRange(1,10);self.verify_reps.setValue(3)
        row.addWidget(Q.QLabel('reps'));row.addWidget(self.verify_reps);row.addStretch()
        advanced=Q.QGroupBox('Advanced sensitivity and timing (click to expand)');advanced.setCheckable(True);advanced.setChecked(False);l.addWidget(advanced);panel=Q.QWidget();outer=Q.QVBoxLayout(advanced);outer.addWidget(panel);settings_layout=Q.QVBoxLayout(panel);panel.setVisible(False);advanced.toggled.connect(panel.setVisible)
        row=Q.QHBoxLayout();settings_layout.addLayout(row);self.threshold_boxes={}
        for k,v in DEFAULTS.items():
            row.addWidget(Q.QLabel(k));b=Q.QSpinBox();b.setRange(10,300);b.setValue(v);row.addWidget(b);self.threshold_boxes[k]=b
        self.min_ms=Q.QSpinBox();self.min_ms.setRange(8,250);self.min_ms.setValue(60);row.addWidget(Q.QLabel('Min ms'));row.addWidget(self.min_ms)
        self.bipolar=Q.QCheckBox('Reject bipolar A1');self.bipolar.setChecked(True);row.addWidget(self.bipolar)
        self.button(row,'Calibrate from training',self.calibrate_thresholds)
        row=Q.QHBoxLayout();settings_layout.addLayout(row);self.return_ms=Q.QSpinBox();self.return_ms.setRange(0,3500);self.return_ms.setSingleStep(100);self.return_ms.setValue(1500);row.addWidget(Q.QLabel('Opposite guard ms'));row.addWidget(self.return_ms);self.animation_ms=Q.QSpinBox();self.animation_ms.setRange(50,500);self.animation_ms.setValue(150);row.addWidget(Q.QLabel('Animation ms'));row.addWidget(self.animation_ms);row.addWidget(Q.QLabel('Observation: 450 ms | Filter: 5 samples'));row.addStretch()
        row=Q.QHBoxLayout();settings_layout.addLayout(row)
        self.double_ms=Q.QSpinBox();self.double_ms.setRange(200,1500);self.double_ms.setSingleStep(50);self.double_ms.setValue(600);row.addWidget(Q.QLabel('Double window ms'));row.addWidget(self.double_ms)
        self.gap_ms=Q.QSpinBox();self.gap_ms.setRange(20,200);self.gap_ms.setSingleStep(4);self.gap_ms.setValue(80);row.addWidget(Q.QLabel('Max lobe gap ms'));row.addWidget(self.gap_ms)
        self.cooldown_ms=Q.QSpinBox();self.cooldown_ms.setRange(300,5000);self.cooldown_ms.setSingleStep(100);self.cooldown_ms.setValue(1500);row.addWidget(Q.QLabel('Click cooldown ms'));row.addWidget(self.cooldown_ms);row.addStretch()
        row=Q.QHBoxLayout();settings_layout.addLayout(row)
        self.return_motion=Q.QCheckBox('Recover look-and-return gestures');self.return_motion.setChecked(True);row.addWidget(self.return_motion)
        self.hold_ms=Q.QSpinBox();self.hold_ms.setRange(60,400);self.hold_ms.setSingleStep(10);self.hold_ms.setValue(140);row.addWidget(Q.QLabel('Min gaze hold ms'));row.addWidget(self.hold_ms)
        self.blink_gap=Q.QSpinBox();self.blink_gap.setRange(20,200);self.blink_gap.setSingleStep(4);self.blink_gap.setValue(80);row.addWidget(Q.QLabel('Blink gap ms (below = blink)'));row.addWidget(self.blink_gap);row.addStretch()
        self.message=Q.QLabel('Connect Arduino to begin.');self.message.setStyleSheet('font-size:20px;color:#93c5fd');l.addWidget(self.message)
        self.curves=[];self.raw_curves=[]
        for label,color in [('A0  /  LEFT & RIGHT','#60a5fa'),('A1  /  UP & DOWN','#4ade80')]:
            p=pg.PlotWidget(title=label);p.showGrid(x=True,y=True,alpha=.2);p.setLabel('left','ADC');p.setLabel('bottom','Seconds');p.setXRange(-5,0);p.setYRange(0,1023);p.addLegend();self.raw_curves.append(p.plot(pen=pg.mkPen('#64748b',width=1),name='Raw'));self.curves.append(p.plot(pen=pg.mkPen(color,width=2),name='Filtered'));l.addWidget(p,1)
        self.log=Q.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(110);self.log.setMaximumBlockCount(150);l.addWidget(self.log)
        self.setStyleSheet('QWidget{background:#151e2c;color:#e2e8f0;font-size:14px} QPushButton{background:#25466b;border:1px solid #466182;border-radius:6px;padding:10px} QPushButton:hover{background:#365e8b} QComboBox,QSpinBox{background:#263449;padding:6px}')
        Q.QShortcut(G.QKeySequence('Escape'),self,activated=self.stop)
        self.load_profile()
        self.timer=C.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(20)
    def button(self,row,label,fn):
        b=Q.QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
    def load_profile(self):
        if PROFILE.exists():
            try:
                saved=json.loads(PROFILE.read_text());assert saved['version']==8
                self.records=saved['records'];self.profile=learn([r for r in self.records if r['label'] in LABELS])
                self.restore_settings(saved);self.set_blink_profile(saved.get('blink_profile'));self.note('Saved training loaded automatically')
                legacy=saved.get('events')
                if legacy:
                    self.events.extend(legacy[-MAX_EVENTS:])
                    try:
                        self.save_events();self.save()
                        self.note(f'Migrated {len(legacy)} diagnostic events out of the training store')
                    except OSError as e:self.note(str(e))
            except Exception as e:self.note(str(e))
        if DIAG.exists() and not self.events:
            try:self.events.extend(json.loads(DIAG.read_text()).get('events',[])[-MAX_EVENTS:])
            except Exception as e:self.note(str(e))
    def refresh(self):
        self.port.clear();self.port.addItems([p.device for p in list_ports.comports()])
    def note(self,s):self.log.appendPlainText(s)
    def connect(self):
        self.stop()
        if self.ser:self.ser.close()
        try:self.ser=serial.Serial(self.port.currentText(),115200,timeout=0);self.buf=b'';self.raw.clear();self.last=0;self.status.setText('Waiting for samples')
        except Exception as e:self.ser=None;self.note(str(e))
    def ready(self):return self.ser is not None and time.monotonic()-self.last<.5
    def stop(self):
        self.mode='idle';self.animation=None;self.pending.clear()
        if self.guide:self.guide.hide();self.guide.deleteLater();self.guide=None
        if self.demo:
            demo=self.demo;self.demo=None;demo.hide();demo.deleteLater()
            if self.isMinimized():self.showNormal()
            self.raise_();self.activateWindow()
        if self.verifier:
            v=self.verifier;self.verifier=None;v.hide();v.deleteLater();self.raise_();self.activateWindow()
        self.message.setText('Stopped — mouse disabled')
    def calibrate(self,label):
        if not self.ready():self.note('Connect Arduino first.');return
        if label not in LABELS and label!='BLINK':return
        self.stop();self.mode='cal';self.trials=[label]*self.reps.value();self.index=0;self.guide=Guide(self.stop);self.guide.showFullScreen();self.begin()
    def begin(self):
        self.phase='REST';self.capture=[];self.guide.label=self.trials[self.index];self.guide.phase='REST';self.guide.progress=f'{self.guide.label} • sample {self.index+1} / {len(self.trials)}';self.guide.detail='LOOK STRAIGHT — relax and prepare';self.guide.update()
    def cal_sample(self,pair):
        self.capture.append(pair)
        if self.phase=='REST' and len(self.capture)>=750:
            self.rest=self.capture;self.capture=[];self.phase='ACTION';self.guide.phase='ACTION';self.guide.detail='GO NOW — blink twice' if self.trials[self.index]=='BLINK' else 'GO NOW — perform the gesture once';self.guide.update()
        elif self.phase=='ACTION' and len(self.capture)>=750:
            label=self.trials[self.index]
            r={'label':label,'rest':self.rest,'raw':self.capture,'timestamp':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
            if label=='BLINK':
                self.records.append(r)
                bi=[e for e in measure(r) if e['shape']=='bi']
                self.note(f"BLINK trial {self.index+1}: {len(bi)} blink(s) found"+('' if len(bi)>=2 else ' — need two'))
                self.index+=1
                if self.index==len(self.trials):self.finish_blink_training();return
                self.begin();return
            reprocess([r])                      # computes features and accepted once
            ch=0 if label in GROUPS[0] else 1;f=r['features'][ch]
            self.records.append(r)
            self.note(f"{label}: accepted={r['accepted']} | crossings={[(p['ms'],round(p['value'],1)) for p in f['crossings']]} | threshold={f['threshold']:.1f}")
            self.index+=1
            if self.index==len(self.trials):
                done=False
                if self.auto_cal.isChecked():
                    done=self.calibrate_thresholds(quiet=True)   # also saves
                if not done:
                    try:self.save()             # one write per batch, not per trial
                    except OSError as e:self.stop();self.note(str(e));return
                self.stop()
                self.message.setText('Training saved and thresholds auto-set — run Test gestures'
                                     if done else 'Training saved — train another gesture or test')
                return
            self.begin()
    def finish_blink_training(self):
        """Fit this person's blink profile and self-test it on their recordings."""
        self.stop()
        blinks=[r for r in self.records if r['label']=='BLINK']
        others=[r for r in self.records if r['label'] in LABELS]
        try:prof,lines=fit_blink(blinks,others)
        except Exception as e:self.note('Blink fit failed: '+str(e));prof,lines=None,[]
        for line in lines:self.note(line)
        if prof:
            self.set_blink_profile(prof)
            self.double_ms.setValue(int(prof['double_ms']));self.gap_ms.setValue(int(prof['max_gap_ms']))
            self.blink_click.setChecked(True)
            self.message.setText(f"Double blink trained: recognised {prof['recognised']}/{len(blinks)}, false clicks {prof['false_clicks']} — run Verify accuracy")
        else:
            self.message.setText('Double blink NOT learned — see the log, then Train DOUBLE BLINK again')
        try:self.save()
        except OSError as e:self.note(str(e))
    def set_blink_profile(self,prof):
        self.blink_profile=prof or None
        if not prof:self.blink_status.setText('Blink: not trained (defaults)');return
        self.blink_status.setText(f"Blink: trained · window {prof['double_ms']} ms · leak limit {prof['xtalk']}x · self-test {prof.get('recognised','?')}/{prof.get('trials','?')}")
    def blink_settings(self):
        bs={k:v for k,v in (self.blink_profile or {}).items() if k not in ('trials','recognised','false_clicks')}
        bs.update(double_ms=self.double_ms.value(),cooldown_ms=self.cooldown_ms.value(),max_gap_ms=self.gap_ms.value())
        return bs
    def new_person(self):
        """Start calibration from scratch for a different person; the old file is kept."""
        if Q.QMessageBox.question(self,'New person','Clear all training (directions and blink) so a new person can calibrate?\nThe current training is backed up first.')!=Q.QMessageBox.Yes:return
        self.stop()
        if PROFILE.exists():
            backup=PROFILE.with_name(time.strftime('training_backup_%Y%m%d_%H%M%S.json'))
            try:backup.write_bytes(PROFILE.read_bytes());self.note('Backed up previous training to '+backup.name)
            except OSError as e:self.note('Backup failed, nothing cleared: '+str(e));return
        self.records=[];self.profile=None;self.set_blink_profile(None)
        for k,b in self.threshold_boxes.items():b.setValue(DEFAULTS[k])
        self.blink_click.setChecked(False);self.double_ms.setValue(600);self.gap_ms.setValue(80)
        try:self.save()
        except OSError as e:self.note(str(e))
        self.message.setText('New person: train CENTER, then LEFT, RIGHT, UP, DOWN, then DOUBLE BLINK')
    def calibrate_thresholds(self,quiet=False):
        """Derive per-direction thresholds from the recorded gesture amplitudes.

        learn() only ever yields max(35, 2*noise+1), which pins to its 35 floor on
        a clean signal and was never read by Controller anyway -- which is why
        adding training trials appeared to change nothing. This measures how large
        each direction's gestures actually are and sets the live thresholds from
        that, so training finally affects detection."""
        directional=[r for r in self.records if r['label'] in LABELS]
        if not directional:self.note('No training records to calibrate from.');return False
        try:th,detail=suggest_thresholds(reprocess(directional))
        except Exception as e:self.note('Calibration failed: '+str(e));return False
        if not th:self.note('Need at least 3 accepted trials of a direction to set its threshold.');return False
        for k,v in th.items():self.threshold_boxes[k].setValue(int(v))
        ax=axis_report(reprocess(directional))
        bad=[]
        for k in ('LEFT','RIGHT','UP','DOWN'):
            d=detail.get(k);a=ax.get(k)
            if d:self.note(f"{k}: {d['trials']} trials, noise {d['noise']}, weakest peak {d['weakest']}, median {d['median']} -> threshold {d['threshold']}")
            else:self.note(f'{k}: too few accepted trials, threshold unchanged')
            if a:
                self.note(f"    axis separation {a['ratio']}:1  (intended {a['intended']} vs other channel {a['other']})")
                if a['ratio']<2.0:bad.append(k)
        if bad:
            self.note('  !! WEAK AXIS SEPARATION: '+', '.join(bad))
            self.note('     The gesture loads the wrong channel almost as much as the right one.')
            self.note('     Re-site the electrodes or move the eyes along one axis only.')
            self.note('     Lowering thresholds makes this WORSE (crosstalk crosses too).')
        if not quiet:
            self.message.setText('Thresholds set from '+str(len(directional))+' training records: '
                                 +'  '.join(f'{k} {v}' for k,v in sorted(th.items())))
        try:self.save()
        except OSError as e:self.note(str(e));return False
        return True
    def save(self):
        self.profile=learn([r for r in self.records if r['label'] in LABELS])
        data={'version':8,'sample_rate_hz':RATE,'window_ms':450,'records':self.records,'model':self.profile,'settings':self.settings(),'blink_profile':self.blink_profile}
        tmp=PROFILE.with_suffix('.tmp');tmp.write_text(json.dumps(data,separators=(',',':')));tmp.replace(PROFILE)
    def save_events(self):
        if not self.events:return
        data={'version':1,'sample_rate_hz':RATE,'events':list(self.events)}
        tmp=DIAG.with_suffix('.tmp');tmp.write_text(json.dumps(data,separators=(',',':')));tmp.replace(DIAG)
    def export(self):
        self.stop();path,_=Q.QFileDialog.getSaveFileName(self,'Export training JSON',str(ROOT/'eye_training_export.json'),'JSON (*.json)')
        if path:
            try:
                self.save();self.save_events();bundle=json.loads(PROFILE.read_text());bundle['events']=list(self.events)
                Path(path).write_text(json.dumps(bundle,separators=(',',':')));self.note('Exported '+path)
            except OSError as e:self.note(str(e))
    def load(self):
        self.stop();path,_=Q.QFileDialog.getOpenFileName(self,'Load training',str(PROFILE),'JSON (*.json)')
        if not path:return
        try:
            p=json.loads(Path(path).read_text());assert p['version'] in (5,6,7,8) and p['sample_rate_hz']==RATE
            records=p['records'];directional=reprocess([r for r in records if r['label'] in LABELS]);model=learn(directional)
            self.records=records;self.profile=model
            self.events.clear();self.events.extend(p.get('events',[])[-MAX_EVENTS:])
            self.restore_settings(p if p['version']==8 else {});self.set_blink_profile(p.get('blink_profile'))
            if self.auto_cal.isChecked() and self.calibrate_thresholds(quiet=True):
                self.message.setText('Training loaded — thresholds auto-set')
            else:
                self.save();self.message.setText('Training loaded')
            self.note(str(model))
        except Exception as e:self.note('Cannot load: '+str(e))
    def start(self,mode,view='hud'):
        if not self.ready() or not self.profile or not self.profile['rules']:self.note('Connect Arduino and train at least one direction (3 valid samples).');return
        self.stop();self.mode=mode;rules=self.profile['rules'];self.active_settings=self.settings()
        self.controller=Controller(rules,{k:b.value() for k,b in self.threshold_boxes.items()},min_ms=self.min_ms.value(),lock_ms=self.lockout.value(),reject_bipolar=self.bipolar.isChecked(),return_ms=self.return_ms.value(),
                                   return_motion=self.return_motion.isChecked(),hold_ms=self.hold_ms.value(),blink_gap_ms=self.blink_gap.value(),
                                   blink_click=self.blink_click.isChecked(),blink_settings=self.blink_settings())
        self.message.setText(mode.upper()+' — look straight for one second');self.note(str(self.profile))
        self.esc.reset()                     # ignore an Esc already held down
        if mode=='control' and view=='full':
            self.demo=Demo(self.stop);self.demo.showFullScreen();self.demo.raise_();self.demo.activateWindow();self.demo.setFocus()
        elif mode=='control':
            self.demo=Hud(self.esc.available);self.demo.show();self.showMinimized()
            self.message.setText('CONTROL — on desktop. '+('Esc stops.' if self.esc.available else 'Move the mouse into a screen corner to stop.'))
        elif mode=='verify':
            self.verifier=Verify(self.stop,reps=self.verify_reps.value(),clicks=self.blink_click.isChecked())
            self.verifier.showFullScreen();self.verifier.raise_();self.verifier.activateWindow();self.verifier.setFocus()
            self.message.setText('VERIFY - follow the prompts on screen')
    def sample(self,pair):
        if self.mode=='cal':self.cal_sample(pair);return
        if self.mode=='verify':self.verify_sample(pair);return
        if self.mode not in ('test','control'):return
        result=self.controller.feed(pair)
        if not result:return
        result['timestamp']=time.strftime('%Y-%m-%dT%H:%M:%S%z');result['mode']=self.mode;result['settings']=self.active_settings.copy();self.events.append(result)
        if result.get('kind')=='click':
            sent=self.mode=='control'
            self.note(f"CLICK | {result['reason']} | {result['blink']}")
            self.message.setText('CLICK' if sent else 'CLICK (preview — not sent in Test mode)')
            if self.demo:self.demo.click_result(result,sent)
            if sent:mouse.click()
            return
        label=result['label'];self.note(f"{label or 'REJECTED'} | {result['reason']} | {result['crossings']}")
        self.message.setText(label or 'Ignored ambiguous / weak event')
        if self.demo:self.demo.event_result(result)
        if label and self.mode=='control':self.pending.append(label)
    def verify_sample(self,pair):
        if not self.verifier:return
        result=self.controller.feed(pair)
        action=self.verifier.tick(result)
        if action=='CLEAR_GUARDS':
            # Anything accepted while the baseline settled armed the direction
            # guards, which would silently reject the first real trial.
            self.controller.clear_guards()
        elif action=='FINISHED':
            for line in self.verifier.lines():self.note(line)
            s=self.verifier.summary()
            self.message.setText('Verification: %d/%d correct (%.0f%%)%s'
                                 %(s['correct'],s['total'],s['accuracy'],
                                   '  -  AXIS WARNING' if s['diagonal'] else ''))
            self.mode='idle'
    def signal_check(self):
        """Resting signal quality from the live trace. No capture needed."""
        if len(self.raw)<500:
            self.note('Connect and wait ~3 s for the trace to fill, then check again.');return
        x=np.asarray(self.raw,float)
        self.note('--- signal check on last %.1f s ---'%(len(x)/RATE))
        verdict=[]
        for ch,name in ((0,'A0 horizontal'),(1,'A1 vertical')):
            v=x[:,ch];f=filtered(v)
            noise=float(np.percentile(np.abs(f-np.median(f)),95))
            jitter=float(np.median(np.abs(np.diff(f))))
            rawj=float(np.median(np.abs(np.diff(v))))
            sat=100*float(np.mean((v<=0)|(v>=1023)))
            self.note('%s: median %.0f  filtered noise %.1f  sample jitter %.1f (raw %.1f, %.1fx)  railed %.1f%%'
                      %(name,float(np.median(v)),noise,jitter,rawj,rawj/max(jitter,.01),sat))
            if sat>1:verdict.append(name+': RAILED - check electrode contact and gain')
            elif noise>40:verdict.append(name+': NOISY - noise %.0f is close to the thresholds'%noise)
        for v in verdict:self.note('  !! '+v)
        if not verdict:self.note('  signal quality OK')
        self.message.setText('; '.join(verdict) if verdict else 'Signal quality OK')
    def dispatch(self):
        if self.mode!='control':return
        if not self.animation and self.pending:
            label=self.pending.popleft();x,y=mouse.position();dx,dy=DIR[label];w,h=mouse.size();step=self.step.value()
            self.animation=(time.monotonic(),x,y,max(1,min(w-2,x+dx*step)),max(1,min(h-2,y+dy*step)))
        if not self.animation:return
        start,x,y,tx,ty=self.animation;t=min(1,(time.monotonic()-start)/(self.animation_ms.value()/1000));e=t*t*(3-2*t)
        mouse.moveTo(round(x+(tx-x)*e),round(y+(ty-y)*e))
        if t>=1:self.animation=None
    def settings(self):
        return dict(thresholds={k:b.value() for k,b in self.threshold_boxes.items()},min_ms=self.min_ms.value(),lock_ms=self.lockout.value(),reject_bipolar=self.bipolar.isChecked(),return_ms=self.return_ms.value(),step=self.step.value(),animation_ms=self.animation_ms.value(),blink_click=self.blink_click.isChecked(),double_ms=self.double_ms.value(),gap_ms=self.gap_ms.value(),cooldown_ms=self.cooldown_ms.value(),return_motion=self.return_motion.isChecked(),hold_ms=self.hold_ms.value(),blink_gap=self.blink_gap.value(),auto_cal=self.auto_cal.isChecked())
    def restore_settings(self,p):
        d=p.get('settings',{})
        for k,b in self.threshold_boxes.items():b.setValue(int(d.get('thresholds',{}).get(k,DEFAULTS[k])))
        self.return_ms.setValue(int(d.get('return_ms',1500)));self.min_ms.setValue(int(d.get('min_ms',60)));self.lockout.setValue(int(d.get('lock_ms',300)));self.bipolar.setChecked(bool(d.get('reject_bipolar',True)));self.step.setValue(int(d.get('step',70)));self.animation_ms.setValue(int(d.get('animation_ms',150)))
        self.blink_click.setChecked(bool(d.get('blink_click',False)));self.double_ms.setValue(int(d.get('double_ms',600)))
        self.gap_ms.setValue(int(d.get('gap_ms',80)));self.cooldown_ms.setValue(int(d.get('cooldown_ms',1500)))
        self.return_motion.setChecked(bool(d.get('return_motion',True)));self.hold_ms.setValue(int(d.get('hold_ms',140)))
        self.blink_gap.setValue(int(d.get('blink_gap',80)));self.auto_cal.setChecked(bool(d.get('auto_cal',True)))
    def tick(self):
        if not self.ser:return
        try:
            if self.ser.in_waiting>4096 and self.mode in ('test','control'):
                self.stop();self.note('Serial backlog — control stopped');self.ser.reset_input_buffer();self.buf=b'';return
            if self.ser.in_waiting:self.buf+=self.ser.read(self.ser.in_waiting)
            lines=self.buf.split(b'\n');self.buf=lines.pop()
            if len(self.buf)>100:self.buf=b''
            for line in lines:
                try:a,b=map(int,line.strip().split(b','));assert 0<=a<=1023 and 0<=b<=1023
                except (ValueError,AssertionError):continue
                self.last=time.monotonic();self.raw.append((a,b));self.sample((a,b))
            if self.raw:
                x=np.asarray(self.raw);t=(np.arange(len(x))-len(x)+1)/RATE
                for ch,c in enumerate(self.curves):
                    self.raw_curves[ch].setData(t,x[:,ch])
                    if len(x)>=5:c.setData(t[4:],filtered(x[:,ch]))
                if self.demo and self.controller:
                    values=np.mean(x[-5:],axis=0) if len(x)>=5 else None
                    self.demo.readings(x[-1],values,self.controller)
                self.status.setText(f'A0: {x[-1,0]}   A1: {x[-1,1]}' if self.ready() else 'No incoming data')
            if not self.ready() and self.mode!='idle':self.stop();self.note('Serial stream lost — control stopped')
            if self.mode=='control' and self.esc.pressed():
                self.stop();self.note('Stopped with Esc');return
            if self.mode in ('test','control'):self.dispatch()
        except (serial.SerialException,OSError,mouse.FailSafeException) as e:self.stop();self.note(str(e))
    def closeEvent(self,e):
        self.stop()
        try:
            if self.records:self.save()
            if self.events:self.save_events()
        except OSError as exc:self.note(str(exc))
        if self.ser:self.ser.close()
        e.accept()

if __name__=='__main__':
    app=Q.QApplication(sys.argv);w=App();w.show();sys.exit(app.exec_())
