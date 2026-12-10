import json, re, sys, base64, gzip
from datetime import datetime, timedelta, timezone
sys.path.insert(0, '.')
import update_m3u as u
from epg_sources import claro, zapping
import update_m3u as u
now = datetime.now(timezone.utc)
print("AHORA", now.isoformat())
# 1) Zapping TVN3
try:
    body = zapping.fetch_zapping_page_bytes(f"{u.ZAPPING_EPG_BASE_URL}/tvn3/")
    page = zapping.decode_web_text(body)
    rows = zapping.zapping_schedule_rows(page)
    print("ZAP tvn3 pagina filas", len(rows))
    for r in rows[:3] + rows[-5:]: print("  ", r)
except Exception as e:
    print("ZAP tvn3 pagina ERROR", type(e).__name__, e)
try:
    np = json.loads(zapping.fetch_zapping_nowplaying_bytes())
    sch = np.get('data', {}).get('schedule', {})
    print("ZAP nowplaying claves", len(sch))
    e = sch.get('tvn3')
    print("ZAP nowplaying tvn3", json.dumps(e, ensure_ascii=False)[:1500])
except Exception as e:
    print("ZAP nowplaying ERROR", e)
# 2) Claro canales por region
key = claro.claro_web_app_key()
from urllib.parse import urlencode
for region in ("chile", "colombia", "argentina"):
    q = urlencode({"device_id":"web","device_category":"web","device_model":"web","device_type":"web","device_so":"Chrome","format":"json","device_manufacturer":"generic","authpn":"webclient","authpt":key,"api_version":"v5.93","region":region,
        "date_from":(now-timedelta(hours=1)).strftime("%Y%m%d%H%M%S"),"date_to":(now+timedelta(days=2)).strftime("%Y%m%d%H%M%S"),"quantity":"2000"})
    st, body, _ = u.fetch_bytes(f"{claro.CLARO_EPG_URL}?{q}", {"User-Agent": u.BROWSER_USER_AGENT, "Accept": "application/json"}, timeout=90, limit=40_000_000)
    chans = (json.loads(body).get("response") or {}).get("channels") or []
    print("CLARO", region, "HTTP", st, "canales", len(chans))
    for c in chans:
        name = str(c.get("name"))
        if re.search(r"animal|discovery|home|h&h|espn|cinecanal|tvn", name, re.I) or str(c.get("group_id")) in ("793440","788650","773940","927634","1313001"):
            ev = c.get("events") or []
            last = max((int(x["unix_end"]) for x in ev), default=0)
            cur = [x.get("name") for x in ev if int(x["unix_begin"]) <= now.timestamp() < int(x["unix_end"])]
            nxt = [(datetime.fromtimestamp(int(x["unix_begin"]),timezone.utc).strftime("%H:%M"), x.get("name")) for x in ev if int(x["unix_begin"]) > now.timestamp()][:4]
            print(f"  {c.get('group_id')} | {name} | n={len(ev)} hasta={datetime.fromtimestamp(last,timezone.utc):%m-%d %H:%M}Z | ahora={cur} | luego={nxt}")
