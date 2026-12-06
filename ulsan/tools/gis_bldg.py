"""국토교통부 GIS건물통합정보(AL_D010, 브이월드) -> 게임 건물 목록.

출처: 국토교통부 GIS건물통합정보 (공공누리 제1유형: 출처표시)
shp 좌표계는 EPSG:5186(중부원점). 필드: A9 용도명, A16 높이(m), A24 건물명, A25 동명, A26 지상층수.
load(path, xy) -> [[pts, holes, h or None, kind, name, base name], ...]   pts/holes 는 게임 좌표(m), 반시계(+) 외곽.
"""
import shapefile
from pyproj import Transformer

USE_KIND = {'공동주택': 4, '단독주택': 5, '제1종근린생활시설': 3, '제2종근린생활시설': 3, '근린생활시설': 3, '판매시설': 3, '업무시설': 3,
            '숙박시설': 3, '위락시설': 3, '공장': 6, '창고시설': 6, '위험물저장및처리시설': 6, '자동차관련시설': 6, '발전시설': 6,
            '분뇨.쓰레기처리시설': 6, '동.식물 관련시설': 6, '교육연구시설': 7, '노유자시설': 7, '수련시설': 7, '문화및집회시설': 7,
            '운동시설': 7, '공공용시설': 7, '의료시설': 8, '종교시설': 1, '관광휴게시설': 3}


def _a2(p): return sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p))) / 2


def load(path, xy, min_area=12):
    tr = Transformer.from_crs(5186, 4326, always_xy=True)
    r = shapefile.Reader(path, encoding='euc-kr')
    fi = {f[0]: i for i, f in enumerate(r.fields[1:])}
    out = []
    for sr in r.iterShapeRecords():
        shp, rec = sr.shape, sr.record
        if not shp.points: continue
        parts = list(shp.parts) + [len(shp.points)]
        rings = []
        for a, b in zip(parts[:-1], parts[1:]):
            ring = shp.points[a:b]
            if len(ring) > 1 and ring[0] == ring[-1]: ring = ring[:-1]
            if len(ring) < 3: continue
            lon, lat = tr.transform([p[0] for p in ring], [p[1] for p in ring])
            rings.append([xy(la, lo) for lo, la in zip(lon, lat)])
        # shapefile: outer rings clockwise, holes counter-clockwise; in game coords (z = south) outers come out with _a2 < 0
        outers = [g[::-1] for g in rings if _a2(g) < 0]
        holes = [g[::-1] for g in rings if _a2(g) > 0]
        if not outers: continue
        use = rec[fi['A9']] or ''
        h = rec[fi['A16']] or 0; f = rec[fi['A26']] or 0
        if not f and (rec[fi['A27']] or 0) > 0 and not h: continue     # 지하상가·지하도처럼 땅 위에 없는 것
        hgt = None
        if 2 <= h <= 400: hgt = float(h)
        if f and f > 0:
            hf = f * 3.2 + (1.5 if f > 3 else 0)
            if hgt is None or hgt < f * 2.2 or hgt > f * 6: hgt = hf     # 높이값이 층수와 안 맞으면 층수를 믿는다
        name = (rec[fi['A24']] or '').strip()
        dong = (rec[fi['A25']] or '').strip()
        if name and dong and dong not in name: name = f'{name} {dong}'
        kind = USE_KIND.get(use, 0)
        for o in outers:
            if abs(_a2(o)) < min_area: continue
            hs = [g for g in holes if len(outers) == 1] if holes else []
            out.append([o, hs, hgt, kind, name or None, (rec[fi['A24']] or '').strip() or None])
    return out
