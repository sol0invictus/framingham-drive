"""Gate for the swarm: the game's script must parse, and the data files must have the agreed shape."""
import re, subprocess, sys, tempfile, os, json
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
html = open(os.path.join(root, 'index.html')).read()
m = re.search(r'<script type="module">(.*?)</script>', html, re.S)
assert m, 'module script not found in index.html'
with tempfile.NamedTemporaryFile('w', suffix='.mjs', delete=False) as f: f.write(m.group(1)); p = f.name
r = subprocess.run(['node', '--check', p], capture_output=True, text=True); os.unlink(p)
if r.returncode: sys.exit('index.html script has a syntax error:\n' + r.stderr[-1500:])
assert '<script src="houses.js"></script>' in html or "houses.js" in html, 'index.html must load houses.js'
js = """
globalThis.window = {};
require(process.argv[1] + '/world.js'); require(process.argv[1] + '/houses.js');
const W = window.WORLD, Hs = window.HOUSES, out = [];
if (!W || !Array.isArray(W.fp)) out.push('WORLD.fp missing');
else {
  if (!Array.isArray(W.roofs) || W.roofs.length !== W.fp.length) out.push('WORLD.roofs must have one entry per fp');
  if (!Array.isArray(W.trees) || (W.trees.length % 3 && W.trees.length % 4)) out.push('WORLD.trees must be a flat array of stride 3 or 4');
  if (!Array.isArray(W.home) || W.home.length !== 2) out.push('WORLD.home missing');
  for (const k of ['edges', 'nodes', 'blds', 'dem', 'lm', 'sig', 'towns', 'pois', 'land', 'rail', 'names']) if (!(k in W)) out.push('WORLD.' + k + ' missing');
}
if (!Hs || typeof Hs !== 'object') out.push('window.HOUSES missing');
else for (const [k, h] of Object.entries(Hs)) {
  if (!(Number(k) >= 0 && Number(k) < W.fp.length)) { out.push('HOUSES key ' + k + ' is not a valid fp index'); break; }
  for (const c of ['siding', 'trim', 'door']) if (h[c] != null && !/^#[0-9a-fA-F]{6}$/.test(h[c])) { out.push('HOUSES[' + k + '].' + c + ' must be #rrggbb'); break; }
  if ('owner' in h || 'OWNER' in h) out.push('HOUSES must not contain owner names');
}
if (out.length) { console.error(out.join('\\n')); process.exit(1); }
console.log('ok: ' + W.fp.length + ' buildings, ' + Object.keys(Hs).length + ' houses with assessor data');
"""
r = subprocess.run(['node', '-e', js, root], capture_output=True, text=True)
print(r.stdout.strip() or r.stderr.strip()); sys.exit(r.returncode)
