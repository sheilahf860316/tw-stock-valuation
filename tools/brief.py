#!/usr/bin/env python3
"""個股總結 → web/brief.json。只讀 build.py 產生的 web/ 資料與 factset_target.csv，不影響其他頁面。
每檔：{t:結論, v:等級0–2, tags:[型態], s:[[標題,內容]], n:還沒買, h:已經持有}
全部是固定規則整理現況，不是漲跌預測。
"""
import csv, json, statistics as st
from datetime import date
from pathlib import Path
from rebuild_monthly import load_reports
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
    stop = min(L[-10:]); heat = [x for x, y in ((f'K 已到 {K[-1]:.0f}', K[-1] >= 80), (f'比月線高 {(p/m20-1)*100:.0f}%', p > m20*1.08)) if y]; a1, a2 = max(m10, m20), min(m10, m20); nm = {m10: '10 日線', m20: '月線'}
    if v == 2:
        nb = f"先不追高（{'、'.join(heat)}）。等拉回{nm[a1]} {fp(a1)} 附近沒有跌破再考慮。" if heat else f'可以列入優先觀察。拉回{nm[a1]} {fp(a1)} 附近守得住再考慮，不要一次買滿。'
        if s_v < 0: nb += '估值已經偏高，部位要更小。'
        ho = f'趨勢還在，可以續抱。收盤跌破{nm[a1]} {fp(a1)} 先減碼，再跌破{nm[a2]} {fp(a2)} 就考慮出場。'
    elif v == 1:
        need = ([f'收盤站上月線 {fp(m20)}'] if p < m20 else []) + ([f'站上 5 日線 {fp(m5)}'] if p < m5 else []) + ([] if gold else ['KD 重新黃金交叉']) + (['法人由賣轉買'] if s_c < 0 else [])
        nb = '先等訊號：' + '、'.join(need or ['帶量突破 20 日高點 ' + fp(high20)]) + '。'
        if spring: nb += f'已有破底翻，守住 {fp(min(L[-5:]))} 才算成立。'
        ho = f'先不加碼。跌破近10日低點 {fp(stop)}，代表轉弱，要考慮出場。'
    else:
        nb = f'先不要接。至少等收盤站回 5 日線 {fp(m5)}、KD 黃金交叉，而且法人不再連續賣超。' + ('估值雖低，但便宜不等於止跌。' if s_v > 0 else '')
        ho = f"反彈到月線 {fp(m20)} 站不上去就減碼；{'今天已是近10日最低點附近，' if p <= stop*1.02 else ''}跌破 {fp(stop)} 不要再攤平。"
    if v20 * p * 1000 < 2e7: nb += '成交量很小，買賣價差會吃掉獲利。'
    return {'t': head, 'v': v, 'w': why, 'tags': tags, 's': [['技術面', tech], ['KD', kd], ['成交量', vol], ['法人買賣', chips], ['法人預估', '；'.join(est) + '。']], 'n': nb, 'h': ho}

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
            out[c] = analyse(k, i, S[c], T.get(c, []), R.get(c, {}), meta['asof'])
    (WEB/'brief.json').write_text(json.dumps({'asof': meta['asof'], 'b': out}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    from collections import Counter
    print('個股總結', meta['asof'], len(out), '檔；資料不足', len(short), Counter(x['t'] for x in out.values()), Counter(t for x in out.values() for t in x['tags']).most_common())
if __name__ == '__main__': main()
