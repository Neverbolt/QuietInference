#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then echo 'Requires Apple Silicon macOS.'; exit 1; fi
if ! command -v brew >/dev/null; then echo 'Install Homebrew from https://brew.sh first.'; exit 1; fi
if ! xcode-select -p >/dev/null 2>&1; then xcode-select --install; echo 'After Command Line Tools finish, run scripts/Setup.command again.'; exit 1; fi
printf 'This installs macmon, Python 3.13 and Tk via Homebrew, then compiles the local GPU helper. No admin access is used for setup. Continue? [y/N] '
read -r answer
[[ "$answer" == y || "$answer" == Y ]] || exit 0
brew install macmon python@3.13 python-tk@3.13
mkdir -p build
xcrun clang -O2 -Wall -Wextra -framework IOKit -framework CoreFoundation native/agent.c -o build/agent
"$(brew --prefix python@3.13)/bin/python3.13" -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -c 'import tkinter; print("Tk OK")'
echo 'Setup complete. Open scripts/Demo.command to preview, or scripts/Launch.command to connect to your GPU.'
