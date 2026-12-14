#!/usr/bin/env python3
"""Download all Framingham parcels (address + map/parcel id + outline, no owner fields) from MassGIS.
Usage: assessor_parcels.py <out.json>"""
import sys, json, math, time, urllib.request, urllib.parse, concurrent.futures as cf
U = 'https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/Massachusetts_Property_Tax_Parcels/FeatureServer/0/query'
KX = 111320 * math.cos(math.radians(42.305)); KZ = 110574
def call(q):
    data = urllib.parse.urlencode(dict(q, f='json')).encode()
    for t in range(7):
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(U, data=data, headers={'User-Agent': 'parcel-fetch/1.0'}), timeout=120).read())
            if 'error' not in d: return d
            err = d['error']
        except Exception as e: err = e
        time.sleep(2 + 3 * t)
    raise RuntimeError(str(err))
ids = sorted(call(dict(where='TOWN_ID=100', returnIdsOnly='true')).get('objectIds') or []); print('ids', len(ids), flush=True)
def feats(batch):
    d = call(dict(objectIds=','.join(map(str, batch)), outFields='ADDR_NUM,FULL_STR,SITE_ADDR,MAP_PAR_ID,LOC_ID,USE_CODE', returnGeometry='true', outSR=4326, maxAllowableOffset=0.00002))
    out = []
    for f in d.get('features', []):
        a = f['attributes']; rings = (f.get('geometry') or {}).get('rings') or []
        if rings: out.append([(a.get('SITE_ADDR') or '').strip().upper(), (a.get('MAP_PAR_ID') or '').strip(), a.get('LOC_ID') or '', a.get('USE_CODE') or '',
                              [round(v, 1) for p in max(rings, key=len) for v in ((p[0] + 71.436) * KX, -(p[1] - 42.305) * KZ)]])
    return out
res = []
with cf.ThreadPoolExecutor(5) as ex:
    for i, r in enumerate(ex.map(feats, [ids[i:i + 150] for i in range(0, len(ids), 150)])):
        res += r
        if i % 30 == 0: print(i, len(res), flush=True)
json.dump(res, open(sys.argv[1], 'w'), separators=(',', ':')); print('parcels', len(res)); print(res[0][:4], res[1000][:4])
