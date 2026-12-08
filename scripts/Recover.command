#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x ./build/agent ]]; then echo 'Run scripts/Setup.command first.'; exit 1; fi
echo 'Close QuietInference before recovery. This restores its saved same-boot original GPU cap, if a session ended abnormally.'
sudo "$(pwd)/build/agent" --recover
