#!/usr/bin/env python3
"""cache/market + factset_eps.csv → web/（全市場頁面的資料）。

  web/meta.json      資料日期、各市場交易日
  web/stocks.json    每檔一列摘要（總覽、搜尋、篩選用）
  web/d/NN.json      個股明細，依 代號 % 100 分成 100 檔，頁面點到才載入
每月列：[月份, 收盤, 今年EPS, 旗標, 明年EPS, 旗標, 近四季EPS]
"""
import json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
from rebuild_monthly import load_reports, estimate

ROOT = Path(__file__).resolve().parent.parent
MK = ROOT / 'cache' / 'market'; WEB = ROOT / 'web'
KDAYS, IDAYS, MIN_PTS, STALE = 250, 120, 24, 12

def load(kind, mk):
    return {f.stem.split('_')[2]: json.loads(f.read_text(encoding='utf-8')) for f in sorted(MK.glob(f'{kind}_{mk}_*.json'))}

def months_between(a, b):
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])

def stock_days():
    """個股月檔（fetch.py 下載過的）→ {code: {日期: [開,高,低,收,量]}}，補全市場日檔還沒下載到的日期。"""
    from market import num
    out = defaultdict(dict)
    for f in (ROOT / 'cache').glob('*_day_*.json'):
        j = json.loads(f.read_text(encoding='utf-8')); otc = f.name.startswith('tpex')
        for r in (j['tables'][0] if otc else j)['data']:
            y, m, d = r[0].strip().split('/'); v = [num(x) for x in r[3:7]]
            if None not in v: out[f.name.split('_')[2]][f'{int(y)+1911}{m}{d}'] = v + [round(num(r[1]) / (1 if otc else 1000))]
    return out

def position(rows, key, n=60):
    """明年EPS（key 4）與股市隱者相同：色帶用「今年EPS」的歷史，再放上目前的明年本益比（見 compare_app.py）。
    位階：[目前PE, 平均, 標準差, z]；目前沒有 EPS 或有效月數不足回傳 None。與網頁 peCalc 相同算法。"""
    rows = rows[-n:]; e = rows[-1][key]
    if not e or e <= 0: return None
    h = 2 if key == 4 else key
    pe = [r[1] / r[h] for r in rows if r[h] and r[h] > 0 and r[1] / r[h] <= 100]
    cur = rows[-1][1] / e
    if len(pe) < MIN_PTS or cur > 100: return None
    mu, sd = st.mean(pe), st.pstdev(pe)
    return [round(cur, 2), round(mu, 2), round(sd, 2), round((cur - mu) / sd, 2)] if sd else None

def build():
    rep = load_reports(); shards = defaultdict(dict); summary = []; meta = {'dates': {}, 'inst': {}}
    asof = None; SD = stock_days()
    for mk in ('twse', 'tpex'):
        Q, P, I = load('quote', mk), load('pe', mk), load('inst', mk)
        days = sorted(Q); last = days[-1]; asof = max(asof or last, last)
        ends = {d[:6]: d for d in days}                         # 每月最後一個有資料的交易日
        months = sorted(ends)[-60:]
        kd = days[-KDAYS:]
        # 較早的月底檔不是連續日K：從後往前，遇到超過 14 天的缺口就截斷
        from datetime import datetime as T
        cut = 0
        for i in range(len(kd) - 1, 0, -1):
            if (T.strptime(kd[i], '%Y%m%d') - T.strptime(kd[i-1], '%Y%m%d')).days > 14: cut = i; break
        kd = sorted(set(kd[cut:]) | {d for d in SD['2330' if mk == 'twse' else '8299'] if d <= last})[-KDAYS:]; idd = sorted(I)[-IDAYS:]
        iso = lambda d: f'{d[:4]}-{d[4:6]}-{d[6:]}'
        meta['dates'][mk] = [iso(d) for d in kd]; meta['inst'][mk] = [iso(d) for d in idd]
        for c, q in Q[last].items():
            # 實際全年 EPS ＝ 次年 4 月底收盤 ÷ 官方本益比（當時的近四季即前一年度）
            act = {}
            for y in range(int(last[:4]) - 5, int(last[:4])):
                d = ends.get(f'{y+1}04')
                if d and c in Q[d] and P.get(d, {}).get(c): act[str(y)] = round(Q[d][c][4] / P[d][c], 2)
            rows = []
            reports = rep.get(c, {})
            for ym in months:
                d = ends[ym]; x = Q[d].get(c)
                if not x: continue
                m = f'{ym[:4]}/{ym[4:]}'; y = int(ym[:4]); row = [m, x[4]]
                for yy in (y, y + 1):
                    past = [r[0] for r in reports.get(str(yy), []) if r[0][:7] <= m.replace('/', '-')]
                    if past and months_between(past[-1], m) > STALE: e, f = None, ''     # 共識過舊視為沒有
                    else: e, f, _ = estimate(rep, {c: act}, c, yy, m)
                    if ym == months[-1] and f != 'F' and not past: e, f = None, ''      # 目前值必須是真的共識
                    row += [round(e, 2) if e is not None else None, f if e is not None else '']
                pe = P.get(d, {}).get(c); row.append(round(x[4] / pe, 2) if pe else None)
                rows.append(row)
            k = [Q[d][c][1:] if c in Q.get(d, {}) else SD.get(c, {}).get(d, 0) for d in kd]
            i = [I[d].get(c, 0) for d in idd]
            newest = max((r[0] for v in reports.values() for r in v), default='')
            prev = next((r[3] for r in reversed(k[:-1]) if r), None)
            pos = [position(rows, j) for j in (2, 4, 6)]
            f5 = sum(z[0] for z in i[-5:] if z); t5 = sum(z[1] for z in i[-5:] if z)
            chg = round((q[4] / prev - 1) * 100, 2) if prev else None
            summary.append([c, q[0], mk, q[4], chg, q[5], *pos, f5, t5, newest])
            shards[int(c) % 100][c] = {'m': rows, 'k': k, 'i': i, 'est': newest}
    meta['asof'] = f'{asof[:4]}-{asof[4:6]}-{asof[6:]}'
    J = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))
    (WEB / 'd').mkdir(parents=True, exist_ok=True)
    (WEB / 'meta.json').write_text(J(meta), encoding='utf-8')
    summary.sort(key=lambda r: r[0])
    (WEB / 'stocks.json').write_text('[\n' + ',\n'.join(map(J, summary)) + '\n]', encoding='utf-8')
    for n in range(100): (WEB / 'd' / f'{n:02d}.json').write_text(J(shards.get(n, {})), encoding='utf-8')
    size = sum(f.stat().st_size for f in WEB.rglob('*') if f.is_file()) / 1e6
    has = lambda j: sum(1 for r in summary if r[j])
    print(f"資料日期 {meta['asof']}｜{len(summary)} 檔｜有明年EPS位階 {has(7)}｜有近四季位階 {has(8)}｜K {len(meta['dates']['twse'])}/{len(meta['dates']['tpex'])} 天｜法人 {len(meta['inst']['twse'])}/{len(meta['inst']['tpex'])} 天｜{size:.1f} MB")
    return summary, shards

if __name__ == '__main__': build()
