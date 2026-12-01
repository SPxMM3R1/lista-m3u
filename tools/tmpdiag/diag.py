import re, sys
sys.path.insert(0, '.')
import update_m3u as U
from epg_sources.common import decode_web_text
from urllib.parse import urljoin
UA = U.BROWSER_USER_AGENT
st, body, final = U.fetch_bytes("https://watch.whaletvplus.com/", {"User-Agent": UA}, timeout=45, limit=8_000_000)
html = decode_web_text(body)
urls = re.findall(r"<script[^>]+src=[\"']([^\"']+)[\"']", html, re.I)
# también chunks referenciados dentro del html/manifest
urls += re.findall(r"/_next/static/chunks/[A-Za-z0-9_\-/\.]+\.js", html)
seen=set()
for s in urls:
    u = urljoin(final, s)
    if u in seen: continue
    seen.add(u)
    try:
        st2, b2, _ = U.fetch_bytes(u, {"User-Agent": UA}, timeout=45, limit=12_000_000)
    except Exception as e:
        continue
    t = decode_web_text(b2)
    for m in re.finditer(r"url:\s*[\"'`]([^\"'`]+)[\"'`]", t):
        print("URL", u.rsplit('/',1)[-1], m.group(1))
    for m in re.finditer(r".{0,300}interceptors\.request\.use.{0,700}", t, re.S):
        print("INTERCEPTOR", u.rsplit('/',1)[-1], m.group(0).replace("\n"," "))
    for m in re.finditer(r".{0,200}(epg|ptList|prgStm).{0,300}", t, re.S|re.I):
        print("EPGCTX", u.rsplit('/',1)[-1], m.group(0).replace("\n"," ")[:500]); 
    for m in re.finditer(r"baseURL.{0,200}", t, re.S):
        print("BASE", m.group(0)[:200])
