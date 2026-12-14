import sys, json, math, os, io, threading, time, urllib.request, concurrent.futures as cf
import numpy as np, laspy
BASE = 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/MA_CentralEastern_1_2021/'
world, out, MAXD = sys.argv[1], sys.argv[2], int(sys.argv[3])
LAT0, LON0 = 42.305, -71.436; KX = 111320 * math.cos(math.radians(LAT0)); KZ = 110574; R = 6378137.0
X0, Z0, X1, Z1 = -6300, -6500, 6600, 7100
W = json.loads(open(world).read().split('window.WORLD=', 1)[1].rstrip().rstrip(';'))
# --- rasterise building footprints to a 1 m id grid
BNX, BNZ = X1 - X0, Z1 - Z0
bgrid = np.zeros((BNZ, BNX), np.uint16)
for bi, f in enumerate(W['fp']):
    p = f[7:]; n = len(p) // 2; xs = p[0::2]; zs = p[1::2]
    for r in range(max(0, int(min(zs) - Z0)), min(BNZ - 1, int(max(zs) - Z0)) + 1):
        zc = r + 0.5 + Z0; cr = []
        j = n - 1
        for i in range(n):
            if (zs[i] > zc) != (zs[j] > zc): cr.append((xs[j] - xs[i]) * (zc - zs[i]) / (zs[j] - zs[i]) + xs[i])
            j = i
        cr.sort()
        for k in range(0, len(cr) - 1, 2):
            a = max(0, int(round(cr[k] - X0))); b = min(BNX, int(round(cr[k + 1] - X0)))
            if b > a: bgrid[r, a:b] = bi + 1
print('buildings rasterised', int((bgrid > 0).sum()), 'm2', flush=True)
GC = 5; GNX, GNZ = BNX // GC + 1, BNZ // GC + 1; gsum = np.zeros(GNX * GNZ, np.float64); gcnt = np.zeros(GNX * GNZ, np.int32)
CC = 2; CNX, CNZ = BNX // CC + 1, BNZ // CC + 1; chm = np.full(CNX * CNZ, -999, np.float32)
bparts = []; lock = threading.Lock()
def merc(x, z):
    lon = LON0 + x / KX; lat = LAT0 - z / KZ
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
mx0, my1 = merc(X0, Z0); mx1, my0 = merc(X1, Z1)
RB = [-8020239, 5144835, -82144, -7854807, 5310267, 83288]; SIZE = RB[3] - RB[0]
def get(url, tries=6):
    for t in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'ept-fetch/1.0'}), timeout=90).read()
        except Exception as e: err = e; time.sleep(1 + t)
    raise err
def hit(d, x, y):
    s = SIZE / 2 ** d; return RB[0] + x * s < mx1 and RB[0] + (x + 1) * s > mx0 and RB[1] + y * s < my1 and RB[1] + (y + 1) * s > my0
nodes = {}
def walk(hkey):
    h = json.loads(get(BASE + 'ept-hierarchy/%s.json' % hkey)); stack = [hkey]; sub = []
    while stack:
        k = stack.pop(); d, x, y, z = map(int, k.split('-'))
        if k not in h or not hit(d, x, y): continue
        if h[k] == -1 and k != hkey: sub.append(k); continue
        nodes[k] = h[k]
        if d >= MAXD: continue
        for i in range(8): stack.append('%d-%d-%d-%d' % (d + 1, 2 * x + (i & 1), 2 * y + ((i >> 1) & 1), 2 * z + ((i >> 2) & 1)))
    return sub
pending = ['0-0-0-0']
with cf.ThreadPoolExecutor(16) as ex:
    while pending: pending = [k for r in ex.map(walk, pending) for k in r]
keys = [k for k, v in nodes.items() if v > 0]; print('nodes', len(keys), 'points', sum(nodes[k] for k in keys), flush=True)
def fetch(k):
    las = laspy.read(io.BytesIO(get(BASE + 'ept-data/%s.laz' % k)))
    X = np.asarray(las.x); Y = np.asarray(las.y)
    lx = (np.degrees(X / R) - LON0) * KX; lz = -(np.degrees(2 * np.arctan(np.exp(Y / R)) - math.pi / 2) - LAT0) * KZ
    z = np.asarray(las.z, dtype=np.float32); cls = np.asarray(las.classification); nr = np.asarray(las.number_of_returns)
    m = (lx > X0) & (lx < X1 - 1) & (lz > Z0) & (lz < Z1 - 1) & (cls != 7) & (cls != 18)
    lx, lz, z, cls, nr = lx[m], lz[m], z[m], cls[m], nr[m]
    if not len(lx): return 0
    g = cls == 2; gi = ((lz[g] - Z0) // GC).astype(np.int64) * GNX + ((lx[g] - X0) // GC).astype(np.int64)
    v = (cls >= 3) & (cls <= 5); ci = ((lz[v] - Z0) // CC).astype(np.int64) * CNX + ((lx[v] - X0) // CC).astype(np.int64)
    ids = bgrid[(lz - Z0).astype(np.int64), (lx - X0).astype(np.int64)]
    b = (ids > 0) & ((cls == 6) | ((cls == 1) & (nr == 1)))
    part = np.stack([ids[b].astype(np.float32), lx[b].astype(np.float32), lz[b].astype(np.float32), z[b], cls[b].astype(np.float32)], 1)
    with lock:
        np.add.at(gsum, gi, z[g]); np.add.at(gcnt, gi, 1); np.maximum.at(chm, ci, z[v]); bparts.append(part)
    return len(lx)
done = 0; t0 = time.time()
with cf.ThreadPoolExecutor(10) as ex:
    for i, n in enumerate(ex.map(fetch, keys)):
        done += n
        if i % 400 == 0: print(i, len(keys), done, '%.0fs' % (time.time() - t0), flush=True)
np.save(os.path.join(out, 'gsum.npy'), gsum.astype(np.float32)); np.save(os.path.join(out, 'gcnt.npy'), gcnt); np.save(os.path.join(out, 'chm.npy'), chm)
np.save(os.path.join(out, 'bpts.npy'), np.concatenate(bparts))
print('DONE points', done, 'building pts', sum(len(p) for p in bparts), '%.0fs' % (time.time() - t0), flush=True)
