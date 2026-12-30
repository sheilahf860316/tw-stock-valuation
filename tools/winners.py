#!/usr/bin/env python3
"""贏勢股（依股市隱者公開說明自行重建，非官方公式）→ web/winners.json

總分 ＝ 24 個指標的加權平均，各指標先換成當天全體候選股的百分位（0–100），缺值給 40。
權重由 tools/fit.py 用官方每月 16 日名單擬合，存在 winner_weights.json；不是官方公式。
候選：20 日平均成交金額 ≥ 1 億元。每月 16 日（遇休市順延）收盤選股，持有到下次換股日收盤，等權重。
只使用選股當天已公布的資料：月營收以次月 10 日後才算已公布。
"""
import bisect, json, statistics as st
from pathlib import Path
from build import load, load_reports
ROOT = Path(__file__).resolve().parent.parent
MIN_TURNOVER = 1e8

class Data:
    def __init__(s):
        s.px, s.name, s.mk, s.inst, s.eps = {}, {}, {}, {}, {}
        s.days = {}
        for mk in ('twse', 'tpex'):
            Q = load('quote', mk); s.days[mk] = sorted(Q)
            for d in s.days[mk]:
                for c, q in Q[d].items():
                    s.px.setdefault(c, []).append((d, q[4], q[5])); s.name[c] = q[0]; s.mk[c] = mk
            for d, v in load('inst', mk).items():
                for c, q in v.items(): s.inst.setdefault(c, {})[d] = q
            for d, v in load('pe', mk).items():
                for c, p in v.items():
                    if c in Q.get(d, {}): s.eps.setdefault(c, []).append((d, Q[d][c][4] / p))
        s.rev = {f.stem: json.loads(f.read_text()) for f in (ROOT / 'cache' / 'revenue').glob('*.json')}
        s.rep = load_reports()

def back(ym, n):
    k = int(ym[:4]) * 12 + int(ym[4:6]) - 1 - n
    return f'{k // 12}{k % 12 + 1:02d}'

def growth(D, c, ym, n):
    a = b = 0
    for i in range(n):
        r = D.rev.get(back(ym, i), {}).get(c)
        if not r or r[1] <= 0: return None
        a += r[0]; b += r[1]
    return a / b - 1

def asof(rows, d):
    x = [v for t, v in rows if t <= d]
    return x[-1] if x else None

def factors(D, c, d):
    px = D.px[c]; i = bisect.bisect_right(px, (d, 1e18, 1e18)); p = px[max(0, i - 125):i]
    if len(p) < 61 or p[-1][0] != d: return None
    # 日資料必須連續（較早的月底檔之間有缺口）
    if (int(d[:4]) - int(p[-61][0][:4])) * 12 + int(d[4:6]) - int(p[-61][0][4:6]) > 4: return None
    C = [x[1] for x in p]; V = [x[2] for x in p]
    if st.mean(a * b * 1000 for a, b in zip(C[-20:], V[-20:])) < MIN_TURNOVER: return None
    ma = lambda n: st.mean(C[-n:])
    ym = back(d, 1 if int(d[6:]) > 10 else 2)
    g3, g12 = growth(D, c, ym, 3), growth(D, c, ym, 12)
    clip = lambda x, a, b: None if x is None else max(a, min(b, x))
    e = [x for x in D.eps.get(c, []) if x[0] <= d]; e6 = asof(e, f'{back(d, 6)}31')
    et = e[-1][1] / e6 - 1 if e and e6 and back(e[-1][0], 0) >= back(d, 2) else None
    iso = f'{d[:4]}-{d[4:6]}-{d[6:]}'; b3 = back(d, 3); iso3 = f'{b3[:4]}-{b3[4:]}-{d[6:]}'; old = f'{back(d, 6)[:4]}-{back(d, 6)[4:]}'
    y = int(d[:4]); R = D.rep.get(c, {}); r0, r1 = R.get(str(y), []), R.get(str(y + 1), [])
    n0, n1 = asof(r0, iso), asof(r1, iso)
    fresh = bool([1 for t, _ in r1 if old <= t[:7] and t <= iso])
    fg = n1 / n0 - 1 if fresh and n0 and n0 > 0 else None
    p1 = asof(r1, iso3); rv = n1 / p1 - 1 if fresh and p1 and p1 > 0 else None
    ds = [x[0] for x in p[-20:]]; I = D.inst.get(c, {}); have = [I[t] for t in ds if t in I]; vol = sum(V[-20:]) or 1
    chip = lambda j: sum(x[j] for x in have) / vol if len(have) >= 10 else None
    return {'f': [clip(g3, -1, 3), clip(g3 - g12, -1, 2) if None not in (g3, g12) else None, clip(et, -1, 3), clip(fg, -1, 3), clip(rv, -1, 2)],
            't': [C[-1] / C[-61] - 1, C[-1] / ma(20) - 1, C[-1] / ma(60) - 1, C[-1] / max(C) - 1], 'c': [chip(0), chip(1)]}

N = ['營收年增3月', '營收加速', 'EPS半年變化', '明年EPS成長', 'EPS上修', '60日漲', '距月線', '距季線', '距高點', '外資20', '投信20',
     '單月年增', '累計12月年增', '月增', '5日漲', '1日漲', '20日漲', '量比', '外資5', '投信5', '外資1', '投信1', '成交額', '低本益比']
def extra(D, c, d):
    px = D.px[c]; i = bisect.bisect_right(px, (d, 1e18, 1e18)); p = px[i-61:i]; C = [x[1] for x in p]; V = [x[2] for x in p]
    ym = back(d, 1 if int(d[6:]) > 10 else 2)
    a, b = D.rev.get(ym, {}).get(c), D.rev.get(back(ym, 1), {}).get(c)
    mom = a[0] / b[0] - 1 if a and b and b[0] > 0 else None
    I = D.inst.get(c, {}); vol = lambda n: sum(V[-n:]) or 1
    chip = lambda j, n: (sum(I[x[0]][j] for x in p[-n:] if x[0] in I) / vol(n)) if any(x[0] in I for x in p[-n:]) else None
    e = [x for x in D.eps.get(c, []) if x[0] <= d]
    ep = e[-1][1] / C[-1] if e and back(e[-1][0], 0) >= back(d, 2) else None
    return [growth(D, c, ym, 1), growth(D, c, ym, 12), mom, C[-1]/C[-6]-1, C[-1]/C[-2]-1, C[-1]/C[-21]-1, sum(V[-5:])/5/(st.mean(V[-60:]) or 1),
            chip(0, 5), chip(1, 5), chip(0, 1), chip(1, 1), st.mean(x*y for x, y in zip(C[-20:], V[-20:])), ep]
def table(D, d):
    """{code: [各指標百分位 0–1]}"""
    F = {}
    for c in D.px:
        x = factors(D, c, d)
        if x: F[c] = x['f'] + x['t'] + x['c'] + extra(D, c, d)
    cols = [sorted(v[j] for v in F.values() if v[j] is not None) for j in range(len(N))]
    pc = lambda j, x: .4 if x is None or len(cols[j]) < 20 else (bisect.bisect_left(cols[j], x) + bisect.bisect_right(cols[j], x)) / 2 / len(cols[j])
    return {c: [pc(j, v[j]) for j in range(len(N))] for c, v in F.items()}
G = {'f': [0, 1, 2, 3, 4, 11, 12, 13, 23], 't': [5, 6, 7, 8, 14, 15, 16, 17, 22], 'c': [9, 10, 18, 19, 20, 21]}

def weights():
    """tools/fit.py --save 產生；合計為 1。"""
    x = json.loads((ROOT / 'winner_weights.json').read_text(encoding='utf-8'))['w']
    return [x.get(n, 0) for n in N]

def rank(D, d):
    """[(總分, code, f, t, c)]，由高到低。f/t/c 為該面向內的加權平均。"""
    w = weights(); g = {k: sum(w[j] for j in v) or 1 for k, v in G.items()}
    return sorted(((100 * sum(a * b for a, b in zip(w, v)), c, *(100 * sum(w[j] * v[j] for j in G[k]) / g[k] for k in 'ftc'))
                   for c, v in table(D, d).items()), reverse=True)

def rebalance_days(days):
    out = []
    for ym in sorted({d[:6] for d in days}):
        x = [d for d in days if d[:6] == ym and d[6:] >= '16']
        if x and int(x[0][6:]) <= 27: out.append(x[0])
    return out

def price(D, c, d):
    return asof([(t, p) for t, p, _ in D.px.get(c, [])], d)

def main():
    D = Data(); days = D.days['twse']; last = days[-1]
    cont = [d for i, d in enumerate(days) if i + 1 == len(days) or int(days[i+1][:4])*372+int(days[i+1][4:6])*31+int(days[i+1][6:]) - (int(d[:4])*372+int(d[4:6])*31+int(d[6:])) < 14]
    start = cont[60] if len(cont) > 60 else last
    iso = lambda d: f'{d[:4]}-{d[4:6]}-{d[6:]}'
    reb = [d for d in rebalance_days(days) if d >= start]
    top = lambda R, n: [[c, round(s), round(f), round(t), round(k)] for s, c, f, t, k in R[:n]]
    hist, ranks = [], {}
    for i, d in enumerate(reb):
        R = ranks[d] = rank(D, d)
        if len(R) < 100: continue
        end = reb[i + 1] if i + 1 < len(reb) else last
        t5 = [[*x, price(D, x[0], d), price(D, x[0], end)] for x in top(R, 5)]
        ret = [x[6] / x[5] - 1 for x in t5]
        uni = st.median(price(D, r[1], end) / price(D, r[1], d) - 1 for r in R)
        hist.append({'d': iso(d), 'e': iso(end), 'open': end == last and i + 1 == len(reb), 'p': t5, 'r': round(st.mean(ret) * 100, 1), 'm': round(uni * 100, 1), 'n': len(R)})
    now = rank(D, last)
    daily = [[iso(d), [x[1] for x in rank(D, d)[:5]]] for d in cont[-10:] if d >= start][::-1]
    chk = []
    for d, L in json.loads((ROOT / 'official_top5.json').read_text()).items():
        k = d.replace('-', '')
        if k not in ranks and k >= start and k in days: ranks[k] = rank(D, k)
        if k in ranks and ranks[k]:
            pos = {r[1]: j + 1 for j, r in enumerate(ranks[k])}
            chk.append({'d': d, 'n': len(pos), 'pos': [[c, pos.get(c)] for c in L]})
    ww = json.loads((ROOT / 'winner_weights.json').read_text(encoding='utf-8'))
    out = {'w': ww, 'g': {k: round(100 * sum(weights()[j] for j in v)) for k, v in G.items()}, 'asof': iso(last), 'now': top(now, 20), 'n': len(now), 'days': daily, 'hist': hist[::-1], 'check': chk}
    (ROOT / 'web' / 'winners.json').write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    nm = lambda c: f'{D.name.get(c, "")}{c}'
    print('今日', iso(last), out['n'], [(nm(x[0]), x[1:]) for x in out['now'][:5]])
    for h in hist: print(h['d'], '→', h['e'], f"Top5 {h['r']:+}% 候選股中位數 {h['m']:+}%", [nm(x[0]) for x in h['p']], h['n'])
    for c in chk: print('官方', c['d'], [(nm(a), b) for a, b in c['pos']], '/', c['n'])
if __name__ == '__main__': main()
