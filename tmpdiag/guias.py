import json, re, sys, gzip
from datetime import datetime, timedelta, timezone
sys.path.insert(0, '.')
import update_m3u as u
from epg_sources import claro, zapping
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
times = [datetime.strptime(t, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) for t in sys.argv[1:]]
PAT = re.compile(r".", re.I)
_OLD = re.compile(r"ESPN|DISC|\bID\b|H&H|HOME|ANIMAL|CINE ?CANAL|HBO|STAR|GOLDEN|UNIVERSAL|SONY|TCM|\bFX\b|AMC|PARAMOUNT|STUDIO|DHE|HISTORY|\bH2\b|A&E|AXN|NAT ?GEO|LIFE ?TIME|TNT|FOX|SYFY|USA|DE ?PELICULAS", re.I)
out = []
def at(items):
    res = []
    for T in times:
        cur = [t for s, e, t in items if s <= T < e]
        res.append((cur[0] if cur else "-")[:45])
    return " || ".join(res)
key = claro.claro_web_app_key()
now = datetime.now(timezone.utc)
for region in ("colombia", "argentina", "ecuador", "mexico", "guatemala", "dominicana", "uruguay", "paraguay", "costarica", "panama", "honduras", "elsalvador", "nicaragua"):
    q = urlencode({"device_id":"web","device_category":"web","device_model":"web","device_type":"web","device_so":"Chrome","format":"json","device_manufacturer":"generic","authpn":"webclient","authpt":key,"api_version":"v5.93","region":region,
        "date_from":(now-timedelta(hours=8)).strftime("%Y%m%d%H%M%S"),"date_to":(now+timedelta(days=1)).strftime("%Y%m%d%H%M%S"),"quantity":"2000"})
    try:
        st, body, _ = u.fetch_bytes(f"{claro.CLARO_EPG_URL}?{q}", {"User-Agent": u.BROWSER_USER_AGENT}, timeout=90, limit=60_000_000)
        chans = (json.loads(body).get("response") or {}).get("channels") or []
    except Exception as e:
        print("CLARO", region, "ERR", e); continue
    print("CLARO", region, len(chans))
    for c in chans:
        if PAT.search(str(c.get("name"))):
            items = [(datetime.fromtimestamp(int(x["unix_begin"]), timezone.utc), datetime.fromtimestamp(int(x["unix_end"]), timezone.utc), str(x.get("name"))) for x in c.get("events") or []]
            print(f"G claro:{region}:{c.get('group_id')} [{c.get('name')}] {at(items)}")
for feed in ("co1", "mx1", "ar1", "uy1", "cl", "pa1", "us2", "gt"):
    try:
        st, comp, _ = u.fetch_bytes(u.EPG_SOURCES[feed], {"User-Agent": u.BROWSER_USER_AGENT}, timeout=120, limit=80_000_000)
        root = ET.fromstring(gzip.decompress(comp))
    except Exception as e:
        print("EPGSHARE", feed, "ERR", e); continue
    names = {c.get("id"): (c.findtext("display-name") or "") for c in root.findall("channel")}
    hit = {i for i, n in names.items() if PAT.search(n) or PAT.search(i)}
    progs = {}
    for p in root.findall("programme"):
        if p.get("channel") in hit:
            progs.setdefault(p.get("channel"), []).append((datetime.strptime(p.get("start"), "%Y%m%d%H%M%S %z"), datetime.strptime(p.get("stop"), "%Y%m%d%H%M%S %z"), p.findtext("title") or ""))
    for i, l in sorted(progs.items()):
        fin = max(x[1] for x in l)
        print(f"G {feed}:{i} fin+{(fin-now).total_seconds()/3600:.0f}h {at(l)}")
try:
    sch = json.loads(zapping.fetch_zapping_nowplaying_bytes())["data"]["schedule"]
    for alias, ent in sorted(sch.items()):
        cards = []
        for k in ("past", "now", "next"):
            v = ent.get(k); v = v if isinstance(v, list) else [v] if isinstance(v, dict) else []
            cards += [(datetime.fromtimestamp(int(c["start_time"]), timezone.utc), datetime.fromtimestamp(int(c["end_time"]), timezone.utc), c.get("title") or "") for c in v]
        print(f"G zapping:{alias} {at(cards)}")
except Exception as e:
    print("ZAP ERR", e)
