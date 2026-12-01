import gzip, json, re, ssl, sys, urllib.request, datetime as dt
sys.path.insert(0, '.')
import update_m3u as U
from epg_sources.common import decode_web_text
UA = U.BROWSER_USER_AGENT
now = dt.datetime.now(dt.timezone.utc)
def get(url, headers=None, ctx=None):
    try:
        st, body, final = U.fetch_bytes(url, headers or {"User-Agent": UA}, timeout=45, limit=300_000_000, **({"context": ctx} if ctx else {}))
        return st, body, final
    except Exception as e:
        return f"EXC {type(e).__name__}: {e}", b"", url
print("=== WHALE")
st, body, final = get(U.AUTENTIC_HISTORY_PAGE)
print("page", st, final, len(body))
html = decode_web_text(body)
scripts = re.findall(r"<script[^>]+src=[\"']([^\"']+)[\"']", html, re.I)
print("scripts", scripts[:20])
from urllib.parse import urljoin, urlencode
tok=None
for s in scripts:
    u = urljoin(final or U.AUTENTIC_HISTORY_PAGE, s)
    st2, b2, _ = get(u)
    t = decode_web_text(b2)
    for m in re.finditer(r"apiToken.{0,200}", t, re.S):
        print("ctx", u, repr(m.group(0)[:220])); break
    for m in re.finditer(r"https?://[a-z0-9.\-]*(zeasn|whale)[a-z0-9.\-/]*", t):
        print("host", m.group(0))
    m = re.search(r"apiToken.{0,160}?[\"']([0-9a-f]{32})[\"']", t, re.I|re.S)
    if m and not tok: tok = m.group(1); print("TOKEN found in", u)
if tok:
    base="https://rlaxx.zeasn.tv/livetv/api"
    h={"User-Agent":UA,"Accept":"application/json,*/*","Origin":"https://watch.whaletvplus.com","Referer":U.AUTENTIC_HISTORY_PAGE}
    for lang in ("en","de"):
        st3,b3,_=get(f"{base}/v1/auth/access?"+urlencode({'uuid':'1','apiToken':tok,'langCode':lang}),h)
        print("auth",lang,st3,b3[:600])
print("=== FEEDS")
feeds = {
 "samsung":"https://i.mjh.nz/SamsungTVPlus/all.xml.gz",
 "roku":"https://i.mjh.nz/Roku/all.xml.gz",
 "plex":"https://i.mjh.nz/Plex/all.xml.gz",
 "pluto":"https://i.mjh.nz/PlutoTV/all.xml.gz",
 "lg":"https://i.mjh.nz/LGTV/all.xml.gz",
 "rakuten":"https://i.mjh.nz/Rakuten/all.xml.gz",
 "stirr":"https://i.mjh.nz/Stirr/all.xml.gz",
 "epgshare":"https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz",
}
import xml.etree.ElementTree as ET
pat = re.compile(r"autentic|red ?bull", re.I)
for name,url in feeds.items():
    st,b,_=get(url)
    print(name, st, len(b))
    if st!=200 or not b: continue
    try: data=gzip.decompress(b)
    except Exception: data=b
    ids={}
    stops={}
    for ev,el in ET.iterparse(__import__('io').BytesIO(data)):
        if el.tag=='channel':
            dn=" | ".join(x.text or '' for x in el.findall('display-name'))
            if pat.search(dn) or pat.search(el.get('id','')): ids[el.get('id')]=dn
            el.clear()
        elif el.tag=='programme':
            c=el.get('channel')
            if c in ids:
                try:
                    s=dt.datetime.strptime(el.get('stop'),'%Y%m%d%H%M%S %z')
                    stops.setdefault(c,[]).append(s)
                except Exception: pass
            el.clear()
    for c,dn in ids.items():
        ss=stops.get(c,[])
        h=(max(ss)-now).total_seconds()/3600 if ss else None
        print(f"  {name} {c!r} {dn!r} n={len(ss)} fut={h}")
print("=== TVN")
ctx=ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
d=now.astimezone(U.CHILE_TIMEZONE).date()
for off in (0,1):
    day=d+dt.timedelta(days=off)
    st,b,_=get(f"{U.TVN_PROGRAMMING_BASE_URL}/{day:%Y/%m/%d}/programacion.json",{"User-Agent":UA,"Referer":U.TVN_PROGRAMMING_PAGE},ctx)
    print("tvn",day,st,b[:200])
