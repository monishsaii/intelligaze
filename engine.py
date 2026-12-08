import numpy as np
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
        # Resting noise floor for this channel, measured once from CENTER trials.
        quiet=[r['features'][ch]['noise'] for r in records if r['label']=='CENTER']
        floor=float(np.median(quiet)) if quiet else 0.
        for label in labels:
            fs=[r['features'][ch] for r in records if r['label']==label and r['accepted']];fs=[f for f in fs if f['last_sign']]
            if len(fs)<3:continue
            sign=1 if sum(f['last_sign'] for f in fs)>0 else -1
            good=[f for f in fs if f['last_sign']==sign]
            if len(good)/len(fs)<.75:warnings.append(label+' inconsistent last crossing');continue
            noise=max(float(np.median([f['noise'] for f in good])),floor)
            threshold=max(35.,2*noise+1)
            rules[label]=dict(sign=sign,threshold=threshold,samples=len(good))
        a,b=labels
        if a in rules and b in rules and rules[a]['sign']==rules[b]['sign']:
            warnings.append(f'A{ch}: both directions have same final polarity; retrain');rules.pop(a);rules.pop(b)
    return dict(version=6,rate=RATE,rules=rules,warnings=warnings)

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


def peak_deviation(record,ch):
    """Peak filtered deviation of the action segment from the rest baseline."""
    rest=filtered(np.asarray(record['rest'],float)[:,ch])[-250:]
    base=float(np.median(rest))
    act=filtered(np.asarray(record['raw'],float)[:,ch])
    return float(np.max(np.abs(act-base)))


def suggest_thresholds(records,fraction=.5,floor=25.):
    """Per-direction detection thresholds derived from measured gesture amplitude.

    learn() only ever yields max(35, 2*noise+1). On a clean signal the noise term
    is ~8 counts, so that expression pins to its 35 floor for every direction and
    carries no information about how large the gestures actually are -- and
    Controller never read it anyway. This instead sets each threshold to a
    fraction of the WEAK end (20th percentile) of that direction's recorded
    peaks, so nearly every genuine gesture clears it while staying well clear of
    the resting noise floor.

    Returns (thresholds, detail) where thresholds maps direction -> int counts.
    """
    out={};detail={}
    for ch,labels in GROUPS.items():
        quiet=[r['features'][ch]['noise'] for r in records if r['label']=='CENTER']
        noise=float(np.median(quiet)) if quiet else 0.
        for label in labels:
            ps=[peak_deviation(r,ch) for r in records
                if r['label']==label and r['accepted']]
            if len(ps)<3:continue
            p20=float(np.percentile(ps,20))
            th=max(floor,4*noise,fraction*p20)
            out[label]=int(round(th))
            detail[label]=dict(trials=len(ps),noise=round(noise,1),
                               weakest=round(min(ps),1),p20=round(p20,1),
                               median=round(float(np.median(ps)),1),
                               threshold=out[label])
    return out,detail


def axis_report(records):
    """Per-direction intended-channel vs other-channel peak ratio.

    A ratio near or below 1 means the gesture put as much signal on the WRONG
    channel as the right one. That is diagonal eye movement or electrode
    placement, and it CANNOT be fixed by changing thresholds -- lowering them
    makes it worse, because the crosstalk then also crosses and the event is
    rejected as a competing-channel ambiguity.
    """
    out={}
    for ch,labels in GROUPS.items():
        for label in labels:
            rs=[(peak_deviation(r,ch),peak_deviation(r,1-ch)) for r in records
                if r['label']==label and r['accepted']]
            if not rs:continue
            a=float(np.median([x[0] for x in rs]));b=float(np.median([x[1] for x in rs]))
            out[label]=dict(intended=round(a,1),other=round(b,1),
                            ratio=round(a/max(b,1e-9),2),trials=len(rs))
    return out
