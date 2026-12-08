# User guide — QuietInference

For a 14-inch MacBook Pro with M4 Max running LM Studio. The GUI is a local Python/Tk desktop window; the small C helper is compiled on your Mac. No app signing, background daemon, network server, kernel extension, SIP change, or fan writes. This is a source distribution, not a precompiled/notarized .app.

## New in 0.3: native oMLX monitoring

The default performance source is now **oMLX logs + DB**. Select it and click
**Connect LM Studio**. No `lms` command, private token, port or HTTP connection
is needed. The older LM Studio CLI source is still selectable when disconnected.

The reader looks under `~/.lmstudio/.internal/temp/lmstudio-omlx-*/logs/server.log`,
selects the most recently modified log, and tails new entries (not the historical
log). It polls every second and follows a newly selected log or rotated file from
its end. Entries written before attachment or during a switch may be missed.
If multiple oMLX instances run at once, only the most recently modified log is
followed. The model identifier may be an opaque LM Studio hash.

- **oMLX request decode:** exact `tok/s` value reported in the completion log,
  plus model and visible TTFT, prompt/output token counts, elapsed request time
  and finish reason. Points use the log timestamp (local Mac time).
- **DB interval decode:** newly committed completion tokens divided by newly
  committed generation seconds, per model.
- **DB interval prefill:** newly committed (prompt tokens minus cached tokens)
  divided by newly committed prefill seconds, per model. The reported timing
  is oMLX's serving-phase accounting, not isolated GPU kernel timing.
- **DB interval cache hit:** newly committed cached prompt tokens as a percentage
  of newly committed prompt tokens. No prefill point for all-cache or missing
  timing intervals. No estimates from unrelated prefix restore lines.

The reader opens `usage.sqlite3` alongside the log's parent directory in SQLite
read-only/query-only mode, using a short timeout and the normal committed WAL
view. It expects upstream schema version 1 (`model_usage_hourly`); an unknown
schema or unreadable DB leaves log monitoring working. The first snapshot is a
baseline; no historical aggregate is treated as new inference. Subsequent reads
are every five seconds; upstream oMLX normally flushes every five seconds, so
points can be delayed or combine several completed requests. The rates are
weighted by the recorded phase durations, not divided by five seconds. Counter
resets re-baseline without a rate. On a database/file switch, a fresh baseline
is taken. No instantaneous token-by-token or per-request prefill rate is claimed.
The CSV includes units, cache token counts, request counts, visible TTFT, finish
reason and poll interval. Different models may appear on the same plot; CSV has
full IDs. The power controller remains GPU-activity based; the performance data
are observational only. Concurrent requests and delayed DB flushes make it
unsafe to infer phase transitions from these sources alone.

No prompt text, generated text, raw logs or credentials are retained or sent.
Sources: https://github.com/jundot/omlx/blob/main/docs/usage-analytics.md and
https://github.com/jundot/omlx/blob/main/omlx/usage_history.py .

Tests for 0.3: 29 unit tests passed, including the supplied completion format,
cache-adjusted deltas, no-new-request intervals, reset handling, read-only WAL
visibility, schema mismatch and new-line monitoring. The Tk demo and CSV export
passed a Linux/Xvfb smoke test. The actual bundled database schema and hardware
interface still need verification on your Mac.

## Setup and first launch

1. Clone the repository (or extract its ZIP) to a normal folder such as `~/Applications/QuietInference`. Keep its files together. Inspect `native/agent.c`, `src/quietinference/ui/app.py`, and `src/quietinference/controller.py` before using administrator access.
2. Install Homebrew if you do not have it (https://brew.sh). Open `scripts/Setup.command` in Finder or run `bash scripts/Setup.command` from the extracted directory. If prompted to install Apple's Command Line Tools, complete that and repeat setup. Setup installs macmon, Python 3.13 and Tk via Homebrew, creates an editable package installation in .venv, and builds the helper in build/. Nothing is downloaded or installed at runtime by the app itself.
3. Optional: open `scripts/Demo.command` to see the GUI and simulated telemetry without any administrator access or hardware writes. The simulated thermal response is illustrative, not a prediction for your Mac.
4. Set macOS energy mode to **Automatic**, plug in your Mac, stop other GPU power-cap utilities, and leave fan control to Apple. Open `scripts/Launch.command` and type your administrator password in Terminal (it will not echo). The GUI starts in Monitor mode without writing the cap.
5. If Finder blocks the launcher, run it directly in Terminal: `cd ~/Applications/QuietInference` (or your actual extraction path) then `bash scripts/Launch.command`. If executability was lost when extracting, `bash scripts/Setup.command` and `bash scripts/Launch.command` still work.

## Use with LM Studio

- Run your usual model. Note tokens/sec in LM Studio and fan RPM in QuietInference. First measure a sustained baseline in Automatic (and separately in Low Power, with QuietInference closed).
- Apply **20 W** manually as an initial experiment. Compare the measured GPU draw and generation speed with the baseline. Keep the workload, model, context length, and room temperature as comparable as possible. Let each setting settle for several minutes. Try 15, 20, 25, 30 W as appropriate; they are illustrative, not validated M4 Max acoustic presets. A cap above the workload's actual draw may have no effect. If 20 W is already loud, try lower.
- To use Adaptive mode, set the requested watts to the cap you found comfortable (if no manual cap is applied), target RPM, min/max cap, and then Start / restart adaptive. Default 2,500 RPM is an experimental noise preference, not a fan safety limit. The faster of the two fans is used for control. If their normal minimum is above the target, increase the target. An RPM is a proxy for loudness, not a dB measurement.
- The cap line is the verified AGX setting; the GPU draw is a separate measurement from macmon. The original driver cap is displayed with an asterisk when no custom cap is being managed and omitted from the graph to keep the watt scale useful. Both fan lines use the left RPM axis; both GPU lines use the right W axis. Select a 5/15/30/60 minute history view and export collected data as CSV. Sampling is nominally every 2 seconds.
- Pause holds the current cap. Restore original / stop restores the initial GPU cap. Quit also attempts restoration. Do not switch macOS power modes while controlling the cap; an external cap change stops adaptive operation. Restart the application to capture a new baseline if you switch modes.

## Adaptive controller

Defaults: target 2,500 RPM, +/-250 RPM deadband, 8–40 W (clamped to the initial driver cap), +1 W / -2 W steps, 120 s uninterrupted active warm-up, 90 s settling before increases. Settings are editable and only applied when you click Start / restart adaptive. The controller does not use a PID integral term.

- Fan feedback is exponentially smoothed (15 s time constant). A decrease requires 15 s above the upper band and at least 45 s since the previous adjustment with default settings. Increases require 45 s of quiet evidence, the full settling period, and sustained GPU activity. Actual and filtered RPM must both be below the lower band to increase.
- GPU-active residency must be at least 20% and power at least 1 W; any observed idle sample clears the continuous-activity timer and both dwell timers. During LM Studio tool waits the cap stays unchanged; once inference resumes, the 120 s warm-up begins again. Brief gaps within one two-second sample might not be observed. GPU activity is system-wide, not a direct LM Studio state signal.
- An increase additionally requires measured GPU draw >=75% of the current cap. This avoids escalating an already nonbinding budget. This is a conservative heuristic, not a token throughput optimizer. For memory-bound or highly intermittent inference, the controller may correctly hold a low cap or never ramp up; use manual testing to determine the best performance point.
- In Adaptive mode only, CPU or GPU average >=85 C triggers step-downs (at least 15 s apart); >=92 C requests the minimum cap. These are conservative tuning choices, not Apple's thermal limits. Average temperatures are not hotspot readings. Manual mode doesn't enforce these extra guards; Apple thermal protections and automatic fans remain untouched in every mode.
- If telemetry goes stale for over 6 seconds, adaptive stops, and the last cap is held; manually restart adaptive after data resumes. No upward change is made from missing samples. The controller cannot guarantee a particular fan speed, e.g. if CPU or memory heat dominates.

## Recovery / security

This version uses only the undocumented GPU-specific AGX `SetMaxGPUAbsolutePower` property, not the CLPC package fallback. The helper requires a single matching AGX service and a numeric original power cap (1–300 W). A requested cap is never above the original. Each write must read back the exact milliwatt value; a rejected write stops the helper and attempts restoration. There is no promise that an accepted setting is a physically enforced limit: compare actual GPU power under sustained load.

The GUI and macmon run as your normal user. The helper runs as root only for the application session, over stdin/stdout, and accepts only GET, SET milliwatts, RESTORE and QUIT. It uses a root-only lock and a same-boot recovery record under `/var/run`. On normal exit, pipe closure, a catchable termination signal, or 20 seconds without commands, it attempts to restore the saved original cap. Abrupt termination of the helper itself (e.g. SIGKILL), driver failure, sleep, or OS updates can prevent automatic recovery. If the application reports an error, close it and run `scripts/Recover.command` (or `bash scripts/Recover.command`). It can restore a saved same-boot original cap if the helper was interrupted. If that fails, stop inference and restart the Mac; check that power and performance have returned to normal. No persistent power settings are intentionally changed. Never use another GPU cap utility simultaneously.

## Verification status

- 11 unit tests passed for telemetry validation, idle/warm-up, deadband, ramp rate, cap bounds, temperature guard and sample gaps.
- GUI smoke test passed under Linux/Xvfb using simulated telemetry and a simulated GPU helper, including manual apply, adaptive, chart drawing, pause and restore.
- Python syntax and shell syntax checked.
- The C helper has not been hardware-tested in this Linux environment. M4 Max compatibility is not confirmed, and the private interface may vary by macOS release. First test monitoring and a modest manual limit, not unattended adaptive operation. No measured M4 Max performance or acoustic data are included.

Run logic tests on your Mac after setup with:

```sh
.venv/bin/python -m unittest discover -s tests -v
```

## References

- GPU interface: https://github.com/maderix/apple-gpu-dvfs (private AGX property documentation; this project uses its own narrow helper, not the upstream CLI or its fallback).
- Telemetry schema and install: https://github.com/vladkens/macmon
- Tk for Homebrew Python: https://formulae.brew.sh/formula/python-tk@3.13

## v0.2 — LM Studio performance monitoring

The existing GPU helper and adaptive controller are unchanged. The older CLI option (select **LM Studio CLI** instead of the default oMLX source) runs
unprivileged and does not send prompts, alter LM Studio configuration, start its HTTP
server, or change the power controller's inputs. Start LM Studio, then click **Connect LM Studio**.
Use LM Studio 0.3.26 or newer. The CLI is discovered in PATH, `~/.lmstudio/bin/lms`,
or the legacy cache path. If unavailable, open LM Studio and bootstrap its CLI as
explained in https://lmstudio.ai/docs/cli. No new Python packages are needed.

The panel subscribes locally to `lms log stream --source model --filter output --stats --json`
and `lms log stream --source runtime --json`. The latter is supported by current open-source
CLI code; older versions may not support it, in which case the app tries `--source server --json`.
The model log can include generated text and runtime/server logs can contain sensitive
content. QuietInference reads them transiently but retains only recognized numeric timing
fields, model identifiers and runtime task IDs. No raw lines, prompts or output text are
saved, displayed or transmitted by QuietInference. Click Stop monitoring to disconnect.
Streams reconnect on exit; listening means a CLI process is running, not that timing events
have been confirmed. A receiving-metrics status confirms parsed events.

Measurements are distinct:

* **LM reported**: `tokensPerSecond` directly from completed prediction stats. This is LM
  Studio's reported throughput, not necessarily pure decode throughput; runtime and version
  may affect the definition. Also displays prompt and output token counts, TTFT and total time.
* **Native decode**: runtime `eval time` timing, in tokens/s, when recognized.
* **Native prefill**: runtime `prompt eval time` timing, in tokens/s, when recognized.
  Supports observed llama.cpp timing formats. Other formats, including MLX variants, may
  not provide native phase timing through these streams. Missing values remain blank.
* **Effective prompt/TTFT**: total reported prompt tokens divided by time to first token.
  This is a latency-oriented estimate, not actual prefill speed: prefix caching can inflate
  it, and tokenization, first-token work and other latency can depress it. The estimate is
  optional on the graph and never substituted for native prefill. It is not calculated
  when TTFT is absent or below 1 ms.

Both charts use the same selected 5/15/30/60-minute window. Speed markers are discrete
observations at the local receipt time (often request completion), not instantaneous
throughput. No line is drawn between requests, no zero is invented during idle, and native
runtime records are not automatically paired to completed requests. Different models and
concurrent requests can share the graph; the latest readings include model and sample age.
There is no reliable per-request ID across both streams, so don't assume paired markers or
attribute an entire request's performance to the cap at its completion. Hold a manual cap
constant across a benchmark to make meaningful comparisons.

**Export LM metrics CSV** creates a separate event CSV with model, phase, rate, token counts,
TTFT, duration, task ID, simulated flag and timestamps. Its elapsed seconds share the
hardware CSV's session origin, so the two files can be joined by elapsed time. The hardware
export is unchanged. Up to 20,000 performance events are retained in memory. The demo
shows synthetic LM measurements, without starting LM Studio or writing hardware settings.

Sources: https://lmstudio.ai/docs/cli/serve/log-stream and
https://github.com/lmstudio-ai/lms/blob/main/src/subcommands/log.ts .

Testing: the original 11 controller tests and 9 additional parser tests passed on Linux;
Tk simulated graph, toggle and CSV export were exercised under Xvfb. Real LM Studio stream
availability, actual native phase timing (especially MLX), and the GPU helper still need
validation on Apple Silicon. To test: `.venv/bin/python -m unittest discover -s tests -v` from the repository root.
