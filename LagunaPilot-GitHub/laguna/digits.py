# SPDX-License-Identifier: GPL-3.0-only
"""Small conservative template reader. Missing glyphs yield None, never authorize actions."""
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
import cv2

def glyphs(im,rect,zone,shift=0):
    x,y,w,h=rect
    dx,dy,rw,rh,lo,hi=[
        (-.69,.675,.56,.105,.054,.092),
        (-.51,.795,.28,.032,.014,.021),
        (1.145,.7,.035,.035,.010,.019),
        (1.145,.821,.035,.035,.010,.019),
        (1.145,.943,.035,.035,.010,.019)][zone]
    a,b=round(x+w*(dx+shift)),round(y+h*dy)
    if min(a,b)<0 or a+rw*w>im.shape[1] or b+rh*h>im.shape[0]:
        return []
    patch=im[b:b+round(h*rh),a:a+round(w*rw)]
    mask=cv2.inRange(patch,(72,200,212) if not zone else (182,183,198),(255,255,255))
    boxes=sorted((int(i),int(j),int(p),int(q)) for i,j,p,q,size in cv2.connectedComponentsWithStats(mask)[2][1:]
                 if size>.19*p*q and lo*h<=q<=hi*h and .27*q<=p<=.99*q)
    if not boxes or boxes[0][0]>(.02 if zone<2 else .018)*w:
        return []
    if any(i+p>=mask.shape[1] or i+p<ii-q*.55 for (i,j,p,q),(ii,*_) in zip(boxes,boxes[1:])):
        return []
    return [cv2.resize(mask[j:j+q,i:i+p],(18,26),interpolation=cv2.INTER_AREA)>124 for i,j,p,q in boxes]

@lru_cache
def templates():
    data=json.loads(Path(__file__).with_name('digits.json').read_text(encoding='utf-8'))
    return [(z,d,np.unpackbits(np.frombuffer(bytes.fromhex(code),np.uint8))[:468].reshape(26,18))
            for z,d,code in data]

def number(im,rect,zone):
    # The label before the total is shorter or longer depending on the client language, so the
    # first digit may sit left of the nominal start. A cut-off number would still look valid
    # (a leading digit lost): read from a second start too and keep the longest reading.
    readings=[v for v in (read(im,rect,zone,s) for s in ((0,-.019) if zone==1 else (0,))) if v is not None]
    return max(readings,key=lambda v:len(str(v)),default=None)

def read(im,rect,zone,shift):
    chars=[]
    for g in glyphs(im,rect,zone,shift):
        best={}
        for z,d,m in templates():
            if z==min(zone,2) or (zone>=2 and z==1 and d not in ("0","3")):
                best[d]=min(best.get(d,1),np.mean(m!=g))
        if len(best)<2:
            return
        (score,d),(other,_)=sorted((s,d) for d,s in best.items())[:2]
        # The total is cross-checked against the round score, so its tolerance can be a bit wider.
        if score>(.2 if zone==1 else .14) or other-score<.038:
            return
        chars.append(d)
    return int(''.join(chars)) if chars else None

def values(im,rect):
    return number(im,rect,0),number(im,rect,1),tuple(number(im,rect,i) for i in range(2,5))

