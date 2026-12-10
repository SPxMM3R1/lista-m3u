import json, re, sys, gzip
from datetime import datetime, timedelta, timezone
sys.path.insert(0, '.')
import update_m3u as u
from epg_sources import claro, zapping
from urllib.parse import urlencode
now = datetime.now(timezone.utc)
print("AHORA", now.isoformat())
PAT = re.compile(r"animal planet|home ?(&|and) ?health|h&h|tvn ?3|tvn3", re.I)
def show(tag, items):
    # items: (start, stop, title) aware
    for s, e, t in sorted(items):
        if now - timedelta(hours=3) <= s <= now + timedelta(hours=5):
            print(f"    {s:%m-%d %H:%M}Z-{e:%H:%M}Z {t}")
try:
    sch = json.loads(zapping.fetch_zapping_nowplaying_bytes())["data"]["schedule"]
    for alias, ent in sch.items():
        blob = json.dumps(ent, ensure_ascii=False)
        if PAT.search(alias) or re.search(r"animal|discovery|home", alias, re.I):
            print("ZAP", alias)
            cards = []
            for k in ("past","now","next"):
                v = ent.get(k); v = v if isinstance(v, list) else [v] if isinstance(v, dict) else []
                for c in v:
                    cards.append((datetime.fromtimestamp(int(c["start_time"]),timezone.utc), datetime.fromtimestamp(int(c["end_time"]),timezone.utc), c.get("title")))
            show("zap", cards)
    print("ZAP aliases:", " ".join(sorted(sch)))
except Exception as e:
    print("ZAP err", e)
key = claro.claro_web_app_key()
for region in ("chile", "colombia", "argentina", "mexico", "peru", "ecuador"):
    for back in (6, 0):
        q = urlencode({"device_id":"web","device_category":"web","device_model":"web","device_type":"web","device_so":"Chrome","format":"json","device_manufacturer":"generic","authpn":"webclient","authpt":key,"api_version":"v5.93","region":region,
            "date_from":(now-timedelta(hours=back)).strftime("%Y%m%d%H%M%S"),"date_to":(now+timedelta(days=2)).strftime("%Y%m%d%H%M%S"),"quantity":"2000"})
        try:
            st, body, _ = u.fetch_bytes(f"{claro.CLARO_EPG_URL}?{q}", {"User-Agent": u.BROWSER_USER_AGENT, "Accept": "application/json"}, timeout=90, limit=40_000_000)
            js = json.loads(body)
        except Exception as e:
            print("CLARO", region, back, "ERR", e); continue
        chans = (js.get("response") or {}).get("channels") or []
        print("CLARO", region, "back", back, "HTTP", st, "canales", len(chans), "" if chans else body[:300])
        if back != 6: continue
        for c in chans:
            if PAT.search(str(c.get("name"))):
                print("  ", c.get("group_id"), c.get("name"))
                show("c", [(datetime.fromtimestamp(int(x["unix_begin"]),timezone.utc), datetime.fromtimestamp(int(x["unix_end"]),timezone.utc), x.get("name")) for x in c.get("events") or []])
import xml.etree.ElementTree as ET
for feed in ("cl","co1","mx1","ar1","uy1","pa1"):
    try:
        st, comp, _ = u.fetch_bytes(u.EPG_SOURCES[feed], {"User-Agent": u.BROWSER_USER_AGENT}, timeout=90, limit=60_000_000)
        root = ET.fromstring(gzip.decompress(comp))
    except Exception as e:
        print("EPGSHARE", feed, "ERR", e); continue
    names = {c.get("id"): " / ".join(d.text or "" for d in c.findall("display-name")) for c in root.findall("channel")}
    hit = {i for i, n in names.items() if PAT.search(n) or PAT.search(i)}
    print("EPGSHARE", feed, "canales", len(names), "coinciden", sorted(hit))
    progs = {}
    for p in root.findall("programme"):
        if p.get("channel") in hit:
            progs.setdefault(p.get("channel"), []).append((datetime.strptime(p.get("start"), "%Y%m%d%H%M%S %z"), datetime.strptime(p.get("stop"), "%Y%m%d%H%M%S %z"), p.findtext("title")))
    for i, l in progs.items():
        print("  ", i, "fin", max(x[1] for x in l).astimezone(timezone.utc).strftime("%m-%d %H:%M"))
        show("e", [(a.astimezone(timezone.utc), b.astimezone(timezone.utc), t) for a, b, t in l])
