"""Rebuild the two separate evidence sets. Do not join the two years on station ID."""
import argparse
import base64
import csv
import hashlib
import io
import json
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SOURCES = json.loads((DATA / 'sources.json').read_text(encoding='utf8'))
IDS = (143, 146, 148, 207, 217, 221)


def inputs(which, cache, download):
    src = SOURCES[which]
    for path, sha in src["files"].items():
        leaf = Path(path)
        local = cache / leaf.name
        coded = cache / (("stations" if "snapshots" in path else leaf.stem) + ".b64")
        if local.exists():
            b = local.read_bytes()
        elif coded.exists():
            b = base64.b64decode(coded.read_bytes())
        elif download:
            url = f"https://raw.githubusercontent.com/{src['repo']}/{src['commit']}/" + urllib.parse.quote(path)
            with urllib.request.urlopen(url, timeout=90) as res:
                b = res.read()
        else:
            raise FileNotFoundError(f"{local} missing. Supply --download or a verified --cache.")
        # The GitHub connector transcodes this legacy Korean sheet to UTF-8.
        # Pin its full byte representation too. Never accept a changed source.
        converted = (path.endswith("20181129.csv") and hashlib.sha256(b).hexdigest()
                     == "1bee0f71e2f2b7b215ba875e13f2dc8b4172b450c2b1cf30081a699b9a4a98a2")
        if not converted and hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest() != sha:
            raise ValueError(f"Git blob mismatch: {leaf.name}")
        if path.endswith("20181129.csv") and not converted:
            b = b.decode("cp949", errors="replace").encode("utf8")
        yield leaf.name, b


def write(name, payload):
    f = DATA / name
    if f.exists() and f.read_bytes() != payload.encode("utf8"):
        raise ValueError(f"{name} differs from committed snapshot. Review before replacing.")
    if not f.exists():
        f.write_bytes(payload.encode("utf8"))


def prepare_demand(cache, download):
    import duckdb
    import pandas as pd
    tables = []
    for name, b in inputs("demand", cache, download):
        frame = pd.read_parquet(io.BytesIO(b))
        if "snapshots" in name:
            frame = frame[(frame.period.astype(str) == "202512") & frame["대여소번호"].isin(list(map(str, IDS)))]
            if len(frame) != 6 or frame["대여소번호"].nunique() != 6:
                raise ValueError("station snapshot key")
            meta = [[int(i), str(n), float(lat), float(lng)] for i, n, lat, lng in
                    frame[["대여소번호", "보관소(대여소)명", "위도", "경도"]].itertuples(index=False, name=None)]
            write('sites26.json', json.dumps(sorted(meta), ensure_ascii=False, indent=2) + '\n')
        else:
            tables.append(frame[frame.station_id.isin(list(map(str, IDS)))].copy())
    obs = pd.concat(tables)
    if obs.duplicated(["station_id","timestamp"]).any() or obs.rentals.isna().any() or (obs.rentals < 1).any():
        raise ValueError("Duplicate or invalid hourly observations")
    db = duckdb.connect()
    db.register("obs", obs)
    # Preserve the fact that absent hours are imputed, not reported zeros.
    out = db.sql("""
      WITH panel AS (
        SELECT t AS ts, station_id AS sid FROM
          generate_series(TIMESTAMP '2026-01-01', TIMESTAMP '2026-06-30 23:00', INTERVAL 1 HOUR) g(t)
          CROSS JOIN (SELECT DISTINCT station_id FROM obs)
      )
      SELECT ts, sid, coalesce(rentals,0)::INTEGER AS n
      FROM panel LEFT JOIN obs ON sid=station_id AND ts=timestamp ORDER BY ts, sid
    """).df()
    a = out.pivot(index='ts', columns='sid', values='n')
    if a.shape != (181*24,6) or list(map(int,a.columns)) != list(IDS) or (a.resample('D').sum() <= 0).any().any():
        raise ValueError("incomplete station-days")
    if int(a.values.sum()) != int(obs.rentals.sum()):
        raise ValueError("volume lost in panel")
    matrix = a[a.index.hour.isin(range(5,11))]
    write("demand.csv", matrix.to_csv(index_label="hour", date_format="%Y-%m-%dT%H",lineterminator="\n"))
    print('2026', a.shape, 'trips', int(a.values.sum()), '06-11', int(matrix[matrix.index.hour>=6].values.sum()))


def prepare_od(cache, download):
    rows = ["day,outSec,from,inSec,to"]
    total = bad = 0
    for filename, raw in inputs("od", cache, download):
        if not filename.startswith("2018-04"):
            meta = []
            for r in list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))[1:]:
                if r and int(r[3]) in IDS:
                    meta.append(dict(id=int(r[3]), name=r[4].split(". ",1)[-1], docks=int(r[5]),
                                     lat=float(r[6]), lng=float(r[7])))
            if len(meta) != 6 or any("\ufffd" in x["name"] for x in meta):
                raise ValueError("invalid station metadata")
            write("sites.json",json.dumps(sorted(meta,key=lambda x:x['id']),ensure_ascii=False,indent=2)+'\n')
            continue
        day = int(filename[8:10])
        clock = datetime(2018,4,day,6)
        for row in raw.decode("utf-8-sig").strip().splitlines()[1:]:
            total += 1
            fields = row.replace("'","").split(",")
            try:
                if len(fields)!=9 or not fields[1].startswith(filename[:10]):
                    raise ValueError
                a,b = int(fields[2] or 0),int(fields[5] or 0)
                s,t = [int((datetime.fromisoformat(fields[k])-clock).total_seconds()) for k in (1,4)]
                if t<s:
                    raise ValueError
            except ValueError:
                bad += 1
                continue
            i = IDS.index(a) if a in IDS and 0<=s<18000 else -1
            j = IDS.index(b) if b in IDS and 0<=t<18000 else -1
            if i>=0 or j>=0:
                rows.append(f"{day},{s if i>=0 else -1},{i},{t if j>=0 else -1},{j}")
    write('events.csv','\n'.join(rows)+'\n')
    print('2018',total,'excluded malformed or reversed',bad,'events in scope',len(rows)-1)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--cache",type=Path, default=DATA/'raw')
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--part",choices=["od","demand","all"],default="all")
    args=parser.parse_args()
    if args.part!="od":
        prepare_demand(args.cache,args.download)
    if args.part!="demand":
        prepare_od(args.cache,args.download)
