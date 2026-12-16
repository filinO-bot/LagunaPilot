# SPDX-License-Identifier: GPL-3.0-only
"""Offline transition checks and conditional A/B experiments. No Windows input."""
import json
from dataclasses import asdict
from pathlib import Path
from .model import Block,Move,board,apply
from .vision import Frame
from .solver import TransitionModel,Weights,rank,features
from .memory import long_fraction

def frame(data):
    return Frame(board(Block(b['y'],b['x'],b['w'],b['color']) for b in data['blocks']),
                 tuple(tuple(p) for p in data['preview']),(),())

def verify_record(steps):
    report=[]
    for prev,nxt in zip(steps,steps[1:]):
        if nxt.get('kind') in ('Золотая ракушка','Бирюзовая ракушка'):
            report.append(dict(matches=[],item=nxt['kind']))
            continue
        a=nxt['action']
        move=Move(Block(**a['block']),a['x'])
        matches=TransitionModel().verify(frame(prev),move,frame(nxt))
        report.append(dict(matches=matches,same_preview=prev['preview']==nxt['preview'],
                           score_change=nxt['score']-prev['score'] if None not in (prev['score'],nxt['score']) else None))
    return report

def compare(initial,waves,order):
    # Conditional experiments assume the same arrivals under alternative moves.
    result={}
    for name,weights in [('height',Weights(stock=0,fit=0)),('reserve',Weights()),('greedy',None)]:
        bs=initial
        cleared=0
        moves=[]
        reason='end_of_data'
        for j,w in enumerate(waves):
            options=rank(bs,[w],long_fraction(w),weights=weights or Weights())
            if weights is None:
                options.sort(key=lambda c:(c.dead,-c.cleared))
            if not options:
                reason='no_moves'
                break
            pick=options[0]
            if order!='clear_then_rise':
                options=rank(bs,[w],long_fraction(w),order=order,weights=weights or Weights())
                pick=min(options,key=lambda c:(c.dead,-c.cleared)) if weights is None else options[0]
            if pick.dead:
                reason='predicted_loss'
                break
            bs=pick.after
            cleared+=pick.cleared
            moves.append(asdict(pick.move))
        result[name]=dict(waves=len(moves),cleared=cleared,stop=reason,moves=moves,
                          headroom=features(bs)['headroom'],items=0)
    return result

def replay(path):
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    if isinstance(data,dict):
        # Every run is separate, even on the same date.
        groups={}
        for row in data['events']:
            if row['kind'] in ('Золотая ракушка','Бирюзовая ракушка'):
                groups.setdefault(row['session'],[]).append(row)
            elif row['kind'] in ('Исходное поле','Сдвиг','Новое поле после очистки','Поле восстановлено') and row['move_index'] is not None:
                groups.setdefault(row['session'],[]).append(row)
    else:
        groups={'sample':data}
    results={}
    for name,steps in groups.items():
        checks=verify_record(steps)
        item={'observed':checks}
        continuous=all(v.get('kind') in (None,'Исходное поле','Сдвиг') for v in steps)
        if continuous and checks and all(c['matches'] and not any(k=='no_rise' or k.startswith('refill_') for k,v in c['matches']) for c in checks):
            waves=[frame(v).preview for v in steps[:-1]]
            item['counterfactual']={order:compare(frame(steps[0]).blocks,waves,order)
                for order in ('clear_then_rise','rise_then_clear')}
        results[name]=item
    return results

