# SPDX-License-Identifier: GPL-3.0-only
"""Read-only CLI observer. Same guards, DB and crop quota as the desktop application."""
from pathlib import Path
from threading import Event
from .store import ObservationStore
from .backend import CaptureProvider,dpi,StopRun
from .runner import Controller,describe

def watch(folder,interval=.8,order='clear_then_rise'):
    dpi()
    db=ObservationStore(Path(folder)/'laguna.sqlite')
    source=CaptureProvider(Event())
    def notify(im,f,choices,n,w,s):
        print(s[:8],f.preview,describe(choices[0].move) if choices else '—',flush=True)
    try:
        print('Open the game within 6 seconds. Stop with F8.')
        source.wait(6,False)
        Controller(source,None,db,notify,keep=True,poll=interval).run()
    except StopRun as e:
        print(e)
    finally:
        db.close()

