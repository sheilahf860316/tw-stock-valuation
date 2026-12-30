#!/usr/bin/env python3
"""官方 Top 5 在每個指標的百分位（50＝跟一般候選股沒差別，越高代表官方越看重）。
只描述、不調參數；正式擬合要分成「訓練月份」和「沒看過的月份」。"""
import bisect, json, statistics as st, winners as W
N = {'f': ['近3月營收年增', '營收加速', '近四季EPS半年變化', '預估明年EPS成長', '預估EPS上修'], 't': ['60日漲幅', '距月線', '距季線', '距120日高點'], 'c': ['外資20日', '投信20日']}
D = W.Data(); acc = {}; miss = []; pos = []
for d, L in json.loads((W.ROOT / 'official_top5.json').read_text()).items():
    k = d.replace('-', ''); R = W.rank(D, k) if k in D.days['twse'] else []
    if len(R) < 100: continue
    F = {r[1]: r[5] for r in R}; order = [r[1] for r in R]
    for c in L:
        if c not in F: miss.append((d, D.name.get(c, '') + c, D.mk.get(c))); continue
        pos.append((order.index(c) + 1) / len(order) * 100)
        for g in N:
            for j, n in enumerate(N[g]):
                x = F[c][g][j]; a = acc.setdefault(n, [[], 0])
                if x is None: a[1] += 1; continue
                v = sorted(f[g][j] for f in F.values() if f[g][j] is not None); a[0].append(100 * bisect.bisect(v, x) / len(v))
print('比對到', len(pos), '檔；總分百分位中位數（越小越前面）', round(st.median(pos)) if pos else None)
for n, (v, m) in acc.items(): print(f'{n:12} 中位 {st.median(v) if v else 0:5.0f}  平均 {st.mean(v) if v else 0:5.0f}  有值 {len(v)}  缺 {m}')
print('不在候選', len(miss), miss)
