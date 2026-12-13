"""Señales distintas del bloque de nuevas a Lista 1 con ficha nueva en el catálogo (2026-12-13)."""
import hashlib, json, re, sys
from pathlib import Path
from urllib.parse import urlparse
ROOT = Path(sys.argv[1]); MODE = sys.argv[2] if len(sys.argv) > 2 else "all"
A = re.compile(r'(\S+?)="([^"]*)"')
RAW = "https://raw.githubusercontent.com/SPxMM3R1/lista-m3u/main/"
TODAY = "2026-12-13"
PEDIDO = "pedido del usuario «Si, deja todo listo para probar en tv» (señales distintas a Lista 1)"
# nombre visible, señal del bloque de nuevas, canal de Lista 1 tras el que va, logo, guía (de dónde)
CH = [
 dict(name="ESPN Norte", nuevo="Nuevo.b52e1a7f76aa31bc", after="ESPN.co@Direct181", slot=1, logo="logos/espn.png", guide="l2",
      why="ESPN Norte (fotograma desde Chile, SportsCenter con horarios de Colombia y Venezuela); el ESPN de Lista 1 es otro feed",
      backups=["Nuevo.ada7784c55317338", "Nuevo.9efa212f794372cc"]),
 dict(name="ESPN B", nuevo="Nuevo.96b43251fbbb4641", after="ESPN.co@Direct181", slot=2, logo="logos/espn.png", guide="base",
      why="ESPN 1 SUR: otro feed, comerciales y programación distintos al ESPN de Lista 1 en dos rondas"),
 dict(name="ESPN 2 D", nuevo="Nuevo.b9ff7cc0774ed060", after="PublicDirect.0b08745e3db22dec9d49648a", slot=1, logo="logos/espn-2.png", guide="base",
      why="ESPN 2>TLVVD: otro feed, LaLiga mientras Lista 1 daba NBA (medido desde Chile)"),
 dict(name="TNT B", nuevo="Nuevo.f0d777fe01b54133", after="PublicDirect.ef0023b214fe77f7918ee36f", slot=1, logo=None, guide="l2",
      why="TNT SRT EN: otro feed, no coincidió con el TNT de Lista 1 en ninguna ronda"),
 dict(name="CNN en Español", nuevo="Nuevo.ec728b6fb3c48e16", after="IPTVOrg.CNNInternational.us-Europe", slot=1, logo=None, guide="l2",
      why="CNN ENVIADO: es CNN en Español (fotograma con «Conclusiones»), no la CNN International de Lista 1",
      backups=["Nuevo.25a59ca8780743a0"]),
 dict(name="MiMúsica Hits", nuevo="Nuevo.a951c74df2827d37", after="XITEHits.nl@Germany", slot=1, logo="logos/lista2/texto-musica-hits.png", guide="none",
      why="MUSICA HITS: otro canal (logo de MiMúsica Hits), no XITE Hits"),
]
def entries(text):
    out, pend = [], None
    for l in text.splitlines():
        if l.startswith("#EXTINF"): pend = (dict(A.findall(l.split(",", 1)[0])), l.rsplit(",", 1)[-1].strip(), l)
        elif l.strip() and not l.startswith("#") and pend:
            out.append(dict(attrs=pend[0], name=pend[1], info=pend[2], url=l.strip())); pend = None
    return out
nuevas_text = (ROOT / "data/lista2-nuevas.m3u").read_text(encoding="utf-8")
nuevas = {e["attrs"]["tvg-id"]: e for e in entries(nuevas_text)}
if MODE == "catalog":
    nuevas = json.load(open(sys.argv[3], encoding="utf-8"))
lay = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
rows = {r["tvgId"]: r for r in lay["channels"] if r.get("kind") == "m3u" and r.get("tvgId")}
def new_id(url): return "PublicDirect." + hashlib.sha1(url.encode()).hexdigest()[:24]
for c in CH:
    e = nuevas[c["nuevo"]]; c["url"] = e["url"]; c["id"] = new_id(e["url"]); base = rows[c["after"]]
    assert base["state"] == "active" and base["sourceList"] == "1.m3u", c
    c["group"] = base["group"]; c["logo"] = c["logo"] or base.get("logoOverride") or base.get("logoPath")
    c["source_name"] = f"{e['attrs'].get('tvg-name', e['name'])} [IP {urlparse(e['url']).hostname}]"
    c["info"] = f'#EXTINF:-1 tvg-id="{c["id"]}" group-title="{c["group"]}" tvg-logo="{RAW}{c["logo"]}",{c["name"]}'
# --- catálogo (se hace igual en Actions sobre el catálogo recién bajado) ---
cat_path = ROOT / "channel-catalog.m3u"
cat = cat_path.read_text(encoding="utf-8").split("\n")
ids_in = set(A.findall("\n".join(l for l in cat if l.startswith("#EXTINF"))))
present = {v for k, v in ids_in if k == "tvg-id"}
for c in sorted(CH, key=lambda c: -c["slot"]):
    if c["id"] in present: continue
    i = next(k for k, l in enumerate(cat) if l.startswith("#EXTINF") and f'tvg-id="{c["after"]}"' in l)
    j = i + 1
    while not cat[j].strip() or cat[j].startswith("#"): j += 1
    cat[j + 1:j + 1] = [c["info"], c["url"]]
cat_path.write_text("\n".join(cat), encoding="utf-8", newline="\n")
print("catálogo:", sum(1 for l in cat if l.startswith("#EXTINF")), "entradas")
if MODE == "catalog": sys.exit(0)
json.dump({k: nuevas[k] for c in CH for k in [c["nuevo"]]}, open("/tmp/clon/apply3/nuevas.json", "w"), ensure_ascii=False, indent=1)
# --- presentation: orden del catálogo ---
pres_path = ROOT / "presentation-overrides.json"; pres = json.loads(pres_path.read_text(encoding="utf-8"))
order = pres["orders"]["channel-catalog.m3u"]
for c in sorted(CH, key=lambda c: -c["slot"]):
    if c["id"] not in order: order.insert(order.index(c["after"]) + 1, c["id"])
pres_path.write_text(json.dumps(pres, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
# --- backups.json: respaldos de ESPN Norte y CNN en Español ---
bkdoc = json.loads((ROOT / "backups.json").read_text(encoding="utf-8")); bk = bkdoc["channels"]
l2map = json.loads((ROOT / "epg-l2-map.json").read_text(encoding="utf-8"))
epgdoc = json.loads((ROOT / "epg-overrides.json").read_text(encoding="utf-8")); epg = epgdoc["channels"]
add_deleted = []
for c in CH:
    g = l2map["channels"].get(c["nuevo"]) if c["guide"] == "l2" else (epg.get(c["after"]) if c["guide"] == "base" else None)
    if g:
        ov = {"source": g["source"], "source_id": g["source_id"]}
        if g.get("backup"): ov["backup"] = g["backup"]
        ov["verified"] = f"{TODAY}: {PEDIDO}; misma guía que " + ("tenía en Lista 2." if c["guide"] == "l2" else "su canal de Lista 1 (otro feed del mismo canal).")
        epg[c["id"]] = ov
    c["guide_obj"] = {"source": g["source"], "source_id": g["source_id"]} if g else {"source": "", "source_id": ""}
    for b in c.get("backups", []):
        e = nuevas_all = entries(nuevas_text)
        e = next(x for x in nuevas_all if x["attrs"]["tvg-id"] == b)
        ch = bk.setdefault(c["id"], {"display_name": c["name"], "list": "Lista 1", "number": None, "group": c["group"],
              "source_name": c["source_name"], "guide": c["guide_obj"], "verified": "", "backups": []})
        if any(x["url"] == e["url"] for x in ch["backups"]): continue
        ch["backups"].append({"tvg_id": b, "display_name": c["name"], "source_name": f"{e['attrs'].get('tvg-name')} [IP {urlparse(e['url']).hostname}]",
            "from_list": "Lista 2", "from_number": None, "group": c["group"], "logo": c["logo"], "url": e["url"], "guide": c["guide_obj"]})
        ch["verified"] = (ch["verified"] + "; " if ch["verified"] else "") + f"{TODAY} ({PEDIDO}): {e['attrs'].get('tvg-name')} es la misma señal (mismo programa a la misma hora, fotograma desde Chile)."
        add_deleted.append({"tvgId": b, "name": e["attrs"].get("tvg-name"), "group": c["group"], "logoPath": c["logo"]})
bkdoc["updated"] = TODAY
(ROOT / "backups.json").write_bytes((json.dumps(bkdoc, ensure_ascii=False, indent=2) + "\n").replace("\n", "\r\n").encode("utf-8"))
(ROOT / "epg-overrides.json").write_text(json.dumps(epgdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
gone = {c["nuevo"] for c in CH} | {b for c in CH for b in c.get("backups", [])}
for k in gone: l2map["channels"].pop(k, None)
l2map["count"] = len(l2map["channels"])
(ROOT / "epg-l2-map.json").write_text(json.dumps(l2map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
out, skip = [], False
for l in nuevas_text.split("\n"):
    if skip:
        skip = False
        if l and not l.startswith("#"): continue
    if l.startswith("#EXTINF") and dict(A.findall(l.split(",", 1)[0])).get("tvg-id") in gone: skip = True; continue
    out.append(l)
(ROOT / "data/lista2-nuevas.m3u").write_text("\n".join(out), encoding="utf-8")
json.dump({"add": [{k: c[k] for k in ("id", "name", "after", "slot", "group", "logo", "source_name", "info")} for c in CH],
           "addDeleted": add_deleted, "why": {c["name"]: c["why"] for c in CH}, "urls": {c["name"]: c["url"] for c in CH}},
          open("/tmp/clon/apply3/layout-plan.json", "w"), ensure_ascii=False, indent=1)
print("listo", [(c["name"], c["id"]) for c in CH])
