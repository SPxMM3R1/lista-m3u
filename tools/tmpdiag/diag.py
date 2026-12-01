import sys, re, json, datetime as dt, urllib.request, http.cookiejar
from urllib.parse import urlencode
sys.path.insert(0, '.')
import update_m3u as U
from epg_sources.common import decode_web_text
UA = U.BROWSER_USER_AGENT
now = dt.datetime.now(dt.timezone.utc)
st, b, _ = U.fetch_bytes("https://watch.whaletvplus.com/_next/static/chunks/484-ef6b971f7ab6580a.js", {"User-Agent": UA}, timeout=45, limit=12_000_000)
t = decode_web_text(b)
i = t.find("/api/device/v2/auth/access")
print("CTX484", t[i:i+3000].replace("\n", " "))
for m in re.finditer(r".{0,200}(Authorization|authorization|AUTHORIZATION).{0,300}", t): print("AUTHCTX", m.group(0)[:500])
tok = "4ef13b5f3d2744e3b0a569feb8dde298"
H = {"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Origin": "https://watch.whaletvplus.com", "Referer": "https://watch.whaletvplus.com/"}
s_ms = int((now - dt.timedelta(hours=6)).timestamp() * 1000); e_ms = int((now + dt.timedelta(days=8)).timestamp() * 1000)
for base in ("https://rlaxx.zeasn.tv/livetv", "https://rlaxx.zeasn.tv"):
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    def call(url, extra=None):
        req = urllib.request.Request(url, headers={**H, **(extra or {})})
        try:
            r = op.open(req, timeout=45); return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read()[:300], dict(e.headers)
        except Exception as e:
            return str(e), b"", {}
    st, body, hd = call(f"{base}/api/device/v2/auth/access?" + urlencode({"uuid": "1", "apiToken": tok, "langCode": "en"}))
    print(base, "auth", st, "set-cookie" in {k.lower() for k in hd}, [c.name for c in jar])
    token = None
    try: token = json.loads(body)["data"]["token"]
    except Exception: print("  body", body[:200])
    q = urlencode({"channelIds": U.AUTENTIC_HISTORY_CHANNEL_ID, "startTime": s_ms, "endTime": e_ms})
    for label, extra in (("sin token", {}), ("token", {"token": token or ""}), ("token+lang", {"token": token or "", "Accept-Language": "en-US"})):
        st, body, hd = call(f"{base}/api/device/v2/browser/epg?{q}", extra)
        info = body[:200]
        try:
            j = json.loads(body); n = sum(len(g.get("ptList", [])) for g in j.get("data", []))
            info = f"{n} programas errorCode={j.get('errorCode')}"
        except Exception: pass
        print(" ", label, st, info)
    st, body, hd = call(f"{base}/api/device/v2/browser/category/channels?langCode=en", {"token": token or ""})
    print("  channels", st, body[:200])
