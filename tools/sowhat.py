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
            'ud': up / max(dn, 1), 'v': v5 / (st.mean(V[-60:]) or 1), 'chip': big, 'ft': [sum(r[j] for r in inst[-5:]) / (v5 * 5) if len(inst) >= 5 and v5 else 0 for j in (0, 1)], 'r5': p / C[-6] - 1, 'r20': p / C[-21] - 1,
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

# 型態 → (分數, 所以呢, 放進優缺點時的短句)。分數依 2024–2026 回測：出現後 20 天和同日全部股票比（research/advice4.py）
TAGS = [
    ('破底翻', 0, '跌破前低又站回來，代表低點有人接。但單看這個型態，過去沒有比較會漲。守住近 5 日低點 {low5}，再站上月線 {m20} 才算數。', '破底翻，低點有人接'),
    ('跌破20日低點', -1, '原本撐住的地方守不住了。過去出現後通常繼續落後，不要急著撿。', '跌破 20 日低點'),
    ('突破20日高點（帶量）', 1, '有量的突破比較像真的有人在買。跌回 {h20} 以下就算假突破。', '帶量突破 20 日高點'),
    ('突破20日高點（量不足）', 1, '突破了但量沒跟上。過去這種不一定比較差，重點是能不能守住 {h20}。', '突破 20 日高點'),
    ('爆量上漲', 0, '很多人同時搶進，接下來波動會變大。隔天守得住今天低點 {low} 才算強，不要當天追。', '爆量上漲'),
    ('爆量下跌', -1, '大量賣出，先讓賣壓跑完。沒有站回今天高點 {high} 以前不要接。', '爆量下跌'),
    ('爆量不漲', 0, '量很大但漲不動，買賣兩邊在對決。站上今天高點 {high} 偏多，跌破今天低點 {low} 就是有人在出貨。', '爆量卻漲不動'),
    ('低檔量縮', -1, '賣的人少了，但也沒有人要買。過去量縮在低檔的股票多半繼續落後，要等放量上漲才有意義。', '低檔沒有人買'),
    ('高檔量縮', 1, '股價在高檔，急著賣的人不多，比較像休息。', '高檔量縮，賣壓不大'),
    ('底部墊高', 0, '低點一個比一個高，賣壓在減輕。但過去光靠這點沒有比較會漲，要等突破前高 {h20}。', '低點在墊高')]

hot_lag = lambda s, r, ex: s < 2 and r >= .7 and ex >= .02

def say(c, f, F, G, name, mkt, light, top5, lv, rev, cheap, fp, v, k):
    """第一版的具體資料（v：技術、KD、量、法人、預估、型態、價位）＋所以呢。
    回傳 {t 標籤, v 顏色, good, bad, n 還沒買, h 已經持有, i [[項目, 分數, 看到什麼, 所以]], T/S 價位, o 機率}"""
    s, far, p = f['s'], f['far'], f['p']; D = dict(v['s']); g = v['g']; tags = v['tags']; I = []; good, bad = [], []
    t1, up, s1, dn = lv; red = light is not None and light < 0; macd = f['dif'] > 0; pc = lambda x: f'{x*100:+.1f}%'
    O, H, L, C, V = zip(*k); val = dict(low5=fp(min(L[-5:])), m20=fp(f['m20']), h20=fp(max(H[-21:-1])), low=fp(L[-1]), high=fp(H[-1]))
    def add(item, sc, see, so, short=None):
        I.append([item, sc, see, so])
        if short and sc: (good if sc > 0 else bad).append(short)
    if top5: add('贏勢股名單', 1 if top5 == 'g' else -1 if top5 == 'r' else 0, '這個月選出的 5 檔之一，選股日是' + {'g': '綠燈。', 'r': '紅燈。', '?': '（燈號尚未算出）。'}[top5], {'g': '照規則抱到下個月換股日早上 10 點賣出。', 'r': '照規則這個月不買。', '?': '等燈號出來再決定。'}[top5])
    # 型態
    for nm, sc, so, short in TAGS:
        if nm in tags: add(nm, sc, '', so.format(**val), short); short and not sc and good.append(short) if nm in ('破底翻', '底部墊高') else None
    # 走勢
    tech = D['技術面'].replace('（0% 是最低點）', '') 
    so = ('中期偏多，這是幾項裡最有參考價值的。' + (f'但比月線高 {far*100:.0f}%，現在買容易追在高點。' if far > .15 else '') if s == 2 else
          '還在弱勢，' + '跌多不等於便宜。' if s == 0 else
          f"還沒選邊。{'月線' if p < f['m20'] else '季線' if p < f['m60'] else '60 天高點'}是下一關。")
    add('走勢', {2: 1, 0: -1, 1: 0}[s], tech, so, {2: '站上月線和季線', 0: '月線、季線都跌破'}.get(s))
    if s == 1:
        for nm, m in (('月線', f['m20']), ('季線', f['m60'])): (good if p > m else bad).append(f'{"守在" if p > m else "還在"}{nm} {fp(m)} {"之上" if p > m else "之下"}')
    if s == 2 and far > .15: bad.append(f'比月線高 {far*100:.0f}%，漲太遠')
    # MACD、KD 各自對應一張圖
    see = f"DIF 在零軸{'上' if macd else '下'}，柱子是{'紅' if f['h'] > 0 else '綠'}的" + (f"，{f['turn'] - 1} 個交易日前翻{'紅' if f['h'] > 0 else '綠'}" if f['turn'] and f['turn'] > 1 else f"，今天剛翻{'紅' if f['h'] > 0 else '綠'}" if f['turn'] else '') + '。'
    add('MACD', *((1, see, '中期偏多，短線動能也在。但單靠這點不用追。') if macd and f['h'] > 0 else (0, see, '中期還偏多，短線在休息。過去這不代表要賣。') if macd else
                  (-1, see, '只是跌得變慢，還不是反轉。很多人這時候買，但過去結果反而偏弱。') if f['h'] > 0 else (-1, see, '中期偏空，短線也還在往下，不要搶先買。')))
    kv = float(D['KD'].split('、')[0].replace('K', '').strip())
    add('KD', 0, D['KD'], '很多人把低檔黃金交叉當成買點，但過去結果沒有比較好，不要只因為這個就買。' if '低檔KD黃金交叉' in tags else '高檔死亡交叉不用急著賣，過去出現後反而常常還比一般股票強。' if '高檔KD死亡交叉' in tags else
        '短線漲得急。強勢股可以在 80 以上待很久，不用因為這個就賣，但也不要追。' if kv >= 80 else '短線跌得急。弱勢股可以一直待在 20 以下，不要因為這個就買。' if kv <= 20 else '在中間位置，沒有特別的意思。')
    # 量價
    see = D['成交量'] + f"近 20 天，上漲日的量是下跌日的 {min(f['ud'], 99):.1f} 倍。"
    if s == 0 and f['v'] > 1.3: add('量價', -1, see, '股價弱、量卻變大，還有人急著賣。過去這是很差的組合，不要接。', '弱勢又放量')
    elif f['ud'] > 1.5: add('量價', 0 if s == 0 else 1, see, '買方比較積極' + ('，但股價還弱，要等價格先轉強。' if s == 0 else '，支持股價往上。'), '上漲時量大、下跌時量小')
    elif f['ud'] < 1 / 1.5: add('量價', -1, see, '賣方比較積極，賣壓還沒消化完。', '下跌時量比較大')
    elif V[-1] < .6 * st.mean(V[-21:-1]): add('量價', 0, see, '今天量縮，沒有人急著買，也沒有人急著賣。等放量往哪邊走，再跟哪邊。')
    else: add('量價', 0, see, '買賣力道差不多，量還沒有給方向。')
    # 法人
    ch = f['chip']; see = D['法人買賣'] + (f"合計約占近 5 天成交量 {abs(ch)*100:.0f}%。" if ch else '')
    if ch > .03: add('法人', 0 if s == 0 else 1, see, '法人在買，是加分。' if s else '法人在買，但弱勢股過去光靠這點沒有用，要等股價跟上。', '法人近 5 天偏買')
    elif ch < -.03: add('法人', -1, see, '法人在賣，股價比較難走遠。', '法人近 5 天偏賣')
    elif min(f['ft']) < -.03 and max(f['ft']) > .03: add('法人', 0, see, f"{'外資在買、投信在賣' if f['ft'][0] > 0 else '投信在買、外資在賣'}，兩邊看法相反，力道互相抵消。等其中一邊停手再看。")
    else: add('法人', 0, see, '買賣不明顯，不影響判斷。')
    # 同業
    m = []
    if c in G:
        cat, P = G[c]; m = [[name(d), round(F[d]['r5'] * 100, 1), int(F[d]['p'] > F[d]['m20']), d] for d in P]; n = len(P); ab = sum(F[d]['p'] > F[d]['m20'] for d in P); r5 = st.mean(F[d]['r5'] for d in P); ex = r5 - mkt; r = ab / n
        see = f'{cat}：' + '、'.join(name(d) for d in P[:4]) + (f'等 {n} 檔' if n > 4 else '') + f"，{ab} 檔站上月線。近 5 天同業平均 {pc(r5)}，它 {pc(f['r5'])}。"
        best = [name(d) for d in sorted(P, key=lambda d: -F[d]['r20']) if F[d]['s'] == 2][:2]; bt = f'想買這個族群，先看更強的{"、".join(best)}。' if best else ''
        if r >= .7 and ex >= .02: add('同業', 1, see, '整個族群一起動，不是只有它。同族群買一檔就好。', '同業一起發動') if s == 2 else add('同業', 0, see, '族群在漲，它沒有走強。' + bt); s < 2 and bad.append('同業在漲，它沒跟上') if hot_lag(s, r, ex) else None
        elif r >= .7: add('同業', 0, see, '同業多數偏強，但這幾天沒有特別動。' + ('' if s == 2 else bt))
        elif r <= .3: add('同業', 0, see, '同業都弱，只有它強。先查它自己的原因，查不到就不要追。') if s == 2 else add('同業', -1, see, '這幾天在反彈，但多數還沒站回月線，先當反彈看，不算轉強。' if ex >= .03 else '資金還沒回到這個族群，不用急。', '同業也弱')
        else: add('同業', 0, see, '有強有弱，沒有一起發動。' + ('' if s == 2 else bt))
    # 預估與估值
    est = D['法人預估']
    if not est.startswith('近期沒有') or cheap:
        if rev is not None and rev <= -.05: add('獲利與估值', -1, est, '賺錢的預期在變差，本益比低也可能只是還沒降完。', '獲利預估被下修')
        elif rev is not None and rev >= .05: add('獲利與估值', 1, est, '賺錢的預期在變好。' + ('' if s == 2 else '股價還沒反應，等走勢轉強再買比較安全。'), '獲利預估上修')
        else: add('獲利與估值', 0, est, '本益比偏低，但便宜不是買進理由' + ('，要等股價先轉強。' if s < 2 else '，也沒有新的獲利預估可以佐證。') if cheap else '沒有明顯變化，不影響判斷。')
    if light is not None: add('大盤', -1 if red else 1, f"比半年線{'低' if red else '高'} {abs(light):.1f}%。", '強勢股也容易被拖下來，先不開新倉。' if red else '環境可以買。', '大盤在半年線下' if red else '大盤在半年線上')
    weak = rev is not None and rev <= -.05; S2, T2 = g['S'][1], g['T'][1]; back = max(f['m20'], f['m60']); risk = pc(s1 / p - 1)
    out = f'收盤跌破 {fp(s1)}（{risk}）就出場'; gate = '月線' if f['m20'] >= f['m60'] else '季線'
    if s == 2:
        if red: t, col, nb = '先等大盤', 1, f'先不買。等大盤站回半年線，而且它還守在月線 {fp(f["m20"])} 之上再買。'
        elif weak: t, col, nb = '先觀察', 1, '先不買，等下次營收或法人預估止穩。'
        elif far > .15: t, col, nb = '強，但別追', 1, f'不追。等拉回月線 {fp(f["m20"])} 附近守住再買。'
        else: t, col, nb = '可以考慮', 2, f'可以小部位分批買，{out}。上面先看 {fp(t1)}（{pc(t1/p-1)}）。'
        ho = f'續抱，{out}，下一個支撐在 {S2[0]}。' + ('先不要加碼。' if red else '')
    elif s == 0: t, col, nb, ho = '先不要買', 0, f'不買。先看能不能站回月線 {fp(f["m20"])}，' + (f'再站上季線 {fp(f["m60"])} 才算轉強。' if f['m60'] > f['m20'] else '站穩才算轉強。'), f'不要攤平。反彈到 {fp(t1)}（{pc(t1/p-1)}）附近漲不上去就先減碼；{out}，下一個支撐在 {S2[0]}。'
    else: t, col, nb, ho = '等方向', 1, (f'等收盤站上{gate} {fp(back)}（{pc(back/p-1)}）再買' if p < back else f'等突破前 60 天高點 {fp(max(H[-61:-1]))} 再買') + ('，大盤也要先站回半年線。' if red else '。'), f'可以續抱，先不加碼。{out}，下一個支撐在 {S2[0]}。'
    if top5 == 'g': t, col, ho = '贏勢股持有中', 2, '照規則抱到下個月換股日早上 10 點賣出，再看新名單。'
    if not f['liq']: nb += '成交量很小，買賣價差會吃掉獲利。'
    return {'t': t, 'v': col, 'good': good[:4], 'bad': bad[:4], 'n': nb, 'h': ho, 'i': I, 'T': g['T'], 'S': g['S'], 'o': g['o'], 'm': m, 'mk': round(mkt * 100, 1)}
