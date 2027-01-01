"""Rebuild the anonymous monthly panel from the pinned UrbanLens source. Python 3.10+."""
import csv
import hashlib
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

REV = "b1b86d579fb79fbd73f3a11218e8a6459643643b"
SOURCE = f"https://raw.githubusercontent.com/ruke1018/urbanlens/{REV}/data/processed/sales_clean_pilot.csv"
BLOB = "5a72a623ded215e298ab5fdab1d0550db1f3e2c1"
GROUPS = ['강서구', '관악구', '마포구', '성동구']
TYPES = ['아파트','연립다세대']
BANDS = ['전체 면적','60㎡ 이하','60㎡ 초과']
MONTHS = [str(y*100+m) for y in (2024,2025,2026) for m in range(1,13) if y*100+m <= 202610]


def make(rows):
    buckets = defaultdict(list)
    n = included = 0
    for g, h, m, a, p in rows:
        n += 1
        if m not in MONTHS:
            continue
        included += 1
        if g not in GROUPS or h not in TYPES or not (0 < float(p) < 1e6 and 0 < float(a) < 1000):
            raise ValueError('Invalid record')
        for band in [0, 1 if float(a) <= 60 else 2]:
            buckets[h,band,g,m].append(float(p))

    def summarize(b):
        return [len(b), round(statistics.median(b), 3) if b else None]
    panels = [dict(key=f"{'apt' if h == TYPES[0] else 'villa'}-{i}", type=h, band=band,
                   series=[[summarize(buckets[h,i,g,m]) for m in MONTHS] for g in GROUPS])
              for h in TYPES for i, band in enumerate(BANDS)]
    assert n == 51189 and included == sum(len(v) for v in buckets.values()) // 2
    return dict(source=SOURCE,rev=REV,blob=BLOB,raw=n,kept=included,groups=GROUPS,months=MONTHS,panels=panels)


if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() != BLOB:
        raise SystemExit('Expected the pinned CSV, including original newlines')
    import io
    records = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    assert len({r['deal_id'] for r in records}) == len(records)
    data = make((r['gu_name'], r['housing_type'], r['deal_ym'], r['area_m2'],
                 r['unit_price_manwon_m2']) for r in records)
    Path(__file__).with_name('web').joinpath('panel.json').write_text(
        json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n', encoding='utf-8')
