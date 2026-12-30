#!/usr/bin/env python3
"""用 factset_eps.csv 重建逐月預估 EPS，並和現行數字比較。

  python3 tools/rebuild_monthly.py index.html            # 只比較，不寫入
  python3 tools/rebuild_monthly.py index.html --write    # 寫入 index.html

每個月取「月底以前最後一次發布」的 FactSet 中位數，不使用之後才發布的預估：
  F 當月有報導   H 沿用先前報導（或在第一次報導之前，暫用第一次）   A 無任何預估，用實際 EPS
"""
import csv, copy, sys, statistics as st
from pathlib import Path
from update import load_page, save_page

ROOT = Path(__file__).resolve().parent.parent
MAX_AGE = 6     # 目前共識超過幾個月沒更新就提醒

def load_reports():
    rep = {}
    rows = [r for f in ('factset_eps.csv', 'manual_eps.csv') if (ROOT / f).exists()   # manual：手動補的較新預估
            for r in csv.DictReader((ROOT / f).open(encoding='utf-8'))]
    for r in rows:
        rep.setdefault(r['code'], {}).setdefault(r['year'], []).append((r['date'], float(r['median'])))
    for c in rep.values():
        for v in c.values(): v.sort()
    return rep

def estimate(rep, actual, code, year, month):
    """回傳 (EPS, 旗標, 是否用了未來資料)。month 為 YYYY/MM。"""
    rows = rep.get(code, {}).get(str(year), [])
    m = month.replace('/', '-')
    past = [r for r in rows if r[0][:7] <= m]
    if past: return past[-1][1], 'F' if past[-1][0][:7] == m else 'H', False
    act = actual.get(code, {}).get(str(year))
    # 離第一次報導 3 個月內沿用第一次；更早則用實際 EPS
    if rows:
        gap = (int(rows[0][0][:4]) - int(m[:4])) * 12 + int(rows[0][0][5:7]) - int(m[5:])
        if gap <= 3 or act is None: return rows[0][1], 'H', True
    return act, 'A', True

def stats(rows, key, n):
    pe = [r[1] / r[key] for r in rows[-n:] if r[key] and r[key] > 0 and r[1] / r[key] <= 100]
    mu, sd = st.mean(pe), st.pstdev(pe)
    cur = rows[-1][1] / rows[-1][key]; z = (cur - mu) / sd
    return cur, mu, sd, z, ['便宜', '偏低', '合理', '偏高', '昂貴'][sum(z >= t for t in (-1.5, -.5, .5, 1.5))]

def rebuild(D, rep):
    N = copy.deepcopy(D); late = {}
    for c in D['order']:
        for r in N['monthly'][c]:
            y = int(r[0][:4])
            for key, yy in ((2, y), (4, y + 1)):
                e, f, future = estimate(rep, D['actual'], c, yy, r[0])
                if e is None: e, f, future = r[key], r[key + 1], True
                r[key], r[key + 1] = round(e, 2), f
                if key == 4: late[c] = late.get(c, 0) + future
        N['anchors'][c] = {y: [[d[:7].replace('-', '/'), e] for d, e in v] for y, v in rep.get(c, {}).items()}
        last = max((d for v in rep.get(c, {}).values() for d, _ in v), default=None)
        for y, v in rep.get(c, {}).items():
            if v and int(y) >= int(D['asof'][:4]): N['est'][c][y] = v[-1][1]
        if last: N['estSrc'][c] = f'FactSet 共識中位數（鉅亨速報，{last.replace("-", "/")}）'
    return N, late

if __name__ == '__main__':
    html, D, m = load_page(sys.argv[1]); rep = load_reports()
    N, late = rebuild(D, rep)
    for c in D['order']:
        print(f"\n{c} {D['names'][c]}  {N['estSrc'][c]}  EPS {D['est'][c]} -> { {y: e for y, e in N['est'][c].items()} }；明年EPS 非當時資料 {late[c]}/60 月")
        for key, n in ((4, 60), (4, 36), (2, 60)):
            a, b = stats(D['monthly'][c], key, n), stats(N['monthly'][c], key, n)
            f = lambda s: f'{s[0]:5.1f}x m{s[1]:5.1f} σ{s[2]:4.1f} z{s[3]:+.2f} {s[4]}'
            print(f"  {'今年' if key == 2 else '明年'}{n//12}年  舊 {f(a)}  →  新 {f(b)}")
    if '--write' in sys.argv: save_page(sys.argv[1], html, N, m); print('\n已寫入', sys.argv[1])
