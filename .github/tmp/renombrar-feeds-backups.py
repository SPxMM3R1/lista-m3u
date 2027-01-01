"""Actualiza display_name y número de los canales renombrados en backups.json."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RENAMES = {
    "PublicDirect.ef0023b214fe77f7918ee36f": "TNT",
    "PublicDirect.de3e91d7c885d797352686e1": "Warner Channel",
    "PublicDirect.3baff060c4b46b169d34e62e": "Universal Premiere",
    "PublicDirect.8da65ba545fa9fd2512f9901": "History",
}
layout = json.loads((ROOT / "data/channel-editor-layout.json").read_text(encoding="utf-8"))
rows = {r.get("tvgId"): r for r in layout["channels"] if r.get("tvgId")}
path = ROOT / "backups.json"
doc = json.loads(path.read_text(encoding="utf-8"))
for key, name in RENAMES.items():
    entry = doc["channels"][key]
    row = rows[key]
    entry["display_name"] = name
    if isinstance(row.get("number"), int):
        entry["number"] = row["number"]
    if "list" in entry:
        entry["list"] = "Lista 1"
    for copy in entry.get("backups", []) + entry.get("papelera", []):
        copy["display_name"] = name
    print(key, name, len(entry.get("backups", [])), entry.get("number"))
path.write_bytes((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").replace("\n", "\r\n").encode("utf-8"))
