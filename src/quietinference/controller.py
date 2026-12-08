"""Pure controller logic; no macOS dependencies. All power values in watts."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Settings:
    target: float = 2500
    band: float = 250
    minimum: float = 8
    maximum: float = 40
    up: float = 1
    down: float = 2
    warmup: float = 120
    settle: float = 90
    high_hold: float = 15
    cool_hold: float = 45
    hot: float = 85
    emergency: float = 92
    activity: float = .20

    def validate(self):
        if not all(math.isfinite(x) for x in vars(self).values()):
            raise ValueError('Non-finite setting')
        if not (1 <= self.minimum <= self.maximum and 500 <= self.target <= 8000 and 50 <= self.band <= 1000 and self.band < self.target and 0 < self.up <= 5 and 0 < self.down <= 10 and self.warmup >= 30 and self.settle >= 30 and self.high_hold >= 5 and self.cool_hold >= 10 and 60 <= self.hot < self.emergency <= 95 and .05 <= self.activity <= .95):
            raise ValueError('Invalid controller settings')
        return self

@dataclass(frozen=True)
class Sample:
    rpm: float
    power: float
    active: float
    gpu_temp: float
    cpu_temp: float

class Controller:
    def __init__(self, settings, now):
        self.s = settings.validate()
        self.reset(now)

    def reset(self, now):
        self.last = now
        self.adjusted = now
        self.active_since = None
        self.high_since = self.cool_since = None
        self.filtered = None

    def step(self, now, cap, sample):
        """Returns (requested cap or None, explanatory status). Upward moves require
        uninterrupted GPU activity, a cool dwell, cap pressure and a settling period.
        No accumulated integral term: idle cannot wind up the controller."""
        s = self.s
        dt = now-self.last
        if dt < 0 or dt > 8:
            self.reset(now)
            dt = 0
        self.last = now
        if self.filtered is None:
            self.filtered = sample.rpm
        else:
            self.filtered += (1-math.exp(-dt/15))*(sample.rpm-self.filtered)
        t = max(sample.gpu_temp, sample.cpu_temp)
        def move(value, why):
            value=round(max(s.minimum,min(s.maximum,value)),3)
            if abs(value-cap)<.0005:
                return None, why+' · at bound'
            self.adjusted=now
            self.high_since=self.cool_since=None
            return value,why
        if t >= s.emergency:
            self.active_since=self.cool_since=None
            return move(s.minimum,'Temperature guard: minimum cap')
        if t >= s.hot:
            self.active_since=self.cool_since=None
            if now-self.adjusted>=15:
                return move(cap-s.down,'Temperature guard: reducing')
            return None,'Temperature guard: holding'
        if cap > s.maximum:
            return move(s.maximum,'Clamping to maximum')
        if cap < s.minimum:
            return None,'Below configured minimum; restart Auto to change'
        # Temperature guards above may reduce during idle; ordinary fan feedback freezes.
        if sample.active < s.activity or sample.power < 1:
            self.active_since=self.high_since=self.cool_since=None
            return None,'Idle / tool wait · cap frozen'
        if self.active_since is None:
            self.active_since=now
        if self.filtered > s.target+s.band:
            if self.high_since is None:
                self.high_since=now
        else:
            self.high_since=None
        # An increase must be useful: demand must approach the applied cap.
        if self.filtered < s.target-s.band and sample.rpm < s.target-s.band and sample.power >= .75*cap and t < s.hot-5:
            if self.cool_since is None:
                self.cool_since=now
        else:
            self.cool_since=None
        elapsed=now-self.adjusted
        if self.high_since is not None and now-self.high_since>=s.high_hold and elapsed>=max(30,s.settle/2):
            return move(cap-s.down,'Above RPM band · reducing')
        if now-self.active_since<s.warmup:
            return None,'Active warm-up · no increases'
        if elapsed<s.settle:
            return None,'Settling after adjustment'
        if self.cool_since is not None and now-self.cool_since>=s.cool_hold:
            return move(cap+s.up,'Sustained demand + quiet · increasing')
        if sample.power < .75*cap:
            return None,'Cap not binding · holding'
        return None,'Within band / waiting for sustained evidence'
