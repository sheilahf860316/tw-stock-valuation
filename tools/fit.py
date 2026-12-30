#!/usr/bin/env python3
"""用官方 16 日名單擬合總分權重（條件 logit：官方檔 vs 同日其他候選股），以「留一個月不看」檢驗。
指標都先換成當天候選股的百分位；缺值＝40 分並另記。只用選股當天已公布的資料。純標準庫。"""
import bisect, json, math, statistics as st, sys, winners as W
N = ['營收年增3月', '營收加速', 'EPS半年變化', '明年EPS成長', 'EPS上修', '60日漲', '距月線', '距季線', '距高點', '外資20', '投信20',
     '單月年增', '累計12月年增', '月增', '5日漲', '1日漲', '20日漲', '量比', '外資5', '投信5', '外資1', '投信1', '成交額', '低本益比']
def extra(D, c, d):
    px = D.px[c]; i = bisect.bisect_right(px, (d, 1e18, 1e18)); p = px[i-61:i]; C = [x[1] for x in p]; V = [x[2] for x in p]
    ym = W.back(d, 1 if int(d[6:]) > 10 else 2)
    a, b = D.rev.get(ym, {}).get(c), D.rev.get(W.back(ym, 1), {}).get(c)
    mom = a[0] / b[0] - 1 if a and b and b[0] > 0 else None
    I = D.inst.get(c, {}); vol = lambda n: sum(V[-n:]) or 1
    chip = lambda j, n: (sum(I[x[0]][j] for x in p[-n:] if x[0] in I) / vol(n)) if any(x[0] in I for x in p[-n:]) else None
    e = [x for x in D.eps.get(c, []) if x[0] <= d]
    ep = e[-1][1] / C[-1] if e and W.back(e[-1][0], 0) >= W.back(d, 2) else None
    return [W.growth(D, c, ym, 1), W.growth(D, c, ym, 12), mom, C[-1]/C[-6]-1, C[-1]/C[-2]-1, C[-1]/C[-21]-1, sum(V[-5:])/5/(st.mean(V[-60:]) or 1),
            chip(0, 5), chip(1, 5), chip(0, 1), chip(1, 1), st.mean(x*y for x, y in zip(C[-20:], V[-20:])), ep]
def table(D, d):
    F = {}
    for c in D.px:
        x = W.factors(D, c, d)
        if x: F[c] = x['f'] + x['t'] + x['c'] + extra(D, c, d)
    cols = [sorted(v[j] for v in F.values() if v[j] is not None) for j in range(len(N))]
    pc = lambda j, x: .4 if x is None or len(cols[j]) < 20 else (bisect.bisect_left(cols[j], x) + bisect.bisect_right(cols[j], x)) / 2 / len(cols[j])
    return {c: [pc(j, v[j]) for j in range(len(N))] for c, v in F.items()}
def fit(sets, cols, l2=2.0, steps=400, lr=.5):
    """sets: [(官方代號, 表)]；回傳非負權重（指標只能加分）。"""
    w = [0.0] * len(cols); n = sum(len(o) for o, _ in sets)
    for _ in range(steps):
        g = [-l2 * x / n for x in w]
        for off, T in sets:
            X = [[v[j] for j in cols] for v in T.values()]; s = [sum(a*b for a, b in zip(w, x)) for x in X]; m = max(s)
            e = [math.exp(z - m) for z in s]; tot = sum(e); mean = [sum(p*x[k] for p, x in zip(e, X)) / tot for k in range(len(cols))]
            for c in off:
                for k, j in enumerate(cols): g[k] += (T[c][j] - mean[k]) / n
        w = [max(0, x + lr * 5 * y) for x, y in zip(w, g)]
    return w
def ranks(T, w, cols, off):
    o = sorted(T, key=lambda c: -sum(a * T[c][j] for a, j in zip(w, cols))); return [o.index(c) + 1 for c in off]
if __name__ == '__main__':
    D = W.Data(); sets = []; miss = []
    for d, L in json.loads((W.ROOT / 'official_top5.json').read_text()).items():
        k = d.replace('-', '')
        if k not in D.days['twse']: continue
        T = table(D, k)
        if len(T) < 100: continue
        off = [c for c in L if c in T]; miss += [(d, D.name.get(c, c), D.mk.get(c)) for c in L if c not in T]
        if off: sets.append((off, T, d))
    A = list(range(len(N))); G = {'原始11項': A[:11], '全部24項': A, '只看基本面': [0, 1, 2, 3, 4, 11, 12, 13], '只看股價': [5, 6, 7, 8, 14, 15, 16, 17], '只看籌碼': [9, 10, 18, 19, 20, 21]}
    print('月份', len(sets), '官方檔', sum(len(s[0]) for s in sets), '缺', len(miss), miss)
    for n, cols in G.items():
        r = []
        for i, (o, T, d) in enumerate(sets):
            w = fit([(a, b) for k, (a, b, _) in enumerate(sets) if k != i], cols); r += ranks(T, w, cols, o)
        w = fit([(a, b) for a, b, _ in sets], cols); ins = [x for o, T, _ in sets for x in ranks(T, w, cols, o)]
        q = lambda r: f'前5 {sum(x<=5 for x in r)}　前20 {sum(x<=20 for x in r)}　中位 {st.median(r):.0f}'
        print(f'{n}｜沒看過的月份：{q(r)}／{len(r)}｜看過的：{q(ins)}'); t = sum(w) or 1
        print('   ', '、'.join(f'{N[j]} {x/t*100:.0f}%' for x, j in sorted(zip(w, cols), reverse=True) if x / t > .02))
    if '--scores' in sys.argv:
        for d, S in json.loads((W.ROOT / 'official_scores.json').read_text()).items():
            k = d[:10].replace('-', '').replace('1216', '1215'); T = table(D, k)
            for c, s in S.items():
                if c in T: print(k, s, D.name[c], ' '.join(f'{n}{T[c][j]*100:.0f}' for j, n in enumerate(N)))
