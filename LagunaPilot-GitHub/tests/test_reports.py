# SPDX-License-Identifier: GPL-3.0-only
from laguna.demo import example
from pathlib import Path
import os
import json
import pytest
from laguna.diagnostics import analyze_export,phase_summary
from laguna.store import ObservationStore
from laguna.vision import read,parse

def test_phases():
    seq=[((0,1),)]*5+[((0,4),)]*6
    report=phase_summary(seq)
    assert report['after_short']==.2
    assert report['after_long']==1
    assert report['durations']==[(False,5),(True,6)]
    assert report['change_points']

def test_holdout():
    rows=[]
    for s in ('a','b'):
        for i in range(9):
            rows.append(dict(version='demo',session=s,blocks=[],preview=[[0,1]],kind='Сдвиг',wave_index=i,
                move_index=i,score=0,created=i,complete=1))
    assert not analyze_export({'events':rows[:9]})['by_version']['demo']['brier']
    report=analyze_export({'events':rows})['by_version']['demo']
    assert report['brier']['overall']['n']==8

def test_journal_offscreen(tmp_path):
    os.environ['QT_QPA_PLATFORM']='offscreen'
    from laguna.gui import Main,Q
    app=Q.QApplication.instance() or Q.QApplication([])
    f=parse(example())
    db=ObservationStore(tmp_path/'laguna.sqlite')
    s=db.start('Test')
    db.event(s,f,'Исходное поле',0,0,save=True)
    db.finish(s,'test')
    db.close()
    view=Main(tmp_path)
    view.show()
    app.processEvents()
    assert view.target.count()==2
    assert not view.keep.isChecked() and '1 GiB' in view.keep.text()
    assert not view.go.isEnabled()
    view.tabs.setCurrentIndex(1)
    view.chart()
    assert 'Previews' in view.analysis.text()
    view.close()



def test_capture_retention(tmp_path,monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import time
    db=ObservationStore(tmp_path/'history.sqlite')
    folder=tmp_path/'frames'
    folder.mkdir()
    sizes=[600,424,1,1]
    for i in range(4):
        (folder/f'field-{i}.png').write_bytes(b'test')
    real=Path.stat
    def fake_stat(path,*args,**kwargs):
        if path.parent==folder and path.stem in {f'field-{i}' for i in range(4)}:
            i=int(path.stem[-1])
            return SimpleNamespace(st_size=sizes[i]*1024**2,st_mtime=time.time()-i-10)
        return real(path,*args,**kwargs)
    with monkeypatch.context() as m:
        m.setattr(Path,'stat',fake_stat)
        m.setattr('laguna.store.cv2.imencode',lambda *a:(False,None))
        db.crop(example(),parse(example()),10)
    assert sorted(p.name for p in folder.iterdir())==['field-0.png','field-1.png']
    os.utime(folder/'field-1.png',(0,0))
    db.crop(example(),parse(example()),10)
    assert not (folder/'field-1.png').exists()
    db.close()
