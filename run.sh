#!/usr/bin/env bash
# kg_metabolism 启动器
#   ./run.sh demo
#   ./run.sh run --source samples/articles.jsonl

set -u
cd "$(dirname "$0")" || exit 1

if [[ -x ".venv/bin/python" ]]; then
  PY=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="python3"
else
  echo "未找到 python3"
  exit 1
fi

exec "$PY" main.py "$@"
