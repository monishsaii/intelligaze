import sys,time,json,csv,random
from pathlib import Path
from collections import deque
import numpy as np
import serial
from serial.tools import list_ports
from PyQt5 import QtWidgets as Q, QtCore as C, QtGui as G
import pyqtgraph as pg
import pyautogui as mouse
from controller import Controller, DEFAULTS
from engine import RATE,GROUPS,Detector,analyze,learn,LABELS,filtered,reprocess
ROOT=Path(__file__).resolve().parent
PROFILE=ROOT/'training_v8.json'
DIR={'LEFT':(-1,0),'RIGHT':(1,0),'UP':(0,-1),'DOWN':(0,1)}
mouse.FAILSAFE=True
mouse.PAUSE=0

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
        heading='LOOK STRAIGHT' if self.phase=='REST' or self.label=='CENTER' else 'LOOK '+self.label
        text(.30,heading, max(24,min(48,w//30)))
        for label,(x,y) in {'CENTER':(0,0),**DIR}.items():
            active=label==('CENTER' if self.phase=='REST' else self.label)
            px=int(w*(.5+.43*x));py=int(h*(.52+.40*y));p.setPen(C.Qt.NoPen);p.setBrush(G.QColor('#4ade80' if active else '#475569'));r=22 if active else 8;p.drawEllipse(C.QPoint(px,py),r,r)
        text(.68,'Move only your eyes. Keep your head still.',22)
        text(.79,'Look toward the dot once; return on the next REST instruction.' if self.label in DIR else 'Keep your gaze centered.',20,'#93c5fd')
        text(.87,'ESC to cancel',12,'#94a3b8')

class Demo(Q.QWidget):
    """Presentation-only view; no changes to acquisition or classification."""
    def __init__(self,stop):
        super().__init__();self.stop=stop;self.setWindowTitle('EyeCursor Studio — Live Demonstration')
        self.setFocusPolicy(C.Qt.StrongFocus);self.label=None;self.last_label='NONE';self.flash_until=0;self.reason='Look straight while the system initializes';self.raw=None;self.values=None;self.base=None;self.state='WARMUP';self.count=0;self.thresholds={};self.setMouseTracking(True)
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
    def readings(self,raw,values,controller):
        self.raw=raw;self.values=values;self.base=controller.base;self.state=controller.state;self.thresholds=controller.thresholds;self.update()
    def paintEvent(self,e):
        p=G.QPainter(self);p.setRenderHint(G.QPainter.Antialiasing);p.fillRect(self.rect(),G.QColor('#101827'))
        w,h=self.width(),self.height();p.scale(w/1200,h/760)
        def rect(x,y,a,b,color,stroke='#334155'):
            p.setPen(G.QPen(G.QColor(stroke),1.3));p.setBrush(G.QColor(color));p.drawRoundedRect(C.QRectF(x,y,a,b),14,14)
        def text(x,y,a,b,s,size=20,color='#f1f5f9',bold=False,align=C.Qt.AlignCenter):
            f=G.QFont('Segoe UI');f.setPixelSize(size);f.setBold(bold);p.setFont(f);p.setPen(G.QColor(color));p.drawText(C.QRectF(x,y,a,b),int(align),str(s))
        text(30,18,780,42,'EyeCursor Studio  /  LIVE DEMONSTRATION',27,bold=True,align=C.Qt.AlignVCenter|C.Qt.AlignLeft)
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
        rect(490,375,220,110,'#172334');text(490,381,220,28,'LAST DETECTED',14,'#94a3b8');text(490,410,220,48,self.last_label,30,'#4ade80' if self.last_label!='NONE' else '#cbd5e1',True)
        rect(30,625,1140,110,'#1a2638');status={'WARMUP':'Initializing baseline','RECOVERY':'Waiting for signal to settle','IDLE':'Ready for eye movement','RECORDING':'Analyzing movement'}.get(self.state,self.state)
        text(48,630,1104,32,f'{status}   •   Accepted gestures: {self.count}',23,'#93c5fd',True)
        text(48,666,1104,32,self.reason,18,'#fbbf24' if self.label is None else '#86efac')
        text(48,701,1104,25,'Escape or Stop control returns to the main application  •  Blink clicking disabled',14,'#94a3b8')

class App(Q.QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('EyeCursor Studio Simple');self.resize(1050,760);self.ser=None;self.buf=b'';self.last=0;self.mode='idle';self.profile=None;self.records=[];self.window_ms=450;self.guide=None;self.raw=deque(maxlen=1250);self.det=[];self.results=[];self.last_action=0;self.events=[];self.animation=None;self.controller=None;self.demo=None
        root=Q.QWidget();self.setCentralWidget(root);l=Q.QVBoxLayout(root)
        title=Q.QLabel('EyeCursor Studio  /  Simple');title.setStyleSheet('font-size:30px;font-weight:700');l.addWidget(title);l.addWidget(Q.QLabel('Independent channels • four directions • threshold crossings • directions only'))
        row=Q.QHBoxLayout();l.addLayout(row);self.port=Q.QComboBox();self.port.setEditable(True);row.addWidget(self.port);self.refresh();self.button(row,'Refresh ports',self.refresh);self.button(row,'Connect',self.connect);self.status=Q.QLabel('Disconnected');row.addWidget(self.status,1)
        row=Q.QHBoxLayout();l.addLayout(row);self.reps=Q.QSpinBox();self.reps.setRange(5,20);self.reps.setValue(5);row.addWidget(Q.QLabel('Samples / gesture'));row.addWidget(self.reps);self.step=Q.QSpinBox();self.step.setRange(10,300);self.step.setValue(70);row.addWidget(Q.QLabel('Cursor step (px)'));row.addWidget(self.step);self.lockout=Q.QSpinBox();self.lockout.setRange(200,4000);self.lockout.setSingleStep(100);self.lockout.setValue(300);row.addWidget(Q.QLabel('Same direction guard (ms)'));row.addWidget(self.lockout);row.addStretch()
        row=Q.QHBoxLayout();l.addLayout(row)
        for name,fn in [('Load training',self.load),('Export JSON',self.export),('Test gestures',lambda:self.start('test')),('Start control',lambda:self.start('control')),('Stop control',self.stop)]:self.button(row,name,fn)
        for group in (LABELS,):
            row=Q.QHBoxLayout();l.addLayout(row)
            for label in group:self.button(row,'Train '+label,lambda _,g=label:self.calibrate(g))
        advanced=Q.QGroupBox('Advanced sensitivity and timing (click to expand)');advanced.setCheckable(True);advanced.setChecked(False);l.addWidget(advanced);panel=Q.QWidget();outer=Q.QVBoxLayout(advanced);outer.addWidget(panel);settings_layout=Q.QVBoxLayout(panel);panel.setVisible(False);advanced.toggled.connect(panel.setVisible)
        row=Q.QHBoxLayout();settings_layout.addLayout(row);self.threshold_boxes={}
        for k,v in DEFAULTS.items():
            row.addWidget(Q.QLabel(k));b=Q.QSpinBox();b.setRange(10,300);b.setValue(v);row.addWidget(b);self.threshold_boxes[k]=b
        self.min_ms=Q.QSpinBox();self.min_ms.setRange(8,250);self.min_ms.setValue(60);row.addWidget(Q.QLabel('Min ms'));row.addWidget(self.min_ms)
        self.bipolar=Q.QCheckBox('Reject bipolar A1');self.bipolar.setChecked(True);row.addWidget(self.bipolar)
        row=Q.QHBoxLayout();settings_layout.addLayout(row);self.return_ms=Q.QSpinBox();self.return_ms.setRange(0,3500);self.return_ms.setSingleStep(100);self.return_ms.setValue(1500);row.addWidget(Q.QLabel('Opposite guard ms'));row.addWidget(self.return_ms);self.animation_ms=Q.QSpinBox();self.animation_ms.setRange(50,500);self.animation_ms.setValue(150);row.addWidget(Q.QLabel('Animation ms'));row.addWidget(self.animation_ms);self.window=Q.QSpinBox();self.window.setRange(450,450);self.window.setValue(450);row.addWidget(Q.QLabel('Observation: 450 ms | Filter: 5 samples'));row.addStretch()
        self.message=Q.QLabel('Connect Arduino to begin.');self.message.setStyleSheet('font-size:20px;color:#93c5fd');l.addWidget(self.message)
        self.curves=[];self.raw_curves=[]
        for label,color in [('A0  /  LEFT & RIGHT','#60a5fa'),('A1  /  UP & DOWN','#4ade80')]:
            p=pg.PlotWidget(title=label);p.showGrid(x=True,y=True,alpha=.2);p.setLabel('left','ADC');p.setLabel('bottom','Seconds');p.setXRange(-5,0);p.setYRange(0,1023);p.addLegend();self.raw_curves.append(p.plot(pen=pg.mkPen('#64748b',width=1),name='Raw'));self.curves.append(p.plot(pen=pg.mkPen(color,width=2),name='Filtered'));l.addWidget(p,1)
        self.log=Q.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(110);self.log.setMaximumBlockCount(150);l.addWidget(self.log)
        self.setStyleSheet('QWidget{background:#151e2c;color:#e2e8f0;font-size:14px} QPushButton{background:#25466b;border:1px solid #466182;border-radius:6px;padding:10px} QPushButton:hover{background:#365e8b} QComboBox,QSpinBox{background:#263449;padding:6px}')
        Q.QShortcut(G.QKeySequence('Escape'),self,activated=self.stop)
        if PROFILE.exists():
            try:
                saved=json.loads(PROFILE.read_text());assert saved['version']==8;self.records=saved['records'];self.profile=learn([r for r in self.records if r['label'] in LABELS]);self.events=saved.get('events',[]);self.restore_settings(saved);self.note('Saved training loaded automatically')
            except Exception as e:self.note(str(e))
        self.timer=C.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(20)
    def button(self,row,label,fn):
        b=Q.QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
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
        self.mode='idle';self.results=[];self.animation=None
        if self.guide:self.guide.hide();self.guide.deleteLater();self.guide=None
        if self.demo:
            demo=self.demo;self.demo=None;demo.hide();demo.deleteLater();self.raise_();self.activateWindow()
        self.message.setText('Stopped — mouse disabled')
    def calibrate(self,label):
        if not self.ready():self.note('Connect Arduino first.');return
        if label not in LABELS:return
        self.stop();self.mode='cal';self.trials=[label]*self.reps.value();self.index=0;self.guide=Guide(self.stop);self.guide.showFullScreen();self.begin()
    def begin(self):
        self.phase='REST';self.capture=[];self.guide.label=self.trials[self.index];self.guide.phase='REST';self.guide.progress=f'{self.guide.label} • sample {self.index+1} / {len(self.trials)}';self.guide.detail='LOOK STRAIGHT — relax and prepare';self.guide.update()
    def cal_sample(self,pair):
        self.capture.append(pair)
        if self.phase=='REST' and len(self.capture)>=750:
            self.rest=self.capture;self.capture=[];self.phase='ACTION';self.guide.phase='ACTION';self.guide.detail='GO NOW — perform the gesture once';self.guide.update()
        elif self.phase=='ACTION' and len(self.capture)>=750:
            label=self.trials[self.index];r={'label':label,'rest':self.rest,'raw':self.capture,'timestamp':time.strftime('%Y-%m-%dT%H:%M:%S%z')};r['features']=[analyze(r,ch) for ch in (0,1)];ch=0 if label in GROUPS[0] else 1;f=r['features'][ch];r['accepted']=bool(label=='CENTER' or (f['crossings'] and f['saturation']<.05));
            reprocess([r])
            self.records.append(r)
            self.note(f"{label}: accepted={r['accepted']} | crossings={[(p['ms'],round(p['value'],1)) for p in f['crossings']]} | threshold={f['threshold']:.1f}")
            self.index+=1
            try:self.save()
            except OSError as e:self.stop();self.note(str(e));return
            if self.index==len(self.trials):
                self.stop();self.message.setText('Training saved — train another gesture or test');return
            self.begin()
    def save(self):
        self.profile=learn([r for r in self.records if r['label'] in LABELS]);data={'version':8,'sample_rate_hz':RATE,'window_ms':450,'records':self.records,'model':self.profile,'events':self.events,'settings':self.settings()};tmp=PROFILE.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2));tmp.replace(PROFILE)
    def export(self):
        self.stop();path,_=Q.QFileDialog.getSaveFileName(self,'Export training JSON',str(ROOT/'eye_training_export.json'),'JSON (*.json)')
        if path:
            try:self.save();Path(path).write_text(PROFILE.read_text());self.note('Exported '+path)
            except OSError as e:self.note(str(e))
    def load(self):
        self.stop();path,_=Q.QFileDialog.getOpenFileName(self,'Load training',str(PROFILE),'JSON (*.json)')
        if not path:return
        try:
            p=json.loads(Path(path).read_text());assert p['version'] in (5,6,7,8) and p['sample_rate_hz']==RATE
            records=p['records'];directional=reprocess([r for r in records if r['label'] in LABELS]);model=learn(directional);self.records=records;self.profile=model;self.events=p.get('events',[]);self.restore_settings(p if p['version']==8 else {});self.save();self.note(str(model));self.message.setText('Training loaded')
        except Exception as e:self.note('Cannot load: '+str(e))
    def start(self,mode):
        if not self.ready() or not self.profile or not self.profile['rules']:self.note('Connect Arduino and train at least one direction (3 valid samples).');return
        self.stop();self.mode=mode;rules=self.profile['rules'];self.active_settings=self.settings();self.controller=Controller(rules,{k:b.value() for k,b in self.threshold_boxes.items()},min_ms=self.min_ms.value(),lock_ms=self.lockout.value(),reject_bipolar=self.bipolar.isChecked(),return_ms=self.return_ms.value());self.last_action=0;self.message.setText(mode.upper()+' — look straight for one second');self.note(str(self.profile))
        if mode=='control':
            self.demo=Demo(self.stop);self.demo.showFullScreen();self.demo.raise_();self.demo.activateWindow();self.demo.setFocus()
    def sample(self,pair):
        if self.mode=='cal':self.cal_sample(pair);return
        if self.mode not in ('test','control'):return
        result=self.controller.feed(pair)
        if result:
            result['timestamp']=time.strftime('%Y-%m-%dT%H:%M:%S%z');result['mode']=self.mode;result['settings']=self.active_settings.copy();self.events.append(result)
            label=result['label'];self.note(f"{label or 'REJECTED'} | {result['reason']} | {result['crossings']}")
            self.message.setText(label or 'Ignored ambiguous / weak event')
            if self.demo:self.demo.event_result(result)
            if label and self.mode=='control' and not self.animation:
                x,y=mouse.position();dx,dy=DIR[label];w,h=mouse.size();step=self.step.value();self.animation=(time.monotonic(),x,y,max(1,min(w-2,x+dx*step)),max(1,min(h-2,y+dy*step)))
    def dispatch(self):
        if not self.animation or self.mode!='control':return
        start,x,y,tx,ty=self.animation;t=min(1,(time.monotonic()-start)/(self.animation_ms.value()/1000));e=t*t*(3-2*t)
        mouse.moveTo(round(x+(tx-x)*e),round(y+(ty-y)*e))
        if t>=1:self.animation=None
    def settings(self):
        return dict(thresholds={k:b.value() for k,b in self.threshold_boxes.items()},min_ms=self.min_ms.value(),lock_ms=self.lockout.value(),reject_bipolar=self.bipolar.isChecked(),return_ms=self.return_ms.value(),step=self.step.value(),animation_ms=self.animation_ms.value())
    def restore_settings(self,p):
        d=p.get('settings',{})
        for k,b in self.threshold_boxes.items():b.setValue(int(d.get('thresholds',{}).get(k,DEFAULTS[k])))
        self.return_ms.setValue(int(d.get('return_ms',1500)));self.min_ms.setValue(int(d.get('min_ms',60)));self.lockout.setValue(int(d.get('lock_ms',300)));self.bipolar.setChecked(bool(d.get('reject_bipolar',True)));self.step.setValue(int(d.get('step',70)));self.animation_ms.setValue(int(d.get('animation_ms',150)))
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
            if self.mode in ('test','control'):self.dispatch()
        except (serial.SerialException,OSError,mouse.FailSafeException) as e:self.stop();self.note(str(e))
    def closeEvent(self,e):
        self.stop()
        if self.records or self.events:
            try:self.save()
            except OSError as exc:self.note(str(exc))
        if self.ser:self.ser.close()
        e.accept()

if __name__=='__main__':
    app=Q.QApplication(sys.argv);w=App();w.show();sys.exit(app.exec_())
