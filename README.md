# QuietInference

**Tune GPU power for quieter local LLM inference on Apple Silicon.**

QuietInference combines manual GPU power limits, an adaptive acoustic controller, hardware history and LM Studio performance metrics in one local desktop dashboard. Built for a 14-inch MacBook Pro with M4 Max; hardware support is experimental.

## Features

- Manual GPU cap and readback, with session-scoped restoration.
- Workload-aware feedback control: fan RPM target, hysteresis, asymmetric steps and idle protection.
- Synchronized fan, GPU power and inference-throughput history, plus CSV export.
- Native oMLX completion logs and read-only SQLite usage statistics, or LM Studio CLI diagnostics.
- Hardware-free demo mode. No cloud services, fan overrides, or permanent privileged daemon.

## Getting started

Requirements for hardware mode: Apple Silicon macOS, Homebrew, Xcode Command Line Tools and administrator access for the GPU helper. Setup installs macmon and Python 3.13 with Tk, creates an isolated Python environment and builds the native helper.

~~~sh
git clone https://github.com/Neverbolt/QuietInference.git
cd QuietInference
./scripts/Setup.command
./scripts/Demo.command      # optional, simulated hardware
./scripts/Launch.command    # real hardware; administrator prompt
~~~

The scripts can also be opened from Finder. Start in macOS Automatic power mode and use the GUI's Monitor mode before applying a modest manual cap. The demo never accesses hardware.

**Updating from v0.3:** close QuietInference, run `git pull`, then run `./scripts/Setup.command` once. The launchers moved to `scripts/`; the native helper now builds into `build/`. Subsequent Python-only changes use the editable installation automatically.

For LM Studio, select **oMLX logs + DB** and click **Connect LM Studio**. Native oMLX metrics require no CLI or API key. The LM Studio CLI source is still available for other engines. See the [user guide](docs/user-guide.md) for rate definitions and limitations.

## Project layout

~~~text
QuietInference/
├── src/quietinference/
│   ├── cli.py             # entry point and session initialization
│   ├── controller.py      # pure acoustic control logic
│   ├── hardware/          # GPU helper client and macmon telemetry
│   ├── inference/         # shared metrics, LM Studio and oMLX readers
│   └── ui/                # Tk dashboard, graphs and shared theme
├── native/agent.c         # narrow privileged GPU helper
├── scripts/               # macOS setup, demo, launch and recovery
├── tests/                 # hardware-independent regression tests
├── docs/                  # user guide and architecture
├── pyproject.toml         # Python package and entry point
└── CHANGELOG.md
~~~

## Development

Python 3.10+ and Tk are needed for the GUI; the macOS setup uses Homebrew Python 3.13. On a development machine, no native build or admin access is required to exercise the controller, parsers or demo.

~~~sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
quietinference --demo
~~~

You can also use `python -m quietinference --demo`. For hardware mode, use the launch script; the entry point requires an explicit path to the native helper. Tk must be provided by your Python installation. Headless GUI testing on Linux uses Xvfb.

## Safety and compatibility

This project uses an **undocumented Apple GPU driver interface**. It is not a signed/notarized application, and actual M4 Max cap enforcement and the LM Studio bundled database schema still require physical-machine validation. The app does not change automatic fan control. Never run two GPU-cap utilities at the same time. Inspect the native helper before using administrator privileges.

If restoration fails, close QuietInference and run `./scripts/Recover.command`. If recovery also fails, stop inference and restart the Mac. See the [recovery details](docs/user-guide.md#recovery--security).

[User guide](docs/user-guide.md) · [Architecture](docs/architecture.md) · [Changelog](CHANGELOG.md)

## GPU target diagnostics

If the driver-reported GPU target changes during monitor-only operation, QuietInference does not treat that as a custom-cap conflict. The existing native write/recovery checks still require a stable pre-write baseline; a fluctuating target may prevent applying a custom cap. Run `./scripts/Inspect.command` with QuietInference closed to sample selected AGX properties directly through IOKit. The probe is read-only and does not request administrator privileges. Raw values are not proof of an enforceable power cap.
