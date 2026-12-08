"""Shared immutable performance measurements."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    wall: float
    mono: float
    kind: str
    rate: float | None = None
    model: str = ''
    tokens: int | None = None
    seconds: float | None = None
    ttft: float | None = None
    output_tokens: int | None = None
    total_seconds: float | None = None
    task: str = ''
    cached_tokens: int | None = None
    requests: int | None = None
    visible_ttft: float | None = None
    finish_reason: str = ''
    interval_seconds: float | None = None
