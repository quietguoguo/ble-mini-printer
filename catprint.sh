#!/usr/bin/env bash
# Linux / macOS 入口：用 .venv 里的 Python 跑 catprint.py
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    echo "环境还没建，先跑 ./setup.sh"
    exit 1
fi
exec .venv/bin/python catprint.py "$@"
