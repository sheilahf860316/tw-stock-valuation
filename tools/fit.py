#!/usr/bin/env python3
"""用官方 16 日名單擬合總分權重（條件 logit：官方檔 vs 同日其他候選股），以「留一個月不看」檢驗。
指標都先換成當天候選股的百分位；缺值＝40 分並另記。只用選股當天已公布的資料。
只在本機擬合時需要 numpy；每日更新不會執行這支。--save 寫入 winner_weights.json。"""
import json, statistics as st, sys, numpy as np, winners as W
from winners import N, table
def fit(sets, cols, l2=2.0, steps=400, lr=2.5):
    """sets: [(官方代號, 表)]；回傳非負權重（指標只能加分）。"""
    w = np.zeros(len(cols)); n = sum(len(o) for o, _ in sets); S = []
    for off, T in sets:
        c = list(T); S.append((np.array([T[x] for x in c])[:, cols], [c.index(x) for x in off]))
    for _ in range(steps):
        g = -l2 * w / n
        for X, o in S:
            z = X @ w; p = np.exp(z - z.max()); p /= p.sum(); g = g + (X[o].sum(0) - len(o) * (p @ X)) / n
        w = np.maximum(0, w + lr * g)
    return w.tolist()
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
    if '--save' in sys.argv:
        w = fit([(a, b) for a, b, _ in sets], A); t = sum(w); r = []
        for i, (o, T, d) in enumerate(sets): r += ranks(T, fit([(a, b) for k, (a, b, _) in enumerate(sets) if k != i], A), A, o)
        (W.ROOT / 'winner_weights.json').write_text(json.dumps({'w': {n: round(x / t, 4) for n, x in zip(N, w) if x / t > .0005},
            'months': len(sets), 'n': len(r), 'top5': sum(x <= 5 for x in r), 'top20': sum(x <= 20 for x in r), 'until': sets[-1][2]}, ensure_ascii=False, indent=1), encoding='utf-8')
    if '--scores' in sys.argv:
        for d, S in json.loads((W.ROOT / 'private' / 'official_scores.json').read_text()).items():
            k = d[:10].replace('-', '').replace('1216', '1215'); T = table(D, k)
            for c, s in S.items():
                if c in T: print(k, s, D.name[c], ' '.join(f'{n}{T[c][j]*100:.0f}' for j, n in enumerate(N)))
