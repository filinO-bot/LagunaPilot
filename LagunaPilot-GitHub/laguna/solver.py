# SPDX-License-Identifier: GPL-3.0-only
"""Bounded beam search. Scores are heuristic, not the game's points."""
from dataclasses import dataclass
from functools import lru_cache
from time import monotonic
from .model import H,W,mask,moves,apply,settle
from dataclasses import replace
from .memory import long_fraction

@dataclass(frozen=True)
class Weights:
    height:float=2.5
    holes:float=1.6
    mobility:float=.07
    clear:float=4.0
    stock:float=1.8
    fit:float=2.2
    risk:float=20.

def gaps(bits):
    i=0
    while i<W:
        if bits>>i&1:
            i+=1
            continue
        j=i+1
        while j<W and not bits>>j&1:
            j+=1
        yield i,j-i
        i=j

def matching(edges):
    """Maximum cardinality, then minimum horizontal travel. One use per tile/gap."""
    costs={frozenset():0}
    for options in edges.values():
        updated=costs.copy()
        for used,cost in costs.items():
            for gap,d in options:
                if gap not in used:
                    key=used|{gap}
                    updated[key]=min(updated.get(key,10**6),cost+d)
        costs=updated
    used=min(costs,key=lambda s:(-len(s),costs[s],sorted(s)))
    return len(used),costs[used]

@lru_cache(6000)
def _features(bs,future):
    rows=mask(bs)
    mm=list(moves(bs))
    mobile={m.block for m in mm}
    height=H-min((b.y for b in bs),default=H)
    holes=above=0
    for row in rows:
        holes+=(above&~row).bit_count()
        above|=row
    singles=sum(b.w==1 for b in mobile)
    doubles=sum(b.w==2 for b in mobile)
    stock=min(3.,singles+.55*doubles)
    extra=sum(((1<<w)-1)<<x for x,w in future)
    target=set(gaps(extra)) if future else set()
    edges={}
    for m in mm:
        b=m.block
        if b.w>2:
            continue
        bits=((1<<b.w)-1)<<m.x
        y=b.y
        while y<H-1 and not rows[y+1]&bits:
            y+=1
        if y==H-1 and (m.x,b.w) in target:
            slot=(H,m.x,b.w)
        elif y>b.y and (m.x,b.w) in gaps(rows[y]):
            slot=(y,m.x,b.w)
        else:
            continue
        edges.setdefault(b,[]).append((slot,abs(m.x-b.x)))
    fit,distance=matching(edges)
    bridges=locked=0
    for b in bs:
        bits=((1<<b.w)-1)<<b.x
        bridges+=b.y<H-1 and rows[b.y+1]&bits!=bits
        locked+=b.w>=3 and b not in mobile
    # Wide pieces stranded over rows with no gap large enough to fall.
    trapped=sum(b.w>=3 and b.y<H-1 and not any(w>=b.w for _,w in gaps(rows[b.y+1]))
                for b in bs)
    narrow=sum(row.bit_count()==7 for row in rows)
    # Two isolated half-rows can clear in two moves: align opposite edges.
    pairs=[(a,b) for a in bs if a.w==4 and rows[a.y].bit_count()==4
           for b in bs if b.y==a.y+1 and b.w==4 and rows[b.y].bit_count()==4]
    paired=sum(1 for a,b in pairs if a.x in (0,4) or b.x in (0,4))
    return dict(pairs=len(pairs),paired=paired,trapped=trapped,shortage=max(0,narrow-singles),height=height,headroom=H-height,holes=holes,mobility=len(mm),
                singles=singles,doubles=doubles,stock=stock,fit=fit,travel=distance,
                bridges=bridges,locked=locked,fill=sum(r.bit_count() for r in rows)/80)

def features(bs,pressure=0.,future=()):
    return dict(_features(tuple(bs),tuple(future)),pressure=pressure)

def evaluate(bs,pressure=0.,weights=Weights(),future=()):
    f=features(bs,pressure,future)
    safety=max(0.,1.-max(0,f['height']-4)/4.)*(1-f['fill'])
    return (-weights.height*f['height']-weights.holes*f['holes']+weights.mobility*min(f['mobility'],40)
        +(.35+pressure)*weights.stock*f['stock']*safety+weights.fit*f['fit']*safety-.08*f['travel']
        -weights.risk*max(0,f['height']-7)**2-5*f['fill']**2-13*f['pairs']+11*f['paired']-1.65*f['trapped']-1.35*f['shortage']**1.5-.5*f['locked']-.25*f['bridges'])

@dataclass(frozen=True)
class Candidate:
    move:object
    value:float
    cleared:int
    dead:bool
    after:tuple
    features:dict

def geometry(bs):
    return tuple((b.y,b.x,b.w) for b in bs)

def rank(bs,waves,pressure=0.,depth=1,width=16,order='clear_then_rise',weights=Weights(),budget=.45):
    if not waves:
        return []
    deadline=monotonic()+budget
    depth=min(max(1,depth),len(waves))
    candidates=[]
    frontier=[]
    def value(r,i):
        following=waves[i+1] if i+1<len(waves) else ()
        p=max(pressure,long_fraction(following))
        return -1e6 if r.dead else evaluate(r.board,p,weights,following)+weights.clear*r.cleared
    for m in moves(bs):
        r=apply(bs,m,waves[0],order,legal=True)
        score=value(r,0)
        if not r.dead:
            frontier.append((score,r.board,len(candidates)))
        candidates.append(Candidate(m,score,r.cleared,r.dead,r.board,features(r.board,pressure)))
    for i in range(1,depth):
        nxt={}
        expanded=set()
        for acc,state,root in sorted(frontier,key=lambda t:-t[0])[:max(1,width)]:
            expanded.add(root)
            for move in moves(state):
                if monotonic()>deadline:
                    return sorted(candidates,key=lambda c:-c.value)
                rr=apply(state,move,waves[i],order,legal=True)
                if rr.dead:
                    continue
                score=acc+(.8**i)*value(rr,i)
                key=(root,geometry(rr.board))
                if key not in nxt or nxt[key][0]<score:
                    nxt[key]=(score,rr.board,root)
        if not nxt:
            break
        frontier=list(nxt.values())
        best={}
        for score,_,root in frontier:
            best[root]=max(score,best.get(root,-1e9))
        # Penalize exhausted roots only if expanded, never infer a forced loss.
        from dataclasses import replace
        # Compare scores over the same horizon. A pruned route cannot beat
        # a searched route just because it skipped the cost of future rows.
        floor=min(best.values())-1
        candidates=[replace(c,value=best.get(j,floor-100 if j in expanded else floor))
                    if not c.dead else c for j,c in enumerate(candidates)]
    return sorted(candidates,key=lambda c:-c.value)

@lru_cache(4096)
def followup(bs):
    """Estimate the next slide using only pieces already on the projected board."""
    top=min((b.y for b in bs),default=H)
    best=0.
    exits=set()
    for m in moves(bs):
        r=apply(bs,m,None,legal=True)
        drop=min((b.y for b in r.board),default=H)-top
        if r.cleared or drop:
            exits.add(geometry(r.board))
            best=max(best,4.*min(4,r.cleared)+4.*min(4,drop))
    return best,min(3,len(exits))

def prepare_escape(c):
    if c.dead or c.features['height']<6:
        return c
    best,exits=followup(c.after)
    height=c.features['height']
    # A potential future clear should never outweigh an actual drop of equal size.
    extra=min(0.85,(height-5)*.22)*(best+1.25*exits)
    if height==9 and exits==1:
        extra-=5
    if height>=8 and not exits:
        extra-=7*(height-7)
    return replace(c,value=c.value+extra,features=dict(c.features,exits=exits,setup=extra))

class Planner:
    def choose(self,frame,forecast=None):
        fc=forecast or {}
        preview=frame.preview
        pressure=max(long_fraction(preview),fc.get('pressure',0))
        future=fc.get('forecast',[]) if fc.get('trusted') else []
        critical=any(b.y<4 for b in frame.blocks)
        scenarios=[future[:3 if critical else 2]] if future else [[w] for w in fc.get('scenarios',[])[:3]]
        scenarios=scenarios or [[]]
        learned=fc.get('likely',[])
        if learned and not future:
            scenarios=[[],learned[:3]]
        results=[]
        for path in scenarios:
            ordered=rank(frame.blocks,[preview]+path,pressure,len(path)+1,36 if critical else 24,
                         budget=(.68 if critical else .30)/len(scenarios))
            results.append({c.move:c for c in ordered})
        from dataclasses import replace
        out=[]
        for m,c in results[0].items():
            scores=[r[m].value for r in results]
            alt=apply(frame.blocks,m,preview,'rise_then_clear',legal=True)
            danger=c.dead or alt.dead or any(b.y==0 for b in frame.blocks)
            out.append(replace(c,value=.7*sum(scores)/len(scores)+.3*min(scores),dead=danger))
        if learned and not future:
            peak=max((c.value for c in results[1].values() if not c.dead),default=0.)
            out=[replace(c,value=results[0][c.move].value+.55*max(-24.,results[1][c.move].value-peak))
                 for c in out]
        return sorted(map(prepare_escape,out),key=lambda c:(c.dead,-c.value))

def compatible(expected,actual):
    return geometry(expected)==geometry(actual) and all(a.color=='?' or a.color==b.color for a,b in zip(expected,actual))

def refill_depth(expected, actual):
    """Can lifting the survivors over additional observed rows explain this board?
    Only accept sparse post-clear bases. No guessed colour for a known survivor.
    A witness proves compatibility, not the exact number/order of unseen waves.
    """
    if not expected or any(b.y!=H-1 for b in expected):
        return None
    if len(actual)<=len(expected) or min(b.y for b in actual)<H-4:
        return None
    # Only the uppermost overlapping tile can be an old survivor in each column.
    tops=[min((a.y for a in actual if a.x<=i<a.x+a.w),default=H) for i in range(W)]
    survivors=[]
    for b in expected:
        matches=[a for a in actual if a.x==b.x and a.w==b.w and
                 (b.color=='?' or b.color==a.color) and
                 all(tops[i]==a.y for i in range(b.x,b.x+b.w))]
        if len(matches)!=1:
            return None
        survivors.append(matches[0])
    if all(b.y==H-1 for b in survivors):
        return None
    new=[a for a in actual if a not in survivors]
    for count in range(1,4):
        if any(a.y<H-count for a in new) or any(a.y<H-1-count for a in survivors):
            continue
        current=tuple(replace(a,y=H-1) for a in survivors)
        for y in range(H-count,H):
            wave=[replace(a,y=H-1) for a in new if a.y==y]
            if not wave or sum(b.w for b in wave)>=W:
                break
            current=settle([replace(a,y=a.y-1) for a in current]+wave)
            if 255 in mask(current):
                break
        else:
            if current==actual:
                return count
    return None

class TransitionModel:
    def outcomes(self,frame,move):
        for name in ('clear_then_rise','rise_then_clear','no_rise'):
            r=apply(frame.blocks,move,None if name=='no_rise' else frame.preview,
                    'rise_then_clear' if name=='rise_then_clear' else 'clear_then_rise')
            yield name,r
    def verify(self,before,move,after):
        if not after.valid or before.rect!=after.rect or before.key==after.key:
            return []
        outcomes=list(self.outcomes(before,move))
        direct=[(name,r.cleared) for name,r in outcomes
                if not r.dead and compatible(r.board,after.blocks)
                and (name!='no_rise' or before.preview==after.preview)]
        if direct:
            return direct
        return [('refill_'+name,r.cleared) for name,r in outcomes
                if name!='no_rise' and not r.dead and r.cleared>0 and
                refill_depth(r.board,after.blocks) is not None]

