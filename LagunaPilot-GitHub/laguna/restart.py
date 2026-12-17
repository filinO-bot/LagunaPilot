# SPDX-License-Identifier: GPL-3.0-only
"""Recognise only the Russian three-button game-over panel."""
from dataclasses import dataclass
import cv2
import numpy as np
from .errors import StopRun

@dataclass(frozen=True)
class Retry:
    size: tuple
    center: tuple

class Defeat(StopRun):
    def __init__(self,screen):
        super().__init__('Game over · round ended')
        self.screen=screen

def retry_button(im):
    if not isinstance(im,np.ndarray) or im.ndim!=3:
        return None
    h,w=im.shape[:2]
    k=min(w/2560,h/1440)
    if k<.45:
        return None
    def x(a): return round(w/2+(a-1280)*k)
    def y(a): return round(h/2+(a-720)*k)
    def crop(a,b,c,d):
        return im[y(b):y(d),x(a):x(c)]
    def white(*box):
        return cv2.inRange(crop(*box),(190,205,212),(255,255,255))
    def label(a,b,c,d):
        m=white(a,b,c,d)
        return (.10<m.mean()/255<.68 and
                all(np.mean(p)>10 for p in np.array_split(m,4,axis=1)))
    for center,lo,hi in [(980,(30,35,155),(162,158,255)),
                         (1288,(70,123,0),(220,255,148)),
                         (1596,(0,90,174),(128,209,255))]:
        patch=crop(center-115,805,center+115,887)
        if np.mean(cv2.inRange(patch,lo,hi))<150:
            return None
    if not (label(1040,369,1520,432) and label(1234,554,1326,592)
            and label(916,829,1048,870) and label(1150,831,1426,866)
            and label(1460,831,1734,866)):
        return None
    if any(np.mean(np.max(crop(805,b,1755,b+14).min(axis=2),axis=0)>145)<.64 for b in (451,974)):
        return None
    if crop(808,525,1080,753).mean()>85:
        return None
    digits=cv2.connectedComponentsWithStats(white(850,593,1710,739))[2][1:]
    boxes=[(a,p) for a,b,p,q,n in digits if 80*k<q<117*k and 30*k<p<97*k and n>.18*p*q]
    if not 1<=len(boxes)<=10 or abs(min(a for a,p in boxes)+max(a+p for a,p in boxes)-860*k)>40*k:
        return None
    return Retry((w,h),(x(1288),y(818)))

@dataclass(frozen=True)
class Play(Retry):
    balance: int

def play_button(im):
    from .digits import templates
    if not isinstance(im,np.ndarray) or im.ndim!=3:
        return None
    h,w=im.shape[:2]
    k=min(w/2560,h/1440)
    if k<.45:
        return None
    def crop(a,b,c,d):
        x=lambda v:round(w/2+(v-1280)*k)
        y=lambda v:round(h/2+(v-720)*k)
        return im[y(b):y(d),x(a):x(c)]
    def has(box,low,high,minimum):
        return cv2.inRange(crop(*box),low,high).mean()>255*minimum
    if not (has((1200,600,1340,704),(145,100,0),(255,255,115),.21)
            and has((1177,873,1216,911),(135,135,135),(255,255,255),.42)
            and has((1349,875,1385,909),(60,130,0),(205,240,137),.32)
            and has((1205,792,1355,837),(175,190,200),(255,255,255),.12)):
        return None
    patch=crop(1230,874,1330,912)
    if patch.mean()>95 or np.mean(cv2.inRange(patch,(0,0,150),(130,130,255))>0)>.01:
        return None
    m=cv2.inRange(patch,(135,146,153) if k<.65 else (173,190,195),(255,255,255))
    boxes=sorted(tuple(map(int,row)) for row in cv2.connectedComponentsWithStats(m)[2][1:]
                 if row[4]>=15*k*k)
    if len(boxes) not in (3,4):
        return None
    chars=''
    for index,(i,j,p,q,n) in enumerate(boxes):
        glyph=m[j:j+q,i:i+p]
        if index==len(boxes)-2:
            if not (21*k<=q<=30*k and .18*q<p<.55*q and
                    np.corrcoef(*np.nonzero(glyph))[0,1]<-.65):
                return None
            continue
        if not (15*k<=q<=23*k and .29*q<p<.95*q):
            return None
        g=cv2.resize(glyph,(18,26),interpolation=cv2.INTER_AREA)>124
        errors={}
        for z,d,v in templates():
            if z in (0,1):
                errors[d]=min(errors.get(d,1.),np.mean(g!=v))
        (best,d),(other,_)=sorted((v,d) for d,v in errors.items())[:2]
        if best>.18 or other-best<.04:
            return None
        chars+=d
    if chars[-1]=='1' and chars[0]!='0':
        return Play((w,h),(w//2,h//2),int(chars[:-1]))
