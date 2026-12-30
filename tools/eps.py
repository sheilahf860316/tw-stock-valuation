#!/usr/bin/env python3
"""收集鉅亨速報引用的 FactSet EPS 預估中位數（全部股票）→ factset_eps.csv。

  python3 tools/eps.py               # 增量：從 CSV 最後日期往前 3 天抓到今天
  python3 tools/eps.py --since 2022-01

CSV 欄位：date,code,name,analysts,year,median,news_id
"""
import argparse, csv, datetime as dt, html, re, time
from pathlib import Path
from net import get_json

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'factset_eps.csv'
TZ = dt.timezone(dt.timedelta(hours=8))
API = 'https://api.cnyes.com/media/api/v1/newslist/category/tw_forecast?startAt={}&endAt={}&limit=30&page={}'
FIELDS = ['date', 'code', 'name', 'analysts', 'year', 'median', 'news_id']

def get(url):
    for n in range(4):
        try: return get_json(url)['items']
        except Exception:
            if n == 3: raise
            time.sleep(5 * (n + 1))

def parse(item):
    """一篇新聞 → [row,...]；沒有 EPS 表格（例如只調目標價）回傳 []。"""
    m = re.search(r'([^\s：:]+?)\((\d{4,6})-TW\)', item['title'])
    text = html.unescape(item.get('content') or '')
    if not m or 'EPS' not in text: return []
    n = re.search(r'共(\d+)位分析師', text)
    day = dt.datetime.fromtimestamp(item['publishAt'], TZ).date().isoformat()
    for table in re.findall(r'<table.*?</table>', text, re.S):
        rows = [[re.sub(r'<[^>]+>|\s', '', c) for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)]
                for r in re.findall(r'<tr.*?</tr>', table, re.S)]
        head = rows[0] if rows else []
        med = next((r for r in rows if r and r[0] == '中位數'), None)
        years = [re.match(r'(20\d\d)年', h) for h in head]
        if not med or not any(years): continue
        # 只要 EPS 表，不要營收表
        before = text[:text.find(table)]
        if before.rfind('營收') > before.rfind('EPS'): continue
        out = []
        for y, v in zip(years, med):
            q = re.match(r'-?[\d,]+(?:\.\d+)?', v)
            if y and q: out.append([day, m[2], m[1], n[1] if n else '', y[1], q[0].replace(',', ''), item['newsId']])
        return out
    return []

def main():
    a = argparse.ArgumentParser(); a.add_argument('--since'); a = a.parse_args()
    old = list(csv.reader(OUT.open(encoding='utf-8')))[1:] if OUT.exists() else []
    today = dt.datetime.now(TZ)
    if a.since: start = dt.datetime.strptime(a.since, '%Y-%m').replace(tzinfo=TZ)
    elif old: start = dt.datetime.fromisoformat(max(r[0] for r in old)).replace(tzinfo=TZ) - dt.timedelta(days=3)
    else: start = today - dt.timedelta(days=30)
    data = {(str(r[6]), r[4]): r for r in old}
    def save():
        with OUT.open('w', encoding='utf-8', newline='') as f:
            w = csv.writer(f); w.writerow(FIELDS); w.writerows(sorted(data.values(), key=lambda r: (r[0], r[1], r[4])))
    seen = parsed = eps = 0
    while start < today:
        end = min(start + dt.timedelta(days=15), today); page = 1; got = 0
        while True:
            j = get(API.format(int(start.timestamp()), int(end.timestamp()), page))
            for it in j['data']:
                rows = parse(it); seen += 1; got += 1; parsed += bool(rows)
                eps += 'EPS預估' in it['title']
                for r in rows: data[(str(r[6]), r[4])] = r
            time.sleep(0.7)
            if page >= j['last_page']: break
            page += 1
        print(start.date(), end.date(), got, flush=True)
        save(); start = end
    print(f'新聞 {seen}，標題為 EPS 預估 {eps}，解析出表格 {parsed}，CSV {len(data)} 列')

if __name__ == '__main__': main()
