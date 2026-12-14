#!/usr/bin/env python3
"""Fetch assessor records for every Framingham property (rough, town-wide), nearest streets first.
Re-runnable: per-property results are cached as small JSON + a 240 px photo thumbnail; raw pages are not kept.
Usage: assessor_town.py <world.js> <cache_dir> <out.json> [workers=3]
Stores no owner names or sale data."""
import json, re, sys, os, math, time, io, threading, urllib.request, urllib.parse, html as H, concurrent.futures as cf
from PIL import Image
BASE = 'https://gis.vgsi.com/framinghamma/'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'
SUF = {'Drive': 'DR', 'Road': 'RD', 'Street': 'ST', 'Avenue': 'AVE', 'Lane': 'LN', 'Court': 'CT', 'Circle': 'CIR', 'Terrace': 'TER',
       'Place': 'PL', 'Way': 'WAY', 'Boulevard': 'BLVD', 'Path': 'PATH', 'Extension': 'EXT', 'Square': 'SQ', 'Parkway': 'PKWY', 'Heights': 'HTS'}
tl = threading.local()
def fetch(url, pause=0.9):
    t = getattr(tl, 'last', 0); w = pause - (time.time() - t)
    if w > 0: time.sleep(w)
    for attempt in range(3):
        try:
            d = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40).read(); tl.last = time.time(); return d
        except Exception as e:
            err = e; time.sleep(3 + 5 * attempt)
    tl.last = time.time(); return None
def cell(t): return H.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ').strip()
def parse(h, pid):
    g = lambda i: (re.search(r'id="%s"[^>]*>(.*?)</span>' % i, h, re.S) or [None, ''])[1]
    attrs = {}; i = h.find('MainContent_ctl02_panView')
    if i >= 0:
        for r in re.findall(r'<tr[^>]*>(.*?)</tr>', h[i:i + 8000], re.S):
            c = [cell(x) for x in re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)]
            if len(c) == 2 and c[0]: attrs[c[0]] = c[1]
    ph = re.search(r'id="MainContent_ctl02_imgPhoto"[^>]*src="([^"]+)"', h); ye = cell(g('MainContent_ctl02_lblYearBuilt'))
    return dict(pid=pid, address=cell(g('MainContent_lblTab1Title')), mblu=re.sub(r'\s+', '', cell(g('MainContent_lblMblu'))),
                style=attrs.get('Style') or attrs.get('Type'), model=attrs.get('Model'), stories=attrs.get('Stories'),
                ext_wall=attrs.get('Ext Wall 1'), roof_structure=attrs.get('Roof Structure'), roof_cover=attrs.get('Roof Cover'),
                year_built=int(ye) if ye.isdigit() else None, _photo=ph.group(1) if ph else None)
def aname(n):
    n = re.sub(r'\(.*?\)', '', n).strip().upper()
    for k, v in SUF.items():
        if n.endswith(' ' + k.upper()): n = n[:-len(k)] + v; break
    return n
def main():
    world, cache, out = sys.argv[1:4]; workers = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    for d in ('props', 'thumbs', 'streets'): os.makedirs(os.path.join(cache, d), exist_ok=True)
    s = open(world).read(); W = json.loads(s[s.index('window.WORLD=') + 13:].rstrip().rstrip(';')); hx, hz = W['home']
    dist = {}
    for e in W['edges']:
        nm = W['names'][e[3]] if e[3] >= 0 else ''
        if not nm: continue
        p = e[8]; d = min(math.hypot(p[i] - hx, p[i + 1] - hz) for i in range(0, len(p) - 1, 2)); a = aname(nm); dist[a] = min(dist.get(a, 1e9), d)
    dist['OAK CREST DR'] = 0
    # ---- every street, then every property on it
    idx = os.path.join(cache, 'streets', '_index.json')
    if os.path.exists(idx): streets = json.load(open(idx))
    else:
        streets = []
        for L in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
            h = fetch(BASE + 'Streets.aspx?Letter=' + L, 0.4)
            if h: streets += [H.unescape(x) for x in re.findall(r"Streets\.aspx\?Name=([^\"'>]*)", h.decode('utf-8', 'replace'))]
        streets = sorted(set(streets)); json.dump(streets, open(idx, 'w'))
    print('streets', len(streets), flush=True)
    def street(nm):
        fn = os.path.join(cache, 'streets', re.sub(r'\W', '_', nm) + '.json')
        if os.path.exists(fn): return json.load(open(fn))
        h = fetch(BASE + 'Streets.aspx?Name=' + urllib.parse.quote(nm), 0.5)
        if h is None: return []
        r = [[int(p), a.strip()] for p, a in re.findall(r"Parcel\.aspx\?pid=(\d+)'>([^<]*)", h.decode('utf-8', 'replace'))]
        json.dump(r, open(fn, 'w')); return r
    streets.sort(key=lambda n: dist.get(n, 5e8))
    with cf.ThreadPoolExecutor(workers) as ex: lists = list(ex.map(street, streets))
    props = []; seen = set()
    for nm, lst in zip(streets, lists):
        for pid, addr in lst:
            if pid not in seen and addr[:1].isdigit(): seen.add(pid); props.append(pid)
    print('properties to fetch', len(props), flush=True)
    done = [0]; t0 = time.time(); lock = threading.Lock()
    def prop(pid):
        fn = os.path.join(cache, 'props', '%d.json' % pid)
        if os.path.exists(fn): r = json.load(open(fn))
        else:
            h = fetch(BASE + 'Parcel.aspx?pid=%d' % pid)
            if h is None: return None
            r = parse(h.decode('utf-8', 'replace'), pid); src = r.pop('_photo'); r['photo'] = None
            if src and 'no_image' not in src.lower() and not src.lower().endswith('default.jpg') and (r.get('model') or '').lower().startswith('res'):
                u = 'https://images.vgsi.com/' + urllib.parse.quote(urllib.parse.unquote(src).replace('///', '/').lstrip('/'))
                b = fetch(u)
                if b:
                    try:
                        im = Image.open(io.BytesIO(b)).convert('RGB'); im.thumbnail((240, 240)); tn = '%d.jpg' % pid
                        im.save(os.path.join(cache, 'thumbs', tn), quality=82); r['photo'] = tn
                    except Exception: pass
            json.dump(r, open(fn, 'w'))
        with lock:
            done[0] += 1
            if done[0] % 250 == 0: print(done[0], len(props), '%.0f min' % ((time.time() - t0) / 60), flush=True)
        return r
    with cf.ThreadPoolExecutor(workers) as ex: res = [r for r in ex.map(prop, props) if r]
    json.dump(res, open(out, 'w')); print('DONE properties', len(res), 'with photo', sum(1 for r in res if r.get('photo')), flush=True)
main()
