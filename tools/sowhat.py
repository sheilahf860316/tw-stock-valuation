"""個股「所以呢」：趨勢、族群、量、MACD、法人預估 → 白話結論與做法。純標準庫。
每一句的方向都先用 2022/3–2026/12 回測過（research/sector.py）：
  自己強（站上月線、季線且離 60 日高 5% 內）60 天平均比同日全部股票多 2.0%；自己弱少 1.4%。
  族群熱不會再加分；族群熱但自己沒跟上，沒有比較會漲。弱勢又放量，60 天少 2.4%。
  MACD 零軸下翻紅，60 天少 1.7%；零軸上不論紅綠柱都略好。
"""
import json, math, statistics as st
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
IND = json.loads((ROOT / 'tools' / 'industry.json').read_text(encoding='utf-8'))
PEERS = 8
ELEC = set('半導體 電腦及週邊 光電 通信網路 電子零組件 電子通路 資訊服務 其他電子 數位雲端'.split())
sector = lambda c: '電子' if IND.get(c) in ELEC else IND.get(c)      # 跨大類要更像才算同伴，避免把牛皮股湊在一起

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
    """X: code -> 對齊交易日的收盤（缺值 None）。回傳 code -> (同伴代號, 是否用產業別)。
    同伴＝近 120 日扣掉大盤後走勢最像的最多 8 檔（同大類相關 ≥.35，跨大類 ≥.55）；不到 5 檔就改用產業別。"""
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
    by = {}
    for c in Z: by.setdefault(IND.get(c), []).append(c)
    out = {}
    for c, z in Z.items():
        q = sorted(((math.sumprod(z, w), d) for d, w in Z.items() if d != c), reverse=True)[:40]
        q = [d for v, d in q if v >= (.35 if sector(d) == sector(c) else .55)][:PEERS]
        if len(q) >= 5: out[c] = (q, False)
        elif IND.get(c) and len(by[IND[c]]) >= 9: out[c] = ([d for d in by[IND[c]] if d != c], True)
    return out

def say(c, f, F, G, name, mkt, light, s1, rev, cheap, fp):
    """回傳 {t 標籤, v 顏色, c 結論, i [[看到什麼, 所以]], n 還沒買, h 已經持有}"""
    s, far = f['s'], f['far']; I = []
    # 趨勢
    I.append([('走勢強', '站在月線、季線之上，離近 60 天高點不遠。這種股票後面平均比一般股票好，是這幾項裡最有參考價值的。') if s == 2 else
              ('走勢弱', '月線、季線都跌破了。這種股票後面平均比一般股票差，跌很多不等於便宜。') if s == 0 else
              ('走勢不上不下', '還沒有明顯方向，現在買等於用猜的。')][0])
    # 族群
    if c in G:
        P, ind = G[c]; ab = sum(F[d]['p'] > F[d]['m20'] for d in P); ex = st.mean(F[d]['r5'] for d in P) - mkt; n = len(P)
        hot = ab / n >= .7 and ex >= .02; cold = ab / n <= .3
        who = f'{IND[c]}類股' if ind else f'走勢最像的 {n} 檔（' + '、'.join(name(d) for d in P[:3]) + '等）'
        best = [d for d in sorted(P, key=lambda d: -F[d]['r20']) if F[d]['s'] == 2][:3]; bt = '、'.join(name(d) for d in best)
        cnt = f'{who}有 {ab} 檔站上月線' if not ind else f'{who} {n} 檔中有 {ab} 檔站上月線'
        if hot and s == 2: t = ('族群一起發動', f'{cnt}，它也在強的那一邊，比較不像單一消息造成的。但一起漲也常一起跌，同族群買一檔就好。')
        elif hot: t = ('族群在漲，它沒跟上', f'{cnt}。不要當成「補漲」買，過去這種股票沒有比較會漲。' + (f'想買這個族群，先看最強的：{bt}。' if bt else ''))
        elif cold and s == 2: t = ('只有它自己強', f'{cnt}，同伴都偏弱。先查它有什麼自己的原因，例如營收、訂單；查不到就不要追。')
        elif cold: t = ('整個族群都弱', f'{cnt}。不是它一檔的問題，資金還沒回來，不用急著撿。')
        elif ab / n >= .7: t = ('族群偏強，但不算剛發動', f'{cnt}，不過這 5 天沒有明顯贏過大盤。' + ('環境對它有利，但沒有急著買的理由。' if s == 2 else f'它比同伴弱，要買也先看最強的：{bt}。' if bt else '它比同伴弱，先等它跟上。'))
        else: t = ('族群沒有一起發動', f'{cnt}，還看不到資金集中。' + ('它強是靠自己，這不是壞事。' if s == 2 else '沒有族群幫忙推，要靠它自己轉強。'))
        I.append(t)
    # 量
    if s == 0 and f['v'] > 1.3: t = ('弱勢又放量', '股價弱、成交量卻變大，代表換手很急，還有人在賣。過去這是很差的組合，不要接。')
    elif s == 2 and f['v'] < .7: t = ('漲多後量縮', '量變少但股價沒垮，代表急著賣的人不多，比較像休息。')
    elif f['ud'] > 1.5: t = ('上漲的日子量比較大', '買的人比賣的人積極' + ('，支持目前的走勢。' if s == 2 else '，但股價還沒轉強，要等價格證明。') )
    elif f['ud'] < 1 / 1.5: t = ('下跌的日子量比較大', '賣的人比較急' + ('，雖然股價還強，要提防轉弱。' if s == 2 else '，賣壓還沒消化完。'))
    elif f['v'] < .6: t = ('沒什麼人交易', '量比平常少很多，代表市場沒在注意它。量縮本身不是買點。')
    else: t = ('量沒有特別訊號', '買賣力道差不多，不能單靠量來決定。')
    if f['chip'] > .03: t = (t[0], t[1] + '外資和投信這 5 天合計在買' + ('，是加分。' if s == 2 else '，但股價弱時法人買也常常沒用。' if s == 0 else '。'))
    elif f['chip'] < -.03: t = (t[0], t[1] + '外資和投信這 5 天合計在賣' + ('，要留意。' if s else '，更不用急。'))
    I.append(t)
    # MACD
    new = f['turn'] is not None
    if f['dif'] > 0: t = ('MACD 在零軸上', '中期還偏多。' + ('紅柱代表短線動能也在，但單靠這點不用追。' if f['h'] > 0 else '雖然短線動能變弱，過去這不代表要賣。'))
    else: t = ('MACD 零軸下' + ('剛翻紅' if new and f['h'] > 0 else '的紅柱' if f['h'] > 0 else ''), '這只代表跌勢變慢，不是反轉。很多人當買點，過去結果反而偏弱。' if f['h'] > 0 else '中期偏空，短線也還在往下，沒有理由搶先買。')
    I.append(t)
    if rev is not None and abs(rev) >= .05: I.append(('法人上修獲利預估', '公司賺錢的預期變好，是加分。' + ('' if s == 2 else '但股價還沒跟上，先等走勢轉強。')) if rev > 0 else ('法人下修獲利預估', '公司賺錢的預期變差。本益比看起來便宜，可能只是獲利還沒降完。'))
    elif cheap and s < 2: I.append(('本益比看起來便宜', '便宜不是買進理由，過去便宜的股票常常繼續落後。要等股價先轉強。'))
    bad = rev is not None and rev <= -.05; red = light is not None and light < 0
    back = max(f['m20'], f['m60']); hold = f'收盤跌破 {fp(s1)} 就先出場，不要攤平。'
    if s == 2:
        if red: t, v, cc, nb = '先等大盤', 1, '這檔夠強，但大盤不配合，先放觀察名單。', '先不買。大盤在半年線之下，強勢股也容易被拖下來。' + ('而且它短線漲太遠，現在追風險更大。' if far > .15 else '') + '等大盤站回半年線，它還維持強勢再考慮。'
        elif bad: t, v, cc, nb = '先觀察', 1, '股價強，但獲利預估在往下修，兩邊對不上。', '先不買，等下次營收或法人預估止穩再看。'
        elif far > .15: t, v, cc, nb = '強，但別追', 1, '走勢強，但短線漲太遠。', f'不追。等拉回月線 {fp(f["m20"])} 附近守住再考慮。'
        else: t, v, cc, nb = '可以考慮', 2, '走勢強，大盤也配合，是值得花時間研究的股票。', f'可以小部位分批，不要一次買滿。買之前先想好：收盤跌破 {fp(s1)} 就認錯出場。'
        ho = '續抱，不用因為 MACD 或 KD 變弱就賣。' + hold + ('大盤偏弱，不要再加碼。' if red else '')
    elif s == 0:
        t, v = '先不要買', 0; cc = '弱勢還沒結束，現在買是在猜底。' if f['dif'] <= 0 or f['ud'] < 1 else '有一點止跌的樣子，但還沒轉強。'
        nb = f'不買。收盤站回 {fp(back)}（月線和季線都站上）再回來看。'; ho = f'不要加碼攤平。收盤跌破 {fp(s1)} 就出場；反彈到 {fp(f["m20"])} 站不上去，先減碼。'
    else:
        t, v, cc = '等方向', 1, '還沒有買的理由，也還沒有明確轉壞。'
        nb = (f'先等。收盤站上 {fp(back)} 再回來看。' if f['p'] < back else '先等它靠近前 60 天高點、成交量跟上再看。') + ('大盤也偏弱，更不用急。' if red else ''); ho = '可以續抱，先不加碼。' + hold
    return {'t': t, 'v': v, 'c': cc, 'i': [list(x) for x in I], 'n': nb, 'h': ho}
