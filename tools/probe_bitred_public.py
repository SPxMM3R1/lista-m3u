"""Verifica o amplía la búsqueda de señales públicas de Bitred.

Solo hace HEAD a ``https://<host>/<slug>/index.m3u8``, sin credenciales ni
autenticación. La lista documentada (8 slugs conocidos y 422 candidatos ya
probados) está en ``contracts/bitred-senales-publicas-20261228.json``.
Sin ``--execute`` no sale ninguna petición a la red.

Ejemplos::

    python tools/probe_bitred_public.py --mode all
    python tools/probe_bitred_public.py --mode known --execute --out outputs/bitred-known.json
    python tools/probe_bitred_public.py --mode all --execute --out outputs/bitred-publico.json
    python tools/probe_bitred_public.py --mode custom --slug iptv.bitred.cl:canal13 \\
        --slug stream1.bitred.cl:caracol --execute --out outputs/bitred-nuevos.json

El script espacia las peticiones (por defecto 200 ms entre inicios, 3 workers),
reintenta una vez ante 429/503 y no prueba contraseñas ni rutas de API.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "bitred-senales-publicas-20261228.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) bitred-public-probe/1.0"
MAX_WORKERS = 4
MAX_REQUESTS = 450


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


OPENER = build_opener(_NoRedirect)
_throttle_lock = threading.Lock()
_next_start = 0.0


def _throttle(delay_s: float) -> None:
    global _next_start
    with _throttle_lock:
        now = time.monotonic()
        wait = max(0.0, _next_start - now)
        _next_start = max(now, _next_start) + delay_s
    if wait:
        time.sleep(wait)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug_from_url(value: str) -> tuple[str, str]:
    """Acepta ``host:slug``, ``host/slug`` o una URL .../<slug>/index.m3u8."""
    value = value.strip()
    if value.startswith(("http://", "https://")):
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        seg = [s for s in parts.path.split("/") if s]
        if not host or not seg:
            raise ValueError(f"URL sin host/slug: {value!r}")
        return host, seg[0]
    for sep in (":", "/"):
        if sep in value:
            host, slug = value.split(sep, 1)
            host, slug = host.strip().lower(), slug.strip("/ ")
            if host and slug:
                return host, slug
    raise ValueError(f"Formato esperado host:slug o URL: {value!r}")


def _load_contract(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _jobs_from_contract(contract: dict, mode: str) -> list[dict]:
    jobs: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(job: dict) -> None:
        key = (job["host"], job["slug"])
        if key in seen:
            return
        seen.add(key)
        jobs.append(job)

    if mode in ("all", "known"):
        for k in contract.get("knownSignals", []):
            add({
                "host": k["host"], "slug": k["slug"], "name": k.get("shortName") or k["name"],
                "channel": k["name"], "expectedStatus": k.get("status"), "kind": "known",
            })
    if mode in ("all", "documented"):
        for r in contract.get("enumeration", {}).get("results", []):
            add({
                "host": r["host"], "slug": r["slug"], "channel": r.get("channel"),
                "expectedStatus": r.get("status", 404), "kind": "enumerated",
            })
        for r in contract.get("enumeration", {}).get("finalTargeted", []):
            add({
                "host": r["host"], "slug": r["slug"], "name": r.get("name"),
                "channel": r.get("name"), "expectedStatus": r.get("status", 404), "kind": "extra",
            })
    return jobs


def _jobs_from_custom(args) -> list[dict]:
    jobs: list[dict] = []
    raw: list = []
    if args.candidates:
        data = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("candidates", data.get("jobs", []))
        raw.extend(data if isinstance(data, list) else [])
    raw.extend(args.slug or [])
    seen: set[tuple[str, str]] = set()
    for item in raw:
        if isinstance(item, str):
            host, slug = _slug_from_url(item)
            job = {"host": host, "slug": slug, "expectedStatus": None, "kind": "custom"}
        elif isinstance(item, dict):
            if item.get("url"):
                host, slug = _slug_from_url(item["url"])
            else:
                host, slug = str(item["host"]).lower(), str(item["slug"]).strip("/ ")
            job = {
                "host": host, "slug": slug, "name": item.get("name") or item.get("channel"),
                "channel": item.get("channel") or item.get("name"),
                "expectedStatus": item.get("expectedStatus", item.get("status")),
                "kind": "custom",
            }
        else:
            raise ValueError(f"Candidato no reconocido: {item!r}")
        key = (job["host"], job["slug"])
        if key not in seen:
            seen.add(key)
            jobs.append(job)
    return jobs


def _probe(job: dict, timeout: float, delay_s: float) -> dict:
    url = f"https://{job['host']}/{job['slug']}/index.m3u8"
    started = time.monotonic()
    last: dict = {}
    for attempt in (1, 2):
        _throttle(delay_s)
        req = Request(url, method="HEAD", headers={"User-Agent": UA, "Accept": "*/*"})
        try:
            with OPENER.open(req, timeout=timeout) as resp:
                headers = resp.headers
                return {
                    **job, "url": url, "status": resp.status, "ms": round((time.monotonic() - started) * 1000),
                    "contentType": headers.get("content-type"), "contentLength": headers.get("content-length"),
                    "location": headers.get("location"), "attempt": attempt, "error": None, "checkedAt": _utcnow(),
                }
        except HTTPError as exc:
            headers = exc.headers
            last = {
                **job, "url": url, "status": exc.code, "ms": round((time.monotonic() - started) * 1000),
                "contentType": headers.get("content-type") if headers else None,
                "contentLength": headers.get("content-length") if headers else None,
                "location": headers.get("location") if headers else None,
                "attempt": attempt, "error": None, "checkedAt": _utcnow(),
            }
            if exc.code in (429, 503, 502, 504) and attempt == 1:
                time.sleep(5)
                continue
            return last
        except (URLError, TimeoutError, OSError) as exc:
            last = {
                **job, "url": url, "status": None, "ms": round((time.monotonic() - started) * 1000),
                "contentType": None, "contentLength": None, "location": None,
                "attempt": attempt, "error": str(exc), "checkedAt": _utcnow(),
            }
            if attempt == 1:
                time.sleep(2)
                continue
            return last
    return last


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("all", "known", "documented", "custom"), default="all")
    parser.add_argument("--contract", default=str(CONTRACT), help="JSON de la búsqueda documentada")
    parser.add_argument("--slug", action="append", help="Candidato host:slug o URL (repetible; implica --mode custom)")
    parser.add_argument("--candidates", help="JSON con lista de candidatos (strings host:slug o {host,slug})")
    parser.add_argument("--execute", action="store_true", help="Enviar los HEAD; sin esto es solo simulación")
    parser.add_argument("--out", help="JSON de salida (obligatorio con --execute)")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--delay-ms", type=int, default=200)
    parser.add_argument("--timeout", type=float, default=12.0)
    args = parser.parse_args()

    if not 1 <= args.workers <= MAX_WORKERS:
        parser.error(f"--workers debe estar entre 1 y {MAX_WORKERS}")
    if args.delay_ms < 100:
        parser.error("--delay-ms debe ser >= 100 (cortesía con el servidor)")
    if args.slug or args.candidates:
        args.mode = "custom"
    if args.mode == "custom":
        if not args.slug and not args.candidates:
            parser.error("--mode custom exige --slug o --candidates")
        jobs = _jobs_from_custom(args)
    else:
        contract_path = Path(args.contract)
        if not contract_path.is_file():
            parser.error(f"No existe el contrato: {contract_path}")
        jobs = _jobs_from_contract(_load_contract(contract_path), args.mode)
    if not jobs:
        parser.error("No hay candidatos que probar")

    hosts: dict[str, int] = {}
    for job in jobs:
        hosts[job["host"]] = hosts.get(job["host"], 0) + 1
    print(f"Modo {args.mode}: {len(jobs)} slugs ({', '.join(f'{h}={n}' for h, n in sorted(hosts.items()))})")
    if not args.execute:
        for job in jobs[:8]:
            print(f"  https://{job['host']}/{job['slug']}/index.m3u8")
        print("Simulación: sin --execute no se envió ninguna petición.")
        return 0
    if len(jobs) > MAX_REQUESTS:
        parser.error(f"Se piden {len(jobs)} slugs y el máximo es {MAX_REQUESTS}; divide la tanda")
    if not args.out:
        parser.error("--execute exige --out")

    started = _utcnow()
    delay_s = args.delay_ms / 1000.0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda j: _probe(j, args.timeout, delay_s), jobs))
    finished = _utcnow()

    by_status: dict[str, int] = {}
    mismatches = []
    for r in results:
        key = str(r["status"]) if r["status"] is not None else "error"
        by_status[key] = by_status.get(key, 0) + 1
        if r.get("expectedStatus") is not None and r["status"] != r["expectedStatus"]:
            mismatches.append({"host": r["host"], "slug": r["slug"], "expected": r["expectedStatus"], "got": r["status"]})
    payload = {
        "schemaVersion": 1,
        "at": finished,
        "startedAt": started,
        "mode": args.mode,
        "contract": str(Path(args.contract)) if args.mode != "custom" else None,
        "workers": args.workers,
        "delayMs": args.delay_ms,
        "tested": len(results),
        "byStatus": by_status,
        "mismatches": mismatches,
        "results": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Probados {len(results)}: {by_status}. Discrepancias: {len(mismatches)}. Guardado en {out}")
    for m in mismatches[:20]:
        print("  DISCREPANCIA", m)
    return 2 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
