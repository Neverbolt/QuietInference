#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x ./build/agent ]]; then echo 'Run scripts/Setup.command first.'; exit 1; fi
[[ -x .venv/bin/quietinference ]] || { echo 'Run scripts/Setup.command first.'; exit 1; }
echo 'QuietInference uses a session-only administrator helper for GPU caps. The GUI and macmon run unprivileged. No changes until you apply a cap.'
echo 'Keep macOS in Automatic and close other GPU cap tools before continuing.'
sudo -v
exec .venv/bin/quietinference --agent-path "$PWD/build/agent"
