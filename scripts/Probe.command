#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo 'Requires Apple Silicon macOS.'
  exit 1
fi
echo 'EXPERIMENTAL: one GPU target reduction to 6 W, then up to 20 seconds of readings.'
echo 'Close QuietInference, use Automatic power mode and keep Apple fan control enabled.'
echo 'Have a sustained inference workload running. A reboot may be needed after the probe.'
echo 'The probe does not reapply the target or bypass a changed system power budget.'
read -r -p 'Proceed? [y/N] ' answer
[[ "$answer" == y || "$answer" == Y ]] || exit 0
mkdir -p build
xcrun clang -O2 -Wall -Wextra -framework IOKit -framework CoreFoundation native/agent.c -o build/agent-probe
sudo "$PWD/build/agent-probe" --probe 6000
