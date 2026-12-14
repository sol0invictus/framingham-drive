import sys, json, math, collections, os
import numpy as np
world, ept, parcels_path, outp = sys.argv[1:5]
X0, Z0, X1, Z1 = -6300, -6500, 6600, 7100; BNX, BNZ = X1 - X0, Z1 - Z0
head, body = open(world).read().split('window.WORLD=', 1)
W = json.loads(body.rstrip().rstrip(';'))
HL_OLD = 7
assert all(len(f) >= HL_OLD + 6 for f in W['fp'][:50]) and abs(W['fp'][0][6]) < 7, 'unexpected fp layout'
# ---------- ground model (5 m) ----------
GC = 5; GNX, GNZ = BNX // GC + 1, BNZ // GC + 1
gs = np.load(ept + '/gsum.npy').reshape(GNZ, GNX).astype(np.float64); gc = np.load(ept + '/gcnt.npy').reshape(GNZ, GNX)
g = np.where(gc > 0, gs / np.maximum(gc, 1), np.nan)
for it in range(60):
    m = np.isnan(g)
    if not m.any(): break
    p = np.pad(g, 1, constant_values=np.nan); st = np.stack([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
    cnt = (~np.isnan(st)).sum(0); fill = np.where(cnt > 0, np.nansum(st, 0) / np.maximum(cnt, 1), np.nan)
    g[m] = fill[m]
g = np.nan_to_num(g, nan=float(np.nanmedian(g)))
def ground(x, z): return g[np.clip(((z - Z0) // GC).astype(int), 0, GNZ - 1), np.clip(((x - X0) // GC).astype(int), 0, GNX - 1)]
# ---------- roofs ----------
bp = np.load(ept + '/bpts.npy'); bp = bp[np.argsort(bp[:, 0], kind='stable')]
ids = bp[:, 0].astype(np.int64); starts = np.searchsorted(ids, np.arange(1, len(W['fp']) + 2))
def decompose(pu, pv, w, d):
    n = len(pu)
    for i in range(n):
        du = pu[(i + 1) % n] - pu[i]; dv = pv[(i + 1) % n] - pv[i]; l = math.hypot(du, dv)
        if l > 1.2 and min(abs(du), abs(dv)) / l > 0.22: return None          # not a right-angled outline
    def lines(vals, lo, hi):
        vals = sorted(list(vals) + [lo, hi]); out = []; grp = [vals[0]]
        for x in vals[1:]:
            if x - grp[0] < 0.8: grp.append(x)
            else: out.append(sum(grp) / len(grp)); grp = [x]
        out.append(sum(grp) / len(grp)); out[0] = lo; out[-1] = hi; return out
    us = lines(pu, -w / 2, w / 2); vs = lines(pv, -d / 2, d / 2); nu = len(us) - 1; nv = len(vs) - 1
    if nu < 1 or nv < 1 or nu * nv > 144: return None
    def inside(x, y):
        ins = False; j = n - 1
        for i in range(n):
            if (pv[i] > y) != (pv[j] > y) and x < (pu[j] - pu[i]) * (y - pv[i]) / (pv[j] - pv[i]) + pu[i]: ins = not ins
            j = i
        return ins
    free = [[inside((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2) for i in range(nu)] for j in range(nv)]
    if not any(any(r) for r in free): return None
    rects = []
    while True:
        best = None
        for j0 in range(nv):
            for i0 in range(nu):
                if not free[j0][i0]: continue
                maxi = nu
                for j1 in range(j0, nv):
                    i = i0
                    while i < maxi and free[j1][i]: i += 1
                    maxi = i
                    if maxi == i0: break
                    a = (us[maxi] - us[i0]) * (vs[j1 + 1] - vs[j0])
                    if best is None or a > best[0]: best = (a, i0, j0, maxi, j1 + 1)
        if not best: break
        a, i0, j0, i1, j1 = best
        for j in range(j0, j1):
            for i in range(i0, i1): free[j][i] = False
        rects.append((us[i0], vs[j0], us[i1], vs[j1]))
    return rects
FLATBIAS = float(os.environ.get('FLATBIAS', '1.1'))      # a roof is called flat only when a sloped fit barely beats it
DBG = set(int(x) for x in os.environ.get('DBG','').split(',') if x)
stats = collections.Counter(); roof = []; grids = []
for bi, f in enumerate(W['fp']):
    cx, cz, w, d, ang = f[2:7]; pts = bp[starts[bi]:starts[bi + 1]]
    g0 = float(ground(np.array([cx]), np.array([cz]))[0])
    if len(pts):
        c6 = pts[pts[:, 4] == 6]
        if len(c6) >= 8: pts = c6
        hh = pts[:, 3] - g0; pts = pts[(hh > 1.8) & (hh < 70)]
    if len(pts) < 6: roof.append(None); grids.append(0); stats['nolidar'] += 1; continue
    h = pts[:, 3] - g0; lo, hi = np.percentile(h, [2, 99.5]); k = (h >= lo) & (h <= hi); h = h[k]; pts = pts[k]
    ca, sa = math.cos(ang), math.sin(ang); dx = pts[:, 1] - cx; dz = pts[:, 2] - cz
    u = dx * ca + dz * sa; v = -dx * sa + dz * ca
    # --- preferred: split the footprint into rectangles (main block, wings, garage) and fit clean roof planes to each
    poly = f[HL_OLD:]; pn = len(poly) // 2
    pu = [(poly[2 * i] - cx) * ca + (poly[2 * i + 1] - cz) * sa for i in range(pn)]; pv = [-(poly[2 * i] - cx) * sa + (poly[2 * i + 1] - cz) * ca for i in range(pn)]
    rects = decompose(pu, pv, w, d)
    if rects:
        bmed = float(np.median(h)); b10 = float(np.percentile(h, 10)); out = []
        for (u0, v0, u1, v1) in rects:
            m = (u >= u0 - 0.2) & (u <= u1 + 0.2) & (v >= v0 - 0.2) & (v <= v1 + 0.2); hr = h[m]; hu = (u1 - u0) / 2; hv = (v1 - v0) / 2; cu = (u0 + u1) / 2; cv = (v0 + v1) / 2
            if len(hr) < 3 or min(hu, hv) < 0.9: out.append([u0, v0, u1, v1, 0, bmed if len(hr) < 3 else float(np.median(hr)), 0]); continue
            du_ = np.abs(u[m] - cu); dv_ = np.abs(v[m] - cv); a0 = float(np.median(hr)); c = [(float(((hr - a0) ** 2).sum()), 0, a0, 0.0)]
            if len(hr) >= 10 and min(hu, hv) >= 1.5:
                longu = hu >= hv
                ts = {1: np.clip(dv_ / hv, 0, 1), 2: np.clip(du_ / hu, 0, 1),
                      3: np.clip(np.maximum(dv_ / hv, (du_ - (hu - hv)) / hv), 0, 1) if longu else np.clip(np.maximum(du_ / hu, (dv_ - (hv - hu)) / hu), 0, 1),
                      4: np.clip((u[m] - u0) / (2 * hu), 0, 1), 5: np.clip((u1 - u[m]) / (2 * hu), 0, 1), 6: np.clip((v[m] - v0) / (2 * hv), 0, 1), 7: np.clip((v1 - v[m]) / (2 * hv), 0, 1)}
                for typ, t in ts.items():
                    A = np.stack([np.ones_like(t), -t], 1); sol, *_ = np.linalg.lstsq(A, hr, rcond=None); r = hr - A @ sol
                    span = (hv if typ == 1 else hu if typ == 2 else min(hu, hv) if typ == 3 else 2 * (hu if typ in (4, 5) else hv))
                    if sol[1] > 0.5 and sol[0] - sol[1] > 1.6 and sol[1] / span < 1.5:
                        pen = 1.0 if typ == (1 if longu else 2) else 1.05 if typ in (1, 2) else 1.12 if typ == 3 else 1.45       # prefer the ordinary gable along the long side
                        c.append((float(r @ r) * pen, typ, float(sol[0]), float(sol[1])))
            if bi in DBG: print('DBG',bi,[round(u0,1),round(v0,1),round(u1,1),round(v1,1)],len(hr),'hu,hv',round(hu,1),round(hv,1),[(round(x[0]),x[1],round(x[2],1),round(x[3],1)) for x in c], 'hr pct',np.percentile(hr,[5,50,95]).round(1))
            rss, typ, ma, mb = min(c)
            if typ and c[0][0] <= rss * FLATBIAS: rss, typ, ma, mb = c[0]
            out.append([u0, v0, u1, v1, typ, max(2.2, ma - mb) if typ else max(2.2, ma), mb if typ else 0])
            stats['rect%d' % typ] += 1
        eave = float(min(max(min(o[5] for o in out if (o[2] - o[0]) * (o[3] - o[1]) > 12) if any((o[2] - o[0]) * (o[3] - o[1]) > 12 for o in out) else b10, 2.2), 60)); top = float(np.percentile(h, 98))
        roof.append((round(eave, 1), round(max(0, top - eave), 1), 8, len(h))); stats['planes'] += 1
        grids.append(['r'] + [[round(x, 1) for x in o[:4]] + [o[4], round(o[5], 1), round(o[6], 1)] for o in out]); continue
    # try clean shapes first: flat, gable (ridge along the long or short side), hip
    long = w >= d; l, sx, L, Sh = (u, v, w / 2, d / 2) if long else (v, u, d / 2, w / 2); L = max(L, 0.5); Sh = max(Sh, 0.5)
    def tfun(typ, ll, ss):
        if typ == 1: return np.clip(np.abs(ss) / Sh, 0, 1)
        if typ == 2: return np.clip(np.abs(ll) / L, 0, 1)
        return np.clip(np.maximum(np.abs(ss) / Sh, (np.abs(ll) - (L - Sh)) / Sh), 0, 1)
    a0 = float(np.median(h)); cands = [(float(((h - a0) ** 2).sum()), 0, a0, 0.0)]
    if len(h) >= 14:
        for typ in (1, 2, 3):
            t = tfun(typ, l, sx); A = np.stack([np.ones_like(t), -t], 1); sol, *_ = np.linalg.lstsq(A, h, rcond=None); r = h - A @ sol
            if sol[1] > 0.4 and sol[0] - sol[1] > 1.5: cands.append((float(r @ r), typ, float(sol[0]), float(sol[1])))
    rss, typ, ma, mb = min(cands); rms = math.sqrt(rss / len(h))
    if typ != 0 and cands[0][0] <= rss * 1.25: rss, typ, ma, mb = cands[0]; rms = math.sqrt(rss / len(h))
    clean = rms < (0.5 if typ else 0.4)
    cell = min(8.0, max(2.0, math.sqrt(max(w * d, 1)) / 7.0)); nu = max(1, int(round(w / cell))); nv = max(1, int(round(d / cell)))
    if clean:                                   # a vertex row must sit on the ridge
        nu += nu % 2; nv += nv % 2
        uu, vv = np.meshgrid(-w / 2 + np.arange(nu + 1) * w / nu, -d / 2 + np.arange(nv + 1) * d / nv)
        gl, gs_ = (uu, vv) if long else (vv, uu)
        gr = np.full(uu.shape, ma) if typ == 0 else ma - mb * tfun(typ, gl, gs_)
        stats['clean%d' % typ] += 1
    else:
        iu = np.clip(np.rint((u + w / 2) / (w / nu)), 0, nu).astype(int); iv = np.clip(np.rint((v + d / 2) / (d / nv)), 0, nv).astype(int)
        idx = iv * (nu + 1) + iu; nvert = (nu + 1) * (nv + 1)
        sm = np.bincount(idx, h, nvert); cn = np.bincount(idx, minlength=nvert)
        gr = np.where(cn > 0, sm / np.maximum(cn, 1), np.nan).reshape(nv + 1, nu + 1)
        for it in range(40):
            m = np.isnan(gr)
            if not m.any(): break
            p = np.pad(gr, 1, constant_values=np.nan); st = np.stack([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
            cnt = (~np.isnan(st)).sum(0); fill = np.where(cnt > 0, np.nansum(st, 0) / np.maximum(cnt, 1), np.nan); gr[m] = fill[m]
        gr = np.nan_to_num(gr, nan=float(np.median(h)))
        p = np.pad(gr, 1, mode='edge')            # one light smoothing pass to take the speckle out
        gr = (4 * gr + 2 * (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) + p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:]) / 16
        stats['scanned'] += 1
    gr = np.clip(gr, 2.2, 70)
    eave = float(min(max(np.percentile(h, 10), 2.2), 60)); top = float(np.percentile(h, 98))
    roof.append((round(eave, 1), round(top - eave, 1), 9, len(h))); stats['lidar'] += 1
    grids.append([nu, nv] + [int(round(x * 10)) for x in gr.ravel()])
print('roofs', dict(stats))
W['roofs'] = grids
# ---------- assessor ----------
P = json.load(open(parcels_path)); PG = 120; pgrid = collections.defaultdict(list); pb = []
for pi, p in enumerate(P):
    r = p[6]; xs = r[0::2]; zs = r[1::2]; pb.append((min(xs), max(xs), min(zs), max(zs)))
    for gx in range(int(min(xs) // PG), int(max(xs) // PG) + 1):
        for gz in range(int(min(zs) // PG), int(max(zs) // PG) + 1): pgrid[(gx, gz)].append(pi)
def inpoly(x, y, r):
    ins = False; n = len(r) // 2; j = n - 1
    for i in range(n):
        xi, yi, xj, yj = r[2 * i], r[2 * i + 1], r[2 * j], r[2 * j + 1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: ins = not ins
        j = i
    return ins
def style_code(s):
    s = s.upper()
    if 'RANCH' in s and 'RAISED' not in s: return 1
    if any(k in s for k in ('SPLIT', 'RAISED')): return 4
    if any(k in s for k in ('CAPE', 'BUNGALOW', 'COTTAGE')): return 3
    if any(k in s for k in ('CONTEMP', 'MODERN')): return 5
    if any(k in s for k in ('COLONIAL', 'GARRISON', 'CONVENTIONAL', 'OLD STYLE', 'ANTIQUE', 'GAMBREL', 'FAM', 'DUPLEX', 'VICTORIAN', 'DECKER')): return 2
    if any(k in s for k in ('CONDO', 'TOWN', 'TNH', 'RISE', 'APART', 'SIMPLEX', 'CONDEX')): return 6
    return 0
def area(f):
    p = f[HL_OLD:]; n = len(p) // 2
    return abs(sum(p[2 * i] * p[(2 * i + 3) % (2 * n)] - p[(2 * i + 2) % (2 * n)] * p[2 * i + 1] for i in range(n))) / 2
bpar = []; inpar = collections.defaultdict(list)
for bi, f in enumerate(W['fp']):
    cx, cz = f[2], f[3]; hit = -1
    for pi in pgrid.get((int(cx // PG), int(cz // PG)), ()):
        b = pb[pi]
        if b[0] <= cx <= b[1] and b[2] <= cz <= b[3] and inpoly(cx, cz, P[pi][6]): hit = pi; break
    bpar.append(hit)
    if hit >= 0: inpar[hit].append(bi)
main = set()
for pi, bl in inpar.items():
    if len(bl) == 1: main.add(bl[0]); continue
    ar = sorted(((area(W['fp'][b]), b) for b in bl), reverse=True)
    for a, b in ar:
        if a >= ar[0][0] * 0.45: main.add(b)          # big secondary buildings on a parcel count as main too
kc = collections.Counter(); sc = collections.Counter(); newfp = []
for bi, f in enumerate(W['fp']):
    kind = f[1]; A = area(f); pi = bpar[bi]; style = 0; year = 0
    if pi >= 0:
        use = str(P[pi][0]); u3 = use[:3]; year = int(P[pi][3] or 0); year = year if 1600 < year < 2030 else 0
        if bi not in main: kind = 3 if A < 90 else kind
        elif u3[:1] == '1' or use[:2] == '01':                       # residential / mixed-use residential
            style = style_code(P[pi][1])
            if u3 in ('111', '112', '125') or A > 420 or style == 6: kind = 6 if A < 1500 else 2
            else: kind = 0
            if kind == 6 and A < 150 and style != 6: kind = 0
        elif u3[:1] == '3' or use[:2] == '03':
            kind = 1 if u3 in ('340', '341', '342', '343', '300', '301', '304', '305', '350') else 5
        elif u3[:1] == '4': kind = 4
        elif u3[:1] == '9': kind = 2 if A > 150 else kind
    r = roof[bi]
    if r: eave, rise, typ, npts = r
    else:
        eave = 2.9 if kind == 3 else (f[0] if kind not in (0,) else (2.9 if f[0] < 6.3 else 5.8)); rise = -1; typ = -1    # -1: no lidar, generator guesses
    if kind == 3 and A > 130: kind = 0 if pi < 0 else kind
    kc[kind] += 1; sc[style] += 1
    newfp.append([eave, kind] + f[2:7] + [rise, typ, style, year] + f[HL_OLD:])
print('kinds', dict(kc), 'styles', dict(sc), 'matched parcels', sum(1 for b in bpar if b >= 0), '/', len(bpar))
W['fp'] = newfp; W['fpHL'] = 11
# ---------- trees from the canopy height model (2 m) ----------
CC = 2; CNX, CNZ = BNX // CC + 1, BNZ // CC + 1
chm = np.load(ept + '/chm.npy').reshape(CNZ, CNX)
gi = np.clip((np.arange(CNZ) * CC + 1) // GC, 0, GNZ - 1); gj = np.clip((np.arange(CNX) * CC + 1) // GC, 0, GNX - 1)
hag = np.where(chm > -900, chm - g[np.ix_(gi, gj)], 0).astype(np.float32); hag[(hag < 3) | (hag > 50)] = 0
p = np.pad(hag, 1); sm = sum(p[1 + a:1 + a + CNZ, 1 + b:1 + b + CNX] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9
Rw = 3; p = np.pad(sm, Rw); mx = np.zeros_like(sm)
for a in range(-Rw, Rw + 1):
    for b in range(-Rw, Rw + 1): np.maximum(mx, p[Rw + a:Rw + a + CNZ, Rw + b:Rw + b + CNX], out=mx)
tops = (sm >= mx) & (sm > 4.5)
# masks: roads (by width) and buildings; and a "visible from the road" zone
road = np.zeros((CNZ, CNX), bool); nearroad = np.zeros((CNZ // 5 + 2, CNX // 5 + 2), bool)
for e in W['edges']:
    wd = e[5]; pts = e[8]; hw = int(math.ceil((wd / 2 + 1.5) / CC))
    for i in range(0, len(pts) - 2, 2):
        ax, az, bx, bz = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]; n = max(1, int(math.hypot(bx - ax, bz - az) / 2))
        for k in range(n + 1):
            x = ax + (bx - ax) * k / n; z = az + (bz - az) * k / n; ci = int((x - X0) // CC); cj = int((z - Z0) // CC)
            if 0 <= ci < CNX and 0 <= cj < CNZ:
                road[max(0, cj - hw):cj + hw + 1, max(0, ci - hw):ci + hw + 1] = True
                nearroad[max(0, cj // 5 - 5):cj // 5 + 6, max(0, ci // 5 - 5):ci // 5 + 6] = True
tz, tx = np.nonzero(tops & ~road)
hh = hag[tz, tx]; wx = tx * CC + 1 + X0; wz = tz * CC + 1 + Z0
near = nearroad[tz // 5, tx // 5]
rng = np.random.default_rng(3); keep = near | (rng.random(len(tz)) < 0.22)
print('tree tops', len(tz), 'near road', int(near.sum()), 'kept', int(keep.sum()))
wx, wz, hh = wx[keep], wz[keep], hh[keep]
MAXT = 90000
if len(wx) > MAXT: sel = rng.choice(len(wx), MAXT, replace=False); wx, wz, hh = wx[sel], wz[sel], hh[sel]
from PIL import Image
LAT0, LON0 = 42.305, -71.436; KX = 111320 * math.cos(math.radians(LAT0)); KZ = 110574
def tilexy(x, z, zoom):
    lon = LON0 + x / KX; lat = math.radians(LAT0 - z / KZ); n = 2 ** zoom
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(lat)) / math.pi) / 2 * n
bytile = collections.defaultdict(list)
for i in range(len(wx)):
    for zoom in (18, 16):
        fx, fy = tilexy(float(wx[i]), float(wz[i]), zoom); p = '%s/%d/%d_%d.jpg' % (sys.argv[5], zoom, int(fx), int(fy))
        if os.path.exists(p): bytile[p].append((i, int((fx % 1) * 256), int((fy % 1) * 256))); break
ever = np.zeros(len(wx), np.int8)
for p, lst in bytile.items():
    im = np.asarray(Image.open(p).convert('RGB'), dtype=np.float32)
    for i, px, py in lst:
        blk = im[max(0, py - 3):py + 4, max(0, px - 3):px + 4].reshape(-1, 3).mean(0)
        ever[i] = 1 if (blk[1] - (blk[0] + blk[2]) / 2 > 7 and blk.sum() < 420) else 0      # still green and dark in spring imagery = evergreen
print('evergreen share', round(float(ever.mean()), 3), 'sampled', sum(len(v) for v in bytile.values()))
W['trees'] = [int(v) for t in zip(wx, wz, np.round(hh), ever) for v in t]; W['treeStride'] = 4
print('trees', len(wx), 'height pct', np.percentile(hh, [10, 50, 90]).round(1))
s = json.dumps(W, separators=(',', ':'))
open(outp, 'w').write(head + 'window.WORLD=' + s + ';\n'); print('bytes', len(s))
