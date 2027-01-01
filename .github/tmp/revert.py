"""Revierte la prioridad temporal AC3 y deja los datos como antes del override.

Uso:
    python outputs/ac3-priority-temp-20261231/revert.py
    python targeted_update.py --mode stream --channel-ids ...  (lo hace el script)
    # luego: commit/push, subir channel-catalog.m3u al release datos y reactivar
    #        gh workflow enable backup-quality.yml
"""
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from scripts import measure_backup_quality as m


def _git_show(rev: str, path: str) -> str:
    return subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT, text=True)


def load_baseline() -> dict:
    local = OUT / "baseline.json"
    if local.is_file():
        return json.loads(local.read_text(encoding="utf-8"))
    contract = json.loads(
        (ROOT / "contracts" / "ac3-priority-temporal-20261231.json").read_text(encoding="utf-8")
    )
    rev = contract["base_commit"]
    base_backups = json.loads(_git_show(rev, "backups.json"))["channels"]
    base_streams = json.loads(_git_show(rev, "stream-overrides.json")).get("channels", {})
    promos = {p["tvg_id"]: p for p in contract["cambios"]["promociones"]}
    keys = set(promos) | {r["tvg_id"] for r in contract["cambios"]["reordenados"]}
    canales = {}
    for key in keys:
        entry = base_backups[key]
        canales[key] = {
            "canal": entry.get("display_name"),
            "principal_url_original": (promos.get(key) or {}).get("url_anterior"),
            "override_original": base_streams.get(key),
            "entrada_original": entry,
        }
    return {"canales": canales, "promociones": list(promos.values())}


def main() -> int:
    baseline = load_baseline()
    backups = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))
    streams = json.loads((ROOT / "stream-overrides.json").read_text(encoding="utf-8"))
    channels = backups["channels"]
    stream_channels = streams.setdefault("channels", {})
    canales = baseline["canales"]
    promos = [p["tvg_id"] for p in baseline.get("promociones", [])]

    # 1) Restaurar cada canal: copias originales + cualquier copia nueva que haya
    #    aparecido durante la ventana temporal (se conserva al final).
    for key, v in canales.items():
        old = v["entrada_original"]
        current = channels[key]
        old_ids = {b.get("tvg_id") for b in old.get("backups", [])}
        extra = [b for b in current.get("backups", []) if b.get("tvg_id") not in old_ids]
        current["backups"] = copy.deepcopy(old.get("backups", [])) + copy.deepcopy(extra)
        for field in (
            "principal_quality",
            "source_name",
            "principal_manual",
            "principal_promoted_from",
            "principal_tv",
        ):
            if field in old:
                current[field] = copy.deepcopy(old[field])
            else:
                current.pop(field, None)

    # 2) Preparar stream-overrides: para los promovidos, dejar temporalmente la URL
    #    antigua para que targeted_update devuelva las listas a esa URL.
    old_overrides = {}
    for key, v in canales.items():
        old_overrides[key] = copy.deepcopy(v.get("override_original"))
    temp_overrides = {}
    for key in promos:
        url = canales[key]["principal_url_original"]
        temp_overrides[key] = stream_channels.get(key)
        stream_channels[key] = {
            "url": url,
            "reason": "reversion prioridad AC3 temporal 2026-12-31",
        }

    m.write(backups)
    m.write_streams(streams)

    # 3) Devolver las URLs de las listas a la principal antigua.
    if promos:
        env = dict(__import__("os").environ)
        env["CI"] = "true"
        subprocess.run(
            [sys.executable, str(ROOT / "targeted_update.py"), "--mode", "stream",
             "--channel-ids", *promos],
            cwd=ROOT,
            env=env,
            check=True,
        )

    # 4) Dejar stream-overrides exactamente como estaba en la base (sin los overrides
    #    temporales que no existían) y volver a escribir.
    for key, old_override in old_overrides.items():
        if key not in promos:
            continue  # solo los promovidos tocaron overrides
        if old_override is None:
            stream_channels.pop(key, None)
        else:
            stream_channels[key] = old_override
    m.write_streams(streams)
    print("Reversion lista en working tree.")
    print("Siguiente: revisar diff, correr pruebas, commit/push a main con [skip ci],")
    print("subir channel-catalog.m3u al release datos y ejecutar:")
    print("  gh workflow enable backup-quality.yml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
