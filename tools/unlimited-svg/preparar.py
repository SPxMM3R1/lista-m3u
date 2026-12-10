"""Prepara los PNG para Unlimited-SVG: recorta al alfa, fondo de un color ausente del logo, cuadrado 2048."""
import json, os, sys
from PIL import Image
meta = json.load(open(sys.argv[1]))
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
C = {'white': (255, 255, 255), 'black': (0, 0, 0), 'green': (0, 255, 0), 'magenta': (255, 0, 255)}
for key, m in meta.items():
    im = Image.open(m['path']).convert('RGBA').crop(tuple(m['bbox']))
    S = m['S']; ox, oy = m['off']
    canvas = Image.new('RGB', (S, S), C[m['bg']])
    canvas.paste(im, (ox, oy), im)
    canvas.resize((2048, 2048), Image.BICUBIC).save(f'{out}/{key}.png')
