# SPDX-License-Identifier: GPL-3.0-only
import json,sqlite3,time
from collections import Counter
from dataclasses import asdict

def signature(wave):return tuple(tuple(p) for p in wave)

def long_fraction(wave):
    return sum(w for _,w in wave if w>=3)/max(1,sum(w for _,w in wave))

def cycle(seq,min_repeats=3,max_period=512):
    """Exact suffix periodicity; require >=3 complete repeats, not proof of future recurrence."""
    n=len(seq)
    for p in range(1,min(max_period,n//min_repeats)+1):
        chunk=seq[-p:]
        if all(seq[-(i+1)*p:-i*p]==chunk for i in range(1,min_repeats)):
            return p
    return None

class Memory:
    def __init__(self,path):
        self.db=sqlite3.connect(path);self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS observations(session TEXT, wave_index INTEGER, preview TEXT, blocks TEXT, score INTEGER, created REAL, PRIMARY KEY(session,wave_index)); CREATE TABLE IF NOT EXISTS predictions(session TEXT, wave_index INTEGER, predicted TEXT, actual TEXT, method TEXT, PRIMARY KEY(session,wave_index));''')
    def record(self,session,index,frame,score=None):
        if not frame.valid:raise ValueError('Invalid frame')
        with self.db:
            self.db.execute('INSERT INTO observations VALUES(?,?,?,?,?,?)',(session,index,json.dumps(frame.preview),json.dumps([asdict(b) for b in frame.blocks]),score,time.time()))
            self.db.execute('UPDATE predictions SET actual=? WHERE session=? AND wave_index=?',(json.dumps(frame.preview),session,index))
    def seq(self,session):
        return [signature(json.loads(s)) for s, in self.db.execute('SELECT preview FROM observations WHERE session=? ORDER BY wave_index',(session,))]
    def forecast(self,session,horizon=5):
        seq=self.seq(session);p=cycle(seq)
        # Require exact cycle and independently measured next-wave hit rate before using predictions for decisions.
        hist=[(s, self.seq(s)) for s, in self.db.execute('SELECT DISTINCT session FROM observations')]
        actual=self.db.execute('SELECT predicted,actual FROM predictions WHERE actual IS NOT NULL AND method="exact_cycle"').fetchall()
        accuracy=sum(a==b for a,b in actual)/len(actual) if actual else None
        future=[seq[-p+i%p] for i in range(horizon)] if p else []
        # Position-based historical risk estimate across other sessions, smoothed by global mean.
        upcoming=[long_fraction(w) for s,ss in hist if s!=session for w in ss[len(seq):len(seq)+horizon]]
        pressure=sum(upcoming)/len(upcoming) if upcoming else (sum(map(long_fraction,seq[-10:]))/min(10,len(seq)) if seq else 0.)
        if future:pressure=max(pressure,sum(map(long_fraction,future))/len(future))
        return dict(period=p,forecast=future,pressure=pressure,verified=len(actual),accuracy=accuracy,trusted=False)
    def register_prediction(self,session,index,wave):
        with self.db:self.db.execute('INSERT OR IGNORE INTO predictions(session,wave_index,predicted,method) VALUES(?,?,?,?)',(session,index,json.dumps(wave),'exact_cycle'))
    def close(self):self.db.close()
