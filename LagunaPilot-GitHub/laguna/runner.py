# SPDX-License-Identifier: GPL-3.0-only
"""Single-flight controller. Every gesture requires fresh observations and an acknowledgement."""
import os
import sys
import time
import cv2
from .vision import parse,Frame
from .errors import StopRun
from .reward import reward_button,reward_expected
from .solver import Planner,TransitionModel
from .model import settle,mask
from .feedback import Feedback
from .restart import Defeat,retry_button,play_button
from .experience import Experience,shape
from dataclasses import replace
from .rescue import plan_rescue, SHELL_LIMIT

DEBUG=os.environ.get('LAGUNA_DEBUG')
_dumps=[0]

def _debug_reward(im,f,anchor):
    """LAGUNA_DEBUG=<dir>: save the frame and print why the reward panel is not recognized."""
    ref=anchor
    if ref is None:
        w,h=f.size
        scale=min(w/2560,h/1440)
        ref=Frame((),(),(),f.size,(round(w/2-511*scale),round(h/2-658*scale),round(1022*scale),round(1255*scale)))
    why=[]
    found=reward_button(im,ref,why)
    _dumps[0]+=1
    print(f'[debug] board not found ({f.warnings[:2]}); reward button: {found}; reason: {why}',file=sys.stderr,flush=True)
    if _dumps[0]<=6:
        os.makedirs(DEBUG,exist_ok=True)
        path=os.path.join(DEBUG,f'reward-miss-{int(time.time())}.png')
        cv2.imwrite(path,im)
        print(f'[debug] saved {path} ({im.shape[1]}x{im.shape[0]}), anchor={anchor and anchor.rect}',file=sys.stderr,flush=True)

def safely(fn):
    def run(*args):
        try:
            fn(*args)
        except Exception as e:
            print(f'[debug] failed: {type(e).__name__}: {e}',file=sys.stderr,flush=True)
    return run

def grid(blocks):
    g=[['.']*8 for _ in range(10)]
    for b in blocks:
        for i in range(b.w):
            g[b.y][b.x+i]=b.color[0].upper() if b.color!='shell' else '*'
    return [''.join(r) for r in g if set(r)!={'.'}]

def _debug_mismatch(ctl,anchor,move):
    """LAGUNA_DEBUG=<dir>: dump before/after screens and what the model expected, on a failed move."""
    f=ctl.last_frame
    stamp=int(time.time())
    os.makedirs(DEBUG,exist_ok=True)
    for name,im in (('before',getattr(ctl,'last_stable',None)),('after',getattr(ctl,'last_im',None))):
        if im is not None:
            cv2.imwrite(os.path.join(DEBUG,f'move-{stamp}-{name}.png'),im)
    out=[f'[debug] move {move} failed. before preview={anchor.preview} blocks={grid(anchor.blocks)}']
    out.append(f'[debug] after  preview={f and f.preview} valid={f and f.valid} warnings={f and f.warnings[:2]} blocks={f and grid(f.blocks)}')
    for name,r in ctl.model.outcomes(anchor,move):
        out.append(f'[debug] model {name}: cleared={r.cleared} dead={r.dead} board={grid(r.board)}')
    print('\n'.join(out),file=sys.stderr,flush=True)
    print(f'[debug] images: {DEBUG}/move-{stamp}-before.png and -after.png',file=sys.stderr,flush=True)

debug_reward=safely(_debug_reward)
debug_mismatch=safely(_debug_mismatch)

def opening(f):
    # The initial deal can leave unsupported pieces until the very first slide.
    return (f.score==0 and f.total is not None and len(f.blocks)>=5
            and {b.y for b in f.blocks}=={8,9} and 255 not in mask(f.blocks))

def guard(f,allow_opening=False):
    if not f.valid:
        raise StopRun(' · '.join(f.warnings[:2]))
    if any(b.y==0 for b in f.blocks):
        raise StopRun("Top border is occupied")
    if 255 in mask(f.blocks) or (settle(f.blocks)!=f.blocks and not (allow_opening and opening(f))):
        raise StopRun("Board is still moving or mechanics do not match")
    if any(b.w>4 for b in f.blocks) or not f.preview:
        raise StopRun("Check the layout")

def score_gain(before,after):
    """Use both counters. One misread digit must not confirm a cascade."""
    if None in (before.score,before.total,after.score,after.total):
        return 0
    delta=after.score-before.score
    return delta if delta>0 and after.total-before.total==delta else 0

def fresh_deal(before,after,predictions,lenient=False,*,progress=False):
    """New observation boundary, never evidence of a particular unseen wave.

    Strict: both arrival orders must predict a low base or several clears.
    Lenient: one order predicting a clear is enough. The two score counters still have to
    rise by the same amount and the board must be settled, valid and on the same frame.
    """
    if (not after.valid or not after.rect or after.rect!=before.rect or
            after.size!=before.size or after.blocks==before.blocks or
            not after.preview or after.preview==before.preview or
            not score_gain(before,after)):
        return False
    if {b.y for b in after.blocks} not in ({7,8,9},{8,9}) or len(after.blocks)<(3 if lenient else 5):
        return False
    if settle(after.blocks)!=after.blocks or 255 in mask(after.blocks):
        return False
    # A clear before the wave can trigger a refill even when raising first
    # would leave several rows. Require intermediate observations in that case.
    early=predictions['clear_then_rise']
    late=predictions['rise_then_clear']
    if (progress and not early.dead and not late.dead and early.cleared>0
            and all(b.y==9 for b in early.board)):
        return True
    both=(early,late)
    if lenient:
        return any(not r.dead and r.cleared>0 for r in both)
    return all(not r.dead and r.cleared>0 and
               (all(b.y==9 for b in r.board) or r.cleared>=2)
               for r in both)

def recovery_evidence(before,after,peak,*,cascade=False):
    """Independent confirmation for a ready position outside the transition model."""
    if (not after.valid or not after.rect or before.rect!=after.rect or before.size!=after.size
            or not after.blocks or not after.preview or mask(before.blocks)==mask(after.blocks)):
        return None
    gain=score_gain(before,after)
    if gain and gain==peak:
        return 'score'
    # OCR may miss a digit on either counter for the entire settled position.
    # Never infer the missing value or override a contradictory reading.
    deltas=[b-a for a,b in ((before.score,after.score),(before.total,after.total))
            if a is not None and b is not None]
    new_wave=before.preview!=after.preview
    if len(deltas)==1 and deltas[0]>0 and deltas[0]>=peak and (new_wave or cascade):
        return 'single_counter'
    if not deltas and cascade and new_wave and len(after.blocks)>=4:
        return 'cascade_geometry'
    if peak or not new_wave or any(deltas):
        return None
    # Without points, require exactly the visible incoming material and a changed preview.
    widths=lambda blocks:sorted(b.w for b in blocks)
    if widths(after.blocks)==sorted(widths(before.blocks)+[w for x,w in before.preview]):
        return 'wave'
    return None

def describe(move):
    b=move.block
    color={'orange':'Orange','pink':'Pink','green':'Green','purple':'Purple','shell':'Shell'}.get(b.color,'Block')
    arrow='→' if move.x>b.x else '←'
    return f'{color} × {b.w}   {arrow}   {abs(move.x-b.x)} cells   ·   row {b.y+1}, column {b.x+1}'

class Controller:
    def __init__(self,source,adapter,store,notify,*,keep=False,version='unknown',decoder=parse,wait_limit=6.,poll=.36,rewards=True,shells=False,lenient=False,restarts=0):
        self.source=source
        self.lenient=lenient
        self.adapter=adapter
        self.rewards=rewards
        self.played=self.used=0
        self.restarts=restarts if adapter is not None else 0
        self.shells=shells and adapter is not None and not self.restarts
        self.receipts=0
        self.store=store
        self.notify=notify
        self.decoder=decoder
        if decoder is parse and callable(getattr(type(adapter),'cursor',None)):
            self.decoder=lambda im:parse(im,cursor=adapter.cursor())
        self.limit=wait_limit
        self.poll=max(.25,poll)
        self.keep=keep
        self.version=version
        self.cascade_limit=max(22.,wait_limit)
        self.model=TransitionModel()
        self.planner=Planner()

    def stable(self,anchor=None,move=None,rescue=None):
        try:
            out=self._stable(anchor,move,rescue)
        except StopRun:
            if DEBUG and move is not None:
                debug_mismatch(self,anchor,move)
            raise
        self.last_stable=out[0]
        return out

    def _stable(self,anchor=None,move=None,rescue=None):
        """Reacquire an occluded board without issuing another gesture."""
        post=move is not None
        starting=self.played>0 and anchor is None
        screen=None
        waiting=post or rescue is not None
        outcomes=dict(self.model.outcomes(anchor,move)) if post else {}
        expect=bool(post and self.rewards and self.adapter is not None and
                    reward_expected(anchor,outcomes))
        seen=set()
        last_gain=peak_gain=0
        button=None
        attempted=0
        retry_at=next_dump=0
        parked=False
        start=last_poll=time.monotonic()
        deadline=start+(self.cascade_limit if waiting or starting else self.limit)
        hard_stop=start+max(120.,self.cascade_limit)
        last=None
        count=0
        since=start
        self.last_frame=None
        self.wait_info={'missing':0, 'unstable':0, 'changed':False}
        info=self.wait_info
        cause='initial board not recognized'
        while True:
            now=time.monotonic()
            if now-last_poll>5:
                raise StopRun('Missed observations. Session aborted')
            last_poll=now
            info['seconds']=round(now-start,2)
            if now>=deadline:
                break
            im=self.source.grab()
            self.last_im=im
            f=self.decoder(im)
            self.last_frame=f
            if self.restarts and not starting:
                target=retry_button(im)
                if anchor is None and target is None:
                    target=play_button(im)
                if target and target==screen:
                    raise Defeat(target)
                screen=target
                if target:
                    self.source.wait(.3)
                    continue
            if starting and (not f.valid or not opening(f)):
                last=None
                count=0
                cause='new round not confirmed, no second click'
                self.source.wait(.25)
                continue
            if (now-start>3 and f.rect and not f.valid and not parked and
                    callable(getattr(type(self.adapter),'park',None)) and
                    any(w.startswith('Unclear cell') for w in f.warnings)):
                self.adapter.park(f)
                parked=True
            if anchor and f.size!=anchor.size:
                raise StopRun('Frame size changed')
            if waiting:
                # During a flash the cells can be unreadable but both counters visible.
                gain=score_gain(anchor,f) if f.rect and f.rect==anchor.rect else 0
                if gain==last_gain and gain>peak_gain:
                    if peak_gain:
                        info['score_progress']=True
                    peak_gain=gain
                    info['score_gain']=gain
                    deadline=min(hard_stop,now+self.cascade_limit)
                last_gain=gain
            if DEBUG and self.rewards and self.adapter is not None and not f.rect and now-start>2 and now>=next_dump:
                next_dump=now+2
                debug_reward(im,f,anchor)
            if not starting and self.rewards and self.adapter is not None and not f.rect and attempted<2 and now>=retry_at:
                ref=anchor
                if ref is None:
                    w,h=f.size
                    scale=min(w/2560,h/1440)
                    rect=(round(w/2-511*scale),round(h/2-658*scale),
                          round(1022*scale),round(1255*scale))
                    ref=Frame((),(),(),f.size,rect)
                found=reward_button(im,ref)
                if found and found==button:
                    attempted+=1
                    button=None
                    info['reward_attempts']=attempted
                    if self.adapter.dismiss_reward(ref,found):
                        if not info.get('reward_ok'):
                            self.receipts+=1
                        self.source.wait(.4)

                        info['reward_ok']=True
                        deadline=min(hard_stop,time.monotonic()+self.cascade_limit)
                        self.source.wait(.45)
                    else:
                        info['reward_changed']=True
                    retry_at=time.monotonic()+1.3
                    count=0
                    last=None
                    continue
                button=found
            else:
                button=None
            if not f.rect:
                cause='board did not return after OK' if info.get('reward_ok') else 'frame did not return'
                info['missing']+=1
            elif anchor and f.rect!=anchor.rect:
                cause='frame shifted'
                info['missing']+=1
            elif not f.valid:
                cause=' · '.join(f.warnings[:2])
            elif waiting and f.key==anchor.key:
                cause='board did not change'
            else:
                if waiting:
                    info['changed']=True
                # Reset the quiet period while points are still ticking up.
                key=(f.key,f.score,f.total,f.items if rescue else ()) if waiting else f.key
                if last==key:
                    count+=1
                else:
                    count=1
                    last=key
                    since=now
                if waiting and count==2 and f.key not in seen:
                    seen.add(f.key)
                    info['positions']=len(seen)
                    deadline=min(hard_stop,now+self.cascade_limit)
                if count>=3:
                    if any(b.y==0 for b in f.blocks):
                        if self.restarts:
                            cause='waiting for game over'
                            self.source.wait(.25)
                            continue
                        raise StopRun('Top border is occupied')
                    initial=anchor is None and opening(f) and count>=6 and now-since>=1.5
                    if 255 in mask(f.blocks) or (settle(f.blocks)!=f.blocks and not initial):
                        cause='rows still falling or full'
                    elif rescue is not None:
                        if rescue.confirmed(anchor,f) and now-since>=3.0:
                            guard(f)
                            return im,f
                        cause='shell effect not confirmed'
                    elif not post:
                        guard(f,initial)
                        return im,f
                    else:
                        matches=self.model.verify(anchor,move,f)
                        kinds={name!='no_rise' for name,_ in matches}
                        if len(kinds)==1:
                            # A landing can precede a wave or a refill by several frames.
                            quiet=0.
                            if not next(iter(kinds)):
                                quiet=4.
                            elif all(b.y==9 for b in f.blocks) or any(c>=2 for _,c in matches):
                                quiet=3.
                            elif any(name.startswith('refill_') for name,_ in matches):
                                quiet=1.6
                            elif any(c>0 for name,c in matches):
                                quiet=.8
                            if expect and not attempted:
                                quiet=max(quiet,2.3)
                            if now-since>=quiet:
                                guard(f)
                                return im,f
                            cause='waiting for cascade to end'
                        elif not matches and fresh_deal(anchor,f,outcomes,self.lenient,progress=(len(seen)>=2 or info.get('score_progress',False))):
                            if now-since>=5.0 and count>=6 and score_gain(anchor,f)==peak_gain:
                                guard(f)
                                info.update(fresh_deal=True,last='board stable after cascade')
                                return im,f
                            cause='checking new board fill'
                        else:
                            clear=outcomes['clear_then_rise']
                            cascade=not clear.dead and clear.cleared>0 and len(seen)>=2
                            evidence=recovery_evidence(anchor,f,peak_gain,cascade=cascade)
                            quiet={'single_counter':7.,'cascade_geometry':9.}.get(evidence,6.)
                            if evidence and count>=8 and now-since>=quiet:
                                guard(f)
                                info.update(recovered=evidence,quiet=round(now-since,2),last='board re-verified')
                                return im,f
                            cause='result did not match the calculation'
                info['last']=cause
                self.source.wait(.18)
                continue
            count=0
            last=None
            info['unstable']+=1
            info['last']=cause
            self.source.wait(.18)
        if rescue is not None:
            raise StopRun('Shell use not confirmed. It was not pressed again')
        if post:
            raise StopRun(f'Waited {now-start:.1f} s · {cause}. Move was not repeated')
        raise StopRun(f'Could not confirm the board · {cause}')

    def run(self,limit=30):
        db=self.store
        auto=self.adapter is not None
        if limit is not None and (type(limit) is not int or limit<1):
            raise ValueError('Invalid limit')
        self.used=0
        self.played=0
        while True:
            try:
                result=self._round(None if limit is None else limit-self.used)
                if self.played:
                    result+=f' · New rounds {self.played} · Total moves {self.used}'
                return result
            except Defeat as end:
                if self.played>=self.restarts or (limit is not None and self.used>=limit):
                    raise StopRun('Game over · limit reached') from end
                self.adapter.restart(end.screen)
                self.played+=1
                self.source.wait(1.)

    def _round(self,limit):
        db=self.store
        auto=self.adapter is not None
        s=db.start("Autopilot" if auto else "Observation",self.version)
        n=wave=recoveries=0
        continuous=True
        rescued=False
        try:
            experience=Experience(db.db,self.version) if auto else None
            feedback=Feedback(db.db,self.version) if auto else None
            im,f=self.stable()
            if self.played:
                db.event(s,f,'Новая партия',0,0,result={'restart':self.played})
            idx=db.event(s,f,"Исходное поле",0 if auto else None,0 if auto else None,save=auto)
            if self.wait_info.get('reward_ok'):
                db.event(s,f,'Награда · ОК',0,None,result=self.wait_info)
            if self.keep:
                db.crop(im,f,idx)
            last_seen=time.monotonic()
            while True:
                if f.score is not None and f.score>=SHELL_LIMIT:
                    self.shells=False
                fc=db.report(s) if continuous else {}
                if auto:
                    fc=dict(fc,likely=experience.forecast(f.preview))
                options=self.planner.choose(f,fc)

                choices=[c for c in options if not c.dead]
                if auto:
                    choices=feedback.rank(f,choices)
                    if experience.traps:
                        choices=sorted((replace(c,value=c.value-min(18,experience.traps[shape(c.after)]))
                                    for c in choices),key=lambda c:-c.value)
                self.notify(im,f,choices,n,wave if auto else None,s)
                if not auto:
                    while True:
                        self.source.wait(self.poll)
                        if time.monotonic()-last_seen>1800:
                            raise StopRun("Long pause. Start a new recording")
                        img=self.source.grab()
                        new=self.decoder(img)
                        if not new.valid or new.key!=f.key:
                            im,updated=self.stable(anchor=f)
                            if updated.key!=f.key:
                                f=updated
                                break
                    last_seen=time.monotonic()
                    idx=db.event(s,f,'Кандидат')
                    if self.keep:
                        db.crop(im,f,idx)
                    continue
                if limit is not None and n>=limit:
                    reason=f"Limit reached · Moves {n}  /  Waves {wave if continuous else 'not all counted'}"
                    if self.receipts:
                        reason+=f'  /  Rewards OK {self.receipts}'
                    if recoveries:
                        reason+=f'  /  Recoveries {recoveries}'
                    db.finish(s,reason,continuous)
                    return reason
                if not choices and self.shells and not rescued:
                    plan=plan_rescue(f)
                    if plan:
                        for _ in range(2):
                            self.source.wait(.22)
                            check=self.decoder(self.source.grab())
                            guard(check)
                            if check!=f:
                                raise StopRun("Board, score or stock changed before the shell was used")
                        db.event(s,f,'План · '+plan.name,n,wave,result=plan)
                        self.adapter.use_shell(f,plan)
                        self.source.wait(.55)
                        im,after=self.stable(anchor=f,rescue=plan)
                        continuous=False
                        wave=None
                        rescued=True
                        idx=db.event(s,after,plan.name,n,None,result=self.wait_info)
                        if self.keep:
                            db.crop(im,after,idx)
                        f=after
                        last_seen=time.monotonic()
                        continue
                    raise StopRun('No safe move. Check the score, the stock and whether splitting is possible')
                if not choices and self.played<self.restarts and options:
                    choices=[options[0]]
                if not choices:
                    raise StopRun('No safe shift found within the search range')
                move=choices[0].move
                predictions={name:result for name,result in self.model.outcomes(f,move)}
                db.event(s,f,'План',n,wave,move,predictions)
                check=self.decoder(self.source.grab())
                if not check.valid:
                    _,check=self.stable(anchor=f)
                guard(check,n==0 and check.score==f.score and check.total==f.total)
                if check.key!=f.key or check.size!=f.size:
                    raise StopRun("Board changed before the move")
                if time.monotonic()-last_seen>20:
                    raise StopRun("Long pause before the move")
                self.adapter.drag(check,move)
                n+=1
                self.used+=1
                self.source.wait(.55)
                try:
                    im,after=self.stable(anchor=f,move=move)
                except Defeat:
                    db.event(s,f,'Поражение',n,None,move,predictions)
                    raise
                except StopRun:
                    if self.last_frame is not None:
                        self.wait_info.update(counters=[f.score,f.total,self.last_frame.score,self.last_frame.total])
                        db.event(s,self.last_frame,'Ожидание прервано',n,None,move,predictions,self.wait_info)
                    raise
                last_seen=time.monotonic()
                if self.wait_info.get('reward_ok'):
                    db.event(s,after,'Награда · ОК',n,None,result=self.wait_info)
                rescued=False
                if self.wait_info.get('fresh_deal') or self.wait_info.get('recovered'):
                    recoveries+=1
                    self.wait_info['feedback_v1']=feedback.observe(f,choices[0],after)
                    kind='Новое поле после очистки' if self.wait_info.get('fresh_deal') else 'Поле восстановлено'
                    continuous=False
                    wave=None
                    idx=db.event(s,after,kind,n,None,move,predictions,self.wait_info)
                    if self.keep:
                        db.crop(im,after,idx)
                    f=after
                    continue
                matches=self.model.verify(f,move,after)
                rise={k!='no_rise' for k,c in matches}
                if len(rise)!=1:
                    idx=db.event(s,after,"Расхождение",n,None,move,predictions,matches)
                    if self.keep:
                        db.crop(im,after,idx)
                    raise StopRun("Move not confirmed by the model. Discrepancy recorded")
                advanced=rise.pop()
                if any(k.startswith('refill_') for k,c in matches):
                    # The ordering of extra arrivals is unknown. Preserve the confirmed
                    # prefix only; never teach the forecast a fabricated sequence.
                    continuous=False
                    wave=None
                    db.event(s,after,'Пополнение',n,None,move,result=self.wait_info)
                if continuous:
                    wave+=int(advanced)
                idx=db.event(s,after,"Сдвиг",n,wave,move,predictions,matches,
                             f.preview if advanced else None,save=advanced and continuous)
                if self.keep:
                    db.crop(im,after,idx)
                f=after
        except Exception as exc:
            db.finish(s,str(exc))
            raise

