#!/bin/sh
# 由已下載的資料產生 web/
set -e
cd "$(dirname "$0")/.."
python3 tools/build.py
python3 tools/winners.py
python3 tools/brief.py || echo '個股總結更新失敗，其他頁面不受影響'
