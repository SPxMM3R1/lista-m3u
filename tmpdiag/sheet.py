import glob, json, re, sys
from PIL import Image, ImageDraw
sel = json.load(open('tmpdiag/tanda1.json'))
files = sorted(glob.glob('f/*.jpg'), key=lambda p: (p.split('-')[0], int(p.split('-')[1])))
W, H, C = 480, 270, 3
for r in sorted({p.split('-')[0] for p in files}):
    fs = [p for p in files if p.split('-')[0] == r]
    for s in range(0, len(fs), 12):
        chunk = fs[s:s+12]
        img = Image.new('RGB', (W*C, (H+22)*((len(chunk)+C-1)//C)), 'black')
        d = ImageDraw.Draw(img)
        for k, p in enumerate(chunk):
            _, idx, t = p[:-4].split('-')
            x, y = (k % C)*W, (k//C)*(H+22)
            try: img.paste(Image.open(p).resize((W, H)), (x, y+22))
            except Exception: pass
            d.rectangle([x, y, x+W, y+22], fill='black')
            d.text((x+4, y+4), f"#{idx} {t}Z {sel[int(idx)][1][:40]}", fill='yellow')
        img.save(f"sheets/{r.split('/')[-1]}-{s//12:02d}.jpg", quality=70)
