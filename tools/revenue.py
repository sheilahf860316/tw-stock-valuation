#!/usr/bin/env python3
"""月營收（公開資訊觀測站）→ cache/revenue/YYYYMM.json：code -> [當月營收, 去年同月]（千元）。
  python3 tools/revenue.py [月數，預設 3]"""
import datetime as dt, json, re, subprocess, sys, time
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent / 'cache' / 'revenue'

def month(y, m):
    out = {}
    for mk in ('sii', 'otc'):
        for co in (0, 1):                       # 0 國內公司、1 KY 公司
            u = f'https://mopsov.twse.com.tw/nas/t21/{mk}/t21sc03_{y-1911}_{m}_{co}.html'
            p = subprocess.run(['curl', '-sS', '-f', '--compressed', '-m', '60', '--retry', '3', '-A', 'Mozilla/5.0', u], capture_output=True)
            if p.returncode: raise OSError(p.stderr.decode(errors='replace'))
            for row in re.findall(r'<tr[^>]*>(.*?)</tr>', p.stdout.decode('big5', 'replace'), re.S | re.I):
                c = [re.sub(r'<[^>]+>|&nbsp;|[\s,]', '', x) for x in re.findall(r'<td[^>]*>(.*?)(?=<td|</td|$)', row, re.S | re.I)]
                if len(c) >= 7 and re.fullmatch(r'[1-9]\d{3}', c[0]):
                    try: out[c[0]] = [int(c[2]), int(c[4])]
                    except ValueError: pass
            time.sleep(1.2)
    return out

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    t = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))); y, m = t.year, t.month
    for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 3):
        m -= 1
        if not m: y, m = y - 1, 12
        f = OUT / f'{y}{m:02d}.json'
        if f.exists() and i > 1: continue       # 最近兩個月會有補申報，重抓
        r = month(y, m)
        if len(r) > 100: f.write_text(json.dumps(r, separators=(',', ':')))
        print(f.stem, len(r), r.get('2330'), r.get('8299'), r.get('3661'), flush=True)
