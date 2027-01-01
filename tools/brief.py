#!/usr/bin/env python3
"""個股總結 → web/b/（依代號末兩碼）。只讀 build.py 產生的 web/ 資料與 factset_target.csv，不影響其他頁面。
每檔：{t:結論, v:等級0–2, tags:[型態], s:[[標題,內容]], n:還沒買, h:已經持有}
g:行動計畫（上下價位、機率、進出場），規則與檢驗見 outlook.py、tools/calib.py。
機率是歷史上類似位置的比例，不是保證。
"""
import csv, json, statistics as st
from datetime import date
from pathlib import Path
from rebuild_monthly import load_reports
import outlook as OL
WEB = Path(__file__).resolve().parent.parent / 'web'; ROOT = WEB.parent

def fp(x): return f'{x:,.0f}' if x >= 1000 else f'{x:.1f}' if x >= 100 else f'{x:.2f}'
pct = lambda x: f'{x*100:+.0f}%'
def shift(iso, n):
    k = int(iso[:4]) * 12 + int(iso[5:7]) - 1 - n
    return f'{k//12}-{k%12+1:02d}{iso[7:]}'

def extreme(V):
    """今天的量是近幾日最低／最高（含今天，至少 10 日才算）。"""
    lo = next((i for i, v in enumerate(reversed(V[:-1])) if v <= V[-1]), len(V) - 1) + 1
    hi = next((i for i, v in enumerate(reversed(V[:-1])) if v >= V[-1]), len(V) - 1) + 1
    return lo, hi

def streak(x):
    """連續買超(+n)或賣超(-n)天數。"""
    n = 0
    for v in reversed(x):
        if not v or (n and (v > 0) != (n > 0)): break
        n += 1 if v > 0 else -1
    return n

def flow(name, x):
    a5, a20, n = sum(x[-5:]), sum(x[-20:]), streak(x)
    w = lambda v: f"{'買超' if v > 0 else '賣超'} {abs(v):,.0f} 張" if v else '買賣相抵'
    t = f'{name}近5日{w(a5)}' + (f'、近20日{w(a20)}' if len(x) >= 20 else '')
    return t + (f"，已連{abs(n)}日{'買' if n > 0 else '賣'}超" if abs(n) >= 3 else '')

def plan(k, v, spring):
    """上下價位＋歷史機率 → 可執行的進出場。v：0 偏弱 1 觀望 2 偏強"""
    x = OL.levels(k); p, T, S = x['p'], x['T'], x['S']; up, dn, no, cnt = OL.odds(x); lo, _, hi = OL.band(x)
    t1, t2, s1, s2 = T[0][0], T[1][0], S[0][0], S[1][0]; C = [r[3] for r in k]
    lean = '偏向先往上' if up-dn >= 8 else '偏向先往下' if dn-up >= 8 else '上下機會差不多'
    ex = [f'未來約 10 個交易日，股價大多落在 {fp(lo)}～{fp(hi)}（歷史上約三分之二的情況）。',
          f'{lean}：先碰到 {fp(t1)} 的機率約 {up}%，先跌到 {fp(s1)} 約 {dn}%，兩邊都沒碰到約 {no}%。']
    for m, nm in ((20, '月線'), (60, '季線')):
        q = OL.deduct(C, m)
        if q: ex.append(f"{nm}扣抵：未來 5 天扣掉的平均價是 {fp(q)}，{'低' if q < p else '高'}於現價，股價守在這附近的話{nm}會往{'上，形成支撐' if q < p else '下，形成壓力'}。")
    tn = min(OL.turn([r[1] for r in k], [r[2] for r in k]), key=lambda z: z[2], default=None)
    if tn: ex.append(f"轉折日：從近 60 日{tn[0]}算起第 {tn[1]} 個交易日，" + (f'今天就是 {tn[3]} 日轉折' if not tn[2] else f'再 {tn[2]} 個交易日是 {tn[3]} 日轉折') + '。回測顯示轉折日只比平常略容易變盤，當提醒就好。')
    loss = lambda e: f'買 10 萬元，停損約虧 {(e-s1)/e*100000:,.0f} 元'
    if v == 0:
        act = '先不買'; nb = f'目前偏弱，先不接。收盤站上 {fp(t1)} 才算轉強，站上後看 {fp(t2)}；跌破 {fp(s1)} 下一個支撐在 {fp(s2)}。'
        ho = f'反彈到 {fp(t1)} 附近先賣一半。收盤跌破 {fp(s1)} 就出場，不要攤平，下方看 {fp(s2)}。'
    else:
        if v and OL.buyable(x):
            act = '可小量進場'; nb = f'現價 {fp(p)} 附近可以先買三分之一。{fp(t1)} 賣一半，剩下看 {fp(t2)}；收盤跌破 {fp(s1)} 停損。可能賺 {pct(t1/p-1)}、賠 {pct(s1/p-1)}，{loss(p)}。'
        else:
            e = (t1+1.5*s1)/2.5; act = '等價位'
            if x['far'] <= .15 and e < p*.995: nb = f'現價買不划算（往上 {pct(t1/p-1)}，往下 {pct(s1/p-1)}）。等拉回 {fp(e)} 以下再買，{fp(t1)} 賣一半，收盤跌破 {fp(s1)} 停損，{loss(e)}。或等收盤站上 {fp(t1)} 再買，目標 {fp(t2)}。'
            elif x['far'] > .15: nb = f"現價比月線高 {x['far']*100:.0f}%，追高風險大。等拉回 {fp(s1)} 附近守住再買；{fp(t1)} 賣一半，跌破 {fp(s2)} 停損。"
            else: nb = f'往上空間還夠，但歷史勝算不夠好。等收盤站上 {fp(t1)} 再買，目標 {fp(t2)}；跌破 {fp(s1)} 就不考慮。'
        ho = f'續抱。到 {fp(t1)} 先賣一半，剩下看 {fp(t2)}；收盤跌破 {fp(s1)} 出場。'
    if spring: nb += '已有破底翻，守住近 5 日低點才算成立。'
    row = lambda q: [[fp(a), f'{(a/p-1)*100:+.1f}%', '、'.join(w[:3])] for a, w in q]
    return {'act': act, 'T': row(T), 'S': row(S), 'o': [up, dn, no], 'x': ex}, nb, ho

def rule(k, inst):
    """量價突破（回測 research/sig.py）：收盤首次創 60 天新高、量 ≥ 20 日均量 1.5 倍、外資＋投信近 5 天買超 > 成交量 3%。
    x：出場價，下一個交易日起收盤低於它就隔天賣（近 20 天最低價）。成交金額太小不列入。"""
    O, H, L, C, V = zip(*k); h = max(H[-61:-1]); vr = V[-1] / (st.mean(V[-21:-1]) or 1); v5 = sum(V[-5:])
    chip = sum(r[0] + r[1] for r in inst[-5:]) / v5 if len(inst) >= 5 and v5 else None
    first = len(k) < 62 or C[-2] <= max(H[-62:-2]); liq = st.mean(a * b for a, b in zip(C[-20:], V[-20:])) * 1000 >= 2e7
    ok = [C[-1] > h and first, vr >= 1.5, chip is not None and chip > .03]
    return {'ok': ok, 'all': all(ok) and liq, 'first': first, 'liq': liq, 'h': fp(h), 'vr': round(vr, 1), 'chip': None if chip is None else round(chip * 100, 1), 'x': fp(min(L[-20:]))}

def analyse(k, inst, row, tg, rep, asof):
    O, H, L, C, V = zip(*k); p = C[-1]; ma = lambda n, e=0: st.mean(C[len(C)-n-e:len(C)-e])
    m5, m10, m20 = ma(5), ma(10), ma(20); m60 = ma(60) if len(C) >= 60 else None
    kk = d = 50; K, D = [], []
    for i in range(len(C)):
        lo, hi = min(L[max(0, i-8):i+1]), max(H[max(0, i-8):i+1])
        kk = kk*2/3 + ((C[i]-lo)/(hi-lo)*100 if hi > lo else 50)/3; d = d*2/3 + kk/3; K.append(kk); D.append(d)
    cross = next((i for i in range(1, 6) if (K[-i] > D[-i]) != (K[-i-1] > D[-i-1])), None); gold = K[-1] > D[-1]
    n = min(120, len(C)); lo, hi = min(L[-n:]), max(H[-n:]); pos = (p-lo)/(hi-lo) if hi > lo else .5
    v5, v20 = st.mean(V[-5:]), st.mean(V[-21:-1]) or 1; vr = V[-1]/v20; vlo, vhi = extreme(V[-120:]); chg = p/C[-2]-1
    low20, high20 = min(L[-25:-5]), max(H[-21:-1]); tags = []
    # 型態
    broke = min(L[-5:]) < low20; spring = broke and p > low20 and p > m5
    if spring: tags.append('破底翻')
    elif p < min(L[-21:-1]): tags.append('跌破20日低點')
    if p > high20: tags.append('突破20日高點' + ('（帶量）' if vr >= 1.5 else '（量不足）'))
    base = st.mean(V[-60:]); dry = v5 < .6*base and (vlo >= 20 or v5 < .4*base)
    if pos < .3 and dry: tags.append('低檔量縮')
    elif pos > .7 and dry: tags.append('高檔量縮')
    if vr >= 2: tags.append('爆量上漲' if chg > .02 else '爆量下跌' if chg < -.02 else '爆量不漲')
    if pos < .5 and min(L[-10:]) > min(L[-30:-10]) and p > m20: tags.append('底部墊高')
    if cross and gold: tags.append('低檔KD黃金交叉' if min(K[-cross-1:]) < 30 else 'KD黃金交叉')
    if cross and not gold: tags.append('高檔KD死亡交叉' if max(K[-cross-1:]) > 70 else 'KD死亡交叉')
    for nm, j in (('投信', 1), ('外資', 0)):
        q = streak([x[j] for x in inst])
        if abs(q) >= 5: tags.append(f"{nm}連{'買' if q > 0 else '賣'}{abs(q)}日")
    # 文字
    al = [(5, m5), (10, m10), (20, m20)] + ([(60, m60)] if m60 else []); up = [f'{a}' for a, m in al if p >= m]; dn = [f'{a}' for a, m in al if p < m]
    tech = '；'.join(x for x in ('站上 ' + '、'.join(up) + ' 日線' if up else '', '跌破 ' + '、'.join(dn) + ' 日線' if dn else '') if x) + f'。目前在近{n}日高低區間的 {pos*100:.0f}% 位置（0% 是最低點）。'
    kd = f"K {K[-1]:.0f}、D {D[-1]:.0f}，" + (f"{'今天' if cross == 1 else f'{cross-1} 個交易日前'}{'黃金' if gold else '死亡'}交叉" if cross else f"K 在 D {'之上' if gold else '之下'}") + ('，已進入 80 以上的過熱區' if K[-1] >= 80 else '，在 20 以下的超賣區' if K[-1] <= 20 else '') + '。'
    vol = f'今天 {V[-1]:,.0f} 張，是 20 日均量的 {vr:.1f} 倍' + (f'，近 {vlo} 日最低量' if vlo >= 10 else f'，近 {vhi} 日最高量' if vhi >= 10 else '') + f"。近5日均量比近60日{'少' if v5 < base else '多'} {abs(v5/base-1)*100:.0f}%。"
    F, T = [x[0] for x in inst], [x[1] for x in inst]
    chips = flow('外資', F) + '；' + flow('投信', T) + '。' if len(inst) >= 5 else '法人資料不足 5 天。'
    est = []; stale = False; t = [x for x in tg if shift(asof, 6) <= x[0] <= asof]; upside = None
    if t:
        day, _, tp = t[-1]; upside = tp/p-1; est.append(f'FactSet 目標價中位數 {fp(tp)}（{day[5:].replace("-", "/")}），比現價{pct(upside)}')
        if tp != t[0][2]: est[-1] += f"，半年內{'調高' if tp > t[0][2] else '調低'} {abs(tp/t[0][2]-1)*100:.0f}%"
        since = (date.fromisoformat(asof) - date.fromisoformat(day)).days
        stale = since > 45 and abs(upside) > .3
        if stale: est.append(f'這個目標價已 {since} 天沒更新，差距這麼大，可能過時')
    y = str(int(asof[:4]) + 1); r = [x for x in rep.get(y, []) if x[0] <= asof]
    if r and r[-1][0] >= shift(asof, 6):
        old = [x for x in r if x[0] <= shift(asof, 3)]; e = r[-1][1]; g = e/old[-1][1]-1 if old and old[-1][1] > 0 else None
        est.append(f'{y} 年預估 EPS {e:g}' + (f"，近3個月{'上修' if g > 0 else '下修'} {abs(g)*100:.0f}%" if g is not None and abs(g) >= .01 else '，近3個月沒什麼變' if g is not None else ''))
    zn = lambda z: '便宜' if z < -1.5 else '偏低' if z < -.5 else '合理' if z < .5 else '偏高' if z < 1.5 else '昂貴'
    lab, zz = next(((l, row[j][3]) for l, j in (('明年EPS', 7), ('近四季EPS', 8)) if row[j]), (None, None))
    if lab: est.append(f'本益比位階 {zz:+.2f}（{zn(zz)}，用{lab}）')
    if not t and not r: est.insert(0, '近期沒有 FactSet 法人預估')
    # 結論：四面向各 -1/0/1
    s_t = 1 if p > m5 and p > m20 and gold else -1 if p < m5 and p < m20 and not gold else 0
    vs = sum(V[-5:]) or 1; big = (sum(F[-5:]) + sum(T[-5:]))/vs if len(inst) >= 5 else 0
    s_c = 1 if big > .03 else -1 if big < -.03 else 0
    s_v = 0 if zz is None else 1 if zz < -.5 else -1 if zz > .5 else 0
    word = lambda s, a, b, c: a if s > 0 else c if s < 0 else b
    tot = s_t*2 + s_c; v = 2 if tot >= 2 else 0 if tot <= -2 else 1
    head = {2: '偏強', 1: '觀望', 0: '偏弱'}[v]
    why = f"技術面{word(s_t, '偏強', '還沒表態', '偏弱')}、法人近5日{word(s_c, '偏買', '沒有明顯方向', '偏賣')}" + ('' if zz is None else f"、估值{zn(zz)}")
    g, nb, ho = plan(k, v, spring)
    if v20 * p * 1000 < 2e7: nb += '成交量很小，買賣價差會吃掉獲利，部位要更小。'
    return {'t': head, 'v': v, 'w': why, 'tags': tags, 's': [['技術面', tech], ['KD', kd], ['成交量', vol], ['法人買賣', chips], ['法人預估', '；'.join(est) + '。']], 'n': nb, 'h': ho, 'g': g}

def main():
    meta = json.loads((WEB/'meta.json').read_text(encoding='utf-8')); S = {r[0]: r for r in json.loads((WEB/'stocks.json').read_text(encoding='utf-8'))}
    T = {}
    for r in list(csv.reader((ROOT/'factset_target.csv').open(encoding='utf-8')))[1:]: T.setdefault(r[2], []).append((r[0], r[1], float(r[3])))
    for x in T.values(): x.sort()
    R = load_reports(); out = {}; short = []
    for f in sorted((WEB/'d').glob('*.json')):
        for c, x in json.loads(f.read_text(encoding='utf-8')).items():
            k = [r for r in x['k'] if r]; i = [r for r in x['i'] if r]
            if len(k) < 61 or not x['k'][-1]: short.append(c); continue
            out[c] = analyse(k, i, S[c], T.get(c, []), R.get(c, {}), meta['asof']); out[c]['r'] = rule(k, i)
    B = WEB/'b'; B.mkdir(exist_ok=True)      # 依代號末兩碼分檔，手機只下載需要的那一份
    for q in range(100):
        (B/f'{q:02d}.json').write_text(json.dumps({'asof': meta['asof'], 'b': {c: v for c, v in out.items() if c[-2:] == f'{q:02d}'}}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    hit = sorted((c for c, v in out.items() if v['r']['all']), key=lambda c: -out[c]['r']['chip'])
    (WEB/'breakout.json').write_text(json.dumps({'asof': meta['asof'], 'rows': [[c, fp(S[c][3]), out[c]['r']['x'], out[c]['r']['vr'], out[c]['r']['chip']] for c in hit]}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('量價突破', len(hit), hit)
    from collections import Counter
    print('個股總結', meta['asof'], len(out), '檔；資料不足', len(short), Counter(x['t'] for x in out.values()), Counter(t for x in out.values() for t in x['tags']).most_common())
if __name__ == '__main__': main()
