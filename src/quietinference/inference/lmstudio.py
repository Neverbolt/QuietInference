"""Read-only LM Studio CLI diagnostics; never retains prompt or output text."""

import json
import math
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .metrics import Metric


def num(x, upper=1e12):
    if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= upper and math.isfinite(x):
        return float(x)
    return None


def count(x):
    n = num(x)
    return int(n) if n is not None and n.is_integer() else None

# Accept only recognized engine timing lines, not arbitrary generated text.
TIMING = re.compile(r'(?:llama_perf_context_print:|slot\s+print_timing:)\s*(?:id\s+\d+\s*\|\s*task\s+(?P<task>\d+)\s*\|\s*)?\s*(?P<phase>prompt eval|eval)\s+time\s*=\s*(?P<ms>\d+(?:\.\d+)?)\s*ms\s*/\s*(?P<n>\d+)\s*(?:tokens|runs)\s*\([^\r\n]*?(?P<rate>\d+(?:\.\d+)?)\s*tokens per second\s*\)', re.I)


def parse(line, source, wall=None, mono=None):
    try:
        event = json.loads(line)
    except (ValueError, TypeError):
        return []
    if not isinstance(event, dict):
        return []
    data = event.get('data', event)
    if not isinstance(data, dict):
        return []
    wall = time.time() if wall is None else wall
    mono = time.monotonic() if mono is None else mono
    model = data.get('modelIdentifier', '')
    model = model[:300] if isinstance(model, str) else ''
    if source == 'model' and data.get('type') == 'llm.prediction.output':
        s = data.get('stats')
        if not isinstance(s, dict):
            return []
        rate = num(s.get('tokensPerSecond'))
        ttft = num(s.get('timeToFirstTokenSec'))
        prompt = count(s.get('promptTokensCount'))
        out = count(s.get('predictedTokensCount'))
        total = num(s.get('totalTimeSec'))
        if all(v is None for v in (rate, ttft, prompt, out, total)):
            return []
        result = [Metric(wall, mono, 'reported', rate, model, prompt, None, ttft, out, total)]
        # NOT native prefill: cached tokens and non-prefill latency can distort it.
        if prompt is not None and prompt > 0 and ttft is not None and ttft >= .001:
            result.append(Metric(wall, mono, 'effective_prefill', prompt/ttft, model, prompt, ttft, ttft, out, total))
        return result
    if source == 'runtime' and data.get('type') == 'runtime.log':
        text = data.get('message')
    elif source == 'server' and data.get('type') == 'server.log':
        text = data.get('content')
    else:
        return []
    if not isinstance(text, str):
        return []
    result = []
    for match in TIMING.finditer(text):
        ms, n, rate = float(match['ms']), int(match['n']), float(match['rate'])
        if not math.isfinite(ms) or not math.isfinite(rate) or ms <= 0 or n <= 0:
            continue
        result.append(Metric(wall, mono, 'prefill' if match['phase'].lower().startswith('prompt') else 'decode', rate, model, n, ms/1000, task=match['task'] or ''))
    return result


def find_lms():
    for path in (shutil.which('lms'), str(Path.home()/'.lmstudio/bin/lms'), str(Path.home()/'.cache/lm-studio/bin/lms')):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


class Monitor:
    def __init__(self):
        self.q = queue.Queue(maxsize=2048)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.procs = set()
        self.status = {'model':'waiting for CLI', 'runtime':'waiting for CLI'}
        self.dropped = 0
        for source in self.status.copy():
            threading.Thread(target=self.worker, args=(source,), daemon=True).start()

    def worker(self, source):
        actual = source
        while not self.stop.is_set():
            cli = find_lms()
            if not cli:
                self.status[source] = 'lms not found (open LM Studio / run lms bootstrap)'
                self.stop.wait(10)
                continue
            cmd = [cli,'log','stream','--source',actual,'--json']
            if source == 'model':
                cmd += ['--filter','output','--stats']
            p = None
            began = time.monotonic()
            try:
                with self.lock:
                    if self.stop.is_set():
                        return
                    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', bufsize=1)
                    self.procs.add(p)
                self.status[source] = f'{actual}: listening (waiting for metrics)'
                for line in p.stdout:
                    if self.stop.is_set():
                        break
                    for metric in parse(line, actual):
                        self.status[source] = f'{actual}: receiving metrics'
                        try:
                            self.q.put_nowait(metric)
                        except queue.Full:
                            self.dropped += 1
                if not self.stop.is_set():
                    self.status[source] = f'{actual}: disconnected; retrying'
            except OSError:
                self.status[source] = f'{actual}: could not launch; retrying'
            finally:
                if p:
                    if p.poll() is None:
                        p.terminate()
                    try:
                        p.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait()
                    p.stdout.close()
                    with self.lock:
                        self.procs.discard(p)
            # Older versions may reject runtime; try server logs instead.
            if source == 'runtime' and actual == 'runtime' and time.monotonic()-began < 5:
                actual = 'server'
            self.stop.wait(5)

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
        with self.lock:
            for p in list(self.procs):
                if p.poll() is None:
                    try:
                        p.terminate()
                    except OSError:
                        pass
