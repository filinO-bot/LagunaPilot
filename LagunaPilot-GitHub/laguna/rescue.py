# SPDX-License-Identifier: GPL-3.0-only
"""Optional shell use in an otherwise lost position."""
from dataclasses import dataclass, replace
from .model import cascade, moves, apply, mask, settle
from .solver import evaluate

SHELL_LIMIT=58000

def safe_values(blocks,preview):
    for m in moves(blocks):
        result=apply(blocks,m,preview,legal=True)
        if not result.dead and not apply(blocks,m,preview,'rise_then_clear',legal=True).dead:
            yield evaluate(result.board)+4*result.cleared

@dataclass(frozen=True)
class Rescue:
    slot:int
    target:object
    expected:tuple
    cleared:int

    @property
    def name(self):
        return ('Золотая ракушка','Бирюзовая ракушка')[self.slot]

    def confirmed(self,before,after):
        if (not after.valid or after.size!=before.size or after.rect!=before.rect
                or after.items[self.slot]!=before.items[self.slot]-1
                or after.blocks==before.blocks or after.score is None
                or after.score<before.score):
            return False
        if after.blocks==self.expected and after.preview==before.preview:
            return True
        return (self.cleared>0 and after.score>before.score and before.total is not None
                and after.total is not None and after.total-before.total==after.score-before.score)

def split(blocks,target):
    for b in blocks:
        if target is not None and b==target:
            size=1
        elif target is None and b.w>=3:
            size=1 if b.w==3 else 2
        else:
            size=b.w
        for x in range(b.x,b.x+b.w,size):
            yield replace(b,x=x,w=size)

def plan_rescue(f):
    if (not f.valid or not f.rect or not f.preview or not f.blocks or type(f.score)!=int
            or not 0<=f.score<SHELL_LIMIT or any(b.y==0 for b in f.blocks)
            or 255 in mask(f.blocks) or settle(f.blocks)!=f.blocks
            or next(safe_values(f.blocks,f.preview),None) is not None):
        return None
    for slot in (0,1):
        if type(f.items[slot])!=int or f.items[slot]<=0:
            continue
        targets=[b for b in f.blocks if b.w>1] if slot==0 else [None]
        best=None
        for target in targets:
            result=cascade(split(f.blocks,target))
            if result.board==f.blocks:
                continue
            value=max(safe_values(result.board,f.preview),default=None)
            if value is None:
                continue
            value+=4*result.cleared
            if best is None or value>best[0]:
                best=value,Rescue(slot,target,result.board,result.cleared)
        if best:
            return best[1]
