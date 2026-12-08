import os, sqlite3, tempfile, time, unittest
from datetime import datetime
from pathlib import Path
from quietinference.inference.omlx import parse_completion, snapshot, interval_metrics, OMLXMonitor

LINE='2026-12-08 18:47:26,177 - omlx.server - INFO - [-] - Chat completion: model=lmstudio-example-model, 1102 tokens in 55.92s (19.8 tok/s), prompt: 1548, finish_reason=stop, max_tokens=32768, request_max_tokens=None, stream_model_ttft=0.34s, stream_visible_ttft=0.35s'
CREATE='CREATE TABLE model_usage_hourly (timestamp_hour INTEGER,model_id TEXT,requests INTEGER,prompt_tokens INTEGER,completion_tokens INTEGER,cached_tokens INTEGER,prefill_seconds REAL,generation_seconds REAL,request_seconds REAL,timed_requests INTEGER, PRIMARY KEY(timestamp_hour,model_id)) WITHOUT ROWID'
class NativeTests(unittest.TestCase):
    def test_exact_user_log(self):
        stamp=datetime.strptime(LINE[:23],'%Y-%m-%d %H:%M:%S,%f').timestamp()
        m=parse_completion(LINE,stamp+1,100)
        self.assertEqual((m.kind,m.rate,m.tokens,m.output_tokens,m.total_seconds,m.ttft,m.visible_ttft,m.finish_reason),('omlx_reported',19.8,1548,1102,55.92,.34,.35,'stop'))
        self.assertAlmostEqual(m.mono,99)
    def test_tool_call(self):
        stamp=datetime.strptime(LINE[:23],'%Y-%m-%d %H:%M:%S,%f').timestamp()
        self.assertEqual(parse_completion(LINE.replace('finish_reason=stop','finish_reason=tool_calls'),stamp,0).finish_reason,'tool_calls')
    def test_cache_record_not_completion(self):
        self.assertIsNone(parse_completion('2026-12-08 18:46:52,603 - omlx.scheduler - INFO - [-] - Prefix cache restore for x: source=paged cached=1039 suffix=4'))
    def test_deltas(self):
        k=(3600,'model')
        old={k:(10,10000,5000,9000,10,250,260,10)}
        new={k:(12,12000,5500,10800,12,275,287,12)}
        result={m.kind:m for m in interval_metrics(old,new,4000,10,5)}
        self.assertEqual(result['omlx_prefill'].rate,100)
        self.assertEqual(result['omlx_decode'].rate,20)
        self.assertEqual(result['omlx_cache'].rate,90)
        self.assertEqual(result['omlx_prefill'].requests,2)
        self.assertEqual(interval_metrics(new,new,4005,15,5),[])
        self.assertEqual(interval_metrics(new,old,4010,20,5),[])
    def test_no_fake_prefill(self):
        k=(3600,'model')
        res=interval_metrics({}, {k:(1,100,10,100,.2,1,1.2,1)},4000,10,5)
        self.assertNotIn('omlx_prefill',[m.kind for m in res])
    def test_new_hour_multiple_models(self):
        k=(3600,'a')
        old={k:(1,100,20,0,1,2,3,1)}
        new=dict(old)
        new[(7200,'a')]=(1,50,20,0,1,2,3,1)
        new[(7200,'b')]=(1,40,20,0,2,2,4,1)
        vals={(m.model,m.kind):m.rate for m in interval_metrics(old,new,7205,10,5)}
        self.assertEqual(vals['a','omlx_prefill'],50)
        self.assertEqual(vals['b','omlx_prefill'],20)
    def test_readonly_and_wal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usage.sqlite3'
            conn=sqlite3.connect(p)
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute(CREATE)
            conn.execute('PRAGMA user_version=1')
            conn.commit()
            conn.execute('INSERT INTO model_usage_hourly VALUES (?,?,?,?,?,?,?,?,?,?)',(3600,'model',1,100,20,50,1,2,3,1))
            self.assertEqual(snapshot(p,4000),{})
            conn.commit()
            self.assertEqual(snapshot(p,4000)[3600,'model'][3],50)
            conn.close()
            absent=Path(d)/'missing.sqlite3'
            with self.assertRaises(sqlite3.Error):
                snapshot(absent,4000)
            self.assertFalse(absent.exists())
    def test_unknown_schema(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usage.sqlite3'
            conn=sqlite3.connect(p)
            conn.execute('PRAGMA user_version=2')
            conn.close()
            with self.assertRaises(ValueError):
                snapshot(p,4000)
    def test_tail_new_lines_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'lmstudio-omlx-test/logs/server.log'
            p.parent.mkdir(parents=True)
            line=datetime.now().strftime('%Y-%m-%d %H:%M:%S,%f')[:23]+LINE[23:]
            p.write_text(line+'\n')
            mon=OMLXMonitor(d)
            try:
                deadline=time.monotonic()+3
                while 'following' not in mon.status['log'] and time.monotonic()<deadline:
                    time.sleep(.02)
                self.assertEqual(mon.drain(),[])
                with p.open('a') as f:
                    f.write(line+'\n')
                deadline=time.monotonic()+3
                result=[]
                while not result and time.monotonic()<deadline:
                    time.sleep(.05)
                    result=mon.drain()
                self.assertEqual(len(result),1)
                self.assertEqual(result[0].rate,19.8)
            finally:
                mon.close()
                mon.thread.join(2)
if __name__=='__main__':
    unittest.main()
