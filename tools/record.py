#!/usr/bin/env python3
"""贏勢股實際紀錄 → winner_record.json（進版本庫）。每日更新呼叫一次。

規則：每月 16 日（休市順延）收盤後選 5 檔並寫入紀錄，寫入後不再改（選股公式 2026-12-30 鎖定，不因績效更改）；
下一個交易日收盤買進，持有到下次換股日早上 10 點賣出，等金額。報酬含除權息；大盤用發行量加權股價報酬指數，同樣時間買賣。
賣出時間 2027-01-01 由收盤改為早上 10 點，是看過 2022–2026 結果後改的，所有月份與隱者、大盤一起重算。
2022、2023 年換股日個股查不到 10 點價，用官方開盤價；大盤一律用證交所 10:00 指數。還沒換股的月份用最新收盤價估算。
g：紅綠燈。選股日的報酬指數距最近 120 個交易日平均（含當天）的百分比；負數＝紅燈，紅燈版整個月不買。寫入後不再改。
q：持有期間有除權息無法解釋的單日跳動（可能是減資、分割），報酬需人工核對。
o：股市隱者同規則的五檔平均，只有本機有名單（private/，不進版本庫）時才算得出來，因此只存平均值、不存股名。
"""
import calendar, json, re, time
from pathlib import Path
import winners as W
from market import get_json as get1
ROOT = Path(__file__).resolve().parent.parent; F = ROOT / 'winner_record.json'
num = lambda s: float(str(s).replace(',', ''))
iso = lambda d: f'{d[:4]}-{d[4:6]}-{d[6:]}'
roc = lambda s: (lambda a: f'{int(a[0]) + 1911}{a[1]}{a[2]}')(re.findall(r'\d+', s))

def get_json(u):
    for n in range(4):
        try: return get1(u)
        except Exception:
            if n == 3: raise
            time.sleep(5 * (n + 1))

def tri(months):
    out = {}
    for ym in months:
        for r in get_json(f'https://www.twse.com.tw/rwd/zh/TAIEX/MFI94U?date={ym}01&response=json').get('data', []): out[roc(r[0])] = num(r[1])
    return out

def exdiv(a, b):
    """{code: {除權息日: 除權息前收盤 ÷ 參考價}}"""
    s = lambda d: f'{d[:4]}/{d[4:6]}/{d[6:]}'; out = {}
    rows = get_json(f'https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={a}&endDate={b}&response=json').get('data') or []
    t = get_json(f'https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={s(a)}&endDate={s(b)}&response=json').get('tables') or [{}]
    for r in rows + (t[0].get('data') or []):
        if num(r[4]) > 0: out.setdefault(r[1].strip(), {})[roc(r[0])] = num(r[3]) / num(r[4])
    return out

H60 = {}
def quote(c, d):
    for mk in ('twse', 'tpex'):
        f = ROOT / 'cache' / 'market' / f'quote_{mk}_{d}.json'
        q = f.exists() and json.loads(f.read_text(encoding='utf-8')).get(c)
        if q: return q
    raise OSError(f'{c} {d} 沒有官方日報價')

def ten(c, d, q):
    """10 點價 ÷ 當天收盤；q 是官方 [名稱, 開, 高, 低, 收, 量]。
    來源 Yahoo 小時線（09:00 那根的收盤）。Yahoo 會還原分割、最後一根也可能不準，所以用官方開盤價對齊，並檢查落在官方高低價內。"""
    t = calendar.timegm(time.strptime(d, '%Y%m%d')) + 3600; e = None   # UTC 01:00 ＝ 台灣 09:00
    for sf in ('TW', 'TWO') * 2:                            # 上櫃轉上市的股票後綴會變，兩個都試
        try:
            if (c, sf) not in H60:
                r = get1(f'https://query1.finance.yahoo.com/v8/finance/chart/{c}.{sf}?interval=60m&range=730d')['chart']['result'][0]; z = r['indicators']['quote'][0]
                H60[c, sf] = {x: (o, p) for x, o, p in zip(r['timestamp'], z['open'], z['close']) if o and p}
            if t not in H60[c, sf]: raise ValueError('沒有 10 點價')
            o, p = H60[c, sf][t]; v = p / o * q[1]
            if not q[3] * .995 <= v <= q[2] * 1.005: raise ValueError(f'10 點價 {v:.2f} 超出當天高低')
            return v / q[4]
        except Exception as x: e = x if e is None or isinstance(x, ValueError) else e
        time.sleep(1)
    raise OSError(f'{c} {d} {e}')

def idx10(d):
    r = {x[0]: num(x[1]) for x in get_json(f'https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_INDEX?date={d}&response=json')['data']}
    return r['10:00:00'] / r['13:30:00']

def main():
    J = json.loads(F.read_text(encoding='utf-8')); R = J['rows']; D = W.Data(); days = D.days['twse']; last = days[-1]
    raw = lambda s: s.replace('-', '')
    for k in W.rebalance_days(days):                       # 新的換股日：當天選股，寫入後不再更動
        if k > raw(R[-1]['k']):
            R[-1]['nk'] = iso(k); R.append({'k': iso(k), 'p': [[c, D.name[c], 0] for _, c, *_ in W.rank(D, k)[:5]], 'u': 0, 'm': 0, 'o': None, 'open': True})
    save = lambda: F.write_text(json.dumps(J, ensure_ascii=False, indent=0, separators=(',', ':')), encoding='utf-8')
    save()                                                 # 名單先存檔，後面算報酬失敗也不影響
    nxt = lambda k: next((d for d in days if d > raw(k)), None)
    todo = [r for r in R if r.get('open')]; b0 = min([nxt(r['k']) or last for r in todo] or [last])
    yms = sorted({d[:6] for d in days if d >= W.back(b0, 8)}); T = tri(yms); td = sorted(T)
    def light(k):
        h = [T[d] for d in td if d <= k][-120:]
        return round((h[-1] / (sum(h) / 120) - 1) * 100, 1) if k in T and len(h) == 120 else None
    for r in R:
        if r.get('g') is None and raw(r['k']) in T: r['g'] = light(raw(r['k']))
    J['light'] = {'d': iso(td[-1]), 'g': light(td[-1])}; save()
    X = exdiv(b0, last)
    priv = {}
    for f in ('official_top5_with_1216.json',):
        if (ROOT / 'private' / f).exists(): priv.update(json.loads((ROOT / 'private' / f).read_text(encoding='utf-8')))
    def ret(c, a, b, s=1):
        f = s
        for d, x in X.get(c, {}).items():
            if a < d <= b: f *= x
        return W.price(D, c, b) / W.price(D, c, a) * f - 1
    for r in todo:
        a = nxt(r['k'])
        if not a: continue                                  # 今天剛選出，明天收盤才買
        e = nxt(r['nk']) if r.get('nk') else None; b = e or last
        if b not in T or a not in T: raise SystemExit(f'大盤報酬指數還沒有 {b}，下次再更新')
        k10, i10 = {}, 1
        if e:                                               # 換股日：抓 10 點價；抓不到就先用收盤估算、維持未結算，下次更新再試
            try: k10 = {c: ten(c, b, quote(c, b)) for c in {x[0] for x in r['p']} | set(priv.get(r['k'], []))}; i10 = idx10(b)
            except Exception as x: print('10 點價抓取失敗，下次再試：', x); k10, i10, e = {}, 1, None
        s10 = lambda c: k10.get(c, 1)
        old = r.get('e'); r['b'], r['e'] = iso(a), iso(b)
        r['p'] = [[x[0], x[1], round(ret(x[0], a, b, s10(x[0])) * 100, 2), W.price(D, x[0], a), round(W.price(D, x[0], b) * s10(x[0]), 2)] for x in r['p']]
        q = []
        for x in r['p']:
            L = [(d, c) for d, c, _ in D.px[x[0]] if a <= d <= b]
            if any(abs(c2 / c1 * X.get(x[0], {}).get(d2, 1) - 1) > .105 for (_, c1), (d2, c2) in zip(L, L[1:])): q.append(x[1])
        r.pop('q', None)
        if q: r['q'] = q
        r['u'] = round(sum(x[2] for x in r['p']) / 5, 2); r['m'] = round((T[b] * i10 / T[a] - 1) * 100, 2)
        if r['k'] in priv: r['o'] = round(sum(ret(c, a, b, s10(c)) for c in priv[r['k']]) / len(priv[r['k']]) * 100, 2)
        elif old != r['e']: r['o'] = None                   # 沒有名單就不沿用舊數字
        if e: r.pop('open'); r.pop('nk', None)
    save()
    try: c = R[-1]['p'][0][0]; ten(c, last, quote(c, last)); print('10 點價來源正常')
    except Exception as x: print('10 點價來源異常：', x)
    print('紀錄', len(R), '個月，最新', R[-1])
if __name__ == '__main__': main()
