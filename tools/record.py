#!/usr/bin/env python3
"""贏勢股實際紀錄 → winner_record.json（進版本庫）。每日更新呼叫一次。

規則（2026-12-30 鎖定，不因績效更改）：每月 16 日（休市順延）收盤後選 5 檔並寫入紀錄，寫入後不再改；
下一個交易日收盤買進，持有到下次換股的同一時點，等金額。報酬含除權息；大盤用發行量加權股價報酬指數。
g：紅綠燈。選股日的報酬指數距最近 120 個交易日平均（含當天）的百分比；負數＝紅燈，紅燈版整個月不買。寫入後不再改。
q：持有期間有除權息無法解釋的單日跳動（可能是減資、分割），報酬需人工核對。
o：股市隱者同規則的五檔平均，只有本機有名單（private/，不進版本庫）時才算得出來，因此只存平均值、不存股名。
"""
import json, re, time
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
    def ret(c, a, b):
        f = 1
        for d, x in X.get(c, {}).items():
            if a < d <= b: f *= x
        return W.price(D, c, b) / W.price(D, c, a) * f - 1
    for r in todo:
        a = nxt(r['k'])
        if not a: continue                                  # 今天剛選出，明天收盤才買
        e = nxt(r['nk']) if r.get('nk') else None; b = e or last
        if b not in T or a not in T: raise SystemExit(f'大盤報酬指數還沒有 {b}，下次再更新')
        old = r.get('e'); r['b'], r['e'] = iso(a), iso(b)
        r['p'] = [[x[0], x[1], round(ret(x[0], a, b) * 100, 2), W.price(D, x[0], a), W.price(D, x[0], b)] for x in r['p']]
        q = []
        for x in r['p']:
            L = [(d, c) for d, c, _ in D.px[x[0]] if a <= d <= b]
            if any(abs(c2 / c1 * X.get(x[0], {}).get(d2, 1) - 1) > .105 for (_, c1), (d2, c2) in zip(L, L[1:])): q.append(x[1])
        r.pop('q', None)
        if q: r['q'] = q
        r['u'] = round(sum(x[2] for x in r['p']) / 5, 2); r['m'] = round((T[b] / T[a] - 1) * 100, 2)
        if r['k'] in priv: r['o'] = round(sum(ret(c, a, b) for c in priv[r['k']]) / len(priv[r['k']]) * 100, 2)
        elif old != r['e']: r['o'] = None                   # 沒有名單就不沿用舊數字
        if e: r.pop('open'); r.pop('nk', None)
    save()
    print('紀錄', len(R), '個月，最新', R[-1])
if __name__ == '__main__': main()
