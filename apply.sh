#!/usr/bin/env bash
set -euo pipefail

HOST="${1:-./kg_metabolism}"
SRC="$(cd "$(dirname "$0")" && pwd)"

echo "Copying plugins to $HOST ..."
cp -R "$SRC/drop-in/." "$HOST/"

cd "$HOST"
python -m unittest discover -s tests
