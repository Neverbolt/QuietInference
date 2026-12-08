#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -x .venv/bin/quietinference ]] || { echo "Run scripts/Setup.command first."; exit 1; }
exec .venv/bin/quietinference --demo
