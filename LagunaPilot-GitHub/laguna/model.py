# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import dataclass, replace
from typing import Iterable
W,H=8,10
@dataclass(frozen=True,order=True)
class Block:
    y:int; x:int; w:int; color:str='?'
    def __post_init__(self):
        if not (0<=self.y<H and 1<=self.w<=4 and 0<=self.x<=W-self.w): raise ValueError(f'Invalid block: {self}')
@dataclass(frozen=True)
class Move:
    block:Block; x:int
@dataclass(frozen=True)
class Result:
    board:tuple[Block,...]; cleared:int=0; dead:bool=False

def board(bs:Iterable[Block])->tuple[Block,...]:
    bs=tuple(sorted(bs)); occ=set()
    for b in bs:
        cells={(b.y,x) for x in range(b.x,b.x+b.w)}
        if occ&cells: raise ValueError('Overlapping blocks')
        occ|=cells
    return bs

def mask(bs):
    out=[0]*H
    for b in bs: out[b.y]|=((1<<b.w)-1)<<b.x
    return out

def moves(bs):
    rows=mask(bs)
    for b in bs:
        occupied=rows[b.y]^(((1<<b.w)-1)<<b.x)
        for step in (-1,1):
            x=b.x+step
            while 0<=x<=W-b.w and not occupied&(((1<<b.w)-1)<<x):
                yield Move(b,x); x+=step

def settle(bs):
    # Hypothesis: rigid blocks fall vertically until supported by at least one cell.
    bs=list(bs)
    while True:
        changed=False
        for b in sorted(bs,reverse=True):
            if b.y==H-1: continue
            if not any(o.y==b.y+1 and o.x<b.x+b.w and b.x<o.x+o.w for o in bs):
                bs.remove(b);bs.append(replace(b,y=b.y+1));changed=True
        if not changed: return board(bs)

def cascade(bs):
    n=0;bs=settle(bs)
    while True:
        full={i for i,m in enumerate(mask(bs)) if m==255}
        if not full:return Result(bs,n)
        n+=len(full);bs=settle(b for b in bs if b.y not in full)

def apply(bs,m,preview=None,order='clear_then_rise',*,legal=False):
    """Experimental transition; order must be calibrated against real recordings.
    preview=None means no future wave supplied, NOT a known empty wave.
    """
    if not legal and m not in set(moves(bs)): raise ValueError('Illegal move')
    moved=board(replace(b,x=m.x) if b==m.block else b for b in bs)
    if order not in ('clear_then_rise','rise_then_clear'):raise ValueError(order)
    first=cascade(moved) if order=='clear_then_rise' else Result(moved)
    if preview is None:
        last=cascade(first.board);return Result(last.board,first.cleared+last.cleared,any(b.y==0 for b in last.board))
    if any(b.y==0 for b in first.board):return Result(first.board,first.cleared,True)
    raised=board([replace(b,y=b.y-1) for b in first.board]+[Block(H-1,x,w) for x,w in preview])
    last=cascade(raised)
    return Result(last.board,first.cleared+last.cleared,any(b.y==0 for b in last.board))
