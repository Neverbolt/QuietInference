#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo 'Requires Apple Silicon macOS.'
  exit 1
fi
echo 'Read-only CLPC inspection. No power changes or administrator access.'
xcrun swift native/inspect_clpc.swift
