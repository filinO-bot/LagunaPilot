# SPDX-License-Identifier: GPL-3.0-only
"""Windows client capture and visible, interruptible, horizontal mouse gestures."""
import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import time
import cv2
import numpy as np
from PIL import ImageGrab
from .model import moves
from .errors import StopRun

def f8_down():
    return bool(ct.windll.user32.GetAsyncKeyState(0x77)&0x8000)

def dpi():
    try:
        ct.windll.user32.SetProcessDpiAwarenessContext(ct.c_void_p(-4))
    except AttributeError:
        pass

class CaptureProvider:
    def __init__(self, cancel, browser=False):
        self.browser=browser
        self.title=None
        self.cancel=cancel
        self.u=u=ct.windll.user32
        self.k=k=ct.windll.kernel32
        u.GetForegroundWindow.restype=wt.HWND
        u.WindowFromPoint.argtypes=[wt.POINT]
        u.WindowFromPoint.restype=wt.HWND
        u.GetAncestor.argtypes=[wt.HWND,wt.UINT]
        u.GetAncestor.restype=wt.HWND
        k.OpenProcess.restype=wt.HANDLE
        k.CloseHandle.argtypes=[wt.HANDLE]
        k.QueryFullProcessImageNameW.argtypes=[wt.HANDLE,wt.DWORD,wt.LPWSTR,ct.POINTER(wt.DWORD)]
        self.bound=None

    def interrupt(self):
        if self.cancel.is_set() or any(self.u.GetAsyncKeyState(key)&0x8000 for key in (0x77,0x1b)):
            raise StopRun("Stopped by user")

    def window(self):
        self.interrupt()
        hwnd=self.u.GetForegroundWindow()
        if not hwnd or self.u.IsIconic(wt.HWND(hwnd)):
            raise StopRun("Window is minimized")
        pid=wt.DWORD()
        self.u.GetWindowThreadProcessId(wt.HWND(hwnd),ct.byref(pid))
        if self.browser:
            caption=ct.create_unicode_buffer(1024)
            self.u.GetWindowTextW(wt.HWND(hwnd),caption,1024)
            if 'lagunarosa' not in caption.value.lower().replace(' ','') or self.title not in (None,caption.value):
                raise StopRun("Cannot see the Laguna Rosa tab or its title changed")
            self.title=caption.value
        if self.bound is None:
            handle=self.k.OpenProcess(0x1000,False,pid.value)
            if not handle:
                raise StopRun("Could not verify the game name")
            try:
                buf=ct.create_unicode_buffer(32768)
                n=wt.DWORD(len(buf))
                allowed={'chrome.exe','msedge.exe','firefox.exe','brave.exe','opera.exe','browser.exe'} if self.browser else {'lagunarosa.exe'}
                if not self.k.QueryFullProcessImageNameW(handle,0,buf,ct.byref(n)) or Path(buf.value).name.lower() not in allowed:
                    raise StopRun("Window does not match the selected mode")
            finally:
                self.k.CloseHandle(handle)
        r,p=wt.RECT(),wt.POINT()
        if not self.u.GetClientRect(wt.HWND(hwnd),ct.byref(r)) or not self.u.ClientToScreen(wt.HWND(hwnd),ct.byref(p)):
            raise StopRun("No window coordinates")
        now=(hwnd,pid.value,(p.x,p.y,p.x+r.right,p.y+r.bottom))
        if self.bound is not None and self.bound!=now:
            raise StopRun("Focus, position or window size changed")
        self.bound=now
        return now

    def grab(self):
        _,_,area=self.window()
        im=ImageGrab.grab(bbox=area,all_screens=True,include_layered_windows=True)
        self.window()
        return cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2BGR)

    def wait(self,seconds,focus=True):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            self.window() if focus else self.interrupt()
            time.sleep(.016)

class MouseInput(ct.Structure):
    _fields_=[('dx',wt.LONG),('dy',wt.LONG),('data',wt.DWORD),('flags',wt.DWORD),
              ('time',wt.DWORD),('extra',ct.c_size_t)]

class Input(ct.Structure):
    _fields_=[('kind',wt.DWORD),('mouse',MouseInput)]

def send_mouse(u,flags,x=0,y=0):
    packet=Input(0,MouseInput(x,y,0,flags,0,0))
    if u.SendInput(1,ct.byref(packet),ct.sizeof(packet))!=1:
        raise StopRun("Windows rejected the mouse input")

class MouseAdapter:
    def __init__(self,source):
        self.source=source

    def cursor(self):
        _,_,(l,t,_,_)=self.source.window()
        p=wt.POINT()
        if self.source.u.GetCursorPos(ct.byref(p)):
            return p.x-l,p.y-t

    def park(self,frame):
        """Move without clicking onto the empty top row, away from the blocks."""
        s=self.source
        hwnd,_,(l,t,r,b)=s.window()
        if (r-l,b-t)!=frame.size or not frame.rect:
            return
        x,y=frame.center(3,0)
        x+=l
        y+=t
        if s.u.GetAncestor(s.u.WindowFromPoint(wt.POINT(x,y)),2)!=hwnd:
            return
        if any(s.u.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,16,17,18)):
            return
        vx,vy,vw,vh=[s.u.GetSystemMetrics(i) for i in (76,77,78,79)]
        send_mouse(s.u,0xC001,int((x-vx+.5)*65536/vw),int((y-vy+.5)*65536/vh))

    def dismiss_reward(self,frame,button):
        """One physical click after revalidating the title, OK and target window."""
        from .reward import reward_button
        s=self.source
        u=s.u
        hwnd,_,(l,t,r,b)=s.window()
        if button.rect!=frame.rect or button.size!=(r-l,b-t):
            raise StopRun('Reward window size changed')
        # Keep the cursor off the label while rechecking a hovered button.
        x=l+button.center[0]+round(.086*frame.rect[2])
        y=t+button.center[1]
        def check():
            s.window()
            if u.GetAncestor(u.WindowFromPoint(wt.POINT(x,y)),2)!=hwnd:
                raise StopRun('Reward button is covered')
            if any(u.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,16,17,18)):
                raise StopRun('Release keys and mouse buttons')
        check()
        vx,vy,vw,vh=[u.GetSystemMetrics(i) for i in (76,77,78,79)]
        send_mouse(u,0xC001,int((x-vx+.5)*65536/vw),int((y-vy+.5)*65536/vh))
        s.wait(.12)
        current=reward_button(s.grab(),frame)
        if current is None or any(abs(a-b)>3 for a,b in zip(current.center,button.center)):
            return False
        check()
        pos=wt.POINT()
        if not u.GetCursorPos(ct.byref(pos)) or max(abs(pos.x-x),abs(pos.y-y))>2:
            raise StopRun('Cursor moved before pressing OK')
        try:
            send_mouse(u,2)
            s.wait(.11)
        finally:
            send_mouse(u,4)
        return True

    def restart(self,screen):
        from .restart import retry_button,play_button,Play
        s=self.source
        if s.browser:
            raise StopRun('Restart requires the game window')
        u=s.u
        hwnd,pid,bounds=s.window()
        l,t,r,b=bounds
        def click(target,detect):
            x,y=target.center
            def check():
                if (target.size!=(r-l,b-t) or s.window()!=(hwnd,pid,bounds)
                        or u.GetAncestor(u.WindowFromPoint(wt.POINT(l+x,t+y)),2)!=hwnd
                        or any(u.GetAsyncKeyState(key)&0x8000 for key in (1,2,4,16,17,18))):
                    raise StopRun('Restart window changed or covered')
            check()
            vx,vy,vw,vh=[u.GetSystemMetrics(i) for i in (76,77,78,79)]
            send_mouse(u,0xC001,int((l+x-vx+.5)*65536/vw),int((t+y-vy+.5)*65536/vh))
            s.wait(.23)
            if detect(s.grab())!=target:
                raise StopRun('Restart button changed')
            check()
            cur=self.cursor()
            if not cur or max(abs(cur[0]-x),abs(cur[1]-y))>2:
                raise StopRun('Cursor moved during restart')
            try:
                send_mouse(u,2)
                s.wait(.15)
            finally:
                send_mouse(u,4)
            s.wait(.65)
        if not isinstance(screen,Play):
            click(screen,retry_button)
            last=None
            for _ in range(32):
                screen=play_button(s.grab())
                if screen and screen==last:
                    break
                last=screen
                s.wait(.25)
            else:
                raise StopRun('Play or Octo coin balance not confirmed')
        click(screen,play_button)

    def use_shell(self,frame,plan):
        from .vision import parse
        from .rescue import SHELL_LIMIT
        s=self.source
        u=s.u
        hwnd,_,(l,t,r,b)=s.window()
        if (plan.slot not in (0,1) or not frame.valid or not frame.rect
                or (r-l,b-t)!=frame.size or frame.score is None or not 0<=frame.score<SHELL_LIMIT
                or not frame.items[plan.slot] or (plan.slot==0 and
                (plan.target not in frame.blocks or plan.target.w<2))):
            raise StopRun('Cannot confirm the shell use')
        left,top,w,h=frame.rect
        # Icon centre relative to the board. Check the red counter badge too.
        icon=(left+round(1.119*w),top+round((.742+.121*plan.slot)*h))
        vx,vy,vw,vh=[u.GetSystemMetrics(i) for i in (76,77,78,79)]
        def click(point,select):
            x,y=point
            def check():
                s.window()
                if not (0<=x<r-l and 0<=y<b-t) or u.GetAncestor(u.WindowFromPoint(wt.POINT(l+x,t+y)),2)!=hwnd:
                    raise StopRun('Shell target is covered')
                if any(u.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,16,17,18)):
                    raise StopRun('Release keys and mouse buttons')
            check()
            send_mouse(u,0xC001,int((l+x-vx+.5)*65536/vw),int((t+y-vy+.5)*65536/vh))
            s.wait(.16)
            im=s.grab()
            current=parse(im,cursor=self.cursor())
            if (not current.valid or current.key!=frame.key or current.score!=frame.score
                    or current.total!=frame.total):
                raise StopRun('Board changed while selecting the shell. Check the selection manually')
            if select:
                cx=left+round(1.163*w)
                cy=top+round((.717+.121*plan.slot)*h)
                d=max(3,round(.016*w))
                badge=im[cy-d:cy+d,cx-d:cx+d]
                if (current.items[plan.slot]!=frame.items[plan.slot] or badge.shape[:2]!=(2*d,2*d)
                        or np.mean(cv2.inRange(badge,(0,0,150),(145,145,255))>0)<.32):
                    raise StopRun('Could not verify the shell stock')
            check()
            cur=self.cursor()
            if not cur or max(abs(cur[0]-x),abs(cur[1]-y))>2:
                raise StopRun('Cursor moved before using the shell')
            try:
                send_mouse(u,2)
                s.wait(.13)
            finally:
                send_mouse(u,4)
            s.wait(.45)
        click(icon,True)
        if plan.slot==0:
            block=plan.target
            click(frame.center(block.x,block.y,block.w),False)

    def drag(self,frame,move):
        s=self.source
        hwnd,_,(l,t,r,b)=s.window()
        if (r-l,b-t)!=frame.size or not frame.valid or move not in moves(frame.blocks):
            raise StopRun("Frame size changed")
        if any(s.u.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,16,17,18)):
            raise StopRun("Release keys and mouse buttons")
        block=move.block
        offset=(block.w-1)//2
        x,y=frame.center(block.x+offset,block.y)
        dest,_=frame.center(move.x+offset,block.y)
        def check(px):
            s.window()
            point=wt.POINT(l+px,t+y)
            if s.u.GetAncestor(s.u.WindowFromPoint(point),2)!=hwnd:
                raise StopRun("Board is covered by another window")
            return point
        vx,vy,vw,vh=[s.u.GetSystemMetrics(i) for i in (76,77,78,79)]
        def place(px):
            p=check(px)
            cur=wt.POINT()
            send_mouse(s.u,0xC001, int((p.x-vx+.5)*65536/vw), int((p.y-vy+.5)*65536/vh))
            time.sleep(.012)
            if not s.u.GetCursorPos(ct.byref(cur)) or max(abs(cur.x-p.x),abs(cur.y-p.y))>2:
                raise StopRun("Cursor is restricted")
        steps=19+5*abs(move.x-block.x)
        path=[round(x+(dest-x)*i/steps) for i in range(steps+1)]
        for px in path:
            check(px)
        place(x)
        s.wait(.20)
        place(x)
        check(x)
        try:
            send_mouse(s.u,2)
            s.wait(.20)
            for px in path[1:]:
                place(px)
                time.sleep(.010)
            s.wait(.19)
        finally:
            send_mouse(s.u,4)

