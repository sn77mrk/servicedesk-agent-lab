#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m pip install -q -r requirements-dev.txt
python3 -m mypy src
python3 -m pytest -q
python3 scripts/run_eval.py
