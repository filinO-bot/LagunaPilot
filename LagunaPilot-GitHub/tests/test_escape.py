# SPDX-License-Identifier: GPL-3.0-only
from laguna.vision import Frame
from laguna.model import Block,board,moves
from laguna.solver import Planner
from laguna.rescue import plan_rescue

def decode(rows):
    return board(Block(y,x,int(w)) for y,row in enumerate(rows,10-len(rows))
                 for x,w in enumerate(row) if w.isdigit())

WAVES=[((0, 2), (2, 1), (3, 1), (4, 1), (7, 1)), ((1, 3), (4, 4)), ((1, 3), (4, 4)), ((0, 3), (4, 4)), ((0, 4), (4, 3))]
START=['12-..2-.', '3--.3--.', '4---3--.', '2-1.3--.', '111.3--.', '3--111..', '2-.113--', '11.11111']
END=['12-.....', '3--..2-.', '4---3--.', '2-1.3--.', '111.3--.', '3--.3--.', '2-1.11.1', '.3--4---', '3--.4---']

def test_escape_before_ceiling():
    blocks=decode(START)
    clears=[]
    for wave in WAVES:
        choice=Planner().choose(Frame(blocks,wave,(),()))[0]
        assert not choice.dead
        blocks=choice.after
        clears.append(choice.cleared)
    assert clears[:2]==[1,3]
    assert min(b.y for b in blocks)>=4

def test_trapped_position():
    f=Frame(decode(END),WAVES[-1],(),(2560,1440),(768,61,1024,1258),19726,136030,(3,0,0))
    assert len(list(moves(f.blocks)))==27
    assert all(c.dead for c in Planner().choose(f))
    plan=plan_rescue(f)
    assert plan.slot==0 and plan.target==Block(7,0,2) and plan.cleared>=1
