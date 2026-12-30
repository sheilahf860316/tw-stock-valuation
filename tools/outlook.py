"""個股的上下價位、扣抵值、轉折日與「先到哪邊」的歷史機率。純標準庫；機率表由 tools/calib.py 產生。"""
import json, math, statistics as st
from pathlib import Path
F = Path(__file__).resolve().parent / 'outlook_table.json'
TAB = json.loads(F.read_text(encoding='utf-8')) if F.exists() else None
EDGE = (.3, .45, .6, .8); HOR = 10; TURN = (13, 21, 34, 55)
bucket = lambda x: sum(x >= e for e in EDGE)

def merge(c, p, atr, up):
    """由近到遠挑兩個價位；距離太近（不到 1 個 ATR 或 2%）的略過，相近的理由合併。"""
    s = 1 if up else -1; gap = max(atr, p*.02); c = sorted((x for x in c if x[0] > p*.5 and s*(x[0]-p) >= gap), key=lambda x: s*x[0]); out = []
    for v, n in c:
        if out and abs(v-out[-1][0]) <= p*.015:
            if n not in out[-1][1]: out[-1][1].append(n)
        elif not out or s*(v-out[-1][0]) >= gap: out.append([v, [n]])
        if len(out) == 3: break
    out = out[:2]
    while len(out) < 2:
        b = out[-1][0] if out else p; out.append([max(b + s*2*atr, p*.3), ['沒有前例價位，用近14日平均振幅的 2 倍推估']])
    return out

def levels(k):
    O, H, L, C, V = zip(*k); n = len(C); p = C[-1]; ma = lambda m: st.mean(C[-m:])
    tr = [max(H[i], C[i-1]) - min(L[i], C[i-1]) for i in range(n-14, n)]; atr = max(st.mean(tr), p*.004)
    r = [math.log(C[i]/C[i-1]) for i in range(n-20, n)]; sg = max(st.pstdev(r), .006)
    w = min(120, n); o = n-w; up, dn = [], []
    add = lambda v, nm: (up if v > p else dn).append((v, nm))
    for m, nm in ((5, '5 日線'), (10, '10 日線'), (20, '月線'), (60, '季線'), (120, '半年線')):
        if n >= m: add(ma(m), nm)
    for i in range(max(o, 5), n-5):
        if H[i] == max(H[i-5:i+6]) and H[i] > p: up.append((H[i], f'{n-1-i} 天前的高點'))
        if L[i] == min(L[i-5:i+6]) and L[i] < p: dn.append((L[i], f'{n-1-i} 天前的低點'))
    hi = max(range(o, n), key=lambda i: H[i]); lo = min(range(o, n), key=lambda i: L[i]); A, B = H[hi], L[lo]
    if A > p: up.append((A, f'近{w}日最高'))
    if B < p: dn.append((B, f'近{w}日最低'))
    if A/B > 1.15:
        for q in (.382, .5, .618): add(B+(A-B)*q if hi < lo else A-(A-B)*q, f"{'反彈' if hi < lo else '拉回'} {q:g}")
    h20, l20 = max(H[-21:-1]), min(L[-21:-1])
    if p > h20: up.append((h20+(h20-l20), '突破後的箱型等幅')); dn.append((h20, '剛突破的 20 日高點'))
    elif h20 > p: up.append((h20, '20 日高點'))
    if p < l20: dn.append((l20-(h20-l20), '跌破後的箱型等幅')); up.append((l20, '剛跌破的 20 日低點'))
    elif l20 < p: dn.append((l20, '20 日低點'))
    bins = {}
    for i in range(o, n): b = round(math.log((H[i]+L[i]+C[i])/3)/.025); bins[b] = bins.get(b, 0)+V[i]
    tot = sum(bins.values()) or 1
    for b, v in bins.items():
        if v/tot >= .1:
            x = math.exp(b*.025); 
            if x > p: up.append((x, '大量套牢區'))
            elif x < p: dn.append((x, '大量成交區'))
    kk = d = 50
    for i in range(max(0, n-60), n):
        a, b = min(L[max(0, i-8):i+1]), max(H[max(0, i-8):i+1]); kk = kk*2/3+((C[i]-a)/(b-a)*100 if b > a else 50)/3; d = d*2/3+kk/3
    m5, m20 = ma(5), ma(20); tw = 2 if p > m5 and p > m20 and kk > d else 0 if p < m5 and p < m20 and kk < d else 1
    z = sg*math.sqrt(HOR); gap = max(atr, p*.02)
    # 近處沒有價位時，用兩週正常波動範圍（約 1 個標準差）當第一站，避免目標與停損遠到不實際
    if not any(gap <= v-p <= p*(math.exp(z)-1) for v, _ in up): up.append((p*math.exp(z), '兩週正常波動的上緣'))
    if not any(gap <= p-v <= p*(1-math.exp(-z)) for v, _ in dn): dn.append((p*math.exp(-z), '兩週正常波動的下緣'))
    T, S = merge(up, p, atr, True), merge(dn, p, atr, False)
    return {'p': p, 'atr': atr, 'z': z, 'tw': tw, 'T': T, 'S': S, 'far': p/ma(20)-1, 'a': math.log(T[0][0]/p)/z, 'b': math.log(p/S[0][0])/z}

def odds(x):
    """(先到上方%, 先到下方%, 都沒到%, 樣本數)；同一天都碰到算下方。"""
    a, b = bucket(x['a']), bucket(x['b']); return (TAB['odds'].get(f"{x['tw']}{a}{b}") or TAB['odds'].get(f'-{a}{b}') or TAB['odds']['all']) if TAB else None

def band(x):
    q = TAB['band'][x['tw']]; return [x['p']*math.exp(v*x['z']) for v in q]

def deduct(C, m, ahead=5):
    """未來 ahead 天，均線會扣掉的收盤價平均；現價高於它，均線會往上。"""
    return st.mean(C[len(C)-m:len(C)-m+ahead]) if len(C) >= m else None

def turn(H, L):
    """近60日最高／最低點算起第幾個交易日；最近的 13/21/34/55。回傳 [(起點名, 第幾天, 還有幾天, 目標天數)]"""
    n = len(H); w = min(60, n); out = []
    for nm, i in (('高點', max(range(n-w, n), key=lambda i: H[i])), ('低點', min(range(n-w, n), key=lambda i: L[i]))):
        e = n-1-i; t = next((x for x in TURN if x >= e), None)
        if t and e: out.append((nm, e, t-e, t))
    return out

def buyable(x):
    """現價可進場：不是偏弱、賺賠比 ≥1.5、歷史期望值為正、停損 ≤10%、沒有離月線太遠（≤15%）。"""
    up, dn, _, _ = odds(x); p = x['p']; g, l = x['T'][0][0]/p-1, 1-x['S'][0][0]/p
    return x['tw'] > 0 and g >= 1.5*l and up*g > dn*l and l <= .1 and x['far'] <= .15
