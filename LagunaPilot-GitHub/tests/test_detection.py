# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests. No desktop capture or real mouse input."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from laguna.demo import example
from laguna.vision import parse
from laguna.reward import ZONES,references,reward_button
from laguna.runner import Controller,StopRun


def dialog():
    # Use the detector's small reference arrays on a blank canvas.
    im=np.zeros((720,1280,3),np.uint8)
    cv2.rectangle(im,(520,570),(759,623),(140,190,35),-1)
    for (x,y,r,b),patch in zip(ZONES,references()):
        im[y//2:b//2,x//2:r//2]=patch[:,:,None]
    return cv2.resize(im,(2560,1440),interpolation=cv2.INTER_NEAREST)


def test_confirmation_needs_full_panel():
    anchor=parse(example())
    panel=dialog()
    hit=reward_button(panel,anchor)
    assert hit and abs(hit.center[0]-1280)<3 and abs(hit.center[1]-1195)<4
    for x,y,r,b in ZONES:
        partial=panel.copy()
        partial[y:b,x:r]=0
        assert reward_button(partial,anchor) is None
    assert reward_button(example(),anchor) is None


@pytest.mark.parametrize("dismiss_after",[1,2,3])
def test_reward_at_startup(monkeypatch,dismiss_after):
    panel=dialog()
    field=example()
    hidden=parse(panel)
    visible=parse(field)
    class Offline:
        t=0.
        attempts=0
        def grab(self):
            return panel if self.attempts<dismiss_after else field
        def wait(self,delay):
            self.t+=delay
        def dismiss_reward(self,frame,button):
            self.attempts+=1
            return True
    sim=Offline()
    monkeypatch.setattr("laguna.runner.time.monotonic",lambda:sim.t)
    ctl=Controller(sim,sim,None,None,decoder=lambda im:hidden if im is panel else visible)
    if dismiss_after>2:
        with pytest.raises(StopRun):
            ctl.stable()
    else:
        assert ctl.stable()[1]==visible
        assert ctl.receipts==1
    assert sim.attempts==min(2,dismiss_after)


def test_pointer_mask():
    img=example()
    original=parse(img)
    for block in original.blocks:
        x,y=original.center(block.x,block.y)
        covered=img.copy()
        covered[y:y+22,x:x+14]=0
        result=parse(covered,cursor=(x,y))
        assert result.valid and result.key==original.key


def test_english_reward_templates():
    from laguna.reward import references_en
    assert [p.shape for p in references_en()]==[p.shape for p in references()]

@pytest.mark.parametrize("name,expected",[("before",58041),("after",58247)])
def test_total_score_english_client(name,expected):
    """Total Score label is shorter in the English client: the first digit used to be cut off."""
    from laguna import digits
    strip=cv2.imread(str(__import__("pathlib").Path(__file__).parent/"data"/f"total_en_{name}.png"))
    canvas=np.zeros((1200,1920,3),np.uint8)
    canvas[855:890,40:260]=strip
    assert digits.number(canvas,(576,106,767,942),1)==expected
