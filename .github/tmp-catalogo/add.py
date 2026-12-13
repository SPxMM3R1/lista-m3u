"""Temporal (2026-12-13): fichas nuevas de la Lista 2 completa a Lista 1 en channel-catalog.m3u."""
import json, sys
from pathlib import Path
cat_path = Path("channel-catalog.m3u")
cat = cat_path.read_text(encoding="utf-8").split("\n")
items = json.load(open(".github/tmp-catalogo/nuevas.json", encoding="utf-8"))
def where(tvg_id):
    for k, l in enumerate(cat):
        if l.startswith("#EXTINF") and f'tvg-id="{tvg_id}"' in l:
            j = k + 1
            while j < len(cat) and (not cat[j].strip() or cat[j].startswith("#")): j += 1
            return j
    return None
pending = [i for i in items if where(i["id"]) is None]
for _ in range(len(pending) + 1):
    left = []
    for i in pending:
        j = where(i["after_id"])
        if j is None and any(x["id"] == i["after_id"] for x in pending if x is not i):
            left.append(i); continue
        if j is None: cat += [i["info"], i["url"]]
        else: cat[j + 1:j + 1] = [i["info"], i["url"]]
    pending = left
    if not pending: break
cat_path.write_text("\n".join(cat), encoding="utf-8", newline="\n")
missing = [i["id"] for i in items if where(i["id"]) is None]
print("catálogo:", sum(1 for l in cat if l.startswith("#EXTINF")), "entradas; faltan:", missing)
sys.exit(1 if missing else 0)
