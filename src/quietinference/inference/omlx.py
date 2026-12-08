"""Passive local oMLX monitoring. No HTTP, auth, or writes to engine data."""
import math
import queue
import re
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from .metrics import Metric

NUM = r'\d+(?:\.\d+)?'
COMPLETION = re.compile(
    rf'^(?P<stamp>\d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d,\d{{3}}) - omlx\.server - INFO - \[[^\]\r\n]*\] - Chat completion: '
    rf'model=(?P<model>[^,\r\n]{{1,300}}), (?P<out>\d+) tokens in (?P<total>{NUM})s \((?P<rate>{NUM}) tok/s\), prompt: (?P<prompt>\d+), finish_reason=(?P<finish>[\w-]+)(?P<rest>[^\r\n]*)$')

def parse_completion(line, wall=None, mono=None):
    m = COMPLETION.fullmatch(line.rstrip('\r\n'))
    if not m:
        return None
    wall = time.time() if wall is None else wall
    mono = time.monotonic() if mono is None else mono
    try:
        stamp = datetime.strptime(m['stamp'], '%Y-%m-%d %H:%M:%S,%f').timestamp()
    except ValueError:
        return None
    # Use the actual completion timestamp, not the tail reader's poll time.
    if not (wall-86400 <= stamp <= wall+5):
        return None
    def ttft(key):
        x = re.search(rf', {key}=({NUM})s(?:,|$)', m['rest'])
        return float(x[1]) if x else None
    rate, total = float(m['rate']), float(m['total'])
    if not math.isfinite(rate) or not math.isfinite(total):
        return None
    return Metric(stamp, mono+(stamp-wall), 'omlx_reported', rate, m['model'], int(m['prompt']),
                  ttft=ttft('stream_model_ttft'), output_tokens=int(m['out']), total_seconds=total,
                  visible_ttft=ttft('stream_visible_ttft'), finish_reason=m['finish'])

FIELDS = 'requests,prompt_tokens,completion_tokens,cached_tokens,prefill_seconds,generation_seconds,request_seconds,timed_requests'
def snapshot(path, wall):
    # Never create or migrate a database; use SQLite's committed WAL-aware read view.
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.2)) as db:
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA user_version').fetchone()[0] != 1:
            raise ValueError('unsupported usage schema')
        rows = db.execute('SELECT timestamp_hour,model_id,'+FIELDS+' FROM model_usage_hourly WHERE timestamp_hour >= ?', (int(wall)-10800,)).fetchall()
    result = {}
    for hour, model, *v in rows:
        if (isinstance(hour,int) and isinstance(model,str) and len(model)<=1024 and
            len(v)==8 and all(isinstance(x,(int,float)) and math.isfinite(x) and x>=0 for x in v) and v[3]<=v[1]):
            result[(hour,model)] = tuple(v)
    return result

def interval_metrics(old,new,wall,mono,elapsed):
    """Newly committed aggregate counters, not instantaneous or per-request timing."""
    totals={}
    # A reset/removed bucket invalidates this interval. Older expired buckets are fine.
    if any(k not in new and k[0]>=wall-10800 for k in old):
        return []
    for key,v in new.items():
        before=old.get(key,(0,)*8)
        d=tuple(a-b for a,b in zip(v,before))
        if any(x<0 for x in d) or d[3]>d[1] or (d[0]==0 and any(d[1:])):
            return []
        if not d[0]:
            continue
        model=key[1]
        totals[model]=tuple(a+b for a,b in zip(totals.get(model,(0,)*8),d))
    result=[]
    for model,(n,prompt,out,cached,pre,gen,req,timed) in totals.items():
        common=dict(cached_tokens=int(cached),requests=int(n),output_tokens=int(out),interval_seconds=elapsed)
        if pre>0 and prompt>cached:
            result.append(Metric(wall,mono,'omlx_prefill',(prompt-cached)/pre,model,int(prompt-cached),pre,**common))
        if gen>0 and out>0:
            result.append(Metric(wall,mono,'omlx_decode',out/gen,model,int(out),gen,**common))
        # Separate cache rate, even on entirely cached requests/no timing.
        if prompt>0:
            result.append(Metric(wall,mono,'omlx_cache',100*cached/prompt,model,int(prompt),**common))
    return result

class OMLXMonitor:
    def __init__(self,root=None):
        self.root=Path(root) if root is not None else Path.home()/'.lmstudio/.internal/temp'
        self.q=queue.Queue(maxsize=2048)
        self.stop=threading.Event()
        self.dropped=0
        self.status={'log':'oMLX: looking for server log','db':'usage DB: waiting'}
        self.thread=threading.Thread(target=self.worker,daemon=True)
        self.thread.start()
    def emit(self,m):
        try:
            self.q.put_nowait(m)
        except queue.Full:
            self.dropped+=1
    def worker(self):
        f=None
        path=None
        identity=None
        partial=b''
        old=None
        db_id=None
        previous=0
        next_db=0
        try:
            while not self.stop.is_set():
                try:
                    candidates=[]
                    for p in self.root.glob('lmstudio-omlx-*/logs/server.log'):
                        try:
                            candidates.append((p.stat().st_mtime_ns,p))
                        except OSError:
                            pass
                    if not candidates:
                        raise FileNotFoundError()
                    chosen=max(candidates)[1]
                    st=chosen.stat()
                    ident=(st.st_dev,st.st_ino)
                    if path!=chosen or identity!=ident or f is None or st.st_size<f.tell():
                        if f:
                            f.close()
                        f=chosen.open('rb')
                        f.seek(0,2)
                        path=chosen
                        identity=ident
                        partial=b''
                        old=None
                        db_id=None
                        next_db=0
                        self.status['log']='oMLX: following '+path.parent.parent.name+' (new completions)'
                    data=f.read(262144)
                    if data:
                        lines=(partial+data).split(b'\n')
                        partial=lines.pop()
                        if len(partial)>262144:
                            partial=b''
                        wall,mono=time.time(),time.monotonic()
                        for line in lines:
                            m=parse_completion(line.decode('utf-8','replace'),wall,mono)
                            if m:
                                self.emit(m)
                                self.status['log']='oMLX: receiving completion metrics'
                    now=time.monotonic()
                    if now>=next_db:
                        next_db=now+5
                        dbpath=path.parent.parent/'usage.sqlite3'
                        wall=time.time()
                        try:
                            ds=dbpath.stat()
                            di=(ds.st_dev,ds.st_ino)
                            new=snapshot(dbpath,wall)
                            if di!=db_id:
                                old=None
                            if old is not None:
                                for m in interval_metrics(old,new,wall,now,now-previous):
                                    self.emit(m)
                            self.status['db']='usage DB: tracking committed deltas (5s polls)'
                            old=new
                            db_id=di
                            previous=now
                        except (OSError,sqlite3.Error,ValueError):
                            self.status['db']='usage DB: unavailable/schema mismatch; log monitoring continues'
                            # Keep last successful snapshot on transient errors; elapsed interval reflects gap.
                except OSError:
                    if f:
                        f.close()
                        f=None
                    path=None
                    identity=None
                    old=None
                    db_id=None
                    self.status['log']='oMLX: waiting for LM Studio server log'
                    self.status['db']='usage DB: waiting'
                self.stop.wait(1)
        finally:
            if f:
                f.close()
    def drain(self):
        result=[]
        for _ in range(2048):
            try:
                result.append(self.q.get_nowait())
            except queue.Empty:
                break
        return result
    def close(self):
        self.stop.set()
