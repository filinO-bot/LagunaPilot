# SPDX-License-Identifier: GPL-3.0-only
"""Board-local calibration. Coordinates are physical client pixels, always x,y,w,h."""
from dataclasses import dataclass
import cv2
import numpy as np
from .digits import values
from .model import Block, board

COLORS = {"orange":(0,34), "green":(35,84), "purple":(125,155), "pink":(156,179)}

@dataclass(frozen=True)
class Frame:
    blocks: tuple
    preview: tuple
    warnings: tuple
    size: tuple
    rect: tuple = ()
    score: int|None = None
    total: int|None = None
    items: tuple = (None,None,None)

    @property
    def valid(self):
        return not self.warnings

    @property
    def key(self):
        return self.blocks, self.preview, self.rect

    def center(self, x, y, width=1):
        left,top,w,h = self.rect
        return round(left+(x+width/2)*w/8),round(top+(y+.5)*h/10)

def read(path):
    im=cv2.imdecode(np.fromfile(str(path),dtype=np.uint8),cv2.IMREAD_COLOR)
    if im is None:
        raise ValueError(f'Cannot read file {path}')
    return im

def runs(mask):
    edges=np.flatnonzero(np.diff(np.r_[False,mask,False]))
    return list(zip(edges[::2],edges[1::2]))

def locate(im):
    h,w=im.shape[:2]
    k=min(1,1250/h)
    small=cv2.resize(im,None,fx=k,fy=k,interpolation=cv2.INTER_AREA) if k<1 else im
    cream=cv2.inRange(small,(183,202,210),(230,241,252))
    # Flying notes and effects can cut the border into pieces: close gaps up to ~1.25% of the height (larger kernels merge outside objects).
    gap=max(3,round(small.shape[0]*.0125)|1)
    cream=cv2.morphologyEx(cream,cv2.MORPH_CLOSE,np.ones((gap,gap),np.uint8))
    contours,_=cv2.findContours(cream,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    found=[]
    for cnt in contours:
        x,y,a,b=cv2.boundingRect(cnt)
        if b<min(300,h*.42)*k or not .80<a/b<.85 or cv2.contourArea(cnt)<.96*a*b:
            continue
        dx,dy=a*.0167,b*.0125
        found.append(tuple(round(t/k) for t in (x+dx,y+dy,a-2*dx,b-2*dy)))
    return found[0] if len(found)==1 else ()

def parse(im,rect=None,cursor=None):
    h,w=im.shape[:2]
    rect=tuple(rect or locate(im))
    def bad(reason):
        return Frame((),(),(reason,),(w,h),rect)
    if not rect:
        return bad("Board frame not found or two boards visible")
    x,y,a,b=rect
    if not (.78<a/b<.85 and a>=240 and x>=0 and y>=0 and x+a<=w and y+b*1.054<h):
        return bad("Check the board borders and the visibility of the bottom strip")
    region=im[y:y+b,x:x+a]
    hsv=cv2.cvtColor(cv2.resize(region,(800,1000)),cv2.COLOR_BGR2HSV)
    warns=[]
    blocks=[]
    for r in range(10):
        colors=[]
        for c in range(8):
            patch=hsv[r*100+18:r*100+71,c*100+19:c*100+81]
            hue,s,v=patch.transpose(2,0,1)
            if cursor is not None:
                # Ignore the in-game pointer and glow, keeping enough samples for classification.
                cx,cy=cursor
                dx=(cx-x)*800/a-c*100
                dy=(cy-y)*1000/b-r*100
                if -14<dx<85 and -14<dy<80:
                    yy,xx=np.ogrid[18:71,19:81]
                    keep=((xx-dx-7)/17)**2+((yy-dy-10)/20)**2>1
                    if keep.mean()>.53:
                        hue,s,v=hue[keep],s[keep],v[keep]
            water=np.mean((hue>=85)&(hue<=118)&(s>45)&(v>102))
            if water>.89:
                colors.append(None)
                continue
            # White pearl fan with a gold clef. One movable cell.
            pale=np.mean((hue<=35)&(s<95)&(v>=155))
            gold=np.mean((hue<=32)&(s>100)&(v>155))
            if pale>.42 and .08<gold<.40 and water<.22:
                colors.append('shell')
                continue
            vals={k:np.mean((hue>=lo)&(hue<=hi)&(s>47)&(v>112))
                  for k,(lo,hi) in COLORS.items()}
            color=max(vals,key=vals.get)
            if vals[color]<.45 or water>.24:
                warns.append(f"Unclear cell {r+1} × {c+1}")
                colors.append(None)
            else:
                colors.append(color)
        c=0
        while c<8:
            color=colors[c]
            if color is None:
                c+=1
                continue
            end=c+1
            while color!='shell' and end<8 and colors[end]==color:
                patch=hsv[r*100+73:r*100+90,end*100-7:end*100+7]
                hue,s,v=patch.transpose(2,0,1)
                seam=np.max(np.mean((hue>=85)&(hue<=120)&(s>45),axis=0))
                if .22<seam<.55:
                    warns.append(f"Unclear border {r+1} × {end}")
                if seam>=.55:
                    break
                end+=1
            if end-c>4:
                warns.append(f"Run longer than 4 in row {r+1}")
            else:
                blocks.append(Block(r,c,end-c,color))
            c=end
    strip=im[y+b+round(.037*b):y+b+round(.049*b),x:x+a]
    hue,s,v=cv2.cvtColor(cv2.resize(strip,(800,10)),cv2.COLOR_BGR2HSV).transpose(2,0,1)
    preview=[]
    for start,end in runs(np.mean((hue>=5)&(hue<=30)&(s>65)&(v>125),axis=0)>.53):
        start,end=int(start),int(end)
        i,j=round(start/100),round(end/100)
        if not 1<=j-i<=4 or max(abs(start-i*100),abs(end-j*100))>15:
            warns.append("Blurry preview strip")
        else:
            preview.append((i,j-i))
    if not preview or sum(t for _,t in preview)>=8:
        warns.append("Preview missing or completely filled")
    if not blocks:
        warns.append("No visible blocks")
    return Frame(board(blocks),tuple(preview),tuple(dict.fromkeys(warns)),(w,h),rect,*values(im,rect))

def annotate(im,frame,move=None):
    out=im.copy()
    if not frame.rect:
        return out
    l,t,w,h=frame.rect
    k=max(1,round(w/450))
    for b in frame.blocks:
        x=l+round(w*b.x/8)
        y=t+round(h*b.y/10)
        cv2.rectangle(out,(x+2,y+2),(x+round(w*b.w/8)-3,y+round(h/10)-3),(255,251,222),k)
    for x,n in frame.preview:
        cv2.rectangle(out,(l+round(x*w/8),t+round(h*1.03)),(l+round((x+n)*w/8)-2,t+round(h*1.055)),(187,243,60),k)
    if move:
        b=move.block
        src=frame.center(b.x,b.y,b.w)
        dst=frame.center(move.x,b.y,b.w)
        for color,width in [((40,29,8),6*k),((42,251,255),3*k)]:
            cv2.arrowedLine(out,src,dst,color,width,cv2.LINE_AA,tipLength=.20/abs(move.x-b.x))
    return out

