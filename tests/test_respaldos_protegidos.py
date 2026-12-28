"""Respaldos protegidos (2026-12-14, pedido del usuario «asegúrate que a nada más le pasó»).

El 2026-12-13, al pasar filas de la papelera a una lista (FX a Lista 2 en el PR #106, Adultos a
Lista 1 en el #127), sus respaldos salieron de backups.json y quedaron como canales sueltos; para
que test_backups_json pasara se vaciaron los respaldos. Esta prueba lo impide: cada respaldo de
contracts/respaldos-protegidos.json sigue siendo respaldo (backups[] o papelera[]), o pasó a ser
principal (promovido por la medición o desde la app), o su salida está aprobada en el contrato.

`python tests/test_respaldos_protegidos.py --sumar` agrega al contrato los respaldos actuales.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "respaldos-protegidos.json"


def current_copies(channels: dict) -> dict[str, str]:
    return {copy["tvg_id"]: key for key, entry in channels.items()
            for copy in entry.get("backups", []) + entry.get("papelera", [])}


class RespaldosProtegidosTest(unittest.TestCase):
    def test_protected_backups_stay_backups(self):
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        channels = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
        copies = current_copies(channels)
        overrides = (ROOT / "stream-overrides.json").read_text(encoding="utf-8")
        approved = {item["tvg_id"] for item in contract["salidas_aprobadas"]}
        lost = [f"{tvg_id} (de {main})" for tvg_id, main in contract["respaldos"].items()
                if tvg_id not in copies and tvg_id not in channels and tvg_id not in approved
                and tvg_id not in overrides]
        self.assertEqual(lost, [], "respaldos que salieron de backups.json sin aprobación: si una fila "
                         "de la papelera es respaldo, no se activa como canal suelto; si el usuario pidió "
                         "sacarla, anotarla en salidas_aprobadas de contracts/respaldos-protegidos.json")

    def test_approved_exits_say_why(self):
        for item in json.loads(CONTRACT.read_text(encoding="utf-8"))["salidas_aprobadas"]:
            with self.subTest(tvg_id=item.get("tvg_id")):
                self.assertTrue(item.get("motivo") and item.get("fecha"))


def sumar() -> int:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    channels = json.loads((ROOT / "backups.json").read_text(encoding="utf-8"))["channels"]
    before = len(contract["respaldos"])
    contract["respaldos"] = dict(sorted({**current_copies(channels), **contract["respaldos"]}.items()))
    CONTRACT.write_text(json.dumps(contract, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return len(contract["respaldos"]) - before


if __name__ == "__main__":
    if sys.argv[1:] == ["--sumar"]:
        print(f"Respaldos protegidos nuevos: {sumar()}")
    else:
        unittest.main()
