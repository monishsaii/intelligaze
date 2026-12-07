import numpy as np
from collections import deque
RATE=250
GROUPS={0:('LEFT','RIGHT'),1:('UP','DOWN')}
LABELS=('CENTER','LEFT','RIGHT','UP','DOWN')
WINDOW_MS=450

def crossings(values,base,thresholds):
    # Every contiguous threshold excursion is retained; no local maximum needed.
    runs=[]
    for i,v in enumerate(values):
        d=float(v)-base
        sign=1 if d>=thresholds[1] else -1 if d<=-thresholds[-1] else 0
        if not sign: continue
        if runs and runs[-1]['sign']==sign and i-runs[-1]['end']<=3:
            r=runs[-1];r['end']=i;r['count']+=1
            if abs(d)>abs(r['value']):r['value']=d
        else:runs.append(dict(sign=sign,start=i,end=i,count=1,value=d))
    return [dict(r,ms=r['start']*4,end_ms=r['end']*4) for r in runs if r['count']>=2]

def filtered(values):
    return np.convolve(np.asarray(values,float), np.ones(5)/5, mode="valid")

def analyze(record,ch):
    rest=filtered(np.asarray(record['rest'],float)[:,ch])[-250:]; original=np.asarray(record['raw'],float)[:,ch];raw=filtered(original)
    base=float(np.median(rest));noise=float(np.percentile(abs(rest-base),95));th=max(35.,noise*2+1)
    runs=crossings(raw,base,{-1:th,1:th});start=runs[0]['start'] if runs else None
    event=crossings(raw[start:start+round(WINDOW_MS/4)],base,{-1:th,1:th}) if start is not None else []
    return dict(base=base,noise=noise,threshold=th,onset_ms=None if start is None else start*4,crossings=event,last_sign=event[-1]['sign'] if event else 0,last_amplitude=abs(event[-1]['value']) if event else 0,minimum=float(raw.min()),maximum=float(raw.max()),saturation=float(np.mean((original<=0)|(original>=1023))))

def learn(records):
    rules={};warnings=[]
    for ch,labels in GROUPS.items():
        for label in labels:
            fs=[r['features'][ch] for r in records if r['label']==label and r['accepted']];fs=[f for f in fs if f['last_sign']]
            if len(fs)<3:continue
            sign=1 if sum(f['last_sign'] for f in fs)>0 else -1
            good=[f for f in fs if f['last_sign']==sign]
            if len(good)/len(fs)<.75:warnings.append(label+' inconsistent last crossing');continue
            quiet=[r['features'][ch]['noise'] for r in records if r['label']=='CENTER']
            noise=max(float(np.median([f['noise'] for f in good])),float(np.median(quiet)) if quiet else 0)
            threshold=max(35.,2*noise+1)
            rules[label]=dict(sign=sign,threshold=threshold,samples=len(good))
        a,b=labels
        if a in rules and b in rules and rules[a]['sign']==rules[b]['sign']:
            warnings.append(f'A{ch}: both directions have same final polarity; retrain');rules.pop(a);rules.pop(b)
    return dict(version=6,rate=RATE,rules=rules,warnings=warnings)

class Detector:
    def __init__(self,rules,window_ms=WINDOW_MS):
        self.buffer=deque(maxlen=5);self.rules=rules;self.window=round(window_ms/4);self.base=None;self.warm=[];self.event=None;self.quiet=0;self.armed=False;self.lock=0;self.last_features=None;self.candidate=[]
        self.thresholds={s:min([r['threshold'] for r in rules.values() if r['sign']==s] or [min([r['threshold'] for r in rules.values()] or [5])]) for s in (-1,1)}
    def feed(self,v):
        if not self.rules:return None
        if not 0<v<1023:self.buffer.clear();self.lock=0;self.base=None;self.warm=[];self.event=None;self.candidate=[];self.quiet=0;self.armed=False;return None
        self.buffer.append(v)
        if len(self.buffer)<5:return None
        v=sum(self.buffer)/5
        if self.base is None:
            self.warm.append(v)
            if len(self.warm)>=RATE:self.base=float(np.median(self.warm));self.warm=[]
            return None
        d=v-self.base;th=min(self.thresholds.values());sign=1 if d>=self.thresholds[1] else -1 if d<=-self.thresholds[-1] else 0
        if self.event is not None:
            self.event.append(v)
            if len(self.event)<self.window:return None
            runs=crossings(self.event,self.base,self.thresholds);self.event=None;self.quiet=0;self.armed=False;self.lock=125
            self.last_features={'crossings':runs,'last_sign':runs[-1]['sign'] if runs else 0,'baseline':self.base}
            if runs:
                for label,r in self.rules.items():
                    if r['sign']==runs[-1]['sign']:return label
            return None
        if self.lock>0:self.lock-=1;return None
        if self.candidate:
            if sign and sign==self.candidate[0][0]:self.event=[self.candidate[0][1],v];self.candidate=[];return None
            self.candidate=[]
        if abs(d)<th*.5:
            self.quiet+=1;self.base+=.008*d
            if self.quiet>=25:self.armed=True
        elif self.armed and sign:self.candidate=[(sign,v)]
        else:self.quiet=0
        return None


def reprocess(records):
    for r in records:
        if r['label'] not in LABELS: raise ValueError('Unknown gesture')
        for key in ('rest','raw'):
            a=np.asarray(r[key],float)
            if a.ndim!=2 or a.shape[1]!=2 or len(a)<255 or not np.isfinite(a).all() or np.any((a<0)|(a>1023)): raise ValueError('Invalid ADC recording')
        r.setdefault('original_accepted',r.get('accepted'))
        r['features']=[analyze(r,ch) for ch in (0,1)]
        ch=0 if r['label'] in GROUPS[0] else 1
        f=r['features'][ch]
        r['accepted']=bool(r['label']=='CENTER' or (f['crossings'] and f['saturation']<.05))
        r['filtered']=[filtered(np.asarray(r['raw'])[:,ch]).tolist() for ch in (0,1)]
    return records
