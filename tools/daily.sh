#!/bin/sh
# 下載當日資料；產生頁面用 tools/page.sh。任何一步失敗就停止，不會發布半套資料。
set -e
cd "$(dirname "$0")/.."
python3 tools/market.py "$@"
python3 tools/eps.py
python3 tools/revenue.py 3
python3 tools/target.py || echo '目標價更新失敗，沿用舊資料'
python3 tools/record.py || echo '贏勢股紀錄更新失敗，沿用舊資料'
