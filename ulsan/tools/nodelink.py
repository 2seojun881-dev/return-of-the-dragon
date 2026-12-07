"""국가교통정보센터 표준노드링크(MOCT_LINK) -> 도로 속성 격자. 출처: 국가교통정보센터 표준노드링크.

좌표계 ITRF2000 중부원점(= EPSG:5186 과 같은 TM). 링크는 한 방향 = 한 링크.
load(path, xy) -> lookup(x0, z0, x1, z1) : OSM 도로 조각 하나에 가장 잘 맞는 링크의 (방향별 차로수, 구조(바로 위에 겹친 링크만), 역방향 링크 여부)
  구조: 'b' 교량, 'f' 고가도로, 'u' 지하차도, 't' 터널, '' 일반
"""
import math
import shapefile
from pyproj import Transformer

TYPE = {'001': 'f', '002': 'u', '003': 'b', '004': 't'}


def load(path, xy, G=40):
    tr = Transformer.from_crs(5186, 4326, always_xy=True)
    r = shapefile.Reader(path, encoding='cp949')
    F = [f[0] for f in r.fields[1:]]; iL, iT = F.index('LANES'), F.index('ROAD_TYPE')
    segs = []; grid = {}
    for sr in r.iterShapeRecords():
        pts = sr.shape.points
        if len(pts) < 2: continue
        lon, lat = tr.transform([p[0] for p in pts], [p[1] for p in pts])
        q = [xy(la, lo) for lo, la in zip(lon, lat)]
        lanes = int(sr.record[iL] or 1); kind = TYPE.get(sr.record[iT], '')
        for a, b in zip(q[:-1], q[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L < .5: continue
            j = len(segs); segs.append((a, b, L, lanes, kind))
            for gx in range(math.floor(min(a[0], b[0]) / G), math.floor(max(a[0], b[0]) / G) + 1):
                for gz in range(math.floor(min(a[1], b[1]) / G), math.floor(max(a[1], b[1]) / G) + 1): grid.setdefault((gx, gz), []).append(j)

    def lookup(x0, z0, x1, z1):
        L = math.hypot(x1 - x0, z1 - z0)
        if L < 1: return None
        ux, uz = (x1 - x0) / L, (z1 - z0) / L; mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
        fw = bw = None; near = None
        for j in grid.get((math.floor(mx / G), math.floor(mz / G)), ()):
            a, b, l, lanes, kind = segs[j]
            vx, vz = (b[0] - a[0]) / l, (b[1] - a[1]) / l
            t = max(0, min(l, (mx - a[0]) * vx + (mz - a[1]) * vz)); d = math.hypot(a[0] + vx * t - mx, a[1] + vz * t - mz)
            al = ux * vx + uz * vz
            if d > 14 or abs(al) < .8: continue
            score = d - abs(al) * 3
            if near is None or d < near[0]: near = (d, kind)
            if al > 0 and (fw is None or score < fw[0]): fw = (score, lanes, kind)
            if al < 0 and (bw is None or score < bw[0]): bw = (score, lanes, kind)
        if not fw and not bw: return None
        best = min([v for v in (fw, bw) if v], key=lambda v: v[0])
        # structure (지하차도 / 고가 / 교량) only from the link that lies right on this road: a street running beside an underpass or under a flyover
        # is within 14 m of it too, and must not be sunk or lifted with it
        kind = near[1] if near and near[0] < 4.5 else ''
        return {'fw': fw[1] if fw else 0, 'bw': bw[1] if bw else 0, 'kind': kind}
    print('node-link segments', len(segs))
    return lookup
