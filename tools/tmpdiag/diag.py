import gzip, io, json, re, sys, unicodedata, datetime as dt
sys.path.insert(0, '.')
import update_m3u as U
from epg_sources.common import decode_web_text
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
UA = U.BROWSER_USER_AGENT
now = dt.datetime.now(dt.timezone.utc)
def get(url, headers=None):
    try:
        return U.fetch_bytes(url, headers or {"User-Agent": UA}, timeout=60, limit=300_000_000)
    except Exception as e:
        return f"EXC {type(e).__name__}: {e}", b"", url
def shape(o, d=0):
    if isinstance(o, dict): return {k: shape(v, d+1) if d < 2 else type(v).__name__ for k, v in o.items()}
    if isinstance(o, list): return [shape(o[0], d+1)] if o else []
    return type(o).__name__
print("=== WHALE")
tok = "4ef13b5f3d2744e3b0a569feb8dde298"
base = "https://rlaxx.zeasn.tv/livetv/api"
h = {"User-Agent": UA, "Accept": "application/json,*/*", "Origin": "https://watch.whaletvplus.com", "Referer": "https://watch.whaletvplus.com/"}
st, b, _ = get(f"{base}/v1/auth/access?" + urlencode({'uuid': '1', 'apiToken': tok, 'langCode': 'en'}), h)
auth = json.loads(b)
print("auth shape", shape(auth))
data = auth.get("data") or {}
cands = {k: v for k, v in data.items() if isinstance(v, str) and 'oken' in k}
print("token keys", {k: len(v) for k, v in cands.items()})
s_ms = int((now - dt.timedelta(hours=6)).timestamp() * 1000); e_ms = int((now + dt.timedelta(days=8)).timestamp() * 1000)
q = urlencode({"channelIds": U.AUTENTIC_HISTORY_CHANNEL_ID, "startTime": s_ms, "endTime": e_ms})
for path in ("/device/browser/v1/epg", "/device/browser/v2/epg", "/device/v2/browser/epg", "/device/v1/browser/epg"):
    for key, val in list(cands.items()) + [("none", "")]:
        for hdr in ("token", "Authorization"):
            hh = dict(h)
            if val: hh[hdr] = val if hdr == "token" else f"Bearer {val}"
            st, b, _ = get(f"{base}{path}?{q}", hh)
            n = None
            try:
                j = json.loads(b); n = sum(len(g.get("ptList", [])) for g in j.get("data", []) if isinstance(g, dict)) if isinstance(j.get("data"), list) else shape(j)
                if isinstance(n, int) and n:
                    last = max(int(p["prgEtm"]) for g in j["data"] for p in g.get("ptList", []))
                    n = f"{n} progs, hasta +{(last/1000 - now.timestamp())/3600:.1f} h"
            except Exception as ex: n = repr(b[:150])
            print(path, key, hdr, st, n)
            if not val: break
print("=== RED BULL")
def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()
def parse(data, wanted):
    out = {w: [] for w in wanted}
    for ev, el in ET.iterparse(io.BytesIO(data)):
        if el.tag == 'programme' and el.get('channel') in out:
            s = dt.datetime.strptime(el.get('start'), '%Y%m%d%H%M%S %z'); e = dt.datetime.strptime(el.get('stop'), '%Y%m%d%H%M%S %z')
            out[el.get('channel')].append((s, e, el.findtext('title') or ''))
        if el.tag in ('programme', 'channel'): el.clear()
    return out
pub = parse(open('epg.xml', 'rb').read(), ["RedBullChileEspanol.cl", "RedBullWorldEnglish.int", "AutenticHistory.de"])
feeds = {
 "roku": ("https://i.mjh.nz/Roku/all.xml.gz", ["c5e8a74546771de365652cd053f73351"]),
 "pluto": ("https://i.mjh.nz/PlutoTV/all.xml.gz", ["5e7cb84a172a0f0007da69e4", "67813f3162bf016db944c9ab", "67813f893886aa863497733d"]),
 "epgshare": ("https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz", ["en:.Red.Bull.TV.Live.ae", "Red.Bull.TV.cz", "Redbull.Dummy.us", "Red.Bull.TV.in", "FR:.Red.Bull.TV.be", "EN:.Red.Bull.TV.sa"]),
}
for name, (url, ids) in feeds.items():
    st, b, _ = get(url)
    if st != 200: print(name, st); continue
    cand = parse(gzip.decompress(b), ids)
    for cid, progs in cand.items():
        fut = (max(e for _, e, _ in progs) - now).total_seconds() / 3600 if progs else 0
        for pid, pp in pub.items():
            win = [p for p in pp if now - dt.timedelta(hours=2) <= p[0] <= now + dt.timedelta(hours=24)]
            starts = sum(1 for p in win if any(abs((c[0] - p[0]).total_seconds()) <= 300 for c in progs))
            titles = sum(1 for p in win if any(abs((c[0] - p[0]).total_seconds()) <= 300 and norm(c[2]) == norm(p[2]) for c in progs))
            print(f"{name} {cid} fut={fut:.1f}h vs {pid}: inicios {starts}/{len(win)} titulos {titles}/{len(win)}")
        print("   muestra", [(c[0].strftime('%d %H:%M'), c[2][:40]) for c in sorted(progs) if c[0] > now][:6])
for pid, pp in pub.items():
    print("PUB", pid, [(p[0].astimezone(dt.timezone.utc).strftime('%d %H:%M'), p[2][:40]) for p in sorted(pp) if p[0] > now][:6])
