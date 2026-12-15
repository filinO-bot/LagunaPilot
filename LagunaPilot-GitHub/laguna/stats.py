# SPDX-License-Identifier: GPL-3.0-only
"""Time-ordered, cross-session diagnostics for verified preview sequences."""
from collections import Counter
from math import sqrt
from .memory import long_fraction,cycle

def describe(wave):
    lengths=[w for x,w in wave]
    spaces=[]
    edge=0
    for x,w in wave:
        if x>edge:
            spaces.append(x-edge)
        edge=x+w
    if edge<8:
        spaces.append(8-edge)
    return dict(long=long_fraction(wave),mean=sum(lengths)/max(1,len(lengths)),
                max=max(lengths,default=0),single=lengths.count(1)/max(1,len(lengths)),
                fill=sum(lengths)/8,gaps=spaces)

def interval(hits,n):
    if not n:
        return None
    p=hits/n
    r=1.96*sqrt((p*(1-p)+.9604/n)/n)
    return [max(0,(p+1.9208/n-r)/(1+3.8416/n)),min(1,(p+1.9208/n+r)/(1+3.8416/n))]

def mode(values):
    return Counter(values).most_common(1)[0][0] if values else None

def lag_report(history,p):
    # Only sessions after discovery can validate this candidate. All baselines use past data.
    discovered=False
    past=[]
    pos={}
    n=hits=tp=fp=fn=0
    sessions=0
    baseline=[0,0,0]
    for seq in history:
        tested=False
        counts=Counter(past)
        for i,w in enumerate(seq):
            if discovered and i>=3*p and seq[i-p:i]==seq[i-2*p:i-p]==seq[i-3*p:i-2*p]:
                guess=seq[i-p]
                n+=1
                tested=True
                hits+=guess==w
                for j,v in enumerate((counts.most_common(1)[0][0],seq[i-1],mode(pos.get(i,[])))):
                    baseline[j]+=v==w
                a,b=long_fraction(guess)>=.5,long_fraction(w)>=.5
                tp+=a and b
                fp+=a and not b
                fn+=b and not a
            counts[w]+=1
            pos.setdefault(i,[]).append(w)
        sessions+=tested
        if not discovered:
            discovered=any(seq[i-p:i]==seq[i-2*p:i-p]==seq[i-3*p:i-2*p] for i in range(3*p,len(seq)+1))
        past.extend(seq)
    return dict(period=p,n=n,sessions=sessions,accuracy=hits/n if n else None,ci=interval(hits,n),
                baseline=[v/n for v in baseline] if n else [],
                precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None)

class WaveModel:
    def __init__(self,max_period=None):
        self.limit=max_period
    def forecast(self,seq,history=(),horizon=5):
        cap=self.limit or max(512,len(seq)//3)
        p=cycle(seq,max_period=cap)
        size_period=cycle([tuple(sorted(w for _,w in v)) for v in seq],max_period=cap)
        levels=[long_fraction(w) for w in seq]
        phase_period=cycle([v>=.5 for v in levels],max_period=cap)
        tests=lag_report(history,p) if p else {}
        trusted=bool(p and tests['sessions']>=2 and tests['n']>=30 and tests['ci'][0]>.8
                     and tests['ci'][0]>max(tests['baseline']))
        known=[w for ss in history for w in ss]+list(seq)
        next_rows=[b for ss in [*history,seq] for a,b in zip(ss,ss[1:]) if seq and a==seq[-1]]
        pool=next_rows if len(next_rows)>=8 else known
        scenarios=[v for v,n in Counter(pool).most_common(3)] if len(pool)>=6 else []
        pressure=sum(map(long_fraction,pool))/max(1,len(pool))
        return dict(period=p,size_period=size_period,phase_period=phase_period,tests=tests,
                    forecast=[seq[-p+i%p] for i in range(horizon)] if p else [],
                    pressure=pressure,scenarios=scenarios,trusted=trusted,levels=levels,
                    distribution=dict(Counter(w for v in known for x,w in v)),
                    sample_size=len(pool),long_probability=sum(long_fraction(w)>=.5 for w in pool)/len(pool) if pool else None)

