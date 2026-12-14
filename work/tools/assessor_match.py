#!/usr/bin/env python3
"""Match assessor properties to WORLD.fp buildings via MassGIS parcel polygons.
Usage: assessor_match.py <world.js> <assessor_trial.json> <out match.json>"""
import time, json, sys, re, math, urllib.request, urllib.parse, os
U = "https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/Massachusetts_Property_Tax_Parcels/FeatureServer/0/query"
def q(**k):
    k['f'] = 'json'
    req = urllib.request.Request(U, urllib.parse.urlencode(k).encode(), headers={'User-Agent': 'Mozilla/5.0'})
    for t in range(5):
        try: return json.load(urllib.request.urlopen(req, timeout=150))
        except Exception as e:
            print('retry', e); time.sleep(3 * (t + 1))
    raise SystemExit('query failed')
def loc(lon, lat): return ((lon + 71.436) * 111320 * math.cos(math.radians(42.305)), -(lat - 42.305) * 110574)
def pip(x, z, ring):
    c = False; n = len(ring)
    for i in range(n):
        x1, z1 = ring[i]; x2, z2 = ring[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1: c = not c
    return c
def main():
    world, trial, out = sys.argv[1:4]
    s = open(world).read(); W = json.loads(s[s.index('window.WORLD=') + 13:].rstrip().rstrip(';'))
    A = json.load(open(trial))
    streets = sorted({re.sub(r'^\d+\w*\s+', '', a['address']) for a in A})
    where = "CITY='FRAMINGHAM' AND FULL_STR IN (%s)" % ",".join("'%s'" % t for t in streets)
    par = []
    cdir = os.environ.get('PARCEL_CACHE', '.')
    for t in streets:
        cf = os.path.join(cdir, 'parcels_%s.json' % re.sub(r'\W', '_', t))
        if os.path.exists(cf):
            fs = json.load(open(cf))
        else:
            fs = []
            for w in ("TOWN_ID=100 AND FULL_STR='%s'" % t, "TOWN_ID=100 AND SITE_ADDR LIKE '%% %s'" % t):
                fs = q(where=w, outFields='ADDR_NUM,FULL_STR,SITE_ADDR,LOC_ID,MAP_PAR_ID', returnGeometry='true',
                       outSR=4326, maxAllowableOffset=0.00002).get('features', [])
                if fs: break
            if fs: json.dump(fs, open(cf, 'w'))
        print(t, len(fs), flush=True)
        for f in fs:
            par.append((f['attributes'], [[loc(*p) for p in rg] for rg in f['geometry']['rings']]))
    print('parcels', len(par))
    fp = W['fp']
    # index buildings by centre
    byaddr = {}
    for at, rings in par:
        byaddr.setdefault((at['SITE_ADDR'] or '').strip().upper(), []).append((at, rings))
    match, unmatched = {}, []
    for a in A:
        cand = byaddr.get(a['address'].upper().strip())
        if not cand and a['address'].upper().startswith(''):
            # assessor address may include unit suffixes; try number+street
            m = re.match(r'(\d+)\w*\s+(.*)', a['address'].upper())
            cand = [c for k, v in byaddr.items() for c in v if m and k.startswith(m.group(1)) and k.endswith(m.group(2))]
        if not cand: unmatched.append(a['address']); continue
        at, rings = cand[0]
        xs = [p[0] for rg in rings for p in rg]; zs = [p[1] for rg in rings for p in rg]
        ins = []
        for i, f in enumerate(fp):
            cx, cz = f[2], f[3]
            if min(xs) <= cx <= max(xs) and min(zs) <= cz <= max(zs) and any(pip(cx, cz, rg) for rg in rings):
                ins.append((f[4] * f[5], i))
        if not ins: unmatched.append(a['address'] + ' (no building in parcel)'); continue
        ins.sort(reverse=True)
        match[str(a['pid'])] = dict(fp=ins[0][1], outbuildings=[i for _, i in ins[1:]], addr=a['address'])
    json.dump(dict(match=match, unmatched=unmatched), open(out, 'w'), indent=0)
    print('matched %d / %d, unmatched %d' % (len(match), len(A), len(unmatched)))
    print(unmatched[:20])
    hx, hz = W['home']
    m = match.get('12329')
    if m:
        f = fp[m['fp']]; print('162 ->', m, 'dist to home %.1f m' % math.hypot(f[2] - hx, f[3] - hz))
main()
