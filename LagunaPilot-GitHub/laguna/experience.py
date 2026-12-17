# SPDX-License-Identifier: GPL-3.0-only
"""Learn observed preview sequences and remember routes to confirmed dead ends."""
from collections import defaultdict, Counter
import json
from .memory import signature

def shape(blocks):
    return tuple(sorted((b.y,b.x,b.w) for b in blocks))

class Experience:
    def __init__(self, db, version):
        self.counts=defaultdict(Counter)
        self.traps=Counter()
        self.tail=()
        rows=db.execute("""SELECT session,move_index,preview FROM events JOIN runs ON runs.id=session
            WHERE kind='План' AND version=? ORDER BY events.id DESC LIMIT 12000""",(version,)).fetchall()
        prev=None
        for sid,i,p in reversed(rows):
            if prev!=(sid,i):
                self.tail=()
            self.record(signature(json.loads(p)))
            prev=sid,i+1
        self.tail=()
        for sid, in db.execute("""SELECT id FROM runs WHERE version=? AND
                (result LIKE 'Не найден безопасный%' OR result LIKE 'Нет безопасного сдвига%' OR result LIKE 'Поражение ·%' OR result LIKE 'Game over ·%' OR result LIKE 'No safe shift%' OR result LIKE 'No safe move%')
                ORDER BY created DESC LIMIT 100""",(version,)):
            # Penalise the observed boards leading up to a trap, never a cancelled run.
            for age,(raw,) in enumerate(db.execute("""SELECT blocks FROM events WHERE session=?
                    AND kind IN ('Сдвиг','Поле восстановлено') ORDER BY id DESC LIMIT 6""",(sid,))):
                key=tuple(sorted((b['y'],b['x'],b['w']) for b in json.loads(raw)))
                self.traps[key]+=12*(.68**age)

    def record(self,wave):
        for n in range(1,len(self.tail)+1):
            self.counts[self.tail[-n:]][wave]+=1
        self.tail=(*self.tail[-5:],wave)

    def forecast(self,preview):
        self.record(signature(preview))
        tail=self.tail
        path=[]
        for _ in range(3):
            for n in range(len(tail),0,-1):
                counts=self.counts.get(tail[-n:])
                if counts and counts.total()>=4:
                    wave,hits=counts.most_common(1)[0]
                    if hits>=.8*counts.total():
                        path.append(wave)
                        tail=(*tail[-5:],wave)
                    break
            else:
                break
            if len(path)<=_:
                break
        return path

