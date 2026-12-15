# SPDX-License-Identifier: GPL-3.0-only
import csv
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import time
import uuid
import cv2
from .memory import Memory,signature
from .stats import WaveModel
from .model import Block,board
from .vision import Frame

def dump(value):
    return json.dumps(value,ensure_ascii=False,default=asdict)

class ObservationStore(Memory):
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        super().__init__(path)
        if self.db.execute('pragma user_version').fetchone()[0]<2:
            if self.db.execute('select count(*) from observations').fetchone()[0]:
                self.backup(self.path.with_suffix('.v1.bak'))
            self.db.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS runs(
              id TEXT PRIMARY KEY, created REAL, source TEXT, version TEXT, calibration TEXT,
              result TEXT DEFAULT 'Прервано', complete INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS events(
              id INTEGER PRIMARY KEY, session TEXT, created REAL, move_index INT, wave_index INT,
              kind TEXT, blocks TEXT, preview TEXT, arrived TEXT, score INT, total INT,
              items TEXT, action TEXT, prediction TEXT, actual TEXT, rect TEXT);
            CREATE INDEX IF NOT EXISTS event_session ON events(session,id);
            PRAGMA user_version=2;
            COMMIT;""")
    def backup(self,path):
        if self.path.resolve()==Path(path).resolve():
            raise ValueError("Выберите другой файл")
        dest=sqlite3.connect(path)
        try:
            self.db.backup(dest)
        finally:
            dest.close()
    def start(self,source,version="unknown"):
        ident=uuid.uuid4().hex
        with self.db:
            self.db.execute("insert into runs(id,created,source,version,calibration) values (?,?,?,?,?)",
                            (ident,time.time(),source,version,'border-v2'))
        return ident
    def finish(self,s,result,complete=False):
        with self.db:
            self.db.execute("update runs set result=?,complete=? where id=?",(str(result),int(complete),s))
    def event(self,s,f,kind,m=None,w=None,move=None,forecast=None,result=None,arrived=None,save=False):
        now=time.time()
        blocks=[dict(asdict(b),id=f'{s[:8]}-{now}-{j}') for j,b in enumerate(f.blocks)]
        with self.db:
            cur=self.db.execute("insert into events values(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (s,now,m,w,kind,dump(blocks),dump(f.preview),dump(arrived),f.score,f.total,
                 dump(f.items),dump(move),dump(forecast),dump(result),dump(f.rect)))
            if save:
                self.db.execute("insert into observations values(?,?,?,?,?,?)",
                    (s,w,dump(f.preview),dump([asdict(b) for b in f.blocks]),f.score,now))
        return cur.lastrowid
    def report(self,s,limit=None):
        seq=self.seq(s)
        histories=[]
        meta=self.db.execute('select created,version from runs where id=?',(s,)).fetchone()
        if meta and meta[1]!='unknown':
            histories=[self.seq(a) for a, in self.db.execute(
                """select id from runs where complete=1 and created<? and version=? and
                (select max(created) from events where session=runs.id)<? order by created""",(*meta,meta[0]))]
        return WaveModel(limit).forecast(seq,histories)
    def import_watch(self,path):
        rows=[]
        for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
            data=json.loads(line)
            blocks=board(Block(**b) for b in data['blocks'])
            preview=signature(data['preview'])
            if not preview or not blocks:
                raise ValueError("Нет блоков или предпросмотра")
            board(Block(9,x,w) for x,w in preview)
            rows.append((Frame(blocks,preview,(),(),score=data.get('score')),data.get('time_ns')))
        s=self.start("Импорт watch")
        for f,ts in rows:
            self.event(s,f,'Кандидат',result=dict(time_ns=ts))
        self.finish(s,'Номера волн не подтверждены')
        return s
    def export(self,path):
        cur=self.db.execute("""select e.*,r.source,r.version,r.calibration,r.result,r.complete
                               from events e join runs r on r.id=e.session order by e.id""")
        names=[col[0] for col in cur.description]
        with open(path,'w',encoding='utf-8-sig' if str(path).endswith('.csv') else 'utf-8',newline='') as out:
            if str(path).endswith('.csv'):
                writer=csv.writer(out)
                writer.writerow(names)
                writer.writerows(cur)
            else:
                records=[]
                for row in cur:
                    item=dict(zip(names,row))
                    for k in ('blocks','preview','arrived','items','action','prediction','actual','rect'):
                        item[k]=json.loads(item[k])
                    records.append(item)
                legacy=[dict(zip(['session','wave_index','preview','blocks','score','created'],row)) for row in
                        self.db.execute('select * from observations where session not in (select id from runs)')]
                json.dump(dict(events=records,legacy=legacy),out,ensure_ascii=False,indent=2)
    def crop(self,im,frame,ident,mb=120,days=7):
        folder=self.path.parent/'frames'
        folder.mkdir(exist_ok=True)
        x,y,w,h=frame.rect
        ok,buf=cv2.imencode('.png',im[y:y+round(h*1.055),x:x+w])
        if ok:
            buf.tofile(str(folder/f'field-{ident}.png'))
        used=0
        for p in sorted(folder.glob('field-*.png'),key=lambda a:a.stat().st_mtime,reverse=True):
            st=p.stat()
            used+=st.st_size
            if time.time()-st.st_mtime>days*86400 or used>mb*1024**2:
                p.unlink()

