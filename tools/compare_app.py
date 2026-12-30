#!/usr/bin/env python3
"""把自算的平均／標準差／位階與股市隱者截圖反推值並列。截圖日期不明，所以主要比較平均與標準差。"""
import json, statistics as st
from build import build, ROOT
APP = {'2330': (18.99, 3.72, -1.45), '3037': (25.90, 17.36, -0.71), '6488': (18.35, 10.15, -0.13), '2379': (17.27, 4.48, 0.85)}
def series(rows, key): return [r[1] / r[key] for r in rows if r[key] and r[key] > 0 and r[1] / r[key] <= 100]
if __name__ == '__main__':
    for c, (m, s, z) in APP.items():
        d = json.loads((ROOT / 'web' / 'd' / f'{int(c) % 100:02d}.json').read_text())[c]['m']
        print(f'\n{c} 截圖 m {m} σ {s} z {z:+}（隱含目前PE {m+z*s:.1f}）｜我們目前 今年 {d[-1][1]/d[-1][2]:.1f}x 明年 {d[-1][1]/d[-1][4]:.1f}x｜{len(d)} 個月')
        for key, n in ((4, '明年'), (2, '今年'), (6, '近四季')):
            for w in (60, 36):
                x = series(d[-w:], key)
                if len(x) > 5: print(f'  {n:4}{w//12}年 n={len(x):2} m {st.mean(x):5.1f} σ {st.pstdev(x):5.1f}  誤差 m {st.mean(x)/m*100-100:+4.0f}% σ {st.pstdev(x)/s*100-100:+4.0f}%')
