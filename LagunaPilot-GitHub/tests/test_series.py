# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import replace
from unittest.mock import Mock
import pytest
from laguna.demo import example
from laguna.runner import Controller,StopRun
from laguna.gui import Main,Q
from laguna.store import ObservationStore
from laguna.model import Block,Move
from laguna.vision import parse

after=parse(example())

class Offline:
    def __init__(self,initial):
        self.now=0.
        self.sent=[]
        self.initial=initial
        self.wake=None
    def grab(self):
        if self.sent:
            return self.wake(self.now-self.sent[-1][1])
        return self.initial
    def drag(self,f,m):
        self.sent.append((m,self.now))
    def wait(self,seconds):
        self.now+=seconds

@pytest.mark.parametrize('limit,count',[(50,50),(None,1002)])
def test_series(limit,count,tmp_path,monkeypatch):
    # Alternate two known geometries in a no-rise test fixture, then simulate F8.
    db=ObservationStore(tmp_path/'db')
    rig=Offline(replace(after,blocks=(Block(9,0,1,'shell'),)))
    monkeypatch.setattr('laguna.runner.time.monotonic',lambda:rig.now)
    rig.wake=lambda t:replace(rig.initial,blocks=(Block(9,rig.sent[-1][0].x,1,'shell'),))
    ctl=Controller(rig,rig,db,lambda *a:None,decoder=lambda f:f)
    def choose(f,fc):
        if limit is None and len(rig.sent)>=count:
            raise StopRun('F8')
        return [Mock(move=Move(f.blocks[0],1-f.blocks[0].x),dead=False)]
    ctl.planner.choose=choose
    if limit is None:
        with pytest.raises(StopRun,match='F8'):
            ctl.run(None)
    else:
        ctl.run(limit)
    assert len(rig.sent)==count
    db.close()

def test_unlimited_checkbox(tmp_path,monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    app=Q.QApplication.instance() or Q.QApplication([])
    ui=Main(tmp_path)
    ui.limit.setValue(50)
    assert not ui.unlimited.isChecked() and not ui.go.isEnabled()
    ui.unlimited.setChecked(True)
    assert not ui.limit.isEnabled() and not ui.go.isEnabled()
    ui.unlimited.setChecked(False)
    assert ui.limit.isEnabled() and ui.limit.value()==50
    ui.close()

