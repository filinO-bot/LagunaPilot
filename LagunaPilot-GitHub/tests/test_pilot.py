# SPDX-License-Identifier: GPL-3.0-only
from laguna.demo import example
import json
import sqlite3
from dataclasses import replace
from pathlib import Path
import numpy as np
import cv2
import pytest
from laguna.vision import parse,read
from laguna.solver import Planner,matching,TransitionModel
from laguna.runner import Controller,StopRun,guard
from laguna.model import Block,Move,board
from laguna.store import ObservationStore
from laguna.stats import WaveModel,lag_report
from laguna.memory import Memory

IMG=example()
F=parse(IMG)
EXPECTED=board([Block(8,2,3,'orange'),Block(9,0,2,'orange'),Block(9,4,1,'pink'),Block(9,7,1,'purple')])
MOVE=Move(EXPECTED[-1],6)

@pytest.mark.parametrize('scale',[.375,.5,.75,1.,1.25])
def test_zoom(scale):
    assert F.valid and F.blocks==EXPECTED and F.preview==((0,2),(2,2))
    scaled=cv2.resize(IMG,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    f=parse(scaled)
    assert f.valid and f.blocks==F.blocks and f.preview==F.preview

def test_top_occupied():
    im=IMG.copy()
    x,y,w,h=F.rect
    im[y:y+125,x+512:x+640]=IMG[y+1130:y+1255,x+512:x+640]
    f=parse(im)
    assert f.valid and f.blocks[0].y==0
    with pytest.raises(StopRun):
        guard(f)

def test_double_matching():
    assert matching({'a':[(1,3),(2,1)],'b':[(1,2)]})==(2,3)
    assert matching({'a':[(1,3)],'b':[(1,2)]})==(1,2)

def test_forecast():
    v=[((0,1),),((3,4),)]*22
    assert not WaveModel().forecast(v,[v])['trusted']
    assert WaveModel().forecast(v,[v,v,v])['tests']['sessions']==2
    assert not WaveModel().forecast(v,[[((0,1),)]*64]*4)['trusted']
    assert not WaveModel().forecast(v,[v]*3)['trusted'] # perfect index baseline

class Source:
    def __init__(self,seq):
        self.seq=iter(seq)
    def grab(self):
        return next(self.seq)
    def wait(self,seconds):
        pass

class Act:
    def __init__(self):
        self.moves=[]
    def drag(self,f,m):
        self.moves.append(m)

def test_recorded_protocol(tmp_path):
    db=ObservationStore(tmp_path/'db')
    act=Act()
    outcome=next(TransitionModel().outcomes(F,MOVE))[1]
    after=replace(F,blocks=tuple(replace(b,color='pink') if b.color=='?' else b for b in outcome.board))
    src=Source([F]*4+[after]*3)
    ctrl=Controller(src,act,db,lambda *a:None,decoder=lambda a:a)
    ctrl.run(1)
    assert act.moves==[MOVE]
    s=db.db.execute('select id from runs').fetchone()[0]
    assert db.seq(s)==[F.preview,F.preview]
    db.export(tmp_path/'data.json')
    assert json.loads((tmp_path/'data.json').read_text('utf-8'))['events'][-1]['wave_index']==1
    db.export(tmp_path/'data.csv')
    db.close()

@pytest.mark.parametrize('phase',('changed','conflict','lost'))
def test_stops(tmp_path,phase,monkeypatch):
    db=ObservationStore(tmp_path/'db')
    act=Act()
    other=replace(F,preview=((2,3),))
    invalid=replace(F,warnings=('error',),rect=())
    seq=[F]*3+([other] if phase=='changed' else [F]+[invalid if phase=='lost' else other]*3)
    # A persistent fault now has to survive the whole observation window.
    seq.extend([seq[-1]]*100)
    clock=iter(range(200))
    monkeypatch.setattr('laguna.runner.time.monotonic',lambda:next(clock))
    with pytest.raises(StopRun,match={'changed':'changed before the move','lost':'frame did not return','conflict':'did not match the calculation'}[phase]):
        Controller(Source(seq),act,db,lambda *a:None,decoder=lambda a:a).run(5)
    assert len(act.moves)==int(phase!='changed')
    db.close()

def test_migration(tmp_path):
    dbfile=tmp_path/'legacy.sqlite'
    old=Memory(dbfile)
    old.record('old',0,F)
    old.close()
    new=ObservationStore(dbfile)
    assert new.seq('old')==[F.preview] and dbfile.with_suffix('.v1.bak').exists()
    new.close()

