#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PY="$(brew --prefix python@3.13)/bin/python3.13"
exec "$PY" quiet.py --demo
