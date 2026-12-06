"""울산 드라이브 · 지형 높이 지도 (Copernicus DEM GLO-30) -> OUT_DIR/height.png

usage: python3 dem.py OUT_DIR DEM1.tif [DEM2.tif ...]
  height.png  30 m 격자. R*256+G = (해발 m + 50) * 10,  B = 큰 면 종류(1 물, 2 숲, 3 공원·풀, 4 논밭, 5 모래, 6 공장지대)
  index.json 에 'hm': {x0, z0, step, w, h} 를 덧붙인다.
출처: Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA.
DSM 이라 건물·나무 높이가 섞여 있어서 약 60 m 폭으로 부드럽게 펴서 땅 모양만 남긴다.
"""
import json, math, os, sys
import numpy as np
import rasterio
from PIL import Image, ImageDraw

OUT = sys.argv[1]; SRCS = sys.argv[2:]
LAT0, LON0 = 35.5394, 129.3114
KX, KZ = 111320 * math.cos(math.radians(LAT0)), 110540
STEP = 30
idx = json.load(open(os.path.join(OUT, 'index.json'))); box = idx['box']
x0, z0 = box[0], box[1]
W = int(math.ceil((box[2] - box[0]) / STEP)) + 1; H = int(math.ceil((box[3] - box[1]) / STEP)) + 1
gx = x0 + np.arange(W) * STEP; gz = z0 + np.arange(H) * STEP
LON = LON0 + gx[None, :] / KX + 0 * gz[:, None]; LAT = LAT0 - gz[:, None] / KZ + 0 * gx[None, :]
elev = np.full((H, W), np.nan, dtype=np.float32)
for src in SRCS:
    with rasterio.open(src) as ds:
        a = ds.read(1).astype(np.float32); inv = ~ds.transform
        col, row = inv * (LON, LAT)
        col = col - .5; row = row - .5                      # pixel centres
        ok = (col >= 0) & (row >= 0) & (col < a.shape[1] - 1) & (row < a.shape[0] - 1)
        c0 = np.floor(col[ok]).astype(int); r0 = np.floor(row[ok]).astype(int); fc = col[ok] - c0; fr = row[ok] - r0
        v = (a[r0, c0] * (1 - fc) * (1 - fr) + a[r0, c0 + 1] * fc * (1 - fr) + a[r0 + 1, c0] * (1 - fc) * fr + a[r0 + 1, c0 + 1] * fc * fr)
        e = elev[ok]; e[np.isnan(e)] = v[np.isnan(e)]; elev[ok] = e
elev = np.nan_to_num(elev, nan=0.0); elev = np.maximum(elev, 0)
# smooth (separable gaussian, sigma 2 cells) so building/tree tops in the DSM melt into the ground shape
k = np.exp(-0.5 * (np.arange(-4, 5) / 2.0) ** 2); k /= k.sum()
pad = np.pad(elev, 4, mode='edge')
tmp = sum(k[i] * pad[:, i:i + W] for i in range(9))
elev = sum(k[i] * tmp[i:i + H, :] for i in range(9)).astype(np.float32)
# land cover from the big areas (forests, river, parks...) for the ground colour far from the streets
CLS = {'water': 1, 'wood': 2, 'park': 3, 'pitch': 3, 'farm': 4, 'sand': 5, 'ind': 6}
cover = Image.new('L', (W, H), 0); d = ImageDraw.Draw(cover)
big = json.load(open(os.path.join(OUT, 'big.json')))
for kind in ('farm', 'ind', 'park', 'pitch', 'wood', 'sand', 'water'):
    for k2, f in big:
        if k2 != kind or len(f) < 6: continue
        d.polygon([((f[i] - x0) / STEP, (f[i + 1] - z0) / STEP) for i in range(0, len(f) - 1, 2)], fill=CLS[kind])
cv = np.array(cover)
v = np.clip(np.round((elev + 50) * 10), 0, 65535).astype(np.uint16)
img = np.stack([(v >> 8).astype(np.uint8), (v & 255).astype(np.uint8), cv.astype(np.uint8)], axis=-1)
Image.fromarray(img, 'RGB').save(os.path.join(OUT, 'height.png'), optimize=True)
idx['hm'] = {'x0': x0, 'z0': z0, 'step': STEP, 'w': W, 'h': H}
import time; idx['v'] = time.strftime('%Y%m%d%H%M')          # cache-buster for map.png / height.png
if 'Copernicus' not in idx.get('src', ''): idx['src'] = idx.get('src', '') + ' · 지형: Copernicus DEM GLO-30 (© DLR/Airbus, EU Copernicus)'
json.dump(idx, open(os.path.join(OUT, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('height.png', W, H, 'elev range', float(elev.min()), float(elev.max()), 'bytes', os.path.getsize(os.path.join(OUT, 'height.png')))
