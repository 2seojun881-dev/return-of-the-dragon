"""울산 드라이브 · 지형 높이 지도 (Copernicus DEM GLO-30) -> OUT_DIR/height.png

usage: python3 dem.py OUT_DIR DEM1.tif [DEM2.tif ...]
  height.png  30 m 격자. R*256+G = (해발 m + 50) * 10 (물이면 바닥 높이), B 하위 3비트 = 큰 면 종류(1 물, 2 숲, 3 공원·풀, 4 논밭, 5 모래, 6 공장지대),
              B 3-4비트 = 물(1 강·호수: 수면 = 바닥 + 2.5 m, 2 바다: 수면 = 0 m, 바닥 -5 m)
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
        ok = (col >= -.5) & (row >= -.5) & (col <= a.shape[1] - .5) & (row <= a.shape[0] - .5)   # up to the tile edge, so no seam
        cc = np.clip(col[ok], 0, a.shape[1] - 1.001); rr = np.clip(row[ok], 0, a.shape[0] - 1.001)
        c0 = np.floor(cc).astype(int); r0 = np.floor(rr).astype(int); fc = cc - c0; fr = rr - r0
        v = (a[r0, c0] * (1 - fc) * (1 - fr) + a[r0, c0 + 1] * fc * (1 - fr) + a[r0 + 1, c0] * (1 - fc) * fr + a[r0 + 1, c0 + 1] * fc * fr)
        e = elev[ok]; e[np.isnan(e)] = v[np.isnan(e)]; elev[ok] = e
elev = np.nan_to_num(elev, nan=0.0); elev = np.maximum(elev, 0)
sea = elev <= 0.05                                   # Copernicus sets the open sea to exactly 0
# smooth (separable gaussian, sigma 2 cells) so building/tree tops in the DSM melt into the ground shape
def gsm(a, sg):
    k = np.exp(-0.5 * (np.arange(-4, 5) / sg) ** 2); k /= k.sum(); pd = np.pad(a, 4, mode='edge')
    t = sum(k[i] * pd[:, i:i + W] for i in range(9)); return sum(k[i] * t[i:i + H, :] for i in range(9)).astype(np.float32)
s2 = gsm(elev, 2.0); s1 = gsm(elev, 0.9)
wm_ = np.clip((s2 - 45) / 60, 0, 1)                 # town (low): strong smoothing to drop buildings; hills and mountains: keep their shape and peaks
elev = s2 * (1 - wm_) + s1 * wm_
# land cover from the big areas (forests, river, parks...) for the ground colour far from the streets
CLS = {'water': 1, 'wood': 2, 'park': 3, 'pitch': 3, 'farm': 4, 'sand': 5, 'ind': 6}
cover = Image.new('L', (W, H), 0); d = ImageDraw.Draw(cover)
big = json.load(open(os.path.join(OUT, 'big.json')))
for kind in ('farm', 'ind', 'park', 'pitch', 'wood', 'sand', 'water'):
    for k2, f in big:
        if k2 != kind or len(f) < 6: continue
        d.polygon([((f[i] - x0) / STEP, (f[i + 1] - z0) / STEP) for i in range(0, len(f) - 1, 2)], fill=CLS[kind])
cv = np.array(cover)
# water: open sea + river / lake / harbour polygons and wide river lines from the tiles
wm = Image.new('L', (W, H), 0); dw = ImageDraw.Draw(wm)
G = lambda f: [((f[i] - x0) / STEP, (f[i + 1] - z0) / STEP) for i in range(0, len(f) - 1, 2)]
for k2, f in big:
    if k2 == 'water' and len(f) >= 6: dw.polygon(G(f), fill=1)
for tx, tz, *_ in idx['tiles']:
    try: t = json.load(open(os.path.join(OUT, 't', f'{tx}_{tz}.json')))
    except Exception: continue
    for k2, ni, f in t['a']:
        if k2 == 'water' and len(f) >= 6: dw.polygon(G(f), fill=1)
    for r in t['r']:
        if r[1] == 99 and r[0] >= 12: dw.line(G(r[6]), fill=1, width=max(1, round(r[0] / STEP)))
# streets and buildings are dry land, whatever an imprecise water outline says (bridge decks excepted)
lm = Image.new('L', (W, H), 0); dl = ImageDraw.Draw(lm)
for tx, tz, *_ in idx['tiles']:
    try: t = json.load(open(os.path.join(OUT, 't', f'{tx}_{tz}.json')))
    except Exception: continue
    for r in t['r']:
        if r[1] <= 9 and r[4] == 0: dl.line(G(r[6]), fill=1, width=max(1, round(r[0] / STEP)))
    for bd in t['b']:
        if len(bd[3]) >= 6: dl.polygon(G(bd[3]), fill=1)
dry = np.array(lm) > 0
inland = (np.array(wm) > 0) & ~sea & ~dry
sea = sea & ~dry
land = ~(inland | sea)
# inland water level = the LOWEST land within ~150 m minus 0.6 m, so water never stands above a nearby street or yard
big_ = 1e4; lowland = np.where(land, elev, big_); pd = np.pad(lowland, 5, mode='constant', constant_values=big_); mn = np.full((H, W), big_, dtype=np.float32)
for dy in range(-5, 6):
    for dx in range(-5, 6):
        if dx * dx + dy * dy <= 25: mn = np.minimum(mn, pd[5 + dy:5 + dy + H, 5 + dx:5 + dx + W])
bank = np.where(mn < big_, mn, elev)
wl = np.maximum(bank - 0.6, 0.2)
elev = np.where(inland, wl - 2.5, elev); elev = np.where(sea, -5.0, elev)
wt = np.where(sea, 2, np.where(inland, 1, 0)).astype(np.uint8)       # B channel: bits 0-2 land cover, bits 3-4 water (1 inland, 2 sea)
cv = (cv & 7) | (wt << 3)
v = np.clip(np.round((elev + 50) * 10), 0, 65535).astype(np.uint16)
img = np.stack([(v >> 8).astype(np.uint8), (v & 255).astype(np.uint8), cv.astype(np.uint8)], axis=-1)
Image.fromarray(img, 'RGB').save(os.path.join(OUT, 'height.png'), optimize=True)
idx['hm'] = {'x0': x0, 'z0': z0, 'step': STEP, 'w': W, 'h': H}
import time; idx['v'] = time.strftime('%Y%m%d%H%M')          # cache-buster for map.png / height.png
if 'Copernicus' not in idx.get('src', ''): idx['src'] = idx.get('src', '') + ' · 지형: Copernicus DEM GLO-30 (© DLR/Airbus, EU Copernicus)'
json.dump(idx, open(os.path.join(OUT, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('height.png', W, H, 'elev range', float(elev.min()), float(elev.max()), 'bytes', os.path.getsize(os.path.join(OUT, 'height.png')))
