# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import replace
from laguna.model import Block,board,apply
from laguna.solver import Planner
from laguna.vision import Frame
from laguna.experience import Experience,shape
from laguna.store import ObservationStore

def test_stack_has_two_move_clear():
    blocks=board(Block(*b) for b in [(6,3,4),(7,3,4),(8,2,3),(8,5,2),(9,3,1),(9,5,3)])
    f=Frame(blocks,((0,2),(2,2),(4,2)),(),())
    first=Planner().choose(f)[0]
    assert first.move.block.w==4 and first.move.x in (0,4)
    f=replace(f,blocks=first.after,preview=((0,4),(4,2)))
    second=Planner().choose(f)[0]
    assert not second.dead and second.cleared and min(b.y for b in second.after)>=6

def test_learning_scope(tmp_path):
    store=ObservationStore(tmp_path/'db')
    f=Frame((Block(8,2,4),Block(9,2,4)),((0,2),),(),())
    for reason in ('Остановлено пользователем','Не найден безопасный сдвиг в пределах поиска'):
        s=store.start('auto')
        store.event(s,f,'Сдвиг',1)
        store.finish(s,reason)
    x=Experience(store.db,'unknown')
    assert x.traps[shape(f.blocks)]==12
    assert not Experience(store.db,'other').traps
    a,b=((0,2),),((1,3),)
    for _ in range(5):
        x.forecast(a)
        x.forecast(b)
    assert x.forecast(a)[0]==b
    store.close()

def test_opening_only():
    from laguna.runner import guard,StopRun
    import pytest
    f=Frame(board([Block(8,x,1) for x in range(4)]+[Block(9,3,2)]),((0,2),),(),(),score=0,total=10)
    with pytest.raises(StopRun):
        guard(f)
    guard(f,True)
    with pytest.raises(StopRun):
        guard(replace(f,score=1),True)
