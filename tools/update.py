#!/usr/bin/env python3
"""Daily updater for the 七檔 本益比位階 / K線 / 法人 page.

usage:
  python3 update.py index.html FILE [FILE ...]            # merge fetched TWSE/TPEx JSON
  python3 update.py index.html --est CODE YEAR EPS "來源"  # set a consensus EPS (weekly)

FILE may be a saved web_fetch result ({"results":[{"url","full_content"}]}) or a raw JSON body.
Understood bodies:
  TWSE STOCK_DAY   (stat/title/data, 各日成交資訊)            -> daily OHLCV
  TPEx tradingStock (tables[0].title == 個股日成交資訊)        -> daily OHLCV (群聯)
  TWSE T86          (title 三大法人買賣超日報)                  -> 法人
  TPEx insti dailyTrade (tables[0].title == 三大法人買賣明細資訊) -> 法人 (群聯)
Writes index.html in place and prints a summary (latest close, 位階 for each stock).
"""
import json, re, sys, statistics as st

KEEP_DAYS = 250
KEEP_INST = 120

def load_page(p):
    html = open(p, encoding='utf-8').read()
    m = re.search(r'^const D=(.*);$', html, re.M)
    if not m: sys.exit('data line not found')
    return html, json.loads(m.group(1)), m

def save_page(p, html, D, m):
    line = 'const D=' + json.dumps(D, ensure_ascii=False, separators=(',', ':')) + ';'
    html = html[:m.start()] + line + html[m.end():]
    open(p, 'w', encoding='utf-8').write(html)

def num(s):
    s = str(s).replace(',', '').strip()
    if s in ('', '--', '---'): return None
    return float(s)

def roc(s):  # 115/12/29 -> 2026-12-29
    y, mo, d = s.strip().split('/')
    return f"{int(y)+1911}-{mo}-{d}"

def bodies(path):
    raw = json.load(open(path, encoding='utf-8'))
    if isinstance(raw, dict) and 'results' in raw and isinstance(raw['results'], list) and raw['results'] and 'full_content' in raw['results'][0]:
        for r in raw['results']:
            try: yield r.get('url', ''), json.loads(r['full_content'])
            except Exception: pass
    else:
        yield '', raw

def merge(D, files):
    codes = set(D['order'])
    nd = ni = 0
    for f in files:
        for url, j in bodies(f):
            if 'tables' in j and j['tables']:
                tb = j['tables'][0]; title = tb.get('title', '')
                if '個股日成交' in title:
                    code = re.search(r'(\d{4})', tb.get('subtitle', '') + url).group(1)
                    if code not in codes: continue
                    for x in tb['data']:
                        o, h, l, c = (num(x[i]) for i in (3, 4, 5, 6))
                        if None in (o, h, l, c): continue
                        nd += put_daily(D, code, [roc(x[0]), o, h, l, c, round(num(x[1]))])
                elif '三大法人' in title:
                    dt = roc(tb['date'])
                    for x in tb['data']:
                        c = x[0].strip()
                        if c in codes:
                            k = lambda i: int(round((num(x[i]) or 0) / 1000))
                            ni += put_inst(D, c, [dt, k(10), k(13), k(22), k(23)])
            elif j.get('stat') == 'OK' and 'data' in j:
                title = j.get('title', '')
                if '各日成交資訊' in title:
                    code = re.search(r'\s(\d{4})\s', title).group(1)
                    if code not in codes: continue
                    for x in j['data']:
                        o, h, l, c = (num(x[i]) for i in (3, 4, 5, 6))
                        if None in (o, h, l, c): continue
                        nd += put_daily(D, code, [roc(x[0]), o, h, l, c, round(num(x[1]) / 1000)])
                elif '三大法人買賣超日報' in title:
                    dt = j['date']; dt = f"{dt[:4]}-{dt[4:6]}-{dt[6:]}"
                    for x in j['data']:
                        c = x[0].strip()
                        if c in codes:
                            g = lambda i: num(x[i]) or 0
                            r = lambda v: int(round(v / 1000))
                            ni += put_inst(D, c, [dt, r(g(4) + g(7)), r(g(10)), r(g(11)), r(g(18))])
    return nd, ni

def put_daily(D, code, row):
    rows = D['daily'][code]
    for i, r in enumerate(rows):
        if r[0] == row[0]:
            rows[i] = row; return 0
    rows.append(row); rows.sort(key=lambda r: r[0])
    del rows[:-KEEP_DAYS]
    return 1

def put_inst(D, code, row):
    rows = D['inst'][code]
    for i, r in enumerate(rows):
        if r[0] == row[0]:
            rows[i] = row; return 0
    rows.append(row); rows.sort(key=lambda r: r[0])
    del rows[:-KEEP_INST]
    return 1

def refresh_monthly(D):
    """Set the current month's close to the latest daily close; open a new month row when needed."""
    asof = max(D['daily'][c][-1][0] for c in D['order'])
    D['asof'] = asof
    for c in D['order']:
        last = D['daily'][c][-1]
        mon = last[0][:7].replace('-', '/')
        rows = D['monthly'][c]
        # 月底當天若漏跑，之後用日K補正各月收盤價
        closes = {r[0][:7].replace('-', '/'): r[4] for r in D['daily'][c]}
        for r in rows[:-1]:
            if r[0] in closes: r[1] = closes[r[0]]
        y = int(mon[:4])
        e1 = D['est'][c].get(str(y)); e2 = D['est'][c].get(str(y + 1))
        if rows[-1][0] == mon:
            rows[-1][1] = last[4]
            if e1: rows[-1][2] = e1
            if e2: rows[-1][4] = e2
        else:
            prev = rows[-1]
            if e1 is None: e1 = prev[4] if int(prev[0][:4]) == y - 1 else prev[2]
            if e2 is None: e2 = e1   # new year with no next-year estimate yet: placeholder until --est
            rows.append([mon, last[4], e1, 'H', e2, 'H'])
            del rows[:-60]

def zsummary(D):
    out = []
    for c in D['order']:
        rows = D['monthly'][c][-60:]
        res = []
        for key in (2, 4):
            pe = [r[1] / r[key] for r in rows if r[key] and r[key] > 0 and r[1] / r[key] <= 100]
            mu, sd = st.mean(pe), st.pstdev(pe)
            cur = rows[-1][1] / rows[-1][key]
            z = (cur - mu) / sd
            zone = ['便宜', '偏低', '合理', '偏高', '昂貴'][sum(z >= t for t in (-1.5, -0.5, 0.5, 1.5))]
            res.append(f"{'今年' if key == 2 else '明年'} {cur:.1f}x z{z:+.2f} {zone}")
        d = D['daily'][c]
        ch = d[-1][4] - d[-2][4]
        out.append(f"{D['names'][c]} {c} 收 {d[-1][4]:g} ({ch/d[-2][4]*100:+.2f}%) | " + ' | '.join(res))
    return '\n'.join(out)

if __name__ == '__main__':
    page = sys.argv[1]
    html, D, m = load_page(page)
    if len(sys.argv) > 2 and sys.argv[2] == '--est':
        code, year, eps, src = sys.argv[3], sys.argv[4], float(sys.argv[5]), sys.argv[6]
        D['est'][code][year] = eps
        D['estSrc'][code] = src
        mon = D['asof'][:7].replace('-', '/')
        D['anchors'].setdefault(code, {}).setdefault(year, []).append([mon, eps])
        refresh_monthly(D)
        for r in D['monthly'][code]:
            if r[0] == mon:
                if int(year) == int(mon[:4]): r[3] = 'F'
                if int(year) == int(mon[:4]) + 1: r[5] = 'F'
    else:
        nd, ni = merge(D, sys.argv[2:])
        refresh_monthly(D)
        print(f"new daily rows: {nd}, new 法人 rows: {ni}")
    save_page(page, html, D, re.search(r'^const D=(.*);$', html, re.M))
    print('asof', D['asof'])
    print(zsummary(D))
