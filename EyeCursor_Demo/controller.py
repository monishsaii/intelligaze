"""Sample-clock gesture gate. Independent direction rules; shared action arbitration."""
from collections import deque
import numpy as np
from engine import RATE, GROUPS, crossings

DEFAULTS={'LEFT':65,'RIGHT':65,'UP':65,'DOWN':55}
class Controller:
    def __init__(self,rules,thresholds=None,min_ms=60,window_ms=450,quiet_ms=150,lock_ms=300,reject_bipolar=True,return_ms=1500):
        self.rules=rules; self.thresholds=thresholds or DEFAULTS.copy(); self.minimum=max(2,round(min_ms*RATE/1000)); self.window=round(window_ms*RATE/1000); self.quiet_needed=round(quiet_ms*RATE/1000); self.lock_needed=round(lock_ms*RATE/1000); self.reject_bipolar=reject_bipolar
        self.buf=deque(maxlen=5); self.warm=[]; self.base=None; self.state='WARMUP'; self.quiet=0; self.lock=0; self.event=[]; self.raw=[]; self.index=0; self.blocked_until={k:0 for k in DEFAULTS}; self.return_samples=round(return_ms*RATE/1000)
        self.axis=[{r['sign']:self.thresholds[k] for k,r in rules.items() if k in GROUPS[ch]} for ch in (0,1)]
        self.axis=[{s:a.get(s,1e9) for s in (-1,1)} for a in self.axis]
        self.neutral=[min(min(a.values())*.4,20) for a in self.axis]
    def feed(self,pair):
        self.index+=1
        if any(v<=0 or v>=1023 for v in pair):
            self.buf.clear();self.warm=[];self.base=None;self.state='WARMUP';self.quiet=0;self.event=[];self.raw=[];return None
        self.buf.append(pair)
        if len(self.buf)<5:return None
        v=np.mean(self.buf,axis=0)
        if self.base is None:
            self.warm.append(v)
            if len(self.warm)>=RATE:
                self.base=np.median(self.warm,axis=0);self.state='RECOVERY';self.lock=0;self.quiet=0
            return None
        d=v-self.base
        neutral=all(abs(d[ch])<self.neutral[ch] for ch in (0,1))
        if self.state=='RECOVERY':
            self.lock=max(0,self.lock-1);self.quiet=self.quiet+1 if neutral else 0
            if neutral:self.base+=.002*d
            if not self.lock and self.quiet>=self.quiet_needed:self.state='IDLE'
            return None
        if self.state=='IDLE':
            hit=any(d[ch]>=self.axis[ch][1] or d[ch]<=-self.axis[ch][-1] for ch in (0,1))
            if not hit:
                if neutral:self.base+=.004*d
                return None
            self.state='RECORDING';self.event=[];self.raw=[]
        self.event.append(v.tolist());self.raw.append(list(pair))
        if len(self.event)<self.window:return None
        result=self.classify(self.event,self.base)
        opposite={'LEFT':'RIGHT','RIGHT':'LEFT','UP':'DOWN','DOWN':'UP'}
        label=result['label']
        onset=self.index-len(self.event)+1
        if label and onset<self.blocked_until[label]:
            result.update(label=None,accepted=False,reason=f'{label}: direction lockout')
        if result['label']:
            self.blocked_until[label]=self.index+self.lock_needed
            other=opposite[label]
            self.blocked_until[other]=max(self.blocked_until[other],self.index+self.return_samples)
        result.update(sample_index=self.index,baseline=self.base.tolist(),raw=self.raw,filtered=self.event)
        self.state='RECOVERY';self.lock=0;self.quiet=0;self.event=[];self.raw=[]
        return result
    def classify(self,event,base):
        a=np.asarray(event); candidates=[]; all_runs=[]; reasons=[]; veto=False
        for ch in (0,1):
            runs=crossings(a[:,ch],base[ch],self.axis[ch]); all_runs.append(runs)
            valid=[r for r in runs if r['count']>=self.minimum]
            # A bipolar vertical excursion is ambiguous, not a confirmed blink.
            # Use a lower screening threshold to catch substantial opposite lobes.
            if ch==1 and self.reject_bipolar:
                screen=crossings(a[:,ch],base[ch],{s:min(self.axis[ch][s],35) for s in (-1,1)})
                signs={r['sign'] for r in screen if r['count']>=max(5,self.minimum//2)}
                if len(signs)==2:
                    veto=True;reasons.append('A1 bipolar event: possible blink/return');continue
            if not valid:continue
            last=valid[-1];label=next((k for k,r in self.rules.items() if k in GROUPS[ch] and r['sign']==last['sign']),None)
            if label:
                score=abs(last['value'])/self.thresholds[label]*min(last['count']/self.minimum,3)**.5
                candidates.append(dict(label=label,score=float(score),channel=ch,excursion=last))
        candidates.sort(key=lambda c:c['score'],reverse=True)
        label=None
        if veto: reasons.append('All actions suppressed for ambiguous vertical event')
        elif not candidates:reasons.append('No sustained threshold excursion')
        elif len(candidates)>1 and candidates[0]['score']<1.35*candidates[1]['score']:reasons.append('Competing channels: ambiguous')
        else:label=candidates[0]['label'];reasons.append('Accepted strongest qualified candidate')
        return dict(label=label,accepted=label is not None,reason='; '.join(reasons),crossings=all_runs,candidates=candidates)
