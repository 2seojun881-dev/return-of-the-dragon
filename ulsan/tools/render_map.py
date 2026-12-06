"""울산 드라이브 · 타일(OUT_DIR/t/*.json)로 전체 지도 그림(map.png)을 그린다. 미니맵과 같은 색: 바탕, 흰 도로, 회갈색 건물, 물.

usage: python3 render_map.py OUT_DIR [폭px=4096]
"""
import json, os, sys
from PIL import Image, ImageDraw

OUT = sys.argv[1]; WPX = int(sys.argv[2]) if len(sys.argv) > 2 else 4096
idx = json.load(open(os.path.join(OUT, 'index.json'))); box = idx['box']
big = json.load(open(os.path.join(OUT, 'big.json')))
S = WPX / max(box[2] - box[0], box[3] - box[1])
im = Image.new('RGB', (int((box[2] - box[0]) * S) + 1, int((box[3] - box[1]) * S) + 1), (226, 221, 210)); d = ImageDraw.Draw(im)
P = lambda f: [((f[i] - box[0]) * S, (f[i + 1] - box[1]) * S) for i in range(0, len(f) - 1, 2)]
WATER = (169, 203, 224)
tiles = []
for tx, tz, *_ in idx['tiles']:
    try: tiles.append(json.load(open(os.path.join(OUT, 't', f'{tx}_{tz}.json'))))
    except Exception: pass
for k, f in big:
    if k == 'water' and len(f) >= 6: d.polygon(P(f), fill=WATER)
for t in tiles:
    for k, ni, f in t['a']:
        if k == 'water' and len(f) >= 6: d.polygon(P(f), fill=WATER)
    for r in t['r']:
        if r[1] == 99: d.line(P(r[-1]), fill=WATER, width=max(1, round(r[0] * S)))
for t in tiles:
    for b in t['b']:
        if len(b[3]) >= 6: d.polygon(P(b[3]), fill=(185, 178, 165))
for t in tiles:
    for r in sorted(t['r'], key=lambda r: -r[1]):
        if r[1] >= 99 or r[1] > 9: continue
        col = (247, 201, 91) if r[1] <= 1 else (255, 255, 255) if r[1] <= 4 else (246, 243, 236)
        d.line(P(r[-1]), fill=col, width=max(1, round(r[0] * S * 1.6)))
im = im.quantize(colors=48)
im.save(os.path.join(OUT, 'map.png'), optimize=True)
print('map.png', im.size, os.path.getsize(os.path.join(OUT, 'map.png')))
