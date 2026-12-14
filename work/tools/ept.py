import sys, json, math, os, io, urllib.request, concurrent.futures as cf
import numpy as np, laspy
BASE = 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/MA_CentralEastern_1_2021/'
out, MAXD, mode = sys.argv[1], int(sys.argv[2]), sys.argv[3]
LAT0, LON0 = 42.305, -71.436; KX = 111320 * math.cos(math.radians(LAT0)); KZ = 110574; R = 6378137.0
X0, Z0, X1, Z1 = -6300, -6500, 6600, 7100
def merc(x, z):
    lon = LON0 + x / KX; lat = LAT0 - z / KZ
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
mx0, my1 = merc(X0, Z0); mx1, my0 = merc(X1, Z1)
RB = [-8020239, 5144835, -82144, -7854807, 5310267, 83288]; SIZE = RB[3] - RB[0]
def get(url, tries=5):
    for t in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'ept-fetch/1.0'}), timeout=60).read()
        except Exception as e: err = e
    raise err
def bounds(d, x, y):
    s = SIZE / 2 ** d; return RB[0] + x * s, RB[1] + y * s, RB[0] + (x + 1) * s, RB[1] + (y + 1) * s
def hit(d, x, y):
    a = bounds(d, x, y); return a[0] < mx1 and a[2] > mx0 and a[1] < my1 and a[3] > my0
nodes = {}
def walk(hkey):
    h = json.loads(get(BASE + 'ept-hierarchy/%s.json' % hkey))
    stack = [hkey]; sub = []
    while stack:
        k = stack.pop(); d, x, y, z = map(int, k.split('-'))
        if k not in h or not hit(d, x, y): continue
        if h[k] == -1:
            if k != hkey: sub.append(k); continue
        nodes[k] = h[k]
        if d >= MAXD: continue
        for i in range(8): stack.append('%d-%d-%d-%d' % (d + 1, 2 * x + (i & 1), 2 * y + ((i >> 1) & 1), 2 * z + ((i >> 2) & 1)))
    return sub
pending = ['0-0-0-0']
with cf.ThreadPoolExecutor(16) as ex:
    while pending:
        res = list(ex.map(walk, pending)); pending = [k for r in res for k in r]
import collections
cnt = collections.Counter(); pts = collections.Counter()
for k, v in nodes.items(): d = int(k.split('-')[0]); cnt[d] += 1; pts[d] += max(v, 0)
for d in sorted(cnt): print('depth', d, 'nodes', cnt[d], 'points', pts[d])
print('total nodes', len(nodes), 'points', sum(pts.values()))
if mode != 'fetch': sys.exit()
def fetch(k):
    p = os.path.join(out, k + '.npy')
    if os.path.exists(p): return 0
    las = laspy.read(io.BytesIO(get(BASE + 'ept-data/%s.laz' % k)))
    X = np.asarray(las.x); Y = np.asarray(las.y)
    lon = np.degrees(X / R); lat = np.degrees(2 * np.arctan(np.exp(Y / R)) - math.pi / 2)
    lx = (lon - LON0) * KX; lz = -(lat - LAT0) * KZ
    m = (lx > X0) & (lx < X1) & (lz > Z0) & (lz < Z1)
    a = np.stack([lx[m], lz[m], np.asarray(las.z)[m], np.asarray(las.classification)[m], np.asarray(las.number_of_returns)[m], np.asarray(las.return_number)[m]], 1).astype(np.float32)
    np.save(p, a); return len(a)
keys = [k for k, v in nodes.items() if v > 0]
done = 0
with cf.ThreadPoolExecutor(12) as ex:
    for i, n in enumerate(ex.map(fetch, keys)):
        done += n
        if i % 500 == 0: print(i, len(keys), done, flush=True)
print('fetched points', done)
