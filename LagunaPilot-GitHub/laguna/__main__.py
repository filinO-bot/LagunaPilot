# SPDX-License-Identifier: GPL-3.0-only
import argparse,json,uuid,time
from dataclasses import asdict
from pathlib import Path
import cv2
from .vision import read,parse,annotate
from .solver import rank
from .memory import Memory,long_fraction

def report(frame,waves,pressure,depth,order):
    return rank(frame.blocks,waves,pressure,depth,order=order) if frame.valid else []

def main():
    p=argparse.ArgumentParser(description='Laguna Pilot')
    p.add_argument('--db',default='laguna.sqlite');p.add_argument('--order',choices=['clear_then_rise','rise_then_clear'],default='clear_then_rise');p.add_argument('--depth',type=int,default=2)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('analyze');a.add_argument('image');a.add_argument('--output',default='annotated.png')
    o=sub.add_parser('observe');o.add_argument('--session',default=None);o.add_argument('--score',type=int);o.add_argument('--index',type=int,required=True);o.add_argument('image')
    r=sub.add_parser('stats');r.add_argument('session')
    l=sub.add_parser('live');l.add_argument('--session',default=None);l.add_argument('--interval',type=float,default=4.0)
    w=sub.add_parser('watch');w.add_argument('--folder',default='captures');w.add_argument('--interval',type=float,default=.8)
    # The CLI live command is read-only. Autopilot is available only in the GUI.
    rr=sub.add_parser('replay');rr.add_argument('file')
    diag=sub.add_parser('diagnostics');diag.add_argument('file')
    args=p.parse_args()
    if args.command=='diagnostics':
        from .diagnostics import analyze_export
        print(json.dumps(analyze_export(json.loads(Path(args.file).read_text(encoding='utf-8'))),ensure_ascii=False,indent=2))
        return
    if args.command=='replay':
        from .replay import replay
        print(json.dumps(replay(args.file),ensure_ascii=False,indent=2))
        return
    mem=Memory(args.db)
    try:
        if args.command=='watch':
            from .watch import watch
            watch(args.folder,args.interval,args.order);return
        if args.command=='stats':print(json.dumps(mem.forecast(args.session),ensure_ascii=False,indent=2));return
        if args.command=='live':
            from .backend import CaptureProvider,dpi
            from threading import Event
            dpi()
            source=CaptureProvider(Event())
            session=args.session or str(uuid.uuid4());print('Session:',session,'Read-only. Ctrl+C to stop. Press Enter in console after each real wave to record it.')
            index=len(mem.seq(session));
            while True:
                input('Enter to capture after animation has stopped (q via Ctrl+C): ')
                import numpy as np
                time.sleep(max(.1,args.interval));a=source.grab();f=parse(a)
                if not f.valid:print('Rejected:',f.warnings);continue
                mem.record(session,index,f);forecast=mem.forecast(session);index+=1
                if forecast['forecast']:mem.register_prediction(session,index,forecast['forecast'][0])
                waves=[f.preview]+(forecast['forecast'] if forecast['trusted'] else [])
                ranked=report(f,waves,max(long_fraction(f.preview),forecast['pressure']),args.depth,args.order)
                print('Forecast:',forecast,'Best:',asdict(ranked[0]) if ranked else None)
                cv2.imwrite('annotated.png',annotate(a,f,ranked[0].move if ranked else None))
            return
        im=read(args.image);f=parse(im);print('Warnings:',f.warnings);print('Blocks:',[asdict(b) for b in f.blocks]);print('Preview:',f.preview)
        waves=[f.preview];pressure=long_fraction(f.preview)
        if args.command=='observe':
            session=args.session or str(uuid.uuid4());print('Session:',session)
            if not f.valid:return
            if args.index!=len(mem.seq(session)):raise ValueError('Index must be consecutive; start at 0')
            mem.record(session,args.index,f,args.score);fc=mem.forecast(session);print('Forecast:',fc)
            if fc['forecast']:mem.register_prediction(session,args.index+1,fc['forecast'][0])
            if fc['trusted']:waves+=fc['forecast']
            pressure=max(pressure,fc['pressure'])
        candidates=report(f,waves,pressure,args.depth,args.order)
        for c in candidates[:5]:print('Candidate:',asdict(c))
        if args.command=='analyze':
            ok,encoded=cv2.imencode('.png',annotate(im,f,candidates[0].move if candidates and not candidates[0].dead else None));
            if ok:encoded.tofile(args.output);print('Annotated:',args.output)
    except KeyboardInterrupt:print('\nStopped')
    finally:mem.close()
if __name__=='__main__':main()
