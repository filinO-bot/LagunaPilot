# SPDX-License-Identifier: GPL-3.0-only
import os
import sys
import json
import time
import threading
from dataclasses import replace
from pathlib import Path
from PySide6 import QtWidgets as Q
from PySide6.QtCore import Qt,QThread,Signal,QTimer
from PySide6.QtGui import QPixmap,QImage,QPainter,QColor,QIcon
from .runner import Controller,describe
from .backend import CaptureProvider,MouseAdapter,StopRun,dpi,f8_down
from .vision import parse,read,annotate,COLORS
from .store import ObservationStore
from .solver import Planner,features
from .diagnostics import phase_summary
from .model import Block,board
from .i18n import T,set_lang,get_lang

from .demo import example
LANGFILE='language'
HOME=(Path(os.environ.get('LOCALAPPDATA',Path.home())) if sys.platform=='win32' else Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local'/'share')))/'LagunaRosaAssistant'
STYLE="""
QWidget {background:#0b1927; color:#e3eff7; font:10pt 'Segoe UI'}
QLabel {background:transparent}
QLabel#title {font:700 19pt 'Segoe UI'; color:#f5fcff}
QLabel#section {font:600 10pt 'Segoe UI'; color:#6ae4cd}
QLabel#muted {color:#9eb5ca}
QLabel#info {background:#132a3e; border-radius:10px; padding:12px; font:11pt 'Segoe UI'}
QLabel#status {background:#16394a; border-radius:8px; color:#a8f0e6; padding:10px}
QPushButton,QSpinBox,QComboBox,QLineEdit {padding:8px 12px; background:#203b52; border:1px solid #31536b; border-radius:7px}
QPushButton:hover {background:#31536b}
QPushButton#start {background:#64dfc6; color:#072527; font-weight:bold; border:0; padding:11px}
QPushButton#start:hover {background:#86f4d9}
QPushButton#lang {padding:5px 11px}
QPushButton#lang:checked {background:#64dfc6; color:#072527; font-weight:bold; border:0}
QPushButton#stop {background:#873e50; font-weight:bold; border:0}
QPushButton:disabled,QPushButton#start:disabled,QPushButton#stop:disabled {background:#1c2d3c;color:#839aac}
QTabWidget::pane {border:0}
QTabBar::tab {padding:9px 17px; color:#a5bbd0; border-bottom:2px solid #284258}
QTabBar::tab:selected {color:#70e6d3; border-bottom:2px solid #70e6d3}
QPlainTextEdit,QTableWidget {background:#102538;border:1px solid #203f59; border-radius:7px; gridline-color:#214259}
QHeaderView::section {background:#1c3548;color:#cde1f0;padding:7px;border:none}
QCheckBox {padding:4px}
QToolTip {color:white;background:#1c3548}
"""

def label(text,style=''):
    obj=Q.QLabel(T(text))
    obj.setObjectName(style)
    obj.setWordWrap(True)
    return obj

def button(text,fn,style=''):
    obj=Q.QPushButton(T(text))
    obj.setObjectName(style)
    obj.clicked.connect(fn)
    return obj

def row(*items):
    layout=Q.QHBoxLayout()
    layout.setContentsMargins(0,0,0,0)
    for item in items:
        layout.addWidget(item)
    return layout

class Worker(QThread):
    viewed=Signal(object,object,object,int,object,str)
    status=Signal(str)
    def __init__(self,path,auto,browser,keep,limit,version,rewards,shells,lenient=False,restarts=0):
        super().__init__()
        self.restarts=restarts
        self.args=(path,auto,browser,keep,limit,version,rewards,shells,lenient)
        self.cancel=threading.Event()
        self.reason=''
    def run(self):
        db=source=None
        try:
            path,auto,browser,keep,limit,version,rewards,shells,lenient=self.args
            db=ObservationStore(path)
            source=CaptureProvider(self.cancel,browser)
            for n in range(6,0,-1):
                self.status.emit(f'Open the game board within {n} s   ·   F8 to cancel')
                source.wait(1,False)
            self.status.emit('Autopilot running   ·   F8 to stop' if auto else 'Observing')
            bot=Controller(source,MouseAdapter(source) if auto else None,db,self.viewed.emit,keep=keep,version=version,rewards=rewards,shells=shells,lenient=lenient,restarts=self.restarts)
            self.reason=bot.run(limit)
        except StopRun as e:
            self.reason=str(e)
        except Exception as e:
            self.reason=f'{type(e).__name__} · {e}'
        finally:
            if db:
                db.close()

class Main(Q.QMainWindow):
    def __init__(self,folder=HOME,lang=None):
        super().__init__()
        if lang is None:
            try:
                lang=(folder/LANGFILE).read_text().strip()
            except OSError:
                lang='en'
        set_lang(lang)
        self.path=folder/'laguna.sqlite'
        self.worker=None
        self.setWindowTitle(T('Laguna Pilot • Octopus Invasion')+' 0.10.0')
        # The controls column needs ~850 px; never smaller than that, never taller than the screen.
        room=Q.QApplication.primaryScreen().availableGeometry().height()-60
        self.resize(1000,max(850,min(950,room)))
        self.setMinimumSize(840,665)
        self.setStyleSheet(STYLE)
        root=Q.QWidget()
        self.setCentralWidget(root)
        body=Q.QVBoxLayout(root)
        body.setContentsMargins(22,14,22,16)
        title=label('Laguna Pilot','title')
        title.setWordWrap(False)
        sub=label('OCTOPUS INVASION     /     0.10.0','section')
        sub.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        self.langbtns={}
        for code,name in (('en','English'),('ru','Русский')):
            b=Q.QPushButton(name)
            b.setObjectName('lang')
            b.setCheckable(True)
            b.setChecked(get_lang()==code)
            b.setToolTip(T('Interface language'))
            b.clicked.connect(lambda checked=False,c=code:self.switch_lang(c))
            self.langbtns[code]=b
        body.addLayout(row(title,sub,*self.langbtns.values()))
        self.tabs=Q.QTabWidget()
        body.addWidget(self.tabs,1)
        live=Q.QWidget()
        self.tabs.addTab(live,T('Round'))
        cols=Q.QHBoxLayout(live)
        cols.setSpacing(20)
        cols.setContentsMargins(0,12,0,8)
        left=Q.QVBoxLayout()
        cols.addLayout(left,10)
        self.caption=label('','section')
        left.addWidget(self.caption)
        self.image=Q.QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setSizePolicy(Q.QSizePolicy.Ignored,Q.QSizePolicy.Ignored)
        left.addWidget(self.image,1)
        self.openbtn=button('Open frame',self.open_file)
        self.editbtn=button('Edit layout',self.correct)
        left.addLayout(row(self.openbtn,self.editbtn))
        controls=Q.QWidget()
        scroll=Q.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(Q.QFrame.NoFrame)
        scroll.setWidget(controls)
        cols.addWidget(scroll,11)
        right=Q.QVBoxLayout(controls)
        right.setContentsMargins(0,0,8,0)
        right.setSpacing(10)
        right.addWidget(label('BOARD STATE','section'))
        self.details=label('','info')
        right.addWidget(self.details)
        right.addWidget(label('MOVE OPTIONS   /   MODEL UNVERIFIED','section'))
        self.plan=label('','info')
        right.addWidget(self.plan)
        right.addWidget(label('CONTROLS','section'))
        self.target=Q.QComboBox()
        self.target.addItems([T('LagunaRosa.exe window'),T('Laguna Rosa tab in browser')])
        right.addWidget(self.target)
        self.limit=Q.QSpinBox()
        self.limit.setRange(1,1000)
        self.limit.setValue(1)
        self.version=Q.QLineEdit()
        self.version.setPlaceholderText(T('Game version, if known'))
        self.version.setMaxLength(32)
        self.unlimited=Q.QCheckBox(T('No limit'))
        self.unlimited.setToolTip(T('Until F8, end of round or a board check error'))
        self.unlimited.toggled.connect(self.enable)
        self.limit.setMinimumWidth(82)
        right.addLayout(row(label('Move limit'),self.limit,self.unlimited))
        right.addWidget(self.version)
        self.keep=Q.QCheckBox(T('Save board locally • 7 days, up to 1 GiB'))
        right.addWidget(self.keep)
        self.rewards=Q.QCheckBox(T('Press “OK” after a shell reward'))
        self.rewards.setChecked(True)
        right.addWidget(self.rewards)
        self.shells=Q.QCheckBox(T('Spend shells when stuck, up to 58,000 points'))
        self.shells.setToolTip(T('Only when there is no safe move. Golden shell first, then turquoise if golden does not fit. At most one until the next move. The music box is not used.'))
        right.addWidget(self.shells)
        self.restart=Q.QCheckBox(T('Restart after defeat'))
        self.budget=Q.QSpinBox()
        self.budget.setRange(1,99)
        self.budget.setSuffix(T(' coins'))
        self.restart.setToolTip(T('Windows, Russian game only. No boosters. Each new round uses one Octo coin. Set the maximum on the right.'))
        self.restart.toggled.connect(self.enable)
        if sys.platform=='win32':
            right.addLayout(row(self.restart,self.budget))
        self.lenient=Q.QCheckBox(T('Continue after unexpected cascades'))
        self.lenient.setToolTip(T('Accept a board the model did not predict when both score counters rose by the same amount'))
        self.lenient.setChecked(True)
        right.addWidget(self.lenient)
        right.addWidget(label('Switch to the game within 6 seconds and keep it in focus. Hold F8 to stop.','muted'))
        self.risk=Q.QCheckBox(T('I understand the Steam account ban risk'))
        self.target.currentIndexChanged.connect(self.risk_reset)
        self.risk.toggled.connect(self.enable)
        right.addWidget(self.risk)
        self.watch=button('Observe',lambda:self.start(False))
        self.go=button('Start autopilot',lambda:self.start(True),'start')
        right.addLayout(row(self.watch,self.go))
        right.addStretch()
        self.journal()
        self.tabs.currentChanged.connect(self.reload)
        self.status=label('Demo   ·   Control disabled','status')
        self.stop=button('Stop   F8',self.halt,'stop')
        bottom=row(self.status,self.stop)
        bottom.setStretch(0,1)
        body.addLayout(bottom)
        self.interrupt_timer=QTimer(self)
        self.interrupt_timer.setInterval(30)
        self.interrupt_timer.timeout.connect(self.poll_stop)
        self.enable()
        im=example()
        f=parse(im)
        self.showfield(im,f,Planner().choose(f) if f.valid else [],0,None,'SAMPLE')

    def journal(self):
        page=Q.QWidget()
        self.tabs.addTab(page,T('Log and waves'))
        lay=Q.QVBoxLayout(page)
        self.table=Q.QTableWidget(0,5)
        self.table.setHorizontalHeaderLabels([T(x) for x in ('Start','Mode','Moves','Waves','Result')])
        self.table.setSelectionBehavior(Q.QAbstractItemView.SelectRows)
        self.table.setEditTriggers(Q.QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(4,Q.QHeaderView.Stretch)
        self.table.setColumnWidth(0,145)
        self.table.setColumnWidth(1,155)
        self.table.setColumnWidth(2,65)
        self.table.setColumnWidth(3,70)
        self.table.itemSelectionChanged.connect(self.chart)
        lay.addWidget(self.table)
        lay.addWidget(label('SHARE OF CELLS IN 3–4 BLOCKS   /   LAST 80 PREVIEWS','section'))
        self.plot=Q.QLabel()
        self.plot.setFixedHeight(105)
        lay.addWidget(self.plot)
        self.analysis=label('Select a record','info')
        lay.addWidget(self.analysis)
        lay.addLayout(row(*(button(T(name),lambda checked=False,k=k:self.files(k)) for k,name in
                          [('jsonl','Import watch'),('json','Export JSON'),('csv','Export CSV'),('sqlite','Database copy')])))
        lay.addWidget(label(str(self.path),'muted'))

    def files(self,k):
        if k=='jsonl':
            p,_=Q.QFileDialog.getOpenFileName(self,T('Import records'),'','watch (*.jsonl)')
        else:
            p,_=Q.QFileDialog.getSaveFileName(self,T('Save'),'laguna-export.'+k,'*.'+k)
        if not p:
            return
        db=ObservationStore(self.path)
        try:
            if Path(p).resolve()==self.path.resolve():
                raise ValueError('Choose a different file')
            if k=='jsonl':
                db.import_watch(p)
                self.reload()
            elif k=='sqlite':
                db.backup(p)
            else:
                db.export(p)
            self.status.setText(T('Done   ·   '+Path(p).name))
        except Exception as e:
            self.status.setText(T(str(e)))
        finally:
            db.close()

    def reload(self,*args):
        if self.tabs.currentIndex()!=1:
            return
        db=ObservationStore(self.path)
        rows=db.db.execute("""select r.id,r.created,r.source,max(e.move_index),max(e.wave_index),r.result
                from runs r left join events e on e.session=r.id group by r.id order by r.created desc limit 200""").fetchall()
        db.close()
        self.table.setRowCount(0)
        for i,(s,t,src,m,w,res) in enumerate(rows):
            self.table.insertRow(i)
            for j,v in enumerate([time.strftime('%d.%m.%y  %H:%M',time.localtime(t)),src,m,w,res]):
                item=Q.QTableWidgetItem(T(str(v)) if v is not None else '—')
                item.setData(Qt.UserRole,s)
                item.setToolTip(item.text())
                self.table.setItem(i,j,item)
        if rows:
            self.table.selectRow(0)
        else:
            self.analysis.setText(T('Records will appear here after the first observation or autopilot run.'))

    def chart(self):
        i=self.table.currentRow()
        if i<0 or not self.table.item(i,0):
            return
        db=ObservationStore(self.path)
        db_seq=db.seq(self.table.item(i,0).data(Qt.UserRole))
        fc=db.report(self.table.item(i,0).data(Qt.UserRole))
        db.close()
        levels=fc['levels'][-80:]
        graph=QPixmap(754,100)
        graph.fill(QColor('#132a3e'))
        p=QPainter(graph)
        for j,v in enumerate(levels):
            p.fillRect(12+j*9,91-round(v*80),7,1+round(v*80),QColor('#fbc87b' if v>=.5 else '#54cebc'))
        p.end()
        self.plot.setPixmap(graph)
        phases=phase_summary(db_seq)
        chance=phases['after_long' if levels and levels[-1]>=.5 else 'after_short']
        label_risk=f'{chance:.0%}' if chance is not None and len(levels)>=10 else 'not enough data'
        info=fc['tests']
        ci=info.get('ci')
        band=f"{ci[0]:.0%} – {ci[1]:.0%}" if ci else 'not enough checks'
        self.analysis.setText(T(f"Previews  {len(fc['levels'])}     •     Candidate period  {fc['period'] or '—'}     •     95% CI  {band}\n"+
                              f"Long-wave rate after a similar wave    {label_risk}     •     Phase changes    {len(phases['change_points'])}\n"+
                              ('Forecast allowed for search' if fc['trusted'] else 'Period not confirmed. Series with gaps are excluded from independent validation.')))

    def load(self,path,caption):
        try:
            im=read(path)
            f=parse(im)
            self.showfield(im,f,Planner().choose(f) if f.valid else [],0,None,caption)
        except Exception as e:
            self.status.setText(T(str(e)))

    def open_file(self):
        name,_=Q.QFileDialog.getOpenFileName(self,T('Open screenshot'),'',T('Images')+' (*.png *.jpg *.jpeg *.bmp)')
        if name:
            self.load(name,'FILE   /   '+Path(name).name)
            self.status.setText(T('File for analysis   ·   Control disabled'))

    def correct(self):
        f=self.frame
        raw=dict(rect=f.rect,blocks=[[b.y,b.x,b.w,b.color] for b in f.blocks],preview=f.preview)
        result,ok=Q.QInputDialog.getMultiLineText(self,T('Edit frame'),T('Frame x, y, width, height in pixels. Blocks [row, column, length, color], zero-based.'),json.dumps(raw))
        if not ok:
            return
        try:
            data=json.loads(result)
            rect=tuple(map(int,data['rect']))
            parsed=parse(self.im,rect)
            if rect==f.rect:
                bs=board(Block(*b) for b in data['blocks'])
                preview=tuple(tuple(x) for x in data['preview'])
                board(Block(9,*v) for v in preview)
                if any(b.color not in COLORS and not (b.color=='shell' and b.w==1) for b in bs) or not bs or not preview:
                    raise ValueError('Check colors and geometry')
                parsed=replace(parsed,blocks=bs,preview=preview,warnings=())
            self.showfield(self.im,parsed,Planner().choose(parsed) if parsed.valid else [],0,None,'MANUAL CHECK')
            self.status.setText(T('Edit applies only to analysis of this frame'))
        except Exception as e:
            self.status.setText(T(str(e)))

    def showfield(self,im,f,choices,n,w,s):
        self.im,self.frame=im,f
        self.caption.setText(T(s if self.worker is None else f'SESSION  {s[:8]}     /     MOVES  {n}     WAVES  {w if w is not None else "—"}'))
        best=next((c.move for c in choices if not c.dead),None)
        pic=annotate(im,f,best)
        if f.rect:
            x,y,a,b=f.rect
            pic=pic[max(0,y-6):y+round(b*1.06),max(0,x-6):x+a+6]
        pic=pic.copy()
        self.pix=QPixmap.fromImage(QImage(pic.data,pic.shape[1],pic.shape[0],pic.strides[0],QImage.Format_BGR888))
        self.scale()
        vals=features(f.blocks)
        score=lambda x: '—' if x is None else str(x)
        self.details.setText(T(f'Round   {score(f.score)}      Total   {score(f.total)}      Blocks   {len(f.blocks)}\n'+
                         f'Headroom   {vals["headroom"]} rows      Moves   {vals["mobility"]}\n'+
                         f'Movable blocks    ×1   {vals["singles"]}      ×2   {vals["doubles"]}\n'+
                         'Items    '+'   /   '.join(map(score,f.items))+('   •   Shells up to 58,000' if self.shells.isChecked() else '   •   Locked')))
        self.plan.setText(T('\n'.join(describe(c.move) for c in choices[:3] if not c.dead) or ' · '.join(f.warnings[:2]) or 'No suitable move'))

    def scale(self):
        if hasattr(self,'pix') and not self.pix.isNull():
            self.image.setPixmap(self.pix.scaled(self.image.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.scale()
    def risk_reset(self,index):
        self.risk.setChecked(False)
        self.restart.setChecked(False)
        self.enable()
        self.risk.setText(T('I understand the account ban risk' if index else 'I understand the Steam account ban risk'))

    def enable(self,*args):
        active=self.worker is not None
        for obj in (*self.langbtns.values(),self.watch,self.risk,self.target,self.unlimited,self.rewards,self.shells,self.lenient,self.keep,self.version,self.openbtn,self.editbtn):
            obj.setEnabled(not active)
        native=self.target.currentIndex()==0 and sys.platform=='win32'
        self.restart.setEnabled(not active and native)
        self.budget.setEnabled(not active and native and self.restart.isChecked())
        if self.restart.isChecked():
            self.shells.setChecked(False)
        self.shells.setEnabled(not active and not self.restart.isChecked())
        self.limit.setEnabled(not active and not self.unlimited.isChecked())
        self.stop.setEnabled(active)
        self.go.setEnabled(not active and self.risk.isChecked())

    def start(self,auto):
        if self.worker or (auto and not self.risk.isChecked()):
            return
        w=Worker(self.path,auto,self.target.currentIndex()==1,self.keep.isChecked(),None if self.unlimited.isChecked() else self.limit.value(),self.version.text().strip() or 'unknown',self.rewards.isChecked(),auto and self.shells.isChecked(),self.lenient.isChecked(),
                 self.budget.value() if auto and self.restart.isChecked() else 0)
        self.worker=w
        self.enable()
        w.viewed.connect(self.showfield)
        w.status.connect(lambda t:self.status.setText(T(t)))
        w.finished.connect(self.done)
        self.interrupt_timer.start()
        self.showMinimized()
        w.start()

    def switch_lang(self,code):
        if self.worker or code==get_lang():
            self.langbtns[get_lang()].setChecked(True)
            return
        folder=self.path.parent
        try:
            folder.mkdir(parents=True,exist_ok=True)
            (folder/LANGFILE).write_text(code)
        except OSError:
            pass
        view=Main(folder,code)
        view.setGeometry(self.geometry())
        Q.QApplication.instance().view=view
        view.show()
        self.close()

    def poll_stop(self):
        if f8_down():
            self.halt()

    def done(self):
        self.interrupt_timer.stop()
        self.status.setText(T(self.worker.reason))
        self.worker.deleteLater()
        self.worker=None
        self.risk.setChecked(False)
        self.restart.setChecked(False)
        self.unlimited.setChecked(False)
        self.shells.setChecked(False)
        self.enable()
        self.showNormal()
        self.reload()
        Q.QApplication.beep()

    def halt(self):
        if self.worker:
            self.worker.cancel.set()
    def closeEvent(self,event):
        if self.worker:
            self.halt()
            event.ignore()
        else:
            event.accept()

def main():
    dpi()
    test='--self-test' in sys.argv
    if test:
        os.environ['QT_QPA_PLATFORM']='offscreen'
    app=Q.QApplication(sys.argv[:1])
    if test:
        from PySide6.QtGui import QFontDatabase
        for name in ('segoeui','segoeuib') if sys.platform=='win32' else ():
            QFontDatabase.addApplicationFont(f'C:/Windows/Fonts/{name}.ttf')
    if test:
        from tempfile import TemporaryDirectory
        tmp=TemporaryDirectory()
        view=Main(Path(tmp.name))
    else:
        view=Main()
    view.show()
    if test:
        app.processEvents()
        view.scale()
        from .reward import references,references_en
        assert len(references())==len(references_en())==6
        assert view.frame.valid and len(view.frame.blocks)==4
        assert not view.go.isEnabled() and not view.shells.isChecked()
        if len(sys.argv)>2:
            assert view.grab().save(sys.argv[2])
        QTimer.singleShot(50,app.quit)
    sys.exit(app.exec())

