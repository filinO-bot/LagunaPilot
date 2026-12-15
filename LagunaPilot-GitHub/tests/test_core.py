# SPDX-License-Identifier: GPL-3.0-only
from laguna.demo import example
from pathlib import Path
import pytest
from laguna.model import Block,board,moves,Move,apply,cascade
from laguna.vision import parse,read
from laguna.memory import cycle,Memory
from laguna.solver import features,rank
from laguna.policy import consumable_allowed

def test_no_jump():
    a=Block(9,0,1);b=Block(9,2,1);bs=board([a,b]);assert Move(a,1) in list(moves(bs));assert Move(a,3) not in list(moves(bs))
def test_clear():
    bs=board([Block(9,0,4),Block(9,4,4),Block(8,3,1)]);r=cascade(bs);assert r.cleared==1;assert r.board==(Block(9,3,1),)
def test_rise_overflow():
    a=Block(0,0,1);bs=board([a]+[Block(i,1,1) for i in range(1,10)]);assert apply(bs,Move(a,1),((0,1),)).dead
@pytest.mark.parametrize('seq,expected', [([1,2,3]*3,3),([1,2,3]*2,None),([1,2,1,2,3],None)])
def test_period(seq,expected):assert cycle(seq)==expected
def test_memory(tmp_path):
    f=parse(example());m=Memory(tmp_path/'a.sqlite');m.record('x',0,f);m.register_prediction('x',1,f.preview);m.record('x',1,f);assert m.forecast('x')['accuracy']==1;assert not m.forecast('x')['trusted'];m.close()
def test_stock():
    assert features(board([Block(9,0,1)]))['stock']>features(board([Block(9,0,4)]))['stock']
    assert features(board([Block(9,0,1),Block(9,1,1),Block(9,2,1),Block(9,3,1),Block(9,4,1),Block(9,5,1)]))['stock']<=3
@pytest.mark.parametrize('complete,mode,safe,benefit,expected',[(True,'round_rewards',False,True,False),(None,'round_rewards',False,True,False),(False,'total',False,True,False),(False,'round_rewards',True,True,False),(False,'round_rewards',False,False,False),(False,'round_rewards',False,True,True)])
def test_policy(complete,mode,safe,benefit,expected):assert consumable_allowed(round_rewards_complete=complete,mode=mode,ordinary_safe=safe,saves_remaining_rewards=benefit,available=3)==expected
