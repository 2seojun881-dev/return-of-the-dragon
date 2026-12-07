"""울산 드라이브 · OpenStreetMap(.osm.pbf / .osm) -> 게임용 지도 타일.

usage: python3 conv_tiles.py ulsan.osm.pbf OUT_DIR [AL_D010_31_*.shp]
  세 번째 인자(국토교통부 GIS건물통합정보)를 주면 건물 외곽·높이·용도는 그 자료를 쓰고, 거기 없는 건물만 OSM 으로 채운다.
  OUT_DIR/index.json   타일 목록, 장소 목록(도감·순간이동), 동네 이름
  OUT_DIR/big.json     타일보다 큰 면(태화강, 큰 공원, 숲, 바다 쪽 물)
  OUT_DIR/t/X_Z.json   500m 타일: 건물, 도로, 면, 교차로, 간판
  OUT_DIR/map.png      전체 지도 (큰 지도 화면용)
좌표: 울산시청 기준 미터, x = 동쪽, z = 남쪽 (three.js 에서 북쪽이 -z)
"""
import json, math, os, sys
import osmium

SRC, OUT = sys.argv[1], sys.argv[2]
GIS = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None
NL = sys.argv[4] if len(sys.argv) > 4 else None
SHOPS = [p for p in (sys.argv[5] if len(sys.argv) > 5 else '').split(',') if p]   # 상가(상권)정보 csv/zip files
LAT0, LON0 = 35.5394, 129.3114          # 울산광역시청
KX, KZ = 111320 * math.cos(math.radians(LAT0)), 110540
T = 500                                  # tile size (m)
def xy(lat, lon): return ((lon - LON0) * KX, -(lat - LAT0) * KZ)

ROADS = {'motorway': 0, 'trunk': 1, 'primary': 2, 'secondary': 3, 'tertiary': 4, 'motorway_link': 5, 'trunk_link': 5, 'primary_link': 5,
         'secondary_link': 5, 'tertiary_link': 5, 'unclassified': 6, 'residential': 7, 'living_street': 8, 'service': 9,
         'pedestrian': 10, 'footway': 11, 'path': 11, 'steps': 11, 'cycleway': 11, 'track': 12}
LANE_DEF = {0: 6, 1: 6, 2: 6, 3: 4, 4: 2, 5: 1, 6: 2, 7: 2, 8: 1, 9: 1, 10: 0, 11: 0, 12: 1}
LANE_OW = {0: 3, 1: 4, 2: 4, 3: 3, 4: 2, 5: 1, 6: 1, 7: 1, 8: 1, 9: 1}   # one half of a divided road (e.g. 삼산로 = 4+4 lanes)
LANE_W = 3.3
AREAS = {'water': 'water', 'river': 'water', 'reservoir': 'water', 'basin': 'water', 'wood': 'wood', 'forest': 'wood', 'scrub': 'wood',
         'park': 'park', 'garden': 'park', 'grass': 'park', 'meadow': 'park', 'recreation_ground': 'park', 'pitch': 'pitch',
         'beach': 'sand', 'sand': 'sand', 'parking': 'lot', 'farmland': 'farm', 'orchard': 'farm', 'cemetery': 'park',
         'industrial': 'ind', 'golf_course': 'park', 'playground': 'park', 'stadium': 'pitch', 'wetland': 'park'}
SIGNK = ('shop', 'amenity', 'office', 'tourism', 'healthcare', 'leisure', 'craft')

def simp(pts, tol):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
    i, dm = 0, -1
    for k in range(1, len(pts) - 1):
        p = pts[k]
        d = abs(dy * p[0] - dx * p[1] + b[0] * a[1] - b[1] * a[0]) / L if L > 1e-6 else math.hypot(p[0] - a[0], p[1] - a[1])
        if d > dm: i, dm = k, d
    if dm <= tol: return [a, b]
    return simp(pts[:i + 1], tol)[:-1] + simp(pts[i:], tol)
def num(v):
    try: return float(str(v).split(';')[0].replace('m', '').replace(',', '.').strip())
    except Exception: return None
def area2(p): return sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p))) / 2
def fl(p): return [round(c, 1) for q in p for c in q]
def tkey(x, z): return (math.floor(x / T), math.floor(z / T))

tiles = {}
NLK = None
if NL:
    import nodelink
    NLK = nodelink.load(NL, xy)
def tile(k): return tiles.setdefault(k, {'b': [], 'r': [], 'a': [], 'x': [], 's': [], 'n': [], '_n': {}})
def tname(t, n):
    if not n: return -1
    if n not in t['_n']: t['_n'][n] = len(t['n']); t['n'].append(n)
    return t['_n'][n]
big, places, hoods = [], [], []
nodeuse = {}   # road node id -> [count, x, z, best class]

bridges = []; bridge_refs = []; plain_ends = []; refxy = {}
def emit_way(r, name, p, deck):
    """split a polyline into runs that stay inside one tile; deck = (ax, az, bx, bz, chain length, offset of p[0], direction)"""
    cum = [0.0]
    for i in range(1, len(p)): cum.append(cum[-1] + math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]))
    def put(k, run, i0):
        t = tile(k); rec = r + [tname(t, name), fl(run)]
        if deck:
            ax, az, bx, bz, L, off, dr = deck
            rec.append([round(ax, 1), round(az, 1), round(bx, 1), round(bz, 1), round(L, 1), round(off + dr * cum[i0], 1), dr])
        t['r'].append(rec); out.append((rec, cum[i0]))
    out = []
    run = [p[0]]; k0 = tkey(*p[0]); i0 = 0
    for qi in range(1, len(p)):
        q = p[qi]
        mk = tkey((run[-1][0] + q[0]) / 2, (run[-1][1] + q[1]) / 2)
        if mk != k0 and len(run) > 1:
            put(k0, run, i0); run = [run[-1]]; i0 = qi - 1
        k0 = mk; run.append(q)
    put(k0, run, i0)
    return out

def emit_bridges():
    """bridge ways that continue into each other (same layer, ends within 1.5 m) form one deck: one rise and one fall.
    Where several decks meet (ramps), the chain goes on along the straightest one."""
    def key(q): return (round(q[0] / 1.5), round(q[1] / 1.5))
    ends = {}
    for i, (r, name, p, a, b) in enumerate(bridges):
        for q in (p[0], p[-1]):
            kx, kz = key(q)
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1): ends.setdefault((kx + dx, kz + dz, r[4]), set()).add(i)
    def unit(u, v):
        dx, dz = v[0] - u[0], v[1] - u[1]; L = math.hypot(dx, dz) or 1; return dx / L, dz / L
    used = set(); nchain = 0; chains = []; deck_recs = {}
    for i0 in range(len(bridges)):
        if i0 in used: continue
        chain = [(i0, 1)]; used.add(i0)
        for side in (1, -1):
            cur, d = i0, side
            while True:
                r, name, p, a, b = bridges[cur]
                pc = p if d == 1 else p[::-1]
                node = pc[-1]; hd = unit(pc[-2], pc[-1])
                best = None
                for j in ends.get((*key(node), r[4]), ()):
                    if j == cur or j in used: continue
                    pj = bridges[j][2]; rj = bridges[j][0]
                    if math.hypot(pj[0][0] - node[0], pj[0][1] - node[1]) < 1.5: dj, pd = 1, pj
                    elif math.hypot(pj[-1][0] - node[0], pj[-1][1] - node[1]) < 1.5: dj, pd = -1, pj[::-1]
                    else: continue
                    if rj[3] and r[3] and dj != d: continue          # one-way decks only continue forwards
                    al = sum(x * y for x, y in zip(hd, unit(pd[0], pd[1])))
                    if al > .6 and (best is None or al > best[0]): best = (al, j, dj)
                if not best: break
                _, j, dj = best; used.add(j)
                if side == 1: chain.append((j, dj))
                else: chain.insert(0, (j, -dj))
                cur, d = j, dj
        nchain += 1
        # lay the chain out end to end and give every member its offset and direction
        pts_chain = []; offs = []; s_acc = 0.0
        for j, dj in chain:
            pj = bridges[j][2] if dj == 1 else bridges[j][2][::-1]
            Lj = sum(math.hypot(pj[k][0] - pj[k - 1][0], pj[k][1] - pj[k - 1][1]) for k in range(1, len(pj)))
            offs.append((j, dj, s_acc, Lj)); s_acc += Lj
            pts_chain += pj if not pts_chain else pj[1:]
        A, B = pts_chain[0], pts_chain[-1]
        chains.append((pts_chain, s_acc, bridges[i0][0][4], offs))
        if bridges[i0][0][4] < 0 and len(pts_chain) >= 2:
            # tunnel portals: the approach roads outside them ramp down, so every tile near a portal gets told where it is
            w0 = bridges[i0][0][0]
            for P, Q in ((A, pts_chain[1]), (B, pts_chain[-2])):
                dx, dz = P[0] - Q[0], P[1] - Q[1]; Lp = math.hypot(dx, dz) or 1
                rec = [round(P[0], 1), round(P[1], 1), round(dx / Lp, 3), round(dz / Lp, 3), w0, round(A[0], 1), round(A[1], 1), round(B[0], 1), round(B[1], 1), round(s_acc, 1)]
                tx, tz = tkey(*P)
                for ox in (-1, 0, 1):
                    for oz in (-1, 0, 1): tile((tx + ox, tz + oz)).setdefault('pt', []).append(rec)
        for j, dj, sa, Lj in offs:
            r, name, p, a, b = bridges[j]
            deck_recs[j] = emit_way(r, name, p, (A[0], A[1], B[0], B[1], s_acc, sa if dj == 1 else sa + Lj, dj))
    print('bridge ways', len(bridges), 'decks', nchain)
    # where a deck end or an ordinary road meets the middle of another deck (on/off ramps), give it that deck's height there
    G = 25; grid = {}
    for ci, (pc, L, layer, offs) in enumerate(chains):
        if layer <= 0: continue
        s0 = 0.0
        for k in range(len(pc) - 1):
            a, b = pc[k], pc[k + 1]; l = math.hypot(b[0] - a[0], b[1] - a[1])
            for gx in range(math.floor(min(a[0], b[0]) / G), math.floor(max(a[0], b[0]) / G) + 1):
                for gz in range(math.floor(min(a[1], b[1]) / G), math.floor(max(a[1], b[1]) / G) + 1): grid.setdefault((gx, gz), []).append((ci, a, b, s0, l))
            s0 += l
    def attach(x, z, skip):
        best = None
        for ci, a, b, s0, l in grid.get((math.floor(x / G), math.floor(z / G)), ()):
            if ci == skip or l < .01: continue
            t = max(0, min(l, ((x - a[0]) * (b[0] - a[0]) + (z - a[1]) * (b[1] - a[1])) / l)); px, pz = a[0] + (b[0] - a[0]) * t / l, a[1] + (b[1] - a[1]) * t / l
            d = math.hypot(px - x, pz - z); s = s0 + t; L = chains[ci][1]
            if d < 2.5 and 20 < s < L - 20 and (best is None or d < best[0]): best = (d, ci, s)
        if not best: return None
        pc, L = chains[best[1]][0], chains[best[1]][1]
        return [round(pc[0][0], 1), round(pc[0][1], 1), round(pc[-1][0], 1), round(pc[-1][1], 1), round(L, 1), round(best[2], 1), chains[best[1]][2]]
    na = 0
    for ci, (pc, L, layer, offs) in enumerate(chains):
        if layer <= 0: continue
        ea, eb = attach(pc[0][0], pc[0][1], ci), attach(pc[-1][0], pc[-1][1], ci)
        if not (ea or eb): continue
        for j, dj, sa, Lj in offs:
            for rec, c0 in deck_recs.get(j, ()): rec[7] += [ea or 0, eb or 0]; na += 1
    nr = 0
    for a, b, recs, p in plain_ends:
        ea, eb = attach(p[0][0], p[0][1], -1), attach(p[-1][0], p[-1][1], -1)
        if not (ea or eb) or not recs: continue
        Lw = sum(math.hypot(p[k][0] - p[k - 1][0], p[k][1] - p[k - 1][1]) for k in range(1, len(p)))
        for rec, c0 in recs: rec.append(['R', ea or 0, eb or 0, round(Lw, 1), round(c0, 1)]); nr += 1
    print('ramp ends attached', na, 'ordinary roads ramped onto decks', nr)

class H(osmium.SimpleHandler):
    def node(self, n):
        tg = n.tags; name = tg.get('name:ko') or tg.get('name')
        if tg.get('highway') == 'crossing' or tg.get('crossing') not in (None, 'no') and tg.get('railway') is None:
            x, z = xy(n.location.lat, n.location.lon); tile(tkey(x, z)).setdefault('cw', []).append([round(x, 1), round(z, 1)])   # real crosswalks
        if tg.get('highway') == 'traffic_signals':
            x, z = xy(n.location.lat, n.location.lon); tile(tkey(x, z)).setdefault('ts', []).append([round(x, 1), round(z, 1)])
        if not name: return
        x, z = xy(n.location.lat, n.location.lon)
        pl = tg.get('place')
        if pl in ('city', 'borough', 'suburb', 'quarter', 'neighbourhood', 'village', 'town'):
            hoods.append([name, pl, round(x), round(z)]); return
        k = next((tg.get(s) for s in SIGNK if s in tg), None) or tg.get('historic')
        if not k: return
        t = tile(tkey(x, z)); t['s'].append([tname(t, name), k, round(x, 1), round(z, 1)])
        places.append([name, k, round(x), round(z)])

    def way(self, w):
        tg = w.tags; hw = tg.get('highway')
        cls = ROADS.get(hw) if hw else None
        if cls is None and tg.get('waterway') not in ('river', 'stream', 'canal'): return
        if tg.get('area') == 'yes': return
        if hw in ('footway', 'path') and tg.get('footway') == 'crossing':       # crossing drawn as a short way: its middle is the crosswalk
            try:
                a, b = w.nodes[0].location, w.nodes[len(w.nodes) - 1].location; x, z = xy((a.lat + b.lat) / 2, (a.lon + b.lon) / 2)
                tile(tkey(x, z)).setdefault('cw', []).append([round(x, 1), round(z, 1)])
            except Exception: pass
            return
        try: pts = [xy(n.lat, n.lon) for n in w.nodes]; refs = [n.ref for n in w.nodes]
        except osmium.InvalidLocationError: return
        if len(pts) < 2: return
        name = tg.get('name:ko') or tg.get('name') or tg.get('ref')
        if cls is None:   # small rivers as lines (the 태화강 itself is an area)
            r = [4 if tg['waterway'] == 'stream' else 14, 99, 0, 0, 0]
        else:
            lanes = num(tg.get('lanes')); ow = tg.get('oneway') in ('yes', '1', 'true') or tg.get('junction') == 'roundabout' or cls == 0
            if lanes is None: lanes = (LANE_OW.get(cls, 1) if ow else LANE_DEF[cls]) or (1 if cls <= 9 else 0)
            lanes = int(max(0, min(12, lanes)))
            w_ = num(tg.get('width')) or (lanes * LANE_W + (1 if cls <= 4 and not ow else 0) if lanes else {10: 6, 11: 2.4, 12: 3}.get(cls, 3))
            layer = int(num(tg.get('layer')) or 0) if tg.get('bridge') or tg.get('tunnel') else 0
            if tg.get('tunnel') == 'building_passage': return
            bridge = tg.get('bridge') not in (None, 'no'); tunnel = tg.get('tunnel') not in (None, 'no')
            if bridge: layer = max(1, layer)          # layer > 0: bridge / flyover deck
            elif tunnel: layer = min(-1, layer)       # layer < 0: underpass (지하차도) / tunnel
            else: layer = 0
            if NLK and cls <= 9 and len(pts) >= 2 and num(tg.get('lanes')) is None:
                # official lanes per direction from the national node-link data (sampled along the way)
                votes = []
                for k in range(len(pts) - 1):
                    m = NLK(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1])
                    if m: votes.append(m)
                if votes:
                    fw = max(v['fw'] for v in votes); bw = max(v['bw'] for v in votes)
                    nl = fw if ow else (fw + bw if fw and bw else 2 * max(fw, bw))
                    if nl: lanes = int(min(12, nl)); w_ = num(tg.get('width')) or lanes * LANE_W + (1 if cls <= 4 and not ow else 0)
                    kinds = [v['kind'] for v in votes]
                    if not layer and not tg.get('tunnel') and kinds.count('u') + kinds.count('t') > len(kinds) / 2: layer = -1   # 지하차도 the map missed
                    if not layer and kinds.count('f') + kinds.count('b') > len(kinds) / 2 and cls <= 5: layer = 1               # 고가/교량 the map missed
            r = [round(w_, 1), cls, lanes, 1 if ow else 0, layer]
            last = len(refs) - 1
            for i, (ref, (x, z)) in enumerate(zip(refs, pts)):
                u = nodeuse.get(ref)
                if not u: u = nodeuse[ref] = [0, x, z, cls, 0]
                u[0] += 1; u[3] = min(u[3], cls)
                if 0 < i < last: u[4] = 1   # the road runs through this node
        p = simp(pts, .6)
        if cls is not None and r[4] != 0:           # bridges and tunnels are emitted after all ways are read, so connected decks can share one profile
            bridges.append((r, name, p, refs[0], refs[-1])); bridge_refs.append(refs); return
        recs = emit_way(r, name, p, None)
        if cls is not None and cls <= 9: plain_ends.append((refs[0], refs[-1], recs, p))

    def area(self, a):
        tg = a.tags
        if 'building' in tg or 'building:part' in tg:
            # every outer ring is its own building; inner rings are courtyards (kept as holes)
            try:
                for outer in a.outer_rings():
                    pts = [xy(n.lat, n.lon) for n in outer][:-1]
                    holes = []
                    for inner in a.inner_rings(outer):
                        hp = simp([xy(n.lat, n.lon) for n in inner][:-1], .3)
                        if len(hp) >= 3 and abs(area2(hp)) > 20: holes.append(hp)
                    if len(pts) >= 3: self.building(tg, pts, holes)
            except Exception: pass
            return
        try:
            ring = next(iter(a.outer_rings()))
            pts = [xy(n.lat, n.lon) for n in ring]
        except Exception: return
        if len(pts) < 4: return
        pts = pts[:-1]
        name = tg.get('name:ko') or tg.get('name')
        k = None
        for key in ('natural', 'landuse', 'leisure', 'amenity', 'water'):
            if tg.get(key) in AREAS: k = AREAS[tg[key]]; break
        if tg.get('waterway') == 'riverbank': k = 'water'
        if not k: return
        xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
        span = max(max(xs) - min(xs), max(zs) - min(zs))
        q = simp(pts, .8 if span < T else 4)
        if len(q) < 3: return
        if span > T * .9: big.append([k, fl(q)])
        else:
            cx, cz = sum(xs) / len(xs), sum(zs) / len(zs); t = tile(tkey(cx, cz)); t['a'].append([k, tname(t, name), fl(q)])
        if name and k in ('park', 'water', 'sand'): places.append([name, k, round(sum(xs) / len(xs)), round(sum(zs) / len(zs))])

    def building(self, tg, pts, holes):
        name = tg.get('name:ko') or tg.get('name')
        if True:
            if tg.get('building') in ('roof', 'no') or 'building:part' in tg and 'building' not in tg: return
            q = simp(pts, .3)
            if len(q) < 3: return
            if area2(q) < 0: q = q[::-1]
            A = abs(area2(q)); bt = tg.get('building')
            h = num(tg.get('height')); lv = num(tg.get('building:levels'))
            trad = bt in ('temple', 'shrine', 'hanok') or tg.get('historic') in ('building', 'monument') and (lv or 1) <= 2
            hexp = h is not None or bool(lv)
            if h is None and lv: h = lv * 3.2 + (1.5 if lv > 3 else 0)
            if h is None:
                h = (6 if trad else 45 if bt == 'apartments' and A > 300 else 7 if bt in ('house', 'detached', 'residential', 'shed', 'garage') else
                     12 if bt in ('industrial', 'warehouse', 'factory', 'manufacture') else 25 if bt in ('hospital', 'hotel', 'office') else
                     min(28, 7 + math.sqrt(A) * .35))
            kind = 2 if trad else {'apartments': 4, 'residential': 5, 'house': 5, 'detached': 5, 'commercial': 3, 'retail': 3, 'office': 3,
                                   'industrial': 6, 'warehouse': 6, 'factory': 6, 'school': 7, 'university': 7, 'hospital': 8, 'church': 1,
                                   'hotel': 3, 'public': 7, 'government': 7}.get(bt, 0)
            osmb.append([q, holes, h, kind, name, hexp])
            return

osmb = []
def emit(q, holes, h, kind, name, place_name=None):
    q = simp(q, .3)
    if len(q) < 3: return
    if area2(q) < 0: q = q[::-1]
    A = abs(area2(q))
    cx = sum(p[0] for p in q) / len(q); cz = sum(p[1] for p in q) / len(q)
    t = tile(tkey(cx, cz)); rec = [round(h, 1), kind, tname(t, name), fl(q)]
    hs = [simp(hp, .3) for hp in holes]
    hs = [hp for hp in hs if len(hp) >= 3 and abs(area2(hp)) > 20]
    if hs: rec.append([fl(hp if area2(hp) < 0 else hp[::-1]) for hp in hs])   # holes wound opposite to the outline
    t['b'].append(rec)
    pn = place_name or name
    if pn and A > 400: places.append([pn, 'building', round(cx), round(cz)])
def inpoly(x, z, p):
    c = False; j = len(p) - 1
    for i in range(len(p)):
        if (p[i][1] > z) != (p[j][1] > z) and x < (p[j][0] - p[i][0]) * (z - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]: c = not c
        j = i
    return c

H().apply_file(SRC, locations=True, idx='flex_mem')
emit_bridges()

if GIS:
    import gis_bldg
    gb = gis_bldg.load(GIS, xy)
    G = 40; grid = {}
    for j, g in enumerate(gb):
        xs = [p[0] for p in g[0]]; zs = [p[1] for p in g[0]]
        for gx in range(math.floor(min(xs) / G), math.floor(max(xs) / G) + 1):
            for gz in range(math.floor(min(zs) / G), math.floor(max(zs) / G) + 1): grid.setdefault((gx, gz), []).append(j)
    kept = 0
    for q, holes, h, kind, name, hexp in osmb:
        cx = sum(p[0] for p in q) / len(q); cz = sum(p[1] for p in q) / len(q)
        hit = next((j for j in grid.get((math.floor(cx / G), math.floor(cz / G)), ()) if inpoly(cx, cz, gb[j][0])), None)
        if hit is None: emit(q, holes, h, kind, name); kept += 1; continue
        g = gb[hit]                              # OSM 이 가진 이름·한옥/사찰·명시 높이는 GIS 건물에 넘겨준다
        if name and not g[4]: g[4] = g[5] = name
        if kind == 2 or not g[3]: g[3] = kind
        if g[2] is None and hexp: g[2] = h
    nh = 0
    for o, hs, h, kind, name, base in gb:
        A = abs(area2(o))
        if h is None:
            nh += 1
            h = 6 if kind == 2 else 6.5 if kind == 5 else 9 if kind == 6 else 4.5 if A < 60 else min(18, 6 + math.sqrt(A) * .25)
        emit(o, hs, h, kind, name, base if kind not in (4, 5) or A > 400 else None)
    print('GIS buildings', len(gb), 'estimated height', nh, 'OSM-only kept', kept, 'of', len(osmb))
else:
    for q, holes, h, kind, name, hexp in osmb: emit(q, holes, h, kind, name)

if SHOPS:   # every shop in Ulsan with its real name and floor, for the signboards
    import shops as shops_mod
    for name, cat, x, z, fl in shops_mod.load(SHOPS, xy):
        t = tile(tkey(x, z)); t['s'].append([tname(t, name), cat, x, z, fl])

for ref, (c, x, z, cls, mid) in nodeuse.items():   # junctions of real roads get crosswalks / stop lines
    if (c >= 3 or c >= 2 and mid) and cls <= 7: tile(tkey(x, z))['x'].append([round(x, 1), round(z, 1), cls])

os.makedirs(os.path.join(OUT, 't'), exist_ok=True)
index = []
BX = [xy(35.73, 128.95), xy(35.32, 129.47)]   # the extract box: long ways that run out of it are cut off here
def inbox(tx, tz): return BX[0][0] - T <= (tx + .5) * T <= BX[1][0] + T and BX[0][1] - T <= (tz + .5) * T <= BX[1][1] + T
big = [a for a in big if any(inbox(math.floor(a[1][i] / T), math.floor(a[1][i + 1] / T)) for i in range(0, len(a[1]), 2))]
for (tx, tz), t in tiles.items():
    if not (t['b'] or t['r'] or t['a']) or not inbox(tx, tz): continue
    t.pop('_n')
    if GIS: t['g'] = 1                       # 건물이 실측 자료라 게임에서 가짜 상가를 채우지 않는다
    s = json.dumps(t, ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(OUT, 't', f'{tx}_{tz}.json'), 'w').write(s)
    index.append([tx, tz, len(t['b']), len(s)])
seen = set(); pl = []
for p in places:
    if p[0] in seen: continue
    seen.add(p[0]); pl.append(p)
xs = [i[0] for i in index]; zs = [i[1] for i in index]
box = [min(xs) * T, min(zs) * T, (max(xs) + 1) * T, (max(zs) + 1) * T]
json.dump({'o': [LAT0, LON0], 'T': T, 'box': box, 'tiles': index, 'places': pl, 'hoods': hoods,
           'src': '© OpenStreetMap contributors (ODbL)' + (' · 건물: 국토교통부 GIS건물통합정보 (공공누리 제1유형)' if GIS else '') + (' · 차로: 국가교통정보센터 표준노드링크' if NL else '') + (' · 상가: 소상공인시장진흥공단 상가(상권)정보' if SHOPS else '')}, open(os.path.join(OUT, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump(big, open(os.path.join(OUT, 'big.json'), 'w'), separators=(',', ':'))

# overview map
try:
    from PIL import Image, ImageDraw
    S = 2048 / max(box[2] - box[0], box[3] - box[1])
    im = Image.new('RGB', (int((box[2] - box[0]) * S) + 1, int((box[3] - box[1]) * S) + 1), (226, 221, 210)); d = ImageDraw.Draw(im)
    P = lambda f: [((f[i] - box[0]) * S, (f[i + 1] - box[1]) * S) for i in range(0, len(f) - 1, 2)]
    COL = {'water': (127, 179, 218), 'wood': (160, 196, 140), 'park': (176, 210, 150), 'sand': (238, 224, 180), 'farm': (220, 226, 190), 'pitch': (176, 210, 150), 'ind': (214, 206, 214), 'lot': (214, 210, 200)}
    for k, f in big:
        if len(f) >= 6: d.polygon(P(f), fill=COL.get(k, (210, 210, 200)))
    for t in tiles.values():
        for k, ni, f in t['a']:
            if len(f) >= 6: d.polygon(P(f), fill=COL.get(k, (210, 210, 200)))
    for t in tiles.values():
        for r in sorted(t['r'], key=lambda r: -r[1] if r[1] != 99 else -100):
            f = r[6]; cls = r[1]
            if cls == 99: d.line(P(f), fill=(127, 179, 218), width=2)
            elif cls <= 5: d.line(P(f), fill=(255, 214, 120) if cls <= 1 else (255, 255, 255), width=3 if cls <= 2 else 2)
            elif cls <= 9: d.line(P(f), fill=(250, 248, 242), width=1)
    im.save(os.path.join(OUT, 'map.png'), optimize=True)
except Exception as e:
    print('map.png skipped', e)
print('tiles', len(index), 'buildings', sum(i[2] for i in index), 'places', len(pl), 'big areas', len(big), 'bytes', sum(i[3] for i in index))
