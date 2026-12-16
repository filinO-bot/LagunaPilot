# SPDX-License-Identifier: GPL-3.0-only
"""Bounded online correction of board quality. Never changes move legality."""
from collections import defaultdict
from dataclasses import replace
import json
from .model import mask
from .solver import evaluate

def context(frame,candidate):
    m=candidate.move
    b=m.block
    rows=mask(frame.blocks)
    # Group similar local supports, independent of cosmetic colours.
    return json.dumps([b.y,b.x,b.w,m.x,rows[b.y:b.y+2],frame.preview,candidate.cleared],
                      separators=(',',':'))

class Feedback:
    def __init__(self,db,version):
        self.stats=defaultdict(lambda:[0,0.0])
        rows=db.execute("""SELECT e.actual FROM events e JOIN runs r ON r.id=e.session
            WHERE r.version=? AND e.kind IN ('Новое поле после очистки','Поле восстановлено')
            ORDER BY e.id DESC LIMIT 5000""",(version,))
        for (data,) in rows:
            info=json.loads(data)
            if isinstance(info,dict) and 'feedback_v1' in info:
                self.add(*info['feedback_v1'])

    def add(self,key,error):
        pair=self.stats[key]
        pair[0]+=1
        pair[1]+=error

    def observe(self,frame,candidate,after):
        key=context(frame,candidate)
        error=evaluate(after.blocks)-evaluate(candidate.after)
        error=max(-6.,min(6.,error))
        self.add(key,error)
        return key,error

    def rank(self,frame,choices):
        if not self.stats:
            return choices
        adjusted=[]
        for c in choices:
            n,total=self.stats.get(context(frame,c),(0,0.))
            # Three neutral observations as prior. One outlier has limited weight.
            adjusted.append(replace(c,value=c.value+total/(3+n)) if n else c)
        return sorted(adjusted,key=lambda c:-c.value)
