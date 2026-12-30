#!/usr/bin/env python3
"""直接向證交所／櫃買中心抓資料，再用 update.py 合併進 index.html（只用標準函式庫）。

  python3 tools/fetch.py                 # 每日更新：本月日K + 最近 5 個交易日法人
  python3 tools/fetch.py --backfill      # 補歷史：13 個月日K + 120 個交易日法人
  python3 tools/fetch.py --no-merge ...  # 只下載到 cache/，不改 index.html

歷史資料下載後存在 cache/，中斷後重跑會接續。兩個網站各一條執行緒，每次請求間隔 GAP 秒，避免被封鎖。
"""
import argparse, datetime as dt, json, subprocess, sys, threading, time
from pathlib import Path
from net import get_json

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / 'cache'
OTC = {'8299'}          # 上櫃股票
GAP = 2.5
TWSE = 'https://www.twse.com.tw/rwd/zh/'
TPEX = 'https://www.tpex.org.tw/www/zh-tw/'

def valid(kind, key, j):
    """回應必須是所要的日期／月份，且真的有資料。"""
    if kind == 'twse_day':
        return j.get('stat') == 'OK' and str(j.get('date', ''))[:6] == key[:6] and bool(j.get('data'))
    if kind == 'twse_inst':
        return j.get('stat') == 'OK' and j.get('date') == key and bool(j.get('data'))
    t = (j.get('tables') or [{}])[0]
    if not t.get('data'): return False
    if kind == 'tpex_day': return str(t.get('date', ''))[:6] == key[:6]
    y, m, d = t['date'].split('/')
    return f'{int(y)+1911}{m}{d}' == key

def fetch(job, fresh):
    kind, code, key = job
    f = CACHE / f'{kind}_{code}_{key}.json'
    if f.exists() and not fresh: return f, False
    s = f'{key[:4]}/{key[4:6]}/{key[6:]}'
    url = {'twse_day': f'{TWSE}afterTrading/STOCK_DAY?date={key}&stockNo={code}&response=json',
           'tpex_day': f'{TPEX}afterTrading/tradingStock?code={code}&date={s}&response=json',
           'twse_inst': f'{TWSE}fund/T86?date={key}&selectType=ALLBUT0999&response=json',
           'tpex_inst': f'{TPEX}insti/dailyTrade?type=Daily&sect=AL&date={s}&response=json'}[kind]
    err = ''
    for n in range(3):
        try:
            j = get_json(url)
            if valid(kind, key, j):
                f.write_text(json.dumps(j, ensure_ascii=False), encoding='utf-8')
                return f, True
            return None, True           # 尚未公布或非交易日
        except Exception as e:
            err = repr(e); time.sleep(8 * (n + 1))
    raise RuntimeError(f'{url}: {err}')

def run(jobs, fresh_keys):
    """每個網站一條執行緒；回傳 (檔案, 沒資料的工作, 錯誤)。"""
    ok, empty, bad, lock = [], [], [], threading.Lock()
    def worker(js):
        for j in js:
            try: f, hit = fetch(j, j[2] in fresh_keys)
            except Exception as e:
                with lock: bad.append((j, str(e)))
                continue
            with lock: (ok if f else empty).append(f or j)
            if hit: time.sleep(GAP)
    ts = [threading.Thread(target=worker, args=([j for j in jobs if j[0].startswith(p)],)) for p in ('twse', 'tpex')]
    [t.start() for t in ts]; [t.join() for t in ts]
    return ok, empty, bad

def main():
    a = argparse.ArgumentParser()
    a.add_argument('--backfill', action='store_true'); a.add_argument('--no-merge', action='store_true')
    a = a.parse_args()
    CACHE.mkdir(exist_ok=True)
    from update import load_page, roc
    page = ROOT / 'index.html'
    codes = load_page(page)[1]['order']
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    months, y, m = [], today.year, today.month
    for _ in range(13 if a.backfill else 2):
        months.append(f'{y}{m:02d}01'); m -= 1
        if m == 0: y, m = y - 1, 12
    # 本月資料每次重抓；上個月在月初也重抓，確保月底收盤價完整
    fresh = {months[0]} | ({months[1]} if today.day <= 10 else set())
    ok, empty, bad = run([('tpex_day' if c in OTC else 'twse_day', c, k) for k in months for c in codes], fresh)
    days = set()
    for f in ok:
        if f.name.startswith('twse_day_2330'):
            days |= {roc(r[0]).replace('-', '') for r in json.loads(f.read_text(encoding='utf-8'))['data']}
    days = sorted(days)[-(120 if a.backfill else 5):]
    r = run([(k, 'all', d) for d in days for k in ('twse_inst', 'tpex_inst')], set())
    ok += r[0]; empty += r[1]; bad += r[2]
    print(f'files {len(ok)}, 無資料 {len(empty)}, 錯誤 {len(bad)}')
    for x in empty + bad: print('  ', x)
    if ok and not a.no_merge:
        subprocess.run([sys.executable, str(ROOT / 'tools/update.py'), str(page), *map(str, sorted(ok))], check=True)
    sys.exit(1 if bad else 0)

if __name__ == '__main__': main()
