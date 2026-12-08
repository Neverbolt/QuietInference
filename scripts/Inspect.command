#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo 'Requires Apple Silicon macOS.'
  exit 1
fi
echo 'Read-only AGX diagnostics. No administrator access or power writes.'
xcrun swift native/inspect.swift
