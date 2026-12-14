#!/usr/bin/env python3
"""Town-wide: match assessor properties (town.json) to WORLD.fp buildings through parcels_town.json.
Usage: assessor_match_town.py <world.js> <town.json> <parcels_town.json> <out match_town.json>"""
import json, sys, re, collections
world, town, parcels, out = sys.argv[1:5]
s = open(world).read(); W = json.loads(s[s.index('window.WORLD=') + 13:].rstrip().rstrip(';'))
A = json.load(open(town)); P = json.load(open(parcels)); fp = W['fp']
def pip(x, z, r):
    c = False; n = len(r) // 2
    for i in range(n):
        x1, z1 = r[2 * i], r[2 * i + 1]; j = (i + 1) % n; x2, z2 = r[2 * j], r[2 * j + 1]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1: c = not c
    return c
# buildings into a 100 m grid
G = collections.defaultdict(list)
for i, f in enumerate(fp): G[(int(f[2] // 100), int(f[3] // 100))].append(i)
inpar = []
for p in P:
    r = p[4]; xs = r[0::2]; zs = r[1::2]; ins = []
    for gx in range(int(min(xs) // 100), int(max(xs) // 100) + 1):
        for gz in range(int(min(zs) // 100), int(max(zs) // 100) + 1):
            for i in G.get((gx, gz), ()):
                if pip(fp[i][2], fp[i][3], r): ins.append((fp[i][4] * fp[i][5], i))
    ins.sort(reverse=True); inpar.append([i for _, i in ins])
norm = lambda a: re.sub(r'\s+', ' ', (a or '').upper().strip())
bymap, byaddr = collections.defaultdict(list), collections.defaultdict(list)
for k, p in enumerate(P):
    bymap[p[1]].append(k); byaddr[norm(p[0])].append(k)
match, how, taken = {}, collections.Counter(), {}
for a in A:
    m = [x for x in (a.get('mblu') or '').split('/') if x.strip()]
    ks = bymap.get('-'.join(m[:3])) if len(m) >= 3 else None
    h = 'mblu'
    if not ks: ks = byaddr.get(norm(a.get('address'))); h = 'addr'
    if not ks: how['no parcel'] += 1; continue
    b = [i for k in ks for i in inpar[k]]
    if not b: how['no building'] += 1; continue
    b.sort(key=lambda i: -fp[i][4] * fp[i][5])
    if b[0] in taken: how['shared (condo/unit)'] += 1; continue
    taken[b[0]] = a['pid']; how[h] += 1
    match[str(a['pid'])] = dict(fp=b[0], outbuildings=[i for i in b[1:] if i not in taken])
    for i in b[1:]: taken.setdefault(i, a['pid'])
json.dump(match, open(out, 'w'))
print(dict(how)); print('matched', len(match), 'of', len(A), '; buildings', len(fp), 'covered', len(taken))
print('with photo', sum(1 for a in A if str(a['pid']) in match and a.get('photo')))
print('kinds', collections.Counter(fp[m['fp']][1] for m in match.values()))
print('162:', [(a['pid'], match.get(str(a['pid']))) for a in A if a.get('address') == '162 OAK CREST DR'])
