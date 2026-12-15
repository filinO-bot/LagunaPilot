# SPDX-License-Identifier: GPL-3.0-only
"""Draw a demonstration board without capturing the desktop."""
import cv2
import numpy as np

def example():
    im=np.full((1440,2560,3),(34,24,13),np.uint8)
    cv2.rectangle(im,(751,46),(1808,1332),(205,220,235),-1)
    for y in range(10):
        for x in range(8):
            l,t=768+x*128,62+y*125
            cv2.rectangle(im,(l,t),(l+127,t+124),(205-y*6,158-y*7,40),-1)
            cv2.rectangle(im,(l,t),(l+127,t+124),(145,113,32),2)
    for x,y,n,color in [(2,8,3,(29,163,248)),(0,9,2,(29,163,248)),
                        (4,9,1,(165,103,247)),(7,9,1,(227,99,161))]:
        l,t=768+x*128+7,62+y*125+9
        r=l+n*128-14
        cv2.rectangle(im,(l,t),(r,t+104),color,-1)
        cv2.line(im,(l+5,t+5),(r-5,t+5),(238,238,238),3)
        for j in range(n):
            cx=l+57+j*128
            for dx in (-16,16):
                cv2.circle(im,(cx+dx,t+43),5,(60,42,29),-1)
            cv2.ellipse(im,(cx,t+55),(15,10),0,10,170,(60,42,29),4)
    for x in (0,2):
        cv2.rectangle(im,(775+x*128,1360),(1016+x*128,1380),(50,148,224),-1)
    return im
