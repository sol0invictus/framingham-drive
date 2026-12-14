#!/usr/bin/env python3
"""Fetch assessor (Vision Government Solutions, Framingham) records near WORLD.home.
Re-runnable: everything is cached under $DATA/assessor/ and never refetched.
Usage: assessor_fetch.py <world.js> <assessor_cache_dir> <out.json> [max_pages=295]
Stores no owner names or sale data."""
import json, re, sys, os, math, time, urllib.request, urllib.parse, html as H

BASE = 'https://gis.vgsi.com/framinghamma/'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'
SUF = {'Drive': 'DR', 'Road': 'RD', 'Street': 'ST', 'Avenue': 'AVE', 'Lane': 'LN', 'Court': 'CT',
       'Circle': 'CIR', 'Terrace': 'TER', 'Place': 'PL', 'Way': 'WAY', 'Boulevard': 'BLVD', 'Path': 'PATH'}
ALIAS = {'OAKCREST DR': 'OAK CREST DR'}
last = [0.0]
nreq = [0]

def get(url, path, binary=False):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return open(path, 'rb').read() if binary else open(path, encoding='utf-8', errors='replace').read()
    wait = 1.1 - (time.time() - last[0])
    if wait > 0: time.sleep(wait)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        data = urllib.request.urlopen(req, timeout=30).read()
    except Exception as e:
        print('fail', url, e); last[0] = time.time(); return None
    last[0] = time.time(); nreq[0] += 1
    open(path, 'wb').write(data)
    return data if binary else data.decode('utf-8', 'replace')

def assessor_name(n):
    n = re.sub(r'\(.*?\)', '', n).strip().upper()
    for k, v in SUF.items():
        if n.endswith(' ' + k.upper()): n = n[:-len(k)] + v; break
    return ALIAS.get(n, n)

def streets_by_distance(world):
    s = open(world).read(); W = json.loads(s[s.index('window.WORLD=') + 13:].rstrip().rstrip(';'))
    hx, hz = W['home']; best = {}
    for e in W['edges']:
        if e[3] < 0 or not W['names'][e[3]]: continue
        nm = W['names'][e[3]]
        if '(MA' in nm or '(US' in nm: continue  # arterials: not residential
        p = e[8]
        d = min(math.hypot(p[i] - hx, p[i + 1] - hz) for i in range(0, len(p) - 1, 2))
        best[nm] = min(best.get(nm, 1e9), d)
    return sorted(best.items(), key=lambda t: t[1])

def cell(t):
    return H.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ').strip()

def parse(h, pid):
    g = lambda i: (re.search(r'id="%s"[^>]*>(.*?)</span>' % i, h, re.S) or [None, ''])[1]
    addr = cell(g('MainContent_lblTab1Title'))
    attrs = {}
    i = h.find('MainContent_ctl02_panView')
    if i >= 0:
        for r in re.findall(r'<tr[^>]*>(.*?)</tr>', h[i:i + 8000], re.S):
            c = [cell(x) for x in re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)]
            if len(c) == 2 and c[0]: attrs[c[0]] = c[1]
    ph = re.search(r'id="MainContent_ctl02_imgPhoto"[^>]*src="([^"]+)"', h)
    st = attrs.get('Stories') or attrs.get('Style')
    ye = cell(g('MainContent_ctl02_lblYearBuilt'))
    return dict(pid=pid, address=addr, mblu=re.sub(r'\s+', '', cell(g('MainContent_lblMblu'))),
                style=attrs.get('Style') or attrs.get('Type'), model=attrs.get('Model'),
                stories=attrs.get('Stories'), ext_wall=attrs.get('Ext Wall 1'), ext_wall2=attrs.get('Ext Wall 2') or None,
                roof_structure=attrs.get('Roof Structure'), roof_cover=attrs.get('Roof Cover'),
                year_built=int(ye) if ye.isdigit() else None,
                _photo=ph.group(1) if ph else None)

def main():
    world, cache, out = sys.argv[1:4]
    maxp = int(sys.argv[4]) if len(sys.argv) > 4 else 295
    os.makedirs(cache + '/pages', exist_ok=True); os.makedirs(cache + '/photos', exist_ok=True)
    pids = []
    for nm, d in streets_by_distance(world):
        if len(pids) >= maxp: break
        a = assessor_name(nm)
        fn = cache + '/street_' + re.sub(r'\W', '_', a) + '.html'
        h = get(BASE + 'Streets.aspx?Name=' + urllib.parse.quote(a), fn)
        if not h: continue
        found = re.findall(r"Parcel.aspx\?pid=(\d+)'>([^<]*)", h)
        print('%-28s %4.0fm  %d parcels' % (a, d, len(found)))
        for pid, ad in found:
            if len(pids) < maxp and pid not in pids and ad.strip()[:1].isdigit(): pids.append(pid)
    res = []
    for pid in pids:
        h = get(BASE + 'Parcel.aspx?pid=' + pid, '%s/pages/%s.html' % (cache, pid))
        if not h: continue
        r = parse(h, int(pid)); src = r.pop('_photo'); r['photo'] = None
        if src and 'no_image' not in src.lower() and not src.lower().endswith('default.jpg'):
            fn = '%s_%s' % (pid, os.path.basename(urllib.parse.unquote(src)).replace(' ', '_'))
            u = 'https://images.vgsi.com/' + urllib.parse.quote(urllib.parse.unquote(src).replace('///', '/').lstrip('/'))
            if get(u, cache + '/photos/' + fn, True): r['photo'] = fn
        res.append(r)
    json.dump(res, open(out, 'w'), indent=0)
    print('properties', len(res), 'with photo', sum(1 for r in res if r['photo']), 'new requests', nreq[0])

main()
