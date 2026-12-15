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
    assert not view.go.isEnabled()
    view.tabs.setCurrentIndex(1)
    view.chart()
    assert 'Предпросмотров' in view.analysis.text()
    view.close()

