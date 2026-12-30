#!/bin/sh
# 全市場每日更新。任何一步失敗就停止，不會發布半套資料。
set -e
cd "$(dirname "$0")/.."
python3 tools/market.py "$@"
python3 tools/eps.py
python3 tools/revenue.py 3
python3 tools/build.py
python3 tools/winners.py
