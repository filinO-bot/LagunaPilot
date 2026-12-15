# SPDX-License-Identifier: GPL-3.0-only
from laguna.demo import example
from dataclasses import replace
from pathlib import Path
import json
import pytest
from laguna.policy import ResourcePolicy
from laguna.runner import Controller,StopRun
from laguna.store import ObservationStore
from laguna.solver import Planner,TransitionModel
from laguna.vision import parse,read
from laguna.replay import replay
from laguna.model import Block,Move,board,apply
from laguna.windows import MouseAdapter
from unittest.mock import Mock,patch

F=parse(example())

def test_synthetic_series(tmp_path):
    # Synthetic frames validate orchestration only. No physical input.
    db=ObservationStore(tmp_path/'mem.sqlite')
    class Offline:
        current=F
        count=0
        def grab(self):
            return self.current
        def wait(self,s):
            pass
        def drag(self,state,move):
            self.count+=1
            assert state==self.current
            next_board=apply(state.blocks,move,state.preview).board
            self.current=replace(state,blocks=next_board)
    offline=Offline()
    c=Controller(offline,offline,db,lambda *args:None,decoder=lambda f:f)
    c.run(3)
    assert offline.count==3
    assert db.db.execute("select max(move_index),max(wave_index) from events").fetchone()==(3,3)
    db.export(tmp_path/'record.json')
    res=next(iter(replay(tmp_path/'record.json').values()))
    assert len(res['observed'])==3
    db.close()

def test_static_timeout(tmp_path):
    db=ObservationStore(tmp_path/'db')
    source=Mock()
    source.grab.return_value=F
    adapter=Mock()
    with patch('laguna.runner.time.monotonic',side_effect=range(100)):
        with pytest.raises(StopRun):
            Controller(source,adapter,db,lambda *a:None,decoder=lambda f:f).run(5)
    adapter.drag.assert_called_once()
    db.close()

def test_no_rise():
    f=replace(F,blocks=(Block(9,0,1,'pink'),))
    m=Move(f.blocks[0],2)
    assert TransitionModel().verify(f,m,replace(f,blocks=(Block(9,2,1,'pink'),)))==[('no_rise',0)]

@pytest.mark.parametrize('available',[0,False,True,-1,1.0,None,'3',3])
def test_policy(available):
    p=ResourcePolicy()
    args=dict(mode='round_rewards',round_rewards_complete=False,ordinary_safe=False,
              saves_remaining_rewards=True,available=available,verified=True,confirmed=True,expanded=True,revision=0)
    assert p.recommend(**args)==(available==3)
    assert not p.recommend(**dict(args,verified=False))
    assert not p.recommend(**dict(args,confirmed=False))
    p.observe('round_rewards',False)
    assert not p.recommend(**args)
    p.observe('total',False)
    p.observe('round_rewards',False)
    assert not p.recommend(**dict(args,revision=3))

def test_import_legacy_watch(tmp_path):
    from dataclasses import asdict
    entry=json.dumps(dict(blocks=[asdict(b) for b in F.blocks],preview=F.preview,time_ns=10))
    path=tmp_path/'events.jsonl'
    path.write_text(entry+'\n'+entry)
    db=ObservationStore(tmp_path/'db')
    session=db.import_watch(path)
    assert not db.seq(session)
    assert db.db.execute('select count(*) from events where wave_index is null').fetchone()==(2,)
    db.close()

def test_cancel_during_drag():
    from laguna import windows
    u=Mock()
    u.GetAsyncKeyState.return_value=0
    u.GetAncestor.return_value=77
    u.GetSystemMetrics.side_effect=[0,0,2560,1440]
    source=Mock(u=u)
    source.window.return_value=77,42,(0,0,*F.size)
    move=Planner().choose(F)[0].move
    def cursor(point):
        point._obj.x,point._obj.y=F.center(move.block.x,move.block.y)
        return True
    u.GetCursorPos.side_effect=cursor
    source.wait.side_effect=[None,StopRun('stop')]
    with patch.object(windows,'send_mouse') as send:
        with pytest.raises(StopRun):
            MouseAdapter(source).drag(F,move)
        assert [call.args[1] for call in send.call_args_list][-2:]==[2,4]

