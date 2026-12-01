import sys, datetime as dt
sys.path.insert(0, '.')
import update_m3u as U
import xml.etree.ElementTree as ET
now = dt.datetime.now(dt.timezone.utc)
ch = [c for c in U.main_playlist_channels() if c.tvg_id == "AutenticHistory.de"]
data, err = U.fetch_autentic_history_epg(ch, now)
print("RESULT error", err)
if data:
    root = ET.fromstring(data)
    progs = root.findall("programme")
    stops = [dt.datetime.strptime(p.get("stop"), "%Y%m%d%H%M%S %z") for p in progs]
    print("RESULT programas", len(progs), "hasta +%.1f h" % ((max(stops) - now).total_seconds() / 3600))
    for p in progs[:14]: print("RESULT", p.get("start"), p.get("stop"), p.findtext("title"))
