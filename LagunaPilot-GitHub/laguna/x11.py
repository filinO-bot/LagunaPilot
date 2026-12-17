# SPDX-License-Identifier: GPL-3.0-only
"""X11 client capture and visible, interruptible, horizontal mouse gestures (XTest). Needs an X11 or XWayland session."""
import os
import time
from pathlib import Path
import numpy as np
import cv2
from Xlib import X,XK,display
from Xlib.error import XError
from .model import moves
from .errors import StopRun

# Pointer buttons 1-3 and Shift/Control/Alt(Mod1): a held input means the user is busy.
BUSY=X.Button1Mask|X.Button2Mask|X.Button3Mask|X.ShiftMask|X.ControlMask|X.Mod1Mask
BROWSERS=('chrome','chromium','firefox','brave','opera','msedge','microsoft-edge','vivaldi','librewolf','zen','epiphany')

def dpi():
    pass

class Desk:
    """One X connection. Not thread-safe: create it in the thread that uses it."""
    def __init__(self):
        try:
            self.d=display.Display()
        except Exception:
            raise StopRun("No X11 connection. An X11 session is required (on Wayland: Xorg or XWayland with DISPLAY)")
        if not self.d.has_extension('XTEST'):
            raise StopRun("The X server has no XTEST extension")
        self.root=self.d.screen().root
        self.f8=self.d.keysym_to_keycode(XK.XK_F8)
        self.esc=self.d.keysym_to_keycode(XK.XK_Escape)

    def atom(self,name):
        return self.d.intern_atom(name)

    def prop(self,win,name):
        p=win.get_full_property(self.atom(name),X.AnyPropertyType)
        return None if p is None else p.value

    def pressed(self,*codes):
        keys=self.d.query_keymap()
        return any(keys[c>>3]>>(c&7)&1 for c in codes)

    def pointer(self):
        r=self.root.query_pointer()
        return r.root_x,r.root_y,r.mask

    def busy(self):
        return bool(self.pointer()[2]&BUSY)

    def move(self,x,y):
        from Xlib.ext import xtest
        xtest.fake_input(self.d,X.MotionNotify,False,X.CurrentTime,X.NONE,x,y)
        self.d.sync()

    def button(self,down):
        from Xlib.ext import xtest
        xtest.fake_input(self.d,X.ButtonPress if down else X.ButtonRelease,1)
        self.d.sync()

    def top(self,win):
        """Top-level (window-manager frame) ancestor of a client window."""
        while True:
            parent=win.query_tree().parent
            if parent.id==self.root.id or parent.id==0:
                return win
            win=parent

    def covered(self,frame,x,y):
        """True when another viewable window lies above the frame at this screen point."""
        for w in reversed(self.root.query_tree().children):
            if w.id==frame.id:
                return False
            a=w.get_attributes()
            if a.map_state!=X.IsViewable or a.win_class==X.InputOnly:
                continue
            g=w.get_geometry()
            if g.x<=x<g.x+g.width+2*g.border_width and g.y<=y<g.y+g.height+2*g.border_width:
                return True
        return True

def f8_down():
    """Main-thread F8 poll for the GUI (own connection, opened once)."""
    global _poll
    try:
        if _poll is None:
            _poll=Desk()
        return _poll.pressed(_poll.f8)
    except (StopRun,XError):
        return False
_poll=None

class CaptureProvider:
    def __init__(self,cancel,browser=False):
        self.browser=browser
        self.title=None
        self.cancel=cancel
        self.x=Desk()
        self.bound=None

    def interrupt(self):
        if self.cancel.is_set() or self.x.pressed(self.x.f8,self.x.esc):
            raise StopRun("Stopped by user")

    def identity(self,win,pid):
        names=[]
        try:
            names+=[Path(f'/proc/{pid}/exe').resolve().name]
            names+=[a for a in Path(f'/proc/{pid}/cmdline').read_bytes().decode('utf-8','replace').split('\0')]
        except (OSError,TypeError):
            pass
        cls=win.get_wm_class()
        if cls:
            names+=list(cls)
        return [n.lower() for n in names if n]

    def window(self):
        self.interrupt()
        x=self.x
        try:
            active=x.prop(x.root,'_NET_ACTIVE_WINDOW')
            if active is None or not active[0]:
                raise StopRun("No active window")
            win=x.d.create_resource_object('window',int(active[0]))
            state=x.prop(win,'_NET_WM_STATE')
            if win.get_attributes().map_state!=X.IsViewable or (state is not None and x.atom('_NET_WM_STATE_HIDDEN') in state):
                raise StopRun("Window is minimized")
            pid=x.prop(win,'_NET_WM_PID')
            pid=int(pid[0]) if pid is not None and len(pid) else 0
            if self.browser:
                caption=x.prop(win,'_NET_WM_NAME')
                caption=bytes(caption).decode('utf-8','replace') if caption is not None else (win.get_wm_name() or '')
                if 'lagunarosa' not in caption.lower().replace(' ','') or self.title not in (None,caption):
                    raise StopRun("Cannot see the Laguna Rosa tab or its title changed")
                self.title=caption
            if self.bound is None:
                ident=self.identity(win,pid)
                if not ident:
                    raise StopRun("Could not verify the game name")
                if self.browser:
                    ok=any(b in n for n in ident for b in BROWSERS)
                else:
                    ok=any('lagunarosa' in n for n in ident)
                if not ok:
                    raise StopRun("Window does not match the selected mode")
            g=win.get_geometry()
            p=x.root.translate_coords(win,0,0)
            now=(win.id,pid,(p.x,p.y,p.x+g.width,p.y+g.height))
        except XError:
            raise StopRun("No window coordinates")
        if self.bound is not None and self.bound!=now:
            raise StopRun("Focus, position or window size changed")
        self.bound=now
        return now

    def frame(self):
        hwnd=self.window()[0]
        try:
            return self.x.top(self.x.d.create_resource_object('window',hwnd))
        except XError:
            raise StopRun("No window coordinates")

    def covered(self,x,y):
        try:
            return self.x.covered(self.frame(),x,y)
        except XError:
            raise StopRun("No window coordinates")

    def grab(self):
        _,_,(l,t,r,b)=self.window()
        try:
            raw=self.x.root.get_image(l,t,r-l,b-t,X.ZPixmap,0xffffffff).data
        except XError:
            raise StopRun("Could not capture the frame (window off-screen?)")
        if len(raw)!=(r-l)*(b-t)*4:
            raise StopRun("Unsupported X11 screen format")
        self.window()
        return np.frombuffer(raw,np.uint8).reshape(b-t,r-l,4)[:,:,:3].copy()  # BGRX -> BGR

    def wait(self,seconds,focus=True):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            self.window() if focus else self.interrupt()
            time.sleep(.016)

class MouseAdapter:
    def __init__(self,source):
        self.source=source

    def cursor(self):
        _,_,(l,t,_,_)=self.source.window()
        x,y,_=self.source.x.pointer()
        return x-l,y-t

    def park(self,frame):
        """Move without clicking onto the empty top row, away from the blocks."""
        s=self.source
        _,_,(l,t,r,b)=s.window()
        if (r-l,b-t)!=frame.size or not frame.rect:
            return
        x,y=frame.center(3,0)
        x+=l
        y+=t
        if s.covered(x,y) or s.x.busy():
            return
        s.x.move(x,y)

    def dismiss_reward(self,frame,button):
        """One physical click after revalidating the title, OK and target window."""
        from .reward import reward_button
        s=self.source
        _,_,(l,t,r,b)=s.window()
        if button.rect!=frame.rect or button.size!=(r-l,b-t):
            raise StopRun('Reward window size changed')
        # Keep the cursor off the label while rechecking a hovered button.
        x=l+button.center[0]+round(.086*frame.rect[2])
        y=t+button.center[1]
        def check():
            s.window()
            if s.covered(x,y):
                raise StopRun('Reward button is covered')
            if s.x.busy():
                raise StopRun('Release keys and mouse buttons')
        check()
        s.x.move(x,y)
        s.wait(.12)
        current=reward_button(s.grab(),frame)
        if current is None or any(abs(a-b)>3 for a,b in zip(current.center,button.center)):
            return False
        check()
        px,py,_=s.x.pointer()
        if max(abs(px-x),abs(py-y))>2:
            raise StopRun('Cursor moved before pressing OK')
        try:
            s.x.button(True)
            s.wait(.11)
        finally:
            s.x.button(False)
        return True

    def use_shell(self,frame,plan):
        from .vision import parse
        from .rescue import SHELL_LIMIT
        s=self.source
        _,_,(l,t,r,b)=s.window()
        if (plan.slot not in (0,1) or not frame.valid or not frame.rect
                or (r-l,b-t)!=frame.size or frame.score is None or not 0<=frame.score<SHELL_LIMIT
                or not frame.items[plan.slot] or (plan.slot==0 and
                (plan.target not in frame.blocks or plan.target.w<2))):
            raise StopRun('Cannot confirm the shell use')
        left,top,w,h=frame.rect
        # Icon centre relative to the board. Check the red counter badge too.
        icon=(left+round(1.119*w),top+round((.742+.121*plan.slot)*h))
        def click(point,select):
            x,y=point
            def check():
                s.window()
                if not (0<=x<r-l and 0<=y<b-t) or s.covered(l+x,t+y):
                    raise StopRun('Shell target is covered')
                if s.x.busy():
                    raise StopRun('Release keys and mouse buttons')
            check()
            s.x.move(l+x,t+y)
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
                s.x.button(True)
                s.wait(.13)
            finally:
                s.x.button(False)
            s.wait(.45)
        click(icon,True)
        if plan.slot==0:
            block=plan.target
            click(frame.center(block.x,block.y,block.w),False)

    def drag(self,frame,move):
        s=self.source
        _,_,(l,t,r,b)=s.window()
        if (r-l,b-t)!=frame.size or not frame.valid or move not in moves(frame.blocks):
            raise StopRun("Frame size changed")
        if s.x.busy():
            raise StopRun("Release keys and mouse buttons")
        block=move.block
        offset=(block.w-1)//2
        x,y=frame.center(block.x+offset,block.y)
        dest,_=frame.center(move.x+offset,block.y)
        def check(px):
            s.window()
            if s.covered(l+px,t+y):
                raise StopRun("Board is covered by another window")
            return l+px,t+y
        def place(px):
            tx,ty=check(px)
            s.x.move(tx,ty)
            time.sleep(.012)
            cx,cy,_=s.x.pointer()
            if max(abs(cx-tx),abs(cy-ty))>2:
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
            s.x.button(True)
            s.wait(.20)
            for px in path[1:]:
                place(px)
                time.sleep(.010)
            s.wait(.19)
        finally:
            s.x.button(False)
