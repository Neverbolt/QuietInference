#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x ./agent ]]; then echo 'Run Setup.command first.'; exit 1; fi
echo 'Close QuietInference before recovery. This restores its saved same-boot original GPU cap, if a session ended abnormally.'
sudo "$(pwd)/agent" --recover
