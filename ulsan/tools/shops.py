"""소상공인시장진흥공단 상가(상권)정보 (공공데이터포털, csv) -> 게임 간판용 상가 목록.

출처: 소상공인시장진흥공단 상가(상권)정보 (공공누리 제1유형: 출처표시)
열: 상호명, 지점명, 상권업종중분류명, 상권업종소분류명, 층정보, 경도, 위도 (시도명이 울산광역시인 줄만 쓴다)
load(paths, xy) -> [[name, category, x, z, floor], ...]   floor: 1, 2, ... (지하 = 0, 모르면 1)
"""
import csv, io, re, zipfile


def _rows(path):
    datas = []
    if path.lower().endswith('.zip'):
        z = zipfile.ZipFile(path)
        for n in z.namelist():
            if n.lower().endswith('.csv'): datas.append(z.read(n))
    else:
        datas.append(open(path, 'rb').read())
    for raw in datas:
        for enc in ('utf-8-sig', 'cp949'):
            try: txt = raw.decode(enc); break
            except UnicodeDecodeError: continue
        else: continue
        yield from csv.DictReader(io.StringIO(txt))


def _floor(s):
    s = (s or '').strip()
    if not s: return 1
    if s.startswith('지하') or s.upper().startswith('B'): return 0
    m = re.search(r'\d+', s)
    return max(1, min(60, int(m.group()))) if m else 1


def load(paths, xy):
    out = []; seen = set()
    for p in paths:
        for r in _rows(p):
            if '울산' not in (r.get('시도명') or '울산'): continue
            name = (r.get('상호명') or '').strip()
            try: lon = float(r.get('경도')); lat = float(r.get('위도'))
            except (TypeError, ValueError): continue
            if not name or len(name) > 24: continue
            x, z = xy(lat, lon); fl = _floor(r.get('층정보'))
            key = (name, round(x), round(z), fl)
            if key in seen: continue
            seen.add(key)
            cat = (r.get('상권업종소분류명') or r.get('상권업종중분류명') or '').strip()
            out.append([name, cat, round(x, 1), round(z, 1), fl])
    print('shops', len(out))
    return out
