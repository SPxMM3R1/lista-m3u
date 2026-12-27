#!/usr/bin/env python3
"""Entidades de clones en la papelera (2026-12-27).

Los canales que son clones entre sí (mismo canal en varias señales, copias de
respaldo o filas repetidas del catálogo viejo) se tratan como UNA entidad:

- ``build_entities(root)`` une por evidencia de clon: ``backups.json``
  (dueño ↔ copias), contratos ``contracts/*clon*.json`` (clones verificados),
  ``tvg-id``, URL y nombre visible normalizado (sin tildes, calidades, prefijos
  de proveedor ni marcas de copia). Nunca mezcla dos canales activos distintos
  (dos feeds activos quedan en entidades separadas).
- ``list`` muestra las entidades con papelera agrupadas (clones juntos).
- ``restore <canal>`` devuelve la entidad completa con todos sus clones:
  copias de ``backups.json`` → ``backups``; entradas de
  ``data/lista2-nuevas-papelera.m3u`` → ``data/lista2-nuevas.m3u``; filas
  ``deleted`` del layout → ``active``; canales TvVoo de
  ``data/lista2-tvvoo-papelera.json`` → fuera de la papelera. Las copias de
  respaldo del layout siguen ocultas (``deleted``) como corresponde.

Sin ``--apply`` solo muestra el plan (dry-run).

Uso:
    python scripts/papelera_entidades.py list [consulta] [--json] [--all]
    python scripts/papelera_entidades.py restore "Telenovelas" [--apply]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import revisar_papelera as rp  # noqa: E402

# Prefijos de proveedor/origen en nombres crudos («@DIG - ESPN HD», «SRT lifetime»).
_PROVIDER_PREFIX = re.compile(
    r"^\s*(?:@?dig\s*[-–:]\s*|srt\s+|alcatel\s+|mpts\s*\d+\s+)", re.IGNORECASE
)
_COPY_WORDS = re.compile(
    r"\b(?:transcodificado|transcodificar|enviado|envio|enviar|clone|clon)\b", re.IGNORECASE
)
_PARA_TRANSCODIFICAR = re.compile(r"\bpara\s+transcodificar\b", re.IGNORECASE)


def _clean_name(raw: str) -> str:
    text = _PROVIDER_PREFIX.sub("", str(raw or "").strip())
    text = _PARA_TRANSCODIFICAR.sub(" ", text)
    text = _COPY_WORDS.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _name_key(raw: str) -> str:
    return rp.normalize_name(_clean_name(raw))


def _name_keys(*names: str) -> set[str]:
    return {key for name in names if (key := _name_key(name))}


class _DSU:
    """Unión-búsqueda que impide juntar dos canales activos distintos."""

    def __init__(self) -> None:
        self.parent: dict[tuple, tuple] = {}
        self.active: dict[tuple, set[str]] = {}

    def find(self, node: tuple) -> tuple:
        self.parent.setdefault(node, node)
        root = node
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[node] != root:
            self.parent[node], node = root, self.parent[node]
        return root

    def set_active(self, node: tuple, key: str) -> None:
        self.parent.setdefault(node, node)
        root = self.find(node)
        self.active.setdefault(root, set()).add(key)

    def union(self, a: tuple, b: tuple) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        keys_a = self.active.get(ra, set())
        keys_b = self.active.get(rb, set())
        if keys_a and keys_b and keys_a != keys_b:
            return False
        self.parent[rb] = ra
        self.active[ra] = keys_a | keys_b
        self.active.pop(rb, None)
        return True


def _blocks_from_text(text: str) -> list[dict]:
    """Bloques #EXTINF + URL de una M3U chica, conservando todas sus líneas."""
    lines = text.splitlines()
    out: list[dict] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.startswith("#EXTINF"):
            index += 1
            continue
        raw = [line]
        index += 1
        while index < len(lines) and lines[index].startswith("#") and not lines[index].startswith("#EXTINF"):
            raw.append(lines[index])
            index += 1
        url = ""
        if index < len(lines) and not lines[index].startswith("#"):
            url = lines[index].strip()
            raw.append(lines[index])
            index += 1
        tvg = re.search(r'tvg-id="([^"]*)"', line)
        name = line.rsplit(",", 1)[-1].strip()
        out.append({"tvg_id": tvg.group(1) if tvg else "", "name": name, "url": url, "lines": raw})
    return out


def _m3u_blocks(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return _blocks_from_text(path.read_text(encoding="utf-8-sig"))


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def _stable_id(row: dict) -> str:
    value = row.get("catalogKey") if row.get("kind") == "provider" else row.get("tvgId")
    return value if isinstance(value, str) else ""


def _row_key(row: dict) -> str:
    if row.get("kind") == "provider":
        return f"provider:{row.get('provider')}:{row.get('catalogKey', '')}"
    return f"m3u:{row.get('tvgId', '')}"


def build_entities(root: Path = ROOT, catalog_path: Path | None = None) -> dict[str, dict]:
    """Agrupa la papelera en entidades de clones y devuelve ``{id: entidad}``."""
    root = Path(root)
    catalog_path = catalog_path or root / "channel-catalog.m3u"
    layout = _read_json(root / "data" / "channel-editor-layout.json", {})
    layout_channels = layout.get("channels", []) if isinstance(layout, dict) else []
    backups_doc = _read_json(root / "backups.json", {})
    backups = backups_doc.get("channels", {}) if isinstance(backups_doc, dict) else {}
    if not isinstance(backups, dict):
        backups = {}

    all_owner_ids = {str(key) for key in backups}
    backup_copy_ids: set[str] = set()
    for entry in backups.values():
        if not isinstance(entry, dict):
            continue
        for copy in (entry.get("backups") or []) + (entry.get("papelera") or []):
            if isinstance(copy, dict) and copy.get("tvg_id"):
                backup_copy_ids.add(str(copy["tvg_id"]))

    # Listas activas: m3u.m3u, 2.m3u y el bloque de nuevas (37 canales sin fila activa).
    list_items: list[tuple[str, dict]] = []
    for filename, label in (("m3u.m3u", "1.m3u"), ("2.m3u", "2.m3u"), ("data/lista2-nuevas.m3u", "2.m3u")):
        path = root / filename
        if not path.is_file():
            continue
        for item in rp.parse_m3u(path.read_text(encoding="utf-8-sig")):
            list_items.append((label, item))

    dsu = _DSU()
    active_entries: list[dict] = []
    active_identities: set[tuple] = set()

    # 1) Canales activos del layout (claves activas antes de cualquier unión).
    for row in sorted(
        (r for r in layout_channels if isinstance(r, dict) and r.get("state") == "active"),
        key=lambda r: (int(r.get("order") or 0), _row_key(r).casefold()),
    ):
        if row.get("kind") == "provider":
            node = ("provider", row.get("provider"), row.get("catalogKey"))
            active_key = f"provider:{row.get('provider')}:{row.get('catalogKey')}"
            dsu.set_active(node, active_key)
            active_identities.add(node)
            active_entries.append({
                "node": node, "list": row.get("sourceList") or "1.m3u",
                "tvg_id": str(row.get("catalogKey") or ""), "name": row.get("displayName") or row.get("name") or "",
                "group": row.get("group") or "", "kind": "provider",
            })
            continue
        tvg_id = str(row.get("tvgId") or "")
        if not tvg_id:
            continue
        node = ("id", tvg_id)
        key = _name_key(row.get("displayName") or row.get("name") or "") or f"tvg:{tvg_id}"
        dsu.set_active(node, key)
        dsu.set_active(("name", key), key)
        active_identities.add(node)
        active_entries.append({
            "node": node, "list": row.get("sourceList") or "1.m3u", "tvg_id": tvg_id,
            "name": row.get("displayName") or row.get("name") or "", "group": row.get("group") or "",
            "kind": "m3u",
        })

    # 2) Canales activos de las listas que no tienen fila activa en el layout (bloque Nuevo.*).
    for label, item in list_items:
        tvg_id = str(item.get("tvg_id") or "")
        if not tvg_id:
            continue
        node = ("id", tvg_id)
        if node not in active_identities:
            key = _name_key(item.get("name") or "") or f"tvg:{tvg_id}"
            dsu.set_active(node, key)
            dsu.set_active(("name", key), key)
            dsu.union(node, ("name", key))
            active_identities.add(node)
            active_entries.append({
                "node": node, "list": label, "tvg_id": tvg_id,
                "name": item.get("name") or "", "group": item.get("group") or "", "kind": "m3u",
            })
        if item.get("url"):
            dsu.union(node, ("url", item["url"].strip()))

    edges: list[tuple] = []

    def union(a: tuple | None, b: tuple | None, reason: str = "") -> bool:
        if a is None or b is None:
            return False
        if dsu.find(a) == dsu.find(b):
            return True
        if dsu.union(a, b):
            edges.append((a, b, reason))
            return True
        return False

    def add_name(node: tuple | None, raw: str, reason: str = "") -> None:
        if node is None:
            return
        for key in _name_keys(raw):
            union(node, ("name", key), reason)

    # 3) Filas del layout: nombres visibles y filas borradas de canal (papelera).
    trash_layout_raw: list[dict] = []
    for row in layout_channels:
        if not isinstance(row, dict) or row.get("kind") != "m3u":
            continue
        tvg_id = str(row.get("tvgId") or "")
        if not tvg_id:
            continue
        node = ("id", tvg_id)
        if row.get("state") == "active":
            add_name(node, row.get("displayName") or row.get("name") or "", "layout-active")
            continue
        if row.get("state") != "deleted":
            continue
        # Las copias de respaldo no son canales en la papelera: van en backups.json.
        if tvg_id in backup_copy_ids:
            continue
        # Filas viejas del bloque Nuevo.*: se manejan desde data/lista2-nuevas*.m3u.
        if tvg_id.startswith("Nuevo."):
            continue
        add_name(node, row.get("displayName") or row.get("name") or "", "layout-trash")
        trash_layout_raw.append({
            "node": node, "tvg_id": tvg_id,
            "name": row.get("displayName") or row.get("name") or tvg_id,
            "raw_name": row.get("name") or "", "group": row.get("group") or "",
            "source_list": row.get("sourceList") or "", "kind": "m3u",
        })

    # 4) backups.json: dueño ↔ copias (solo por tvg-id; los nombres de copias son genéricos).
    owners_raw: list[dict] = []
    trash_backups_raw: list[dict] = []
    for owner_id, entry in backups.items():
        if not isinstance(entry, dict):
            continue
        owner_id = str(owner_id)
        owner_name = entry.get("display_name") or owner_id
        owner_node = ("id", owner_id)
        owners_raw.append({"node": owner_node, "owner_id": owner_id, "name": owner_name})
        add_name(owner_node, owner_name, "backup-owner")
        for copy in (entry.get("backups") or []) + (entry.get("papelera") or []):
            if not isinstance(copy, dict) or not copy.get("tvg_id"):
                continue
            copy_id = str(copy["tvg_id"])
            copy_node = ("id", copy_id)
            if copy.get("url"):
                union(copy_node, ("url", str(copy["url"]).strip()), "backup-url")
            # Dueño legado que a su vez figura como copia de otro: solo se une si es el mismo nombre.
            if copy_id in all_owner_ids and copy_id != owner_id:
                other = backups.get(copy_id, {}).get("display_name") or copy_id
                if _name_keys(other) == _name_keys(owner_name):
                    union(copy_node, owner_node, "backup-legacy-owner")
            else:
                union(copy_node, owner_node, "backup-copy")
        for copy in entry.get("papelera") or []:
            if not isinstance(copy, dict) or not copy.get("tvg_id"):
                continue
            trash_backups_raw.append({
                "node": ("id", str(copy["tvg_id"])), "owner_id": owner_id, "owner_name": owner_name,
                "tvg_id": str(copy["tvg_id"]), "name": copy.get("display_name") or owner_name,
                "url": copy.get("url") or "", "motivo": copy.get("papelera_motivo") or "",
            })

    # 5) URLs activas y del catálogo canónico.
    for _label, item in list_items:
        tvg_id = str(item.get("tvg_id") or "")
        if tvg_id and item.get("url"):
            union(("id", tvg_id), ("url", item["url"].strip()), "active-url")
    if catalog_path.is_file():
        for item in rp.parse_m3u(catalog_path.read_text(encoding="utf-8-sig")):
            tvg_id = str(item.get("tvg_id") or "")
            if tvg_id and item.get("url"):
                union(("id", tvg_id), ("url", item["url"].strip()), "catalog-url")

    # 6) Bloque de nuevas en papelera.
    trash_block_raw: list[dict] = []
    for block in _m3u_blocks(root / "data" / "lista2-nuevas-papelera.m3u"):
        node = ("id", block["tvg_id"]) if block["tvg_id"] else None
        if node is None:
            keys = _name_keys(block["name"])
            node = ("name", sorted(keys)[0]) if keys else None
        if node is not None:
            add_name(node, block["name"], "block-trash")
            if block["url"]:
                union(node, ("url", block["url"].strip()), "block-trash-url")
        trash_block_raw.append({**block, "node": node})

    # 7) Papelera TvVoo de Lista 2 (claves de bloque; hoy vacía).
    trash_tvvoo_raw: list[dict] = []
    tvvoo_block_names: dict[str, str] = {}
    tvvoo_block = root / "data" / "lista2-tvvoo-bloque.m3u"
    if tvvoo_block.is_file():
        for item in rp.parse_m3u(tvvoo_block.read_text(encoding="utf-8-sig")):
            tvg_id = str(item.get("tvg_id") or "")
            if tvg_id.endswith("@TvVoo"):
                tvvoo_block_names[tvg_id[: -len("@TvVoo")]] = item.get("name") or tvg_id
    tvvoo_trash_path = root / "data" / "lista2-tvvoo-papelera.json"
    tvvoo_payload = _read_json(tvvoo_trash_path, {}) if tvvoo_trash_path.is_file() else {}
    for item in (tvvoo_payload.get("canales", []) if isinstance(tvvoo_payload, dict) else []):
        if isinstance(item, dict):
            catalog_key = str(item.get("catalogKey") or item.get("tvgId") or item.get("key") or "")
            name = item.get("name") or item.get("displayName") or tvvoo_block_names.get(catalog_key) or catalog_key
        else:
            catalog_key = str(item)
            name = tvvoo_block_names.get(catalog_key) or catalog_key
        node = ("provider", "tvvoo", catalog_key) if catalog_key else None
        if node is not None and name:
            add_name(node, name, "tvvoo-trash")
        trash_tvvoo_raw.append({"node": node, "catalog_key": catalog_key, "name": name, "raw": item})

    # 8) Contratos de clones verificados (evidencia positiva; nunca ``no_clones``).
    contract_dir = root / "contracts"
    for filename in sorted(glob.glob(str(contract_dir / "*clon*.json"))):
        try:
            doc = json.loads(Path(filename).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict):
            continue

        def anchor_for(item: dict, fields: tuple[str, ...]) -> tuple | None:
            for field in ("copia", "tvg_id"):
                value = item.get(field)
                if isinstance(value, str) and value:
                    return ("id", value)
            for field in ("url", "u1", "u2"):
                value = item.get(field)
                if isinstance(value, str) and value.startswith("http"):
                    return ("url", value.strip())
            for field in fields:
                keys = _name_keys(item.get(field) or "")
                if keys:
                    return ("name", sorted(keys)[0])
            return None

        for item in doc.get("clones_a_respaldo") or []:
            if not isinstance(item, dict):
                continue
            anchor = anchor_for(item, ("canal_lista1", "lista2", "canal", "nombre"))
            if anchor is None:
                continue
            for field in ("canal", "canal_lista1", "lista2", "nombre"):
                add_name(anchor, item.get(field) or "", "contract-clone")
            for field in ("copia", "tvg_id"):
                if item.get(field):
                    union(anchor, ("id", str(item[field])), "contract-clone-id")
            if isinstance(item.get("url"), str) and item["url"].startswith("http"):
                union(anchor, ("url", item["url"].strip()), "contract-clone-url")
        for item in doc.get("clones") or []:
            if not isinstance(item, dict):
                continue
            for name_field, url_field in (("l1", "u1"), ("l2", "u2")):
                name = item.get(name_field) or ""
                keys = _name_keys(name)
                if not keys:
                    continue
                name_node = ("name", sorted(keys)[0])
                add_name(name_node, name, "contract-clones")
                if isinstance(item.get(url_field), str) and item[url_field].startswith("http"):
                    union(name_node, ("url", item[url_field].strip()), "contract-clones-url")
            keys_l1 = _name_keys(item.get("l1") or "")
            keys_l2 = _name_keys(item.get("l2") or "")
            if keys_l1 and keys_l2:
                union(("name", sorted(keys_l1)[0]), ("name", sorted(keys_l2)[0]), "contract-clones-pair")
        for item in doc.get("a_lista1") or []:
            if not isinstance(item, dict):
                continue
            node = ("id", str(item["tvg_id"])) if item.get("tvg_id") else None
            if node is not None:
                add_name(node, item.get("nombre") or "", "contract-a-lista1")
                if isinstance(item.get("url"), str) and item["url"].startswith("http"):
                    union(node, ("url", item["url"].strip()), "contract-a-lista1-url")
        for item in doc.get("grupos") or []:
            if not isinstance(item, dict):
                continue
            principal = item.get("principal")
            if isinstance(principal, dict):
                anchor = ("id", str(principal["tvg_id"])) if principal.get("tvg_id") else None
                if anchor is None:
                    continue
                add_name(anchor, principal.get("name") or "", "contract-grupo")
                for copy in item.get("respaldos") or []:
                    if isinstance(copy, dict) and copy.get("tvg_id"):
                        union(anchor, ("id", str(copy["tvg_id"])), "contract-grupo-respaldo")
            elif isinstance(principal, str):
                canal = item.get("canal") or ""
                keys = _name_keys(canal)
                anchor = ("name", sorted(keys)[0]) if keys else None
                if anchor is None:
                    continue
                add_name(anchor, canal, "contract-grupo")
                match = re.match(r"\s*([^(\s]+)", principal)
                if match:
                    union(anchor, ("id", match.group(1)), "contract-grupo-principal")

    # 9) Reunir registros por componente.
    groups: dict[tuple, dict] = {}

    def group_for(node: tuple | None) -> dict | None:
        if node is None:
            return None
        root_node = dsu.find(node)
        return groups.setdefault(root_node, {
            "active": [], "owners": [], "trash_backups": [], "trash_block": [],
            "trash_layout": [], "trash_tvvoo": [],
        })

    for entry in active_entries:
        group = group_for(entry["node"])
        if group is not None:
            group["active"].append({k: v for k, v in entry.items() if k != "node"})
    for entry in owners_raw:
        group = group_for(entry["node"])
        if group is not None:
            group["owners"].append({"owner_id": entry["owner_id"], "name": entry["name"]})
    for entry in trash_backups_raw:
        group = group_for(entry["node"])
        if group is not None:
            group["trash_backups"].append({k: v for k, v in entry.items() if k != "node"})
    for entry in trash_layout_raw:
        group = group_for(entry["node"])
        if group is not None:
            group["trash_layout"].append({k: v for k, v in entry.items() if k != "node"})
    for entry in trash_block_raw:
        group = group_for(entry["node"])
        if group is not None:
            group["trash_block"].append({k: v for k, v in entry.items() if k != "node"})
    for entry in trash_tvvoo_raw:
        group = group_for(entry["node"])
        if group is not None:
            group["trash_tvvoo"].append({k: v for k, v in entry.items() if k != "node"})

    keys_by_root: dict[tuple, set[str]] = defaultdict(set)
    for node in list(dsu.parent):
        if node[0] == "name":
            root_node = dsu.find(node)
            if root_node in groups:
                keys_by_root[root_node].add(node[1])

    def pick_name(names: list[str]) -> str:
        counts = Counter(name for name in names if name)
        if not counts:
            return ""
        return sorted(
            counts,
            key=lambda name: (
                -counts[name], name.isupper(), name.islower(), name[:1].islower(), -len(name), name
            ),
        )[0]

    entities: dict[str, dict] = {}
    for root_node, data in groups.items():
        active = data["active"]
        active_l1 = [item for item in active if item["list"] == "1.m3u"]
        active_l2 = [item for item in active if item["list"] == "2.m3u"]
        display = (
            (active_l1[0]["name"] if active_l1 else "")
            or (data["owners"][0]["name"] if data["owners"] else "")
            or pick_name([item["name"] for item in active_l2])
            or pick_name([item["name"] for item in data["trash_layout"]])
            or pick_name([item["name"] for item in data["trash_block"]])
            or pick_name([item["name"] for item in data["trash_backups"]])
            or pick_name([item["name"] for item in data["trash_tvvoo"]])
            or (sorted(keys_by_root.get(root_node, set()))[0] if keys_by_root.get(root_node) else "sin nombre")
        )
        canonical = (
            (active_l1[0]["tvg_id"] if active_l1 else "")
            or (data["owners"][0]["owner_id"] if data["owners"] else "")
            or (active_l2[0]["tvg_id"] if active_l2 else "")
            or (data["trash_layout"][0]["tvg_id"] if data["trash_layout"] else "")
            or (data["trash_block"][0]["tvg_id"] if data["trash_block"] else "")
            or (data["trash_backups"][0]["tvg_id"] if data["trash_backups"] else "")
            or (data["trash_tvvoo"][0]["catalog_key"] if data["trash_tvvoo"] else "")
            or (sorted(keys_by_root.get(root_node, set()))[0] if keys_by_root.get(root_node) else f"root:{root_node}")
        )
        if canonical in entities:
            target = entities[canonical]
            for key in ("active", "owners", "trash_backups", "trash_block", "trash_layout", "trash_tvvoo"):
                target[key].extend(data[key])
            target["trash_total"] = (
                len(target["trash_backups"]) + len(target["trash_block"])
                + len(target["trash_layout"]) + len(target["trash_tvvoo"])
            )
            continue
        entities[canonical] = {
            "id": canonical,
            "name": display,
            "keys": sorted(keys_by_root.get(root_node, set())),
            "active": active,
            "owners": data["owners"],
            "trash_backups": data["trash_backups"],
            "trash_block": data["trash_block"],
            "trash_layout": data["trash_layout"],
            "trash_tvvoo": data["trash_tvvoo"],
            "trash_total": (
                len(data["trash_backups"]) + len(data["trash_block"])
                + len(data["trash_layout"]) + len(data["trash_tvvoo"])
            ),
        }
    return dict(sorted(entities.items(), key=lambda kv: (_name_key(kv[1]["name"]), kv[0])))


def match_entities(entities: dict[str, dict], query: str) -> list[dict]:
    """Entidades que coinciden exactamente por tvg-id/nombre normalizado, o por texto."""
    query = str(query or "").strip()
    if not query:
        return []
    query_key = _name_key(query)
    query_fold = query.casefold()

    def ids_of(entity: dict) -> set[str]:
        ids = {entity["id"]}
        for item in entity["active"]:
            if item.get("tvg_id"):
                ids.add(str(item["tvg_id"]))
        for key in ("trash_backups", "trash_layout", "trash_block"):
            for item in entity[key]:
                if item.get("tvg_id"):
                    ids.add(str(item["tvg_id"]))
        for owner in entity["owners"]:
            ids.add(str(owner["owner_id"]))
        for item in entity["trash_tvvoo"]:
            if item.get("catalog_key"):
                ids.add(str(item["catalog_key"]))
        return ids

    exact = []
    for entity in entities.values():
        ids = ids_of(entity)
        if query in ids or query_fold in {value.casefold() for value in ids}:
            exact.append(entity)
        elif query_key and (query_key == _name_key(entity["name"]) or query_key in entity["keys"]):
            exact.append(entity)
    if exact:
        exact.sort(key=lambda entity: (
            query_key != _name_key(entity["name"]), -entity["trash_total"],
            _name_key(entity["name"]), entity["id"],
        ))
        return exact
    if not query_key:
        return []
    loose = []
    for entity in entities.values():
        haystack = " ".join([entity["name"], *(item["name"] for item in entity["active"])]).casefold()
        if any(query_key in key for key in entity["keys"]) or query_fold in haystack:
            loose.append(entity)
    loose.sort(key=lambda entity: (-entity["trash_total"], _name_key(entity["name"]), entity["id"]))
    return loose


# ---------------------------------------------------------------------------
# Restauración conjunta de la entidad
# ---------------------------------------------------------------------------

def _write_text_preserve_eol(path: Path, text: str) -> None:
    """Escribe conservando el fin de línea original (CRLF o LF) y el salto final."""
    try:
        original = path.read_bytes()
    except OSError:
        original = b""
    crlf = b"\r\n" in original
    trailing_newline = original.endswith((b"\n", b"\r"))
    body = text.replace("\r\n", "\n").replace("\r", "\n")
    if body.endswith("\n"):
        body = body[:-1]
    if trailing_newline or not original:
        body += "\n"
    if crlf:
        body = body.replace("\n", "\r\n")
    path.write_bytes(body.encode("utf-8"))


def _seal_layout(layout: dict, source: str = "chat") -> None:
    content = {
        "schemaVersion": layout.get("schemaVersion"),
        "excludedM3u": layout.get("excludedM3u", []),
        "channels": layout.get("channels", []),
    }
    digest = hashlib.sha256(
        json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    layout["approval"] = {"source": source, "sha256": digest}


def _row_sort_key(row: dict) -> tuple:
    return (int(row.get("order") or 0), _row_key(row).casefold())


def _normalize_lists(layout: dict) -> None:
    """Mismo orden y numeración que normalizeLists de site/editor-core.mjs."""
    rank = {"1.m3u": 0, "2.m3u": 1}
    current = layout.get("channels", [])
    active_rows = [row for row in current if row.get("state") == "active"]
    linked: set[str] = set()
    for row in active_rows:
        for value in [*(row.get("backupm3u") or []), row.get("preferredM3u")]:
            if isinstance(value, str) and value and value != row.get("tvgId"):
                linked.add(value)

    def is_linked(row: dict) -> bool:
        return row.get("kind") == "m3u" and row.get("tvgId") in linked

    def by_order(row: dict) -> tuple:
        return (rank.get(row.get("sourceList"), 2), _row_sort_key(row))

    active = sorted([row for row in active_rows if not is_linked(row)], key=by_order) + sorted(
        [row for row in active_rows if is_linked(row)], key=by_order
    )
    hidden = sorted([row for row in current if row.get("state") == "hidden"], key=_row_sort_key)
    deleted = sorted([row for row in current if row.get("state") == "deleted"], key=_row_sort_key)
    others = [row for row in current if row.get("state") not in {"active", "hidden", "deleted"}]
    layout["channels"] = [*active, *hidden, *deleted, *others]
    for index, row in enumerate(layout["channels"], 1):
        row["order"] = index
    for index, row in enumerate(active, 1):
        row["number"] = index


def _sync_presentation_orders(layout: dict, presentation: dict) -> None:
    """Actualiza órdenes, exclusiones y prueba como buildPresentationOverrides."""
    channels = sorted(layout.get("channels", []), key=_row_sort_key)
    listed = [
        row for row in channels
        if row.get("state") == "active"
        and row.get("kind") in {"m3u", "provider"}
        and not _stable_id(row).startswith("Nuevo.")
    ]

    def ids_for(source: str) -> list[str]:
        result: list[str] = []
        for row in listed:
            if row.get("sourceList") == source:
                value = _stable_id(row)
                if value and value not in result:
                    result.append(value)
        return result

    orders = presentation.setdefault("orders", {})
    orders["m3u.m3u"] = ids_for("1.m3u")
    orders["m3u-externa.m3u"] = ids_for("2.m3u")
    if "1.m3u" in orders:
        orders["1.m3u"] = list(orders["m3u.m3u"])
    if "2.m3u" in orders:
        orders["2.m3u"] = list(orders["m3u-externa.m3u"])
    excluded = {str(item) for item in presentation.get("excluded_m3u", [])}
    for item in layout.get("excludedM3u", []):
        excluded.add(str(item))
    for row in layout.get("channels", []):
        if row.get("kind") != "m3u":
            continue
        row_id = _stable_id(row)
        if not row_id:
            continue
        if row.get("state") == "active":
            excluded.discard(row_id)
        else:
            excluded.add(row_id)
    presentation["excluded_m3u"] = sorted(excluded, key=str.casefold)
    trial = sorted({
        _stable_id(row) for row in layout.get("channels", [])
        if row.get("kind") == "m3u" and row.get("state") == "active"
        and row.get("trial") is True and _stable_id(row)
    }, key=str.casefold)
    presentation["trial_m3u"] = trial


def _write_m3u_blocks(path: Path, blocks: list[dict]) -> None:
    lines = ["#EXTM3U"]
    for block in blocks:
        lines.extend(block["lines"])
    _write_text_preserve_eol(path, "\n".join(lines) + "\n")


def restore_entity(root: Path, query: str, apply: bool = False, catalog_path: Path | None = None,
                   source: str = "chat") -> dict:
    """Restaura la entidad que coincide con ``query`` con todos sus clones."""
    root = Path(root)
    entities = build_entities(root, catalog_path)
    matches = match_entities(entities, query)
    if not matches:
        return {"ok": False, "error": f"no hay ninguna entidad en la papelera que coincida con {query!r}"}
    if len(matches) > 1:
        return {
            "ok": False,
            "error": "la consulta coincide con varias entidades; precisa el tvg-id o el nombre",
            "ambiguous": [
                {"id": entity["id"], "name": entity["name"], "trash": entity["trash_total"]}
                for entity in matches[:30]
            ],
        }
    entity = matches[0]
    backup_ids = {item["tvg_id"] for item in entity["trash_backups"]}
    block_ids = {item["tvg_id"] for item in entity["trash_block"] if item.get("tvg_id")}
    layout_ids = [
        item["tvg_id"] for item in entity["trash_layout"]
        if item.get("tvg_id") and item.get("kind") == "m3u" and not item["tvg_id"].startswith("Nuevo.")
    ]
    tvvoo_keys = [item["catalog_key"] for item in entity["trash_tvvoo"]]
    plan = {
        "ok": True,
        "apply": apply,
        "entity": {
            "id": entity["id"],
            "name": entity["name"],
            "keys": entity["keys"],
            "active": [
                {"list": item["list"], "tvg_id": item["tvg_id"], "name": item["name"]}
                for item in entity["active"]
            ],
        },
        "backups": sorted(backup_ids),
        "block": sorted(block_ids),
        "layout": sorted(layout_ids),
        "tvvoo": sorted(key for key in tvvoo_keys if key),
        "changed": {"backups": 0, "block": 0, "layout": 0, "tvvoo": 0},
    }

    # 1) backups.json: copias de la papelera → backups activos de su canal.
    backups_path = root / "backups.json"
    if backups_path.is_file() and backup_ids:
        backups_doc = _read_json(backups_path, {})
        channels = backups_doc.get("channels", {}) if isinstance(backups_doc, dict) else {}
        changed_backups = 0
        for entry in channels.values() if isinstance(channels, dict) else []:
            if not isinstance(entry, dict) or not entry.get("papelera"):
                continue
            trash = list(entry.get("papelera") or [])
            moving = [copy for copy in trash if isinstance(copy, dict) and str(copy.get("tvg_id") or "") in backup_ids]
            if not moving:
                continue
            staying = [copy for copy in trash if copy not in moving]
            active_copies = list(entry.get("backups") or [])
            existing_ids = {copy.get("tvg_id") for copy in active_copies if isinstance(copy, dict)}
            existing_urls = {copy.get("url") for copy in active_copies if isinstance(copy, dict) and copy.get("url")}
            for copy in moving:
                restored = {
                    key: value for key, value in copy.items()
                    if not str(key).startswith("papelera_")
                }
                if restored.get("tvg_id") in existing_ids or (restored.get("url") and restored.get("url") in existing_urls):
                    continue
                active_copies.append(restored)
                if restored.get("tvg_id"):
                    existing_ids.add(restored["tvg_id"])
                if restored.get("url"):
                    existing_urls.add(restored["url"])
            entry["backups"] = active_copies
            if staying:
                entry["papelera"] = staying
            else:
                entry.pop("papelera", None)
            changed_backups += len(moving)
        plan["changed"]["backups"] = changed_backups
        if apply and changed_backups:
            backups_doc["updated"] = datetime.now(timezone.utc).date().isoformat()
            _write_text_preserve_eol(
                backups_path, json.dumps(backups_doc, ensure_ascii=False, indent=2) + "\n"
            )

    # 2) Bloque de nuevas: papelera → data/lista2-nuevas.m3u (ordenado por grupos de Lista 1).
    block_path = root / "data" / "lista2-nuevas.m3u"
    trash_path = root / "data" / "lista2-nuevas-papelera.m3u"
    if trash_path.is_file() and block_ids:
        trash_blocks = _m3u_blocks(trash_path)
        moving_blocks = [block for block in trash_blocks if block["tvg_id"] in block_ids]
        staying_blocks = [block for block in trash_blocks if block["tvg_id"] not in block_ids]
        plan["changed"]["block"] = len(moving_blocks)
        if apply and moving_blocks:
            active_blocks = _m3u_blocks(block_path) if block_path.is_file() else []
            existing_ids = {block["tvg_id"] for block in active_blocks}
            existing_urls = {block["url"] for block in active_blocks if block.get("url")}
            merged = list(active_blocks)
            for block in moving_blocks:
                if block["tvg_id"] in existing_ids or (block.get("url") and block["url"] in existing_urls):
                    continue
                merged.append(block)
                existing_ids.add(block["tvg_id"])
                if block.get("url"):
                    existing_urls.add(block["url"])
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            try:
                import update_m3u
                sort_lines = update_m3u._sort_lista2_by_group
            except Exception:
                sort_lines = None
            lines = ["#EXTM3U"]
            for block in merged:
                lines.extend(block["lines"])
            if sort_lines is not None:
                lines = sort_lines(lines)
            _write_text_preserve_eol(block_path, "\n".join(lines) + "\n")
            _write_m3u_blocks(trash_path, staying_blocks)

    # 3) Layout: filas deleted de canal → active; las copias de respaldo siguen ocultas.
    layout_path = root / "data" / "channel-editor-layout.json"
    if layout_path.is_file() and layout_ids:
        layout = _read_json(layout_path, {})
        restore_set = set(layout_ids)
        restored_rows = 0
        for row in layout.get("channels", []):
            if (
                row.get("state") == "deleted"
                and row.get("kind") == "m3u"
                and row.get("tvgId") in restore_set
            ):
                row["state"] = "active"
                restored_rows += 1
        plan["changed"]["layout"] = restored_rows
        if apply and restored_rows:
            excluded = layout.get("excludedM3u")
            if isinstance(excluded, list):
                layout["excludedM3u"] = [item for item in excluded if item not in restore_set]
            _normalize_lists(layout)
            _seal_layout(layout, source)
            _write_text_preserve_eol(
                layout_path,
                json.dumps(layout, ensure_ascii=False, separators=(",", ":")) + "\n",
            )
            presentation_path = root / "presentation-overrides.json"
            if presentation_path.is_file():
                presentation = _read_json(presentation_path, {})
                _sync_presentation_orders(layout, presentation)
                _write_text_preserve_eol(
                    presentation_path,
                    json.dumps(presentation, ensure_ascii=False, indent=2) + "\n",
                )

    # 4) Papelera TvVoo de Lista 2: quitar las claves de la entidad.
    tvvoo_path = root / "data" / "lista2-tvvoo-papelera.json"
    if tvvoo_path.is_file() and tvvoo_keys:
        payload = _read_json(tvvoo_path, {})
        canales = payload.get("canales", []) if isinstance(payload, dict) else []
        target = set(tvvoo_keys)
        staying = []
        removed = 0
        for item in canales:
            key = (
                str(item.get("catalogKey") or item.get("tvgId") or item.get("key") or "")
                if isinstance(item, dict) else str(item)
            )
            if key in target:
                removed += 1
            else:
                staying.append(item)
        plan["changed"]["tvvoo"] = removed
        if apply and removed:
            payload["canales"] = staying
            _write_text_preserve_eol(
                tvvoo_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            )
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_list = sub.add_parser("list", help="lista entidades de la papelera agrupadas por clones")
    p_list.add_argument("query", nargs="?", default="")
    p_list.add_argument("--json", action="store_true")
    p_list.add_argument("--all", action="store_true", help="incluye entidades sin papelera")
    p_restore = sub.add_parser("restore", help="restaura una entidad con todos sus clones")
    p_restore.add_argument("query")
    p_restore.add_argument("--apply", action="store_true", help="escribe los cambios (sin esto es dry-run)")
    p_restore.add_argument("--source", default="chat")
    args = parser.parse_args()
    if args.command == "list":
        entities = build_entities(ROOT)
        if args.query:
            matches = match_entities(entities, args.query)
        else:
            matches = list(entities.values())
            if not args.all:
                matches = [entity for entity in matches if entity["trash_total"]]
                matches.sort(key=lambda entity: (-entity["trash_total"], _name_key(entity["name"]), entity["id"]))
        if not args.all:
            matches = [entity for entity in matches if entity["trash_total"]]
        if args.json:
            print(json.dumps([
                {
                    "id": entity["id"], "name": entity["name"], "keys": entity["keys"],
                    "active": len(entity["active"]), "trash": entity["trash_total"],
                    "block": len(entity["trash_block"]), "backups": len(entity["trash_backups"]),
                    "layout": len(entity["trash_layout"]), "tvvoo": len(entity["trash_tvvoo"]),
                }
                for entity in matches
            ], ensure_ascii=False, indent=2))
        else:
            limit = 300 if args.query or args.all else 100
            for entity in matches[:limit]:
                print(
                    f'{entity["name"]} [{entity["id"]}] · papelera={entity["trash_total"]} '
                    f'(bloque={len(entity["trash_block"])}, respaldos={len(entity["trash_backups"])}, '
                    f'layout={len(entity["trash_layout"])}, tvvoo={len(entity["trash_tvvoo"])}) '
                    f'· activos={len(entity["active"])}'
                )
            if len(matches) > limit:
                print(f"... y {len(matches) - limit} más (consulta por nombre o usa --json)")
        return 0
    if args.command == "restore":
        result = restore_entity(ROOT, args.query, apply=args.apply, source=args.source)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
