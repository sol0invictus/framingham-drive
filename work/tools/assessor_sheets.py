#!/usr/bin/env python3
"""Pack property photo thumbnails into labelled contact sheets (20 per sheet) for by-eye colour reading.
Usage: assessor_sheets.py <out_dir> <pid:imagefile> ...   or   assessor_sheets.py <out_dir> --list <file with 'pid<TAB>path' lines>"""
import sys, os
from PIL import Image, ImageDraw, ImageFont
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
items = [l.rstrip('\n').split('\t') for l in open(sys.argv[3])] if sys.argv[2] == '--list' else [a.split(':', 1) for a in sys.argv[2:]]
CW, CH, LB, COLS, ROWS = 240, 180, 26, 5, 4
font = ImageFont.load_default(size=20)
for s in range(0, len(items), COLS * ROWS):
    sheet = Image.new('RGB', (CW * COLS, (CH + LB) * ROWS), (20, 20, 20)); d = ImageDraw.Draw(sheet)
    for k, (pid, path) in enumerate(items[s:s + COLS * ROWS]):
        x = (k % COLS) * CW; y = (k // COLS) * (CH + LB)
        try:
            im = Image.open(path).convert('RGB'); im.thumbnail((CW, CH)); sheet.paste(im, (x + (CW - im.width) // 2, y + LB + (CH - im.height) // 2))
        except Exception: pass
        d.text((x + 6, y + 2), str(pid), fill=(255, 255, 80), font=font)
    sheet.save(os.path.join(out, 'sheet_%04d.jpg' % (s // (COLS * ROWS))), quality=85)
print('sheets', (len(items) + COLS * ROWS - 1) // (COLS * ROWS), 'for', len(items), 'photos')
