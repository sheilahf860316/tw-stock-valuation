#!/usr/bin/env python3
"""全市場（上市＋上櫃普通股）官方資料下載，每日一份，精簡後存 cache/market/。

  python3 tools/market.py                 # 每日：補最近 7 天缺的
  python3 tools/market.py --backfill      # 月底 60 個月、日K 250 天、法人 120 天

檔名 {quote|pe|inst}_{twse|tpex}_{YYYYMMDD}.json
  quote: code -> [名稱, 開, 高, 低, 收, 量(張)]   pe: code -> 本益比   inst: code -> [外資, 投信, 自營, 合計](張)
"""
import argparse, datetime as dt, json, re, sys, threading, time
from pathlib import Path
from net import get_json

OUT = Path(__file__).resolve().parent.parent / 'cache' / 'market'
GAP = {'twse': 2.5, 'tpex': 4}     # 櫃買中心對連續請求較敏感
STOCK = re.compile(r'[1-9]\d{3}$')
TW = 'https://www.twse.com.tw/rwd/zh/'
TP = 'https://www.tpex.org.tw/www/zh-tw/'

def num(s):
    s = re.sub(r'<[^>]+>|[,\s+]', '', str(s))
    try: return float(s)
    except ValueError: return None

def url(kind, mk, d):
    s = f'{d[:4]}/{d[4:6]}/{d[6:]}'
    return {('quote', 'twse'): f'{TW}afterTrading/MI_INDEX?date={d}&type=ALLBUT0999&response=json',
            ('quote', 'tpex'): f'{TP}afterTrading/dailyQuotes?date={s}&type=EW&response=json',
            ('pe', 'twse'): f'{TW}afterTrading/BWIBBU_d?date={d}&selectType=ALL&response=json',
            ('pe', 'tpex'): f'{TP}afterTrading/peQryDate?date={s}&response=json',
            ('inst', 'twse'): f'{TW}fund/T86?date={d}&selectType=ALLBUT0999&response=json',
            ('inst', 'tpex'): f'{TP}insti/dailyTrade?type=Daily&sect=AL&date={s}&response=json'}[kind, mk]

def parse(kind, mk, d, j):
    """回傳 {code: ...}；非交易日或尚未公布回傳 None；日期不符視為沒資料。"""
    if mk == 'twse' and j.get('stat') != 'OK': return None
    if str(j.get('date', d)).replace('/', '') != d: return None
    tabs = j.get('tables') or [j]
    key = {'quote': '收盤', 'pe': '本益比', 'inst': '三大法人'}[kind]
    if kind == 'inst': t = tabs[0]
    else: t = next((t for t in tabs if t.get('data') and any(key in f for f in t.get('fields', [])) and
                    any('代號' in f for f in t['fields'])), None)
    if not t or not t.get('data'): return None
    td = str(t.get('date', ''))
    if mk == 'tpex' and '/' in td:
        y, m, q = td.split('/')
        if f'{int(y)+1911}{m}{q}' != d: return None
    F = [re.sub(r'\s', '', f) for f in t['fields']]
    at = lambda *names: next(i for i, f in enumerate(F) if any(f.startswith(n) for n in names))
    out = {}
    for x in t['data']:
        c = str(x[0]).strip()
        if not STOCK.match(c): continue
        if kind == 'quote':
            o, h, l, p, v = (num(x[at(n)]) for n in ('開盤', '最高', '最低', '收盤', '成交股數'))
            if None in (o, h, l, p) or not p: continue
            out[c] = [str(x[1]).strip(), o, h, l, p, round((v or 0) / 1000)]
        elif kind == 'pe':
            p = num(x[at('本益比')])
            if p: out[c] = p
        else:
            k = lambda *i: round(sum(num(x[q]) or 0 for q in i) / 1000)
            out[c] = [k(4, 7), k(10), k(11), k(18)] if mk == 'twse' else [k(10), k(13), k(22), k(23)]
    return out or None

def grab(kind, mk, d):
    """回傳 dict 或 None。有資料才存檔。"""
    f = OUT / f'{kind}_{mk}_{d}.json'
    if f.exists(): return json.loads(f.read_text(encoding='utf-8'))
    raw = OUT.parent / f'{mk}_inst_all_{d}.json'
    if kind == 'inst' and raw.exists(): r = parse(kind, mk, d, json.loads(raw.read_text(encoding='utf-8')))
    else:
        for n in range(4):
            try: j = get_json(url(kind, mk, d), 90); break
            except Exception as e:
                if n == 3: raise RuntimeError(f'{kind} {mk} {d}: {e}')
                time.sleep(10 * (n + 1))
        time.sleep(GAP[mk])
        r = parse(kind, mk, d, j)
    if r: f.write_text(json.dumps(r, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return r

def weekdays_back(day):
    while True:
        if day.weekday() < 5: yield day.strftime('%Y%m%d')
        day -= dt.timedelta(days=1)

def worker(mk, a, today, errs):
    def safe(k, d):
        try: return grab(k, mk, d)
        except Exception as e: errs.append(str(e)); print('錯誤', e, flush=True)
    n = {'quote': 0, 'pe': 0, 'inst': 0}
    if a.backfill:
        y, m = today.year, today.month
        for _ in range(60):            # 每月最後一個交易日：收盤＋本益比
            last = min(today, dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1))
            for i, d in enumerate(weekdays_back(last)):
                if safe('quote', d): n['quote'] += 1; n['pe'] += bool(safe('pe', d)); break
                if i > 9: errs.append(f'{mk} {y}/{m} 找不到月底'); break
            m -= 1
            if not m: y, m = y - 1, 12
        print(mk, '月底完成', n, flush=True)
    want_q, want_i, gq, gi = (a.days, a.inst, 0, 0) if a.backfill else (5, 5, 0, 0)
    for i, d in enumerate(weekdays_back(today)):
        if gq >= want_q or i > want_q * 1.3 + 15: break
        if safe('quote', d):
            gq += 1
            if gq == 1: safe('pe', d)
            if gi < want_i: gi += bool(safe('inst', d))
        if gq and gq % 50 == 0: print(mk, d, 'K', gq, '法人', gi, flush=True)
    print(mk, '完成 K', gq, '法人', gi, flush=True)

def main():
    p = argparse.ArgumentParser(); p.add_argument('--backfill', action='store_true')
    p.add_argument('--days', type=int, default=250); p.add_argument('--inst', type=int, default=120); p.add_argument('--market', choices=['twse', 'tpex']); a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date(); errs = []
    ts = [threading.Thread(target=worker, args=(m, a, today, errs)) for m in ('twse', 'tpex') if a.market in (None, m)]
    [t.start() for t in ts]; [t.join() for t in ts]
    print('錯誤', len(errs)); sys.exit(bool(errs))

if __name__ == '__main__': main()
