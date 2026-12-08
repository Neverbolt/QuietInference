"""macmon sampling and validation, independent of the UI."""

import json
import math
import queue
import subprocess
import threading
import time

from ..controller import Sample


def number(v, lo, hi):
    if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or not lo<=v<=hi:
        raise ValueError('Missing or invalid sensor')
    return float(v)

def parse_metrics(d):
    fans=d['fans']
    if len(fans)!=2:
        raise ValueError('Expected two fan readings on 14-inch M4 Max')
    fans=sorted(fans,key=lambda f:f['name'])
    if len({f['name'] for f in fans})!=2:
        raise ValueError('Duplicate fan readings')
    rpm=[number(f['rpm'],0,12000) for f in fans]
    t=d['temp']
    return rpm, Sample(max(rpm),number(d['gpu_power'],0,300),number(d['gpu_active_ratio'],0,1),number(t['gpu_temp_avg'],0,120),number(t['cpu_temp_avg'],0,120))


class Telemetry:
    def __init__(self, path):
        self.q=queue.Queue(maxsize=1)
        self.error=None
        self.p=subprocess.Popen([path,'pipe','-i','2000'],stdout=subprocess.PIPE,text=True,bufsize=1)
        threading.Thread(target=self.run,daemon=True).start()
    def run(self):
        try:
            for line in self.p.stdout:
                try:
                    item=(time.monotonic(),parse_metrics(json.loads(line)))
                except (ValueError,TypeError,KeyError,AttributeError) as e:
                    self.error=str(e)
                    continue
                self.error=None
                try:
                    self.q.get_nowait()
                except queue.Empty:
                    pass
                self.q.put_nowait(item)
        finally:
            self.error='macmon exited; check Terminal output'
    def latest(self):
        try:
            return self.q.get_nowait()
        except queue.Empty:
            return None
    def close(self):
        if self.p.poll() is None:
            self.p.terminate()
