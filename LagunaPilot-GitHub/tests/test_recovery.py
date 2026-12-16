# SPDX-License-Identifier: GPL-3.0-only
"""Recorded endpoints. Intermediate frames, timings and inventories are simulated."""
import json
from dataclasses import replace
import pytest
from laguna.model import Block,Move,apply
from laguna.runner import Controller,StopRun
from laguna.vision import Frame
from laguna.store import ObservationStore
from laguna.rescue import plan_rescue


def unpack(data):
    bs,preview,score=data
    blocks=tuple(Block(int(b[0]),int(b[1]),int(b[2]),b[3:]) for b in bs.split())
    return Frame(blocks,tuple(map(tuple,preview)),(),(2560,1440),(769,62,1022,1255),
                 score,score,(3,0,0))

records=[[0, ['741purple 751green 771green 811orange 822orange 844purple 902green 922pink 941orange 952purple', [[0, 1], [1, 1], [2, 1], [3, 1], [6, 1], [7, 1]], 100], ['811pink 821orange 911purple 921green 951green 961green 971pink', [[0, 1], [3, 1], [4, 1], [5, 1], [6, 2]], 600], [7, 4, 0]], [1, ['802purple 902orange 922purple 941green 971shell', [[3, 1], [4, 2], [6, 2]], 100], ['721orange 732purple 762orange 802pink 821orange 831purple 851green 862green 901pink 924orange 962purple', [[0, 2], [2, 1], [3, 2], [6, 2]], 246], [8, 0, 5]], [2, ['762green 801orange 811purple 842purple 862green 902pink 933pink 962orange', [[2, 2], [4, 1], [5, 2], [7, 1]], 100], ['762orange 833orange 862purple 932green 951pink 961orange 971purple', [[0, 1], [2, 1], [3, 2], [5, 1], [6, 1], [7, 1]], 245], [7, 6, 2]], [3, ['212purple 253green 304pink 353orange 403purple 444green 504pink 553orange 603purple 644green 703pink 743purple 804orange 853purple 913green 944pink', [[1, 4], [5, 3]], 100], ['112purple 153green 204pink 253orange 303purple 344green 404pink 453orange 503purple 544green 603pink 653purple 704orange 753purple 813green 844pink 914orange 953purple', [[0, 1], [3, 1], [4, 1], [5, 1], [6, 2]], 100], [7, 4, 5]]]
stuck=unpack(records[-1][2])

class Rig:
    t=0
    def __init__(self,initial):
        self.current=initial
        self.clicks=[]
        self.drags=[]
    def wait(self,delay):
        self.t+=delay
    def grab(self):
        if self.drags and len(self.drags)==1 and hasattr(self,'end'):
            if self.t-self.drags[0][0]<2:
                return replace(self.end,score=self.end.score and self.end.score-1,total=self.end.total and self.end.total-1,
                               preview=self.drags[0][1].preview if self.geometry else self.end.preview)
            return self.end
        return self.current
    def use_shell(self,f,plan):
        self.clicks.append(plan)
        items=list(f.items)
        items[plan.slot]-=1
        self.current=replace(f,blocks=plan.expected,items=tuple(items))
    def drag(self,f,m):
        self.drags.append((self.t,f,m))
        self.current=replace(f,blocks=apply(f.blocks,m,f.preview).board)

@pytest.fixture
def run(tmp_path,monkeypatch):
    db=ObservationStore(tmp_path/'test.sqlite')
    def setup(rig,shells=True):
        monkeypatch.setattr('laguna.runner.time.monotonic',lambda:rig.t)
        return Controller(rig,rig,db,lambda *args:None,decoder=lambda f:f,shells=shells)
    yield setup
    db.close()

@pytest.mark.parametrize('geometry',[True,False])
@pytest.mark.parametrize('index,before,after,action',records[:3])
def test_recorded_recovery(geometry,index,before,after,action,run):
    first=unpack(before)
    rig=Rig(first)
    rig.end=unpack(after)
    rig.geometry=geometry
    y,x,dest=action
    move=Move(next(b for b in first.blocks if (b.y,b.x)==(y,x)),dest)
    ctl=run(rig)
    choose=ctl.planner.choose
    ctl.planner.choose=lambda f,fc:sorted(choose(f,fc),key=lambda c:c.move!=move)
    ctl.run(2)
    assert len(rig.drags)==2 and rig.drags[0][2]==move
    assert rig.drags[1][1]==rig.end and rig.drags[1][0]-rig.drags[0][0]>=7
    assert not rig.clicks and not ctl.store.db.execute('select complete from runs').fetchone()[0]

@pytest.mark.parametrize('items,slot',[((3,0,0),0),((0,2,1),1)])
def test_rescue_resume(items,slot,run):
    rig=Rig(replace(stuck,items=items,score=57999))
    run(rig).run(1)
    assert len(rig.clicks)==len(rig.drags)==1
    assert rig.clicks[0].slot==slot
    assert rig.drags[0][1].blocks==rig.clicks[0].expected

@pytest.mark.parametrize('enabled,score,items',[(False,100,(3,1,1)),(True,None,(3,2,1)),
    (True,58000,(3,2,1)),(True,58001,(3,2,1)),(True,42,(None,0,1)),(True,42,(0,0,1))])
def test_no_spend(enabled,score,items,run):
    rig=Rig(replace(stuck,score=score,items=items))
    with pytest.raises(StopRun):
        run(rig,enabled).run(1)
    assert not rig.clicks and not rig.drags

def test_unconfirmed(run):
    rig=Rig(stuck)
    rig.use_shell=lambda f,plan:rig.clicks.append(plan)
    with pytest.raises(StopRun):
        run(rig).run(1)
    assert len(rig.clicks)==1 and not rig.drags

def test_normal_priority():
    assert plan_rescue(unpack(records[0][1])) is None

def test_mismatch_continues_and_learns(run):
    from laguna.feedback import Feedback
    from laguna.solver import Planner
    first=unpack(records[0][1])
    rig=Rig(first)
    rig.geometry=False
    # A taller board than the narrow cascade recovery allows.
    rig.end=replace(unpack(records[0][2]),blocks=(Block(6,0,2),Block(7,0,2),
                    Block(8,0,2),Block(9,0,2),Block(9,5,1)))
    ctl=run(rig)
    ctl.run(2)
    assert len(rig.drags)==2 and rig.drags[1][1]==rig.end
    assert rig.drags[1][0]-rig.drags[0][0]>=8
    db=ctl.store.db
    assert db.execute("select count(*) from events where kind='Поле восстановлено'").fetchone()==(1,)
    assert db.execute("select count(*) from observations").fetchone()==(1,)
    choices=[c for c in Planner().choose(first) if not c.dead]
    old={c.move:c.value for c in choices}
    new={c.move:c.value for c in Feedback(db,'unknown').rank(first,choices)}
    assert old.keys()==new.keys()
    assert [m for m in old if old[m]!=new[m]]==[rig.drags[0][2]]
    assert not Feedback(db,'different').stats

def test_wave_without_points():
    from laguna.runner import recovery_evidence
    before=replace(stuck,blocks=(Block(9,0,2),),preview=((2,1),))
    after=replace(before,blocks=(Block(9,1,2),Block(9,6,1)),preview=((4,1),))
    assert recovery_evidence(before,after,0)=='wave'
    for bad in (replace(after,score=after.score+1),replace(after,preview=before.preview),
                replace(after,blocks=before.blocks),replace(after,rect=()),replace(after,warnings=('x',))):
        assert not recovery_evidence(before,bad,0)

@pytest.mark.parametrize('missing', ['total','score','both'])
def test_partial_ocr(run,missing):
    first=unpack(('843green 902pink 941pink 951orange 962purple',((0,1),(5,2),(7,1)),100))
    end=unpack(('701green 801orange 812purple 841pink 861pink 871orange 902purple 931green 942green 962pink',((0,2),(2,2)),193))
    rig=Rig(first)
    rig.geometry=True
    rig.end=replace(end,**{missing:None}) if missing!='both' else replace(end,score=None,total=None)
    ctl=run(rig)
    ctl.run(2)
    assert rig.drags[0][2]==Move(first.blocks[0],2)
    assert rig.drags[1][1]==rig.end
    assert rig.drags[1][0]-rig.drags[0][0]>=9
    row=ctl.store.db.execute("select actual from events where kind='Поле восстановлено'").fetchone()
    assert json.loads(row[0])['recovered']==('cascade_geometry' if missing=='both' else 'single_counter')
