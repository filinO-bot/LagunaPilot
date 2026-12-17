# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import replace
from laguna.demo import example
from unittest.mock import Mock
import pytest
from laguna.restart import Defeat,Retry,play_button,retry_button
from laguna.runner import Controller,StopRun
from laguna.vision import parse,read
from laguna.store import ObservationStore

IM=example()
F=parse(IM)
END=Retry(F.size,(1288,818))

def test_board_is_neither_button():
    assert not play_button(IM) and not retry_button(IM)

@pytest.mark.parametrize('budget,limit,starts',[(0,2,0),(1,1,0),(1,2,1),(2,3,2)])
def test_only_confirmed_defeats_restart(tmp_path,budget,limit,starts):
    db=ObservationStore(tmp_path/'db')
    act=Mock()
    bot=Controller(Mock(),act,db,Mock(),restarts=budget,decoder=lambda _:F)
    candidate=replace(bot.planner.choose(F)[0],dead=True)
    bot.planner.choose=Mock(return_value=[candidate])
    bot.wait_info={}
    bot.stable=Mock(side_effect=[(IM,F),Defeat(END)]*4)
    with pytest.raises(StopRun):
        bot.run(limit)
    assert act.restart.call_count==starts
    assert act.drag.call_count==min(limit,budget)
    act.use_shell.assert_not_called()
    db.close()

def test_no_double_start_or_shell(monkeypatch):
    act=Mock()
    bot=Controller(Mock(),act,Mock(),Mock(),restarts=2,shells=True,decoder=lambda _:F)
    assert not bot.shells
    monkeypatch.setattr('laguna.runner.retry_button',lambda _:END)
    with pytest.raises(Defeat):
        bot.stable()
    bot.played=1
    bot.cascade_limit=0
    with pytest.raises(StopRun) as exc:
        bot.stable()
    assert not isinstance(exc.value,Defeat)
    act.restart.assert_not_called()
    assert not Controller(Mock(),None,Mock(),Mock(),restarts=1).restarts

