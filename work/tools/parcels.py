import sys, json, urllib.request, urllib.parse, math, collections, concurrent.futures as cf, time
LAT0, LON0 = 42.305, -71.436; KX = 111320 * math.cos(math.radians(LAT0)); KZ = 110574
U = 'https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/Massachusetts_Property_Tax_Parcels/FeatureServer/0/query'
def call(q):
    data = urllib.parse.urlencode(dict(q, f='json')).encode()
    for t in range(6):
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(U, data=data, headers={'User-Agent': 'parcel-fetch/1.0'}), timeout=90).read())
            if 'error' not in d: return d
            err = d['error']
        except Exception as e: err = e
        time.sleep(1 + 2 * t)
    raise RuntimeError(str(err))
x0, y0, x1, y1 = -71.5125, 42.2408, -71.3558, 42.3638; N = 12
cells = [(x0 + (x1 - x0) * i / N, y0 + (y1 - y0) * j / N, x0 + (x1 - x0) * (i + 1) / N, y0 + (y1 - y0) * (j + 1) / N) for i in range(N) for j in range(N)]
def ids(c):
    d = call(dict(where='1=1', geometry='%f,%f,%f,%f' % c, geometryType='esriGeometryEnvelope', inSR=4326, spatialRel='esriSpatialRelIntersects', returnIdsOnly='true'))
    return d.get('objectIds') or []
with cf.ThreadPoolExecutor(6) as ex: allids = sorted(set(i for r in ex.map(ids, cells) for i in r))
print('ids', len(allids), flush=True)
def feats(batch):
    d = call(dict(objectIds=','.join(map(str, batch)), outFields='USE_CODE,STYLE,STORIES,YEAR_BUILT,UNITS,BLD_AREA', returnGeometry='true', outSR=4326, maxAllowableOffset=0.00002))
    res = []
    for f in d.get('features', []):
        a = f['attributes']; rings = (f.get('geometry') or {}).get('rings') or []
        if not rings: continue
        ring = max(rings, key=len)
        res.append([a.get('USE_CODE') or '', (a.get('STYLE') or '').strip(), a.get('STORIES') or '', a.get('YEAR_BUILT') or 0, a.get('UNITS') or 0, a.get('BLD_AREA') or 0,
                    [round(v, 1) for p in ring for v in ((p[0] - LON0) * KX, -(p[1] - LAT0) * KZ)]])
    return res
batches = [allids[i:i + 150] for i in range(0, len(allids), 150)]; out = []
with cf.ThreadPoolExecutor(6) as ex:
    for i, r in enumerate(ex.map(feats, batches)):
        out += r
        if i % 40 == 0: print(i, len(batches), len(out), flush=True)
json.dump(out, open(sys.argv[1], 'w'), separators=(',', ':'))
print('parcels', len(out))
print(collections.Counter(o[1] for o in out).most_common(45))
print(collections.Counter(str(o[2]) for o in out).most_common(15))
print(collections.Counter(str(o[0])[:3] for o in out).most_common(25))
