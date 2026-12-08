# Changelog

## 0.3.1 — Project organization

- Adopt a standard `src/` Python package, editable installation and console entry point.
- Separate GUI, hardware access, inference readers and shared metric models.
- Move launch scripts to `scripts/`, native source to `native/`, tests to `tests/`, and documentation to `docs/`.
- Build the helper into an ignored `build/` directory and isolate Python in `.venv/`.
- Expand compact compound statements for readability; add CLI and demo regression coverage.
- Preserve the v0.3 controller, native helper, and metric definitions. No hardware compatibility claim is added.

## 0.3 — Native oMLX metrics

- Read native completion logs and SQLite usage deltas without authentication.
- Plot reported generation rate, interval decode/prefill throughput, cache hit rate and TTFT.
- Retain the LM Studio CLI source.

## 0.2 — LM Studio integration

- Add completed-prediction statistics, runtime timings, synchronized performance graph and CSV export.

## 0.1 — Initial prototype

- Manual GPU caps, acoustic feedback with idle protection, hardware graphs and recovery helper.
