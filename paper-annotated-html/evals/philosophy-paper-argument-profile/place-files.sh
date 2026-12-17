#!/usr/bin/env bash
set -eu
DIR="$(dirname "$0")"
if [ ! -f "$DIR/files/ethics-of-ai-belief.pdf" ]; then
  python "$DIR/download.py"
fi
cp -R "$DIR/files/." .
