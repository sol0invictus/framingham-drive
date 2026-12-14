#!/usr/bin/env python3
"""Rough siding colour from an assessor photo. `siding(img)` -> (#rrggbb, confidence).
Run as a script to score it against the trial's by-eye colours:  assessor_colour.py eval <cache_dir> <data_dir>"""
import sys, os, json, glob
import numpy as np
from PIL import Image

def siding(im):
    im = im.convert('RGB'); im.thumbnail((240, 240)); a = np.asarray(im, dtype=np.float32); h, w, _ = a.shape
    reg = a[int(h * 0.22):int(h * 0.80), int(w * 0.12):int(w * 0.88)].reshape(-1, 3)
    r, g, b = reg[:, 0], reg[:, 1], reg[:, 2]; mx = reg.max(1); mn = reg.min(1); lum = reg.mean(1); sat = mx - mn
    veg = (g > r * 1.04) & (g > b * 1.04) & (sat > 18)                       # lawn, trees
    sky = (b > r * 1.08) & (b > g * 1.0) & (lum > 135)                       # blue sky
    dark = lum < 55                                                          # windows, deep shade, roofs
    road = (sat < 14) & (lum < 120)                                          # asphalt, shadowed grey
    keep = ~(veg | sky | dark | road)
    if keep.sum() < 150: return '#d6d2c8', 0.1
    p = reg[keep]; q = (p // 24).astype(np.int32); key = q[:, 0] * 400 + q[:, 1] * 20 + q[:, 2]
    vals, cnt = np.unique(key, return_counts=True); top = vals[np.argmax(cnt)]
    c0 = np.array([top // 400, (top // 20) % 20, top % 20], np.float32) * 24 + 12
    near = p[np.abs(p - c0).max(1) < 34]; c = np.median(near, 0); share = len(near) / len(p)
    # photos are shot in mixed light: lift toward how the wall looks in even light
    lum = c.mean(); sat = c.max() - c.min()
    if sat < 26 and lum > 150: c = np.array([240, 240, 238.0])                # white siding
    elif sat < 22: c = c * min(1.25, 205 / max(lum, 1))                       # greys
    else: c = np.clip(c * min(1.22, 190 / max(c.max(), 1)), 0, 255)
    c = np.clip(c, 0, 255).astype(int)
    return '#%02x%02x%02x' % tuple(c), float(min(0.8, 0.25 + share))

def cls(hexc):
    r, g, b = int(hexc[1:3], 16), int(hexc[3:5], 16), int(hexc[5:7], 16); mx, mn = max(r, g, b), min(r, g, b); lum = (r + g + b) / 3; sat = mx - mn
    if sat < 28: return 'white' if lum > 205 else 'grey' if lum > 90 else 'dark'
    if r >= g >= b: return 'red/brown' if r - g > 45 else ('yellow' if lum > 170 and r - b > 50 else 'beige/tan')
    if b >= r and b >= g: return 'blue'
    if g >= r and g >= b: return 'green'
    return 'other'

if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'eval':
    cache, data = sys.argv[2:4]; col = {}
    for n in ('colours_a.json', 'colours_b.json'): col.update(json.load(open(os.path.join(data, n))))
    trial = {str(t['pid']): t for t in json.load(open(os.path.join(data, 'assessor_trial.json')))}
    ok = n = 0; dists = []; conf = {}
    for pid, c in col.items():
        t = trial.get(pid)
        if c.get('src') != 'photo' or not t or not t.get('photo'): continue
        f = os.path.join(cache, 'photos', t['photo'])
        if not os.path.exists(f): continue
        hx, cf_ = siding(Image.open(f)); n += 1
        a = np.array([int(hx[i:i + 2], 16) for i in (1, 3, 5)]); b = np.array([int(c['siding'][i:i + 2], 16) for i in (1, 3, 5)])
        dists.append(float(np.abs(a - b).mean())); k = (cls(c['siding']), cls(hx)); conf[k] = conf.get(k, 0) + 1; ok += k[0] == k[1]
    print('photos', n, 'same colour family %.0f%%' % (100 * ok / n), 'median channel error', round(float(np.median(dists)), 1))
    for k, v in sorted(conf.items(), key=lambda t: -t[1])[:18]: print('  by eye %-10s script %-10s %d' % (k[0], k[1], v))
