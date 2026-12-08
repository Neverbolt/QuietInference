#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x ./agent ]]; then echo 'Run Setup.command first.'; exit 1; fi
PY="$(brew --prefix python@3.13)/bin/python3.13"
[[ -x "$PY" ]] || { echo 'Run Setup.command first.'; exit 1; }
echo 'QuietInference uses a session-only administrator helper for GPU caps. The GUI and macmon run unprivileged. No changes until you apply a cap.'
echo 'Keep macOS in Automatic and close other GPU cap tools before continuing.'
sudo -v
exec "$PY" quiet.py
