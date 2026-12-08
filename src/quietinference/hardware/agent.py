"""Session-scoped GPU helper client and simulation."""

import os
import selectors
import subprocess
import time
from pathlib import Path


class Agent:
    def __init__(self, path: Path):
        self.p=subprocess.Popen(['/usr/bin/sudo','-n',str(path)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0)
        self.sel=selectors.DefaultSelector()
        self.sel.register(self.p.stdout,selectors.EVENT_READ)
        self.buf=b''
        try:
            self.original=self.read('READY')/1000
            self.cap=self.original
        except Exception:
            self.close()
            raise
    def read(self, expected):
        deadline=time.monotonic()+5
        while b'\n' not in self.buf:
            if not self.sel.select(max(0,deadline-time.monotonic())):
                raise RuntimeError('GPU helper timed out')
            b=os.read(self.p.stdout.fileno(),1024)
            if not b:
                raise RuntimeError('GPU helper exited')
            self.buf+=b
        line,self.buf=self.buf.split(b'\n',1)
        text=line.decode(errors='replace')
        if not text.startswith(expected+' '):
            raise RuntimeError(text)
        return int(text.split()[1])
    def command(self, cmd):
        self.p.stdin.write((cmd+'\n').encode())
        self.p.stdin.flush()
        self.cap=self.read('OK')/1000
        return self.cap
    def close(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        try:
            self.p.wait(timeout=7)
        except subprocess.TimeoutExpired:
            pass  # watchdog will restore; never SIGKILL
        self.sel.close()

class DemoAgent:
    original=75.
    cap=75.
    def command(self,cmd):
        if cmd.startswith('SET '):
            self.cap=int(cmd.split()[1])/1000
        elif cmd in ('RESTORE','QUIT'):
            self.cap=self.original
        return self.cap
    def close(self):
        pass
