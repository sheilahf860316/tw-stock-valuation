#!/bin/sh
# 由已下載的資料產生 web/
set -e
cd "$(dirname "$0")/.."
python3 tools/build.py
python3 tools/winners.py
