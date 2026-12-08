# Architecture

QuietInference is a standard-library Python/Tk application with one narrowly scoped native macOS helper. Keep the hardware boundary separate from UI and inference diagnostics.

## Components

| Module | Responsibility |
| --- | --- |
| `cli.py` | Validate platform and helper path, start the app, handle exit. |
| `controller.py` | Pure acoustic feedback logic and validated settings. No I/O or Tk. |
| `hardware/agent.py` | GPU helper protocol, readback and simulated agent. |
| `hardware/telemetry.py` | Parse macmon JSON, validate sensors, publish recent samples. |
| `inference/metrics.py` | Immutable performance event data model. |
| `inference/lmstudio.py` | Passive CLI diagnostic streams and parser. |
| `inference/omlx.py` | Read-only usage DB deltas and native completion-log tailer. |
| `ui/app.py` | Main Tk dashboard, cap commands, hardware history and lifecycle. |
| `ui/performance.py` | Performance-source controls, metric history and CSV export. |
| `ui/theme.py` | Shared dashboard colors. |
| `native/agent.c` | Privileged session protocol, AGX writes, lock and recovery. |

## Data flow

~~~text
macmon -> validated samples -> dashboard -> Controller -> GPU helper -> AGX
                                     |                       ^
                                     +---- manual control ---+
                                     |
                                     +---- hardware history / CSV

LM Studio CLI or oMLX logs + SQLite -> Metric events -> performance panel / CSV
~~~

The GUI and telemetry readers run as the normal user. Only the native helper is launched through sudo; it communicates via stdin/stdout and attempts restoration on session exit. No privileged GUI or background service is installed. The app starts in monitor mode.

The controller consumes only hardware samples and monotonic time. Inference events are observational, not control signals: completions and database flushes can lag actual phases. Missing telemetry prevents adaptive adjustments. The hardware cap is a setting read back from the driver, distinct from measured GPU draw.

## Development conventions

- Put new non-UI behavior in independently testable modules. Keep Tk out of hardware and inference parsers.
- Use relative imports within the package and absolute package imports in tests.
- Preserve source comments and safety checks when refactoring the helper or controller. Never disable Apple cooling.
- Use synthetic log fixtures, fake helpers and temporary SQLite databases. Do not commit raw logs, usage databases, credentials or model identifiers from a user's machine.
- Update the single version value in `src/quietinference/__init__.py` and changelog for releases. Package metadata and the GUI title read that version.
- Run `python -m unittest discover -s tests -v`; run the demo smoke test with a display or Xvfb. Real driver changes require separate testing on a Mac.

Setup builds the native executable into the ignored `build/` folder. Python installs in `.venv/` using editable mode. The Python package intentionally does not distribute a prebuilt privileged binary.
