# SPDX-License-Identifier: GPL-3.0-only
"""Single-flight controller. Every gesture requires fresh observations and an acknowledgement."""
import time
from .vision import parse,Frame
from .windows import StopRun
from .reward import reward_button,reward_expected
from .solver import Planner,TransitionModel
from .model import settle,mask

def guard(f):
    if not f.valid:
        raise StopRun(' · '.join(f.warnings[:2]))
    if any(b.y==0 for b in f.blocks):
        raise StopRun("Верхняя граница занята")
    if 255 in mask(f.blocks) or settle(f.blocks)!=f.blocks:
        raise StopRun("Поле ещё движется или механика не совпадает")
    if any(b.w>4 for b in f.blocks) or not f.preview:
        raise StopRun("Проверьте разметку")

def score_gain(before,after):
    """Use both counters. One misread digit must not confirm a cascade."""
    if None in (before.score,before.total,after.score,after.total):
        return 0
    delta=after.score-before.score
    return delta if delta>0 and after.total-before.total==delta else 0

def fresh_deal(before,after,predictions):
    """New observation boundary, never evidence of a particular unseen wave."""
    if (not after.valid or not after.rect or after.rect!=before.rect or
            after.size!=before.size or after.blocks==before.blocks or
            not after.preview or after.preview==before.preview or
            not score_gain(before,after)):
        return False
    if {b.y for b in after.blocks} not in ({7,8,9},{8,9}) or len(after.blocks)<5:
        return False
    if settle(after.blocks)!=after.blocks or 255 in mask(after.blocks):
        return False
    # Extra waves can clear even a nearly full bottom row. Both orders
    # must predict a low base or multiple clears before trusting a new deal.
    return all(not r.dead and r.cleared>0 and
               (all(b.y==9 for b in r.board) or r.cleared>=2)
               for r in (predictions['clear_then_rise'],predictions['rise_then_clear']))

def describe(move):
    b=move.block
    color={'orange':'Оранжевый','pink':'Розовый','green':'Зелёный','purple':'Фиолетовый','shell':'Ракушка'}.get(b.color,'Блок')
    arrow='→' if move.x>b.x else '←'
    return f'{color} × {b.w}   {arrow}   {abs(move.x-b.x)} кл.   ·   ряд {b.y+1}, столбец {b.x+1}'

class Controller:
    def __init__(self,source,adapter,store,notify,*,keep=False,version='unknown',decoder=parse,wait_limit=6.,poll=.36,rewards=True):
        self.source=source
        self.adapter=adapter
        self.rewards=rewards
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

    def stable(self,anchor=None,move=None):
        """Reacquire an occluded board without issuing another gesture."""
        post=move is not None
        outcomes=dict(self.model.outcomes(anchor,move)) if post else {}
        expect=bool(post and self.rewards and self.adapter is not None and
                    reward_expected(anchor,outcomes))
        seen=set()
        last_gain=peak_gain=0
        button=None
        attempted=0
        retry_at=0
        parked=False
        start=last_poll=time.monotonic()
        deadline=start+(self.cascade_limit if post else self.limit)
        hard_stop=start+max(120.,self.cascade_limit)
        last=None
        count=0
        since=start
        self.last_frame=None
        self.wait_info={'missing':0, 'unstable':0, 'changed':False}
        info=self.wait_info
        cause='начальное поле не распознано'
        while True:
            now=time.monotonic()
            if now-last_poll>5:
                raise StopRun('Пропуск наблюдений. Сеанс прерван')
            last_poll=now
            info['seconds']=round(now-start,2)
            if now>=deadline:
                break
            im=self.source.grab()
            f=self.decoder(im)
            self.last_frame=f
            if (now-start>3 and f.rect and not f.valid and not parked and
                    callable(getattr(type(self.adapter),'park',None)) and
                    any(w.startswith('Неясная клетка') for w in f.warnings)):
                self.adapter.park(f)
                parked=True
            if anchor and f.size!=anchor.size:
                raise StopRun('Изменился размер кадра')
            if post:
                # During a flash the cells can be unreadable but both counters visible.
                gain=score_gain(anchor,f) if f.rect and f.rect==anchor.rect else 0
                if gain==last_gain and gain>peak_gain:
                    peak_gain=gain
                    info['score_gain']=gain
                    deadline=min(hard_stop,now+self.cascade_limit)
                last_gain=gain
            if self.rewards and self.adapter is not None and not f.rect and attempted<2 and now>=retry_at:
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
                cause='после ОК поле не вернулось' if info.get('reward_ok') else 'рамка не вернулась'
                info['missing']+=1
            elif anchor and f.rect!=anchor.rect:
                cause='рамка смещена'
                info['missing']+=1
            elif not f.valid:
                cause=' · '.join(f.warnings[:2])
            elif post and f.key==anchor.key:
                cause='поле не изменилось'
            else:
                if post:
                    info['changed']=True
                # Reset the quiet period while points are still ticking up.
                key=(f.key,f.score,f.total) if post else f.key
                if last==key:
                    count+=1
                else:
                    count=1
                    last=key
                    since=now
                if post and count==2 and f.key not in seen:
                    seen.add(f.key)
                    info['positions']=len(seen)
                    deadline=min(hard_stop,now+self.cascade_limit)
                if count>=3:
                    if any(b.y==0 for b in f.blocks):
                        raise StopRun('Верхняя граница занята')
                    if 255 in mask(f.blocks) or settle(f.blocks)!=f.blocks:
                        cause='ряды ещё падают или заполнены'
                    elif not post:
                        guard(f)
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
                            cause='ожидание окончания каскада'
                        elif not matches and fresh_deal(anchor,f,outcomes):
                            if now-since>=3.0 and count>=6 and score_gain(anchor,f)==peak_gain:
                                guard(f)
                                info.update(fresh_deal=True,last='поле устойчиво после каскада')
                                return im,f
                            cause='проверяю новое заполнение поля'
                        else:
                            cause='результат не совпал с расчётом'
                info['last']=cause
                self.source.wait(.18)
                continue
            count=0
            last=None
            info['unstable']+=1
            info['last']=cause
            self.source.wait(.18)
        if post:
            raise StopRun(f'Ожидание {now-start:.1f} с · {cause}. Ход не повторялся')
        raise StopRun(f'Не удалось подтвердить поле · {cause}')

    def run(self,limit=30):
        db=self.store
        auto=self.adapter is not None
        if limit is not None and (type(limit) is not int or limit<1):
            raise ValueError('Недопустимый лимит')
        s=db.start("Автопилот" if auto else "Наблюдение",self.version)
        n=wave=0
        continuous=True
        try:
            im,f=self.stable()
            idx=db.event(s,f,"Исходное поле",0 if auto else None,0 if auto else None,save=auto)
            if self.wait_info.get('reward_ok'):
                db.event(s,f,'Награда · ОК',0,None,result=self.wait_info)
            if self.keep:
                db.crop(im,f,idx)
            last_seen=time.monotonic()
            while True:
                fc=db.report(s) if continuous else {}
                options=self.planner.choose(f,fc)
                choices=[c for c in options if not c.dead]
                self.notify(im,f,choices,n,wave if auto else None,s)
                if not auto:
                    while True:
                        self.source.wait(self.poll)
                        if time.monotonic()-last_seen>1800:
                            raise StopRun("Длинная пауза. Начните новую запись")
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
                    reason=f"Лимит достигнут · Ходы {n}  /  Волны {wave if continuous else 'не все учтены'}"
                    if self.receipts:
                        reason+=f'  /  Награды ОК {self.receipts}'
                    db.finish(s,reason,continuous)
                    return reason
                if not choices:
                    raise StopRun('Не найден безопасный сдвиг в пределах поиска')
                move=choices[0].move
                predictions={name:result for name,result in self.model.outcomes(f,move)}
                db.event(s,f,'План',n,wave,move,predictions)
                check=self.decoder(self.source.grab())
                if not check.valid:
                    _,check=self.stable(anchor=f)
                guard(check)
                if check.key!=f.key or check.size!=f.size:
                    raise StopRun("Поле изменилось до хода")
                if time.monotonic()-last_seen>20:
                    raise StopRun("Долгая пауза перед ходом")
                self.adapter.drag(check,move)
                n+=1
                self.source.wait(.55)
                try:
                    im,after=self.stable(anchor=f,move=move)
                except StopRun:
                    if self.last_frame is not None:
                        db.event(s,self.last_frame,'Ожидание прервано',n,None,move,predictions,self.wait_info)
                    raise
                last_seen=time.monotonic()
                if self.wait_info.get('reward_ok'):
                    db.event(s,after,'Награда · ОК',n,None,result=self.wait_info)
                if self.wait_info.get('fresh_deal'):
                    continuous=False
                    wave=None
                    idx=db.event(s,after,'Новое поле после очистки',n,None,move,predictions,self.wait_info)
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
                    raise StopRun("Ход не подтверждён моделью. Записано расхождение")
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

