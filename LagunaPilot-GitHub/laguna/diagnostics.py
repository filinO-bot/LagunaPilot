# SPDX-License-Identifier: GPL-3.0-only
"""Descriptive phase changes and prequential scoring, kept separate from the actuator."""
from collections import Counter,defaultdict
from itertools import groupby
from .memory import long_fraction,signature
from .stats import interval

def phase_summary(seq):
    values=[long_fraction(w) for w in seq]
    changes=[]
    for i in range(4,len(seq)-3):
        shift=(sum(values[i:i+4])-sum(values[i-4:i]))/4
        if abs(shift)>=.4 and (not changes or i-changes[-1]['index']>=4):
            changes.append(dict(index=i,delta=shift))
    spans=[(kind,len(list(items))) for kind,items in groupby(v>=.5 for v in values)]
    transitions=Counter(zip([v>=.5 for v in values],[v>=.5 for v in values[1:]]))
    def chance(state):
        n=transitions[state,True]+transitions[state,False]
        return transitions[state,True]/n if n else None
    return dict(change_points=changes,durations=spans,after_long=chance(True),after_short=chance(False))

def context(row,begin):
    heights=[10-v['y'] for v in row['blocks']]
    return dict(score=row['score']//1000 if row['score'] is not None else None,
                wave=row['wave_index']//10,move=row['move_index']//10,
                minutes=int((row['created']-begin)//60),height=max(heights,default=0),
                density=sum(b['w'] for b in row['blocks'])//8)

def evaluate_runs(runs):
    # Each forecast sees only earlier completed sessions and this run's observed context.
    buckets=defaultdict(Counter)
    errors=defaultdict(list)
    calibration=defaultdict(list)
    lengths=Counter()
    hits=Counter()
    count=Counter()
    histories=[]
    for rows in runs:
        if not rows:
            continue
        seq=[signature(r['preview']) for r in rows]
        histories.append(phase_summary(seq))
        records=[]
        for i,row in enumerate(rows[:-1]):
            ctx=context(row,rows[0]['created'])
            ctx['overall']=0
            actual=long_fraction(seq[i+1])>=.5
            for key,val in ctx.items():
                if val is None:
                    continue
                past=buckets[key,val]
                n=sum(past.values())
                if n>=5:
                    p=(past[True]+1)/(n+2)
                    errors[key].append((p-actual)**2)
                    calibration[key,int(p*10)].append(actual)
                records.append((key,val,actual))
            for h in (1,2,3,4,5):
                if i+h<len(rows):
                    count[h]+=1
                    hits[h]+=seq[i]==seq[i+h]
        for key,val,actual in records:
            buckets[key,val][actual]+=1
        lengths.update(w for wave in seq for x,w in wave)
    return dict(sessions=histories,tile_lengths=dict(lengths),
                last_wave_by_horizon={h:dict(n=count[h],exact=hits[h]/count[h],ci=interval(hits[h],count[h])) for h in count},
                brier={k:dict(n=len(v),error=sum(v)/len(v)) for k,v in errors.items()},
                calibration=[dict(feature=k,bin=i,n=len(v),actual=sum(v)/len(v)) for (k,i),v in calibration.items()])

def analyze_export(data):
    groups=defaultdict(list)
    for r in data['events']:
        if r['complete'] and r['wave_index'] is not None and r['kind'] in ('Исходное поле','Сдвиг'):
            groups[r['version'],r['session']].append(r)
    versions=defaultdict(list)
    incomplete=[]
    for (version,sid),rows in groups.items():
        unique={}
        for r in rows:
            unique.setdefault(r['wave_index'],r)
        if list(unique)!=list(range(len(unique))) or version=='unknown':
            incomplete.append(sid)
            continue
        versions[version].append(list(unique.values()))
    return dict(excluded=incomplete,by_version={k:evaluate_runs(v) for k,v in versions.items()})

