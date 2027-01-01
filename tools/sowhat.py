"""個股總結：只留會影響買不買的事 → 結論、做法、理由。純標準庫。
方向都用 2022/3–2026/12 回測過（research/sector.py、sector2.py），數字是 60 天平均和同日全部股票的差：
  自己強（站上月線、季線且離 60 日高 5% 內）+2.0%；自己弱 −1.4%；弱勢又放量 −2.4%；MACD 零軸下翻紅 −1.7%。
  業務同業一起熱：自己也強的比「自己強但同業不熱」好，但優勢多半來自 2025 年；自己沒跟上的明顯不如強的。
同業：tools/chain.json（產業價值鏈資訊平台的業務分類＋少數人工題材），同類裡再取近 120 日走勢最接近的最多 8 檔。
"""
import json, math, statistics as st
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
CHAIN = json.loads((ROOT / 'tools' / 'chain.json').read_text(encoding='utf-8')); PEERS = 8
TIER = []
for k in ('theme', 'core', 'alt'):
    m = {}
    for name, q in CHAIN[k].items():
        for c in q: m.setdefault(c, []).append((name if k == 'theme' else name.split(' ', 1)[1], q))
    TIER.append(m)

def facts(k, inst):
    O, H, L, C, V = zip(*k); p = C[-1]; m20, m60 = st.mean(C[-20:]), st.mean(C[-60:]); hi = max(H[-61:-1])
    def ema(x, n):
        e, o = x[0], []
        for v in x: e += 2 / (n + 1) * (v - e); o.append(e)
        return o
    dif = [a - b for a, b in zip(ema(C, 12), ema(C, 26))]; hist = [a - b for a, b in zip(dif, ema(dif, 9))]
    up = sum(V[i] for i in range(-20, 0) if C[i] > C[i-1]); dn = sum(V[i] for i in range(-20, 0) if C[i] < C[i-1])
    v5 = st.mean(V[-5:]); big = sum(r[0] + r[1] for r in inst[-5:]) / (v5 * 5) if len(inst) >= 5 and v5 else 0
    return {'p': p, 'm20': m20, 'm60': m60, 's': 2 if p > m20 and p > m60 and p >= hi * .95 else 0 if p < m20 and p < m60 else 1, 'far': p / m20 - 1,
            'dif': dif[-1], 'h': hist[-1], 'turn': next((i for i in range(1, 6) if (hist[-i] > 0) != (hist[-i-1] > 0)), None),
            'ud': up / max(dn, 1), 'v': v5 / (st.mean(V[-60:]) or 1), 'chip': big, 'r5': p / C[-6] - 1, 'r20': p / C[-21] - 1,
            'liq': st.mean(a * b for a, b in zip(C[-20:], V[-20:])) * 1000 >= 2e7}

def groups(X, F):
    """X: code -> 對齊交易日的收盤（缺值 None）。回傳 code -> (分類名稱, 同業代號)。"""
    R = {}
    for c, x in X.items():
        x = x[-121:]
        if not F[c]['liq'] or len(x) < 121 or sum(v is None for v in x) > 5: continue
        for i in range(1, len(x)): x[i] = x[i] if x[i] is not None else x[i-1]
        if x[0]: R[c] = [max(-.11, min(.11, math.log(b / a))) for a, b in zip(x, x[1:])]
    if not R: return {}
    mk = [st.mean(z) for z in zip(*R.values())]; Z = {}
    for c, r in R.items():
        y = [a - b for a, b in zip(r, mk)]; m = st.mean(y); y = [a - m for a in y]; n = math.sqrt(math.sumprod(y, y)) or 1; Z[c] = [a / n for a in y]
    out = {}
    for c in Z:
        for t, m in enumerate(TIER):                       # 人工題材 → 主要產業鏈 → 其他主題；有就停
            best = None
            for name, q in m.get(c, []):
                v = sorted(((math.sumprod(Z[c], Z[d]), d) for d in q if d in Z and d != c), reverse=True)[:PEERS]
                if len(v) < (2 if t == 0 else 3): continue
                x = st.mean(a for a, _ in v)
                if best is None or x > best[0]: best = (x, name, [d for _, d in v])
            if best: out[c] = best[1:]; break
    return out

def say(c, f, F, G, name, mkt, light, top5, lv, rev, cheap, fp):
    """回傳 {t 標籤, v 顏色, c 結論, n 還沒買, h 已經持有, i [[項目, 1 加分/0 普通/-1 扣分, 說明]], p [上方價, 機率, 下方價, 機率]}"""
    s, far = f['s'], f['far']; t1, up, s1, dn = lv; I = []; red = light is not None and light < 0; macd = f['dif'] > 0
    if top5: I.append(['贏勢股', 1 if top5 == 'g' else -1 if top5 == 'r' else 0, '這個月選出的 5 檔之一' + ('，選股日是綠燈，照規則抱到下個月換股日。' if top5 == 'g' else '，但選股日是紅燈，照規則這個月不買。' if top5 == 'r' else '，選股日燈號尚未算出。')])
    if light is not None: I.append(['大盤', -1 if red else 1, '在半年線之下，強勢股也容易被拖下來，不適合開新倉。' if red else '在半年線之上，環境可以買。'])
    # 走勢（價格＋MACD 合併）
    if s == 2: I.append(['走勢', 1, '站上月線和季線，也接近 60 天高點，' + ('MACD 同樣偏多。' if macd else 'MACD 還沒轉多，但以股價為準。') + ('不過離月線太遠，現在買容易追在高點。' if far > .15 else '')])
    elif s == 0: I.append(['走勢', -1, '月線和季線都跌破，' + ('MACD 還在零軸上，但股價已經先轉弱。' if macd else 'MACD 翻紅只代表跌得變慢，不是反轉。' if f['h'] > 0 else 'MACD 也偏空，還沒有止跌跡象。')])
    else: I.append(['走勢', 0, '方向還沒出來，' + ('MACD 中期偏多，等股價確認。' if macd else 'MACD 也還沒轉多，不用搶先。')])
    # 同業
    if c in G:
        cat, P = G[c]; n = len(P); ab = sum(F[d]['p'] > F[d]['m20'] for d in P); ex = st.mean(F[d]['r5'] for d in P) - mkt; r = ab / n
        who = f'{cat}：' + '、'.join(name(d) for d in P[:3]) + (f'等 {n} 檔' if n > 3 else f' {n} 檔')
        best = [name(d) for d in sorted(P, key=lambda d: -F[d]['r20']) if F[d]['s'] == 2][:2]; bt = f'想買這個族群，先看更強的{"、".join(best)}。' if best else ''
        if r >= .7 and ex >= .02: q = [1, '，一起發動，不是只有它在漲。同族群買一檔就好。'] if s == 2 else [0, '，族群在漲，它沒跟上。' + bt]
        elif r >= .7: q = [0, '，多數站上月線，但最近沒有特別強。' + ('' if s == 2 else bt)]
        elif r <= .3: q = [0, '，同業都弱，只有它強。先查原因，查不到就不要追。'] if s == 2 else [-1, '，幾乎都在月線下，資金還沒回到這個族群。']
        else: q = [0, '，有強有弱，沒有一起發動。' + ('' if s == 2 else bt)]
        I.append(['同業', q[0], who + q[1]])
    # 買賣力道（量＋法人合併）
    buy, sell = f['chip'] > .03, f['chip'] < -.03; big = '外資和投信近 5 天也在買' if buy else '外資和投信近 5 天在賣' if sell else ''
    if s == 0 and f['v'] > 1.3: I.append(['買賣力道', -1, '股價弱又放量，還有人急著賣，不要接。' + (big.replace('也在買', '雖然在買，但弱勢時常常沒用') + '。' if buy else '')])
    elif f['ud'] > 1.5 or buy and f['ud'] >= 1 / 1.5: I.append(['買賣力道', 0 if sell or s == 0 else 1, ('上漲的日子量比較大，買方積極' if f['ud'] > 1.5 else '量價普通') + (('，' if f['ud'] > 1.5 and not sell else '，但') + big if big else '') + '。' + ('股價還弱，要等它先轉強。' if s == 0 else '')])
    elif f['ud'] < 1 / 1.5 or sell: I.append(['買賣力道', 0 if buy else -1, ('下跌的日子量比較大，賣方積極' if f['ud'] < 1 / 1.5 else '量價普通') + (('，但' if buy or f['ud'] >= 1 / 1.5 else '，') + big.replace('也在買', '在買') if big else '') + '。'])
    bad = rev is not None and rev <= -.05
    if bad: I.append(['獲利預估', -1, '法人在下修。本益比看起來便宜，可能只是獲利還沒降完。'])
    elif rev is not None and rev >= .05: I.append(['獲利預估', 1, '法人在上修，公司賺錢的預期變好。'])
    elif cheap and s < 2: I.append(['本益比', 0, '看起來便宜，但便宜不是買進理由，要等股價先轉強。'])
    back = max(f['m20'], f['m60']); out = f'收盤跌破 {fp(s1)} 就出場'
    if s == 2:
        if red: t, v, cc, nb = '先等大盤', 1, '股票夠強，但大盤不配合。', '放觀察名單。等大盤站回半年線，它還是這麼強再買。'
        elif bad: t, v, cc, nb = '先觀察', 1, '股價強，但獲利預估在下修，兩邊對不上。', '等下次營收或法人預估止穩再看。'
        elif far > .15: t, v, cc, nb = '強，但別追', 1, '走勢強，但短線漲太遠。', f'等拉回月線 {fp(f["m20"])} 附近守住再考慮。'
        else: t, v, cc, nb = '可以考慮', 2, '走勢強，大盤也配合。', f'小部位分批買，{out}。'
        ho = f'續抱，{out}。' + ('先不要加碼。' if red else '')
    elif s == 0: t, v, cc, nb, ho = '先不要買', 0, '弱勢還沒結束，現在買是在猜底。', f'等收盤站回月線和季線（{fp(back)}）再看。', f'不要攤平，{out}。'
    else: t, v, cc, nb, ho = '等方向', 1, '還沒有買的理由，也沒有明確轉壞。', f'等收盤站上 {fp(back)} 再看。' if f['p'] < back else '等它接近 60 天高點、成交量也跟上再看。', f'可以續抱但不加碼，{out}。'
    if s == 1 and red: nb += '大盤也要先站回半年線。'
    if top5 == 'g': t, v, cc, ho = '贏勢股持有中', 2, '這個月的贏勢股，照規則抱到換股日。', '抱到下個月換股日再看新名單。'
    if not f['liq']: nb += '成交量很小，買賣價差會吃掉獲利。'
    return {'t': t, 'v': v, 'c': cc, 'n': nb, 'h': ho, 'i': I, 'p': [fp(t1), up, fp(s1), dn]}
