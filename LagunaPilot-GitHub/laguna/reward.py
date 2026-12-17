# SPDX-License-Identifier: GPL-3.0-only
"""Detect the shell-reward panel (Russian or English client) in the coordinate system of a known board."""
from dataclasses import dataclass
import json
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np

@dataclass(frozen=True)
class RewardButton:
    center: tuple
    size: tuple
    rect: tuple

# Templates refer to the reference layout at 2560 x 1440. The reward artwork varies.
# Normalize to 1/2 resolution. Require title, OK lettering, all panel edges and green fill.
ZONES=((1080,196,1480,292),(1240,1164,1320,1228),
       (448,308,680,544),(1880,308,2112,544),
       (448,834,680,1064),(1880,834,2112,1064))
def window(im,box):
    x,y,r,b=box
    return im[y//2:b//2,x//2:r//2]

@lru_cache(maxsize=1)
def references():
    rows=json.loads(Path(__file__).with_name('reward_templates.json').read_text('utf-8'))
    patches=tuple(np.array([list(bytes.fromhex(row)) for row in patch],np.uint8) for patch in rows)
    if len(patches)!=len(ZONES) or any(
            p.shape!=((b-y)//2,(r-x)//2) for p,(x,y,r,b) in zip(patches,ZONES)):
        raise ValueError("Invalid reward templates")
    return patches

@lru_cache(maxsize=1)
def references_en():
    """English client: only the title and the OK lettering differ; the panel edges are shared."""
    rows=json.loads(Path(__file__).with_name('reward_templates_en.json').read_text('utf-8'))
    patches=tuple(np.array([list(bytes.fromhex(row)) for row in patch],np.uint8) for patch in rows)
    base=references()
    if len(patches)!=2 or any(p.shape!=q.shape for p,q in zip(patches,base)):
        raise ValueError("Invalid English reward templates")
    return patches+base[2:]

def reward_button(im,anchor,trace=None):
    """Locate the OK button. `trace` (a list) receives the reason of each rejection, for debugging."""
    for name,templates in (('ru',references),('en',references_en)):
        why=[]
        found=_button(im,anchor,templates(),why)
        if found:
            return found
        if trace is not None:
            trace.extend(f'[{name}] {w}' for w in why)
    return None

def _button(im,anchor,templates,trace):
    def no(why):
        trace.append(why)
    if not isinstance(im,np.ndarray) or not anchor.valid or not anchor.rect:
        return no('anchor invalid or without rect')
    h,w=im.shape[:2]
    if (w,h)!=anchor.size:
        return no(f'image size {(w,h)} != anchor size {anchor.size}')
    l,t,bw,bh=anchor.rect
    sx,sy=bw/1022,bh/1255
    cx,cy=l+bw/2,t+bh*.5243
    # Extract just the panel and its header/button. Avoid stale screen coordinates.
    def point(x,y):
        return round(cx+(x-1280)*sx),round(cy+(y-720)*sy)
    left,top=point(400,160)
    right,bottom=point(2160,1280)
    if left<0 or top<0 or right>w or bottom>h:
        return no(f'panel area {(left,top,right,bottom)} outside image {(w,h)}')
    panel=cv2.resize(im[top:bottom,left:right],(880,560),interpolation=cv2.INTER_LINEAR)
    def roi(box):
        x,y,r,b=box
        return window(panel,(x-400,y-160,r-400,b-160))
    hsv=cv2.cvtColor(roi((1056,1154,1504,1234)),cv2.COLOR_BGR2HSV)
    green=np.mean(cv2.inRange(hsv,(64,70,115),(92,255,255))>0)
    if green<.78:
        return no(f'green fill of the OK button {green:.2f} < 0.78')
    # Small independent tolerances accommodate integer scaling and the cursor.
    gray=cv2.cvtColor(panel,cv2.COLOR_BGR2GRAY)
    offsets=[]
    for j,((x,y,r,b),template) in enumerate(zip(ZONES,templates)):
        sample=window(gray,(x-420,y-180,r-380,b-140))
        _,score,_,pos=cv2.minMaxLoc(cv2.matchTemplate(sample,template,cv2.TM_CCOEFF_NORMED))
        need=.83 if j==0 else .74 if j==1 else .68
        if score<need:
            return no(f'template {j} ({"title" if j==0 else "OK lettering" if j==1 else "edge"}) score {score:.2f} < {need}')
        offsets.append((pos[0]-10,pos[1]-10))
    if any(abs(dx)>7 or abs(dy)>7 for dx,dy in offsets):
        return no(f'template offsets too large {offsets}')
    # One centered button, no nearby additional green confirmation controls.
    strip=cv2.cvtColor(roi((480,1120,2080,1270)),cv2.COLOR_BGR2HSV)
    mask=cv2.inRange(strip,(64,70,115),(92,255,255))
    controls=[(x,y,a,b) for x,y,a,b,n in cv2.connectedComponentsWithStats(mask)[2][1:] if n>1300]
    if len(controls)!=1:
        return no(f'{len(controls)} green controls found, expected 1')
    x,y,a,b=controls[0]
    if not (214<=a<=268 and 40<=b<=65 and abs(x+a/2-400)<9 and abs(y+b/2-37)<9):
        return no(f'button geometry off: w={a} h={b} cx={x+a/2:.0f} cy={y+b/2:.0f}')
    return RewardButton(point(480+2*x+a,1120+2*y+b),(w,h),anchor.rect)

def reward_expected(frame,predictions):
    shells=sum(b.color=='shell' for b in frame.blocks)
    return bool(shells and any(r.cleared and sum(b.color=='shell' for b in r.board)<shells
                             for r in predictions.values()))

