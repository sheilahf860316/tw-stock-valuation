#!/usr/bin/env python3
"""收集鉅亨速報標題中的 FactSet 預估目標價 → factset_target.csv（date,time,code,target,news_id）。

  python3 tools/target.py                          # 增量：從最後日期往前 3 天
  python3 tools/target.py --since 2024-06 [--until 2025-09] [--out 檔名]
"""
import argparse, csv, datetime as dt, re, time
from pathlib import Path
from eps import API, ROOT, TZ, get
OUT = ROOT / 'factset_target.csv'
def parse(it):
    t = it['title']; m = re.search(r'\((\d{4,6})-TW\)', t); v = re.search(r'目標價(?:為|調[升降]至|維持在?|至)?\s*([\d,]+(?:\.\d+)?)元', t)
    if not m or not v: return None
    d = dt.datetime.fromtimestamp(it['publishAt'], TZ)
    return [d.date().isoformat(), d.strftime('%H:%M'), m[1], v[1].replace(',', ''), str(it['newsId'])]
def main():
    a = argparse.ArgumentParser(); a.add_argument('--since'); a.add_argument('--until'); a.add_argument('--out'); a = a.parse_args()
    out = Path(a.out) if a.out else OUT
    old = list(csv.reader(out.open(encoding='utf-8')))[1:] if out.exists() else []
    data = {r[4]: r for r in old}; ym = lambda s: dt.datetime.strptime(s, '%Y-%m').replace(tzinfo=TZ)
    now = ym(a.until) if a.until else dt.datetime.now(TZ)
    s = ym(a.since) if a.since else dt.datetime.fromisoformat(max(r[0] for r in old)).replace(tzinfo=TZ) - dt.timedelta(days=3) if old else now - dt.timedelta(days=30)
    seen = ok = 0; bad = []
    while s < now:
        e = min(s + dt.timedelta(days=15), now); p = 1
        while True:
            j = get(API.format(int(s.timestamp()), int(e.timestamp()), p))
            for it in j['data']:
                seen += 1; r = parse(it)
                if r: data[r[4]] = r; ok += 1
                elif '目標價' in it['title']: bad.append(it['title'])
            time.sleep(.7)
            if p >= j['last_page']: break
            p += 1
        with out.open('w', encoding='utf-8', newline='') as f:
            w = csv.writer(f); w.writerow(['date', 'time', 'code', 'target', 'news_id']); w.writerows(sorted(data.values()))
        s = e
    print(f'目標價：新聞 {seen}，取得 {ok}，標題有目標價但讀不出 {len(bad)} {bad[:3]}，共 {len(data)} 列')
if __name__ == '__main__': main()
