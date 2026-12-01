"""Canales cuya única fuente publica menos de 24 h y firma de Whale TV+ (2026-12-01)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import update_m3u  # noqa: E402
from epg_sources import autentic  # noqa: E402

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def guide(hours_by_channel: dict[str, float]) -> bytes:
    parts = ["<tv>"]
    for channel_id, hours in hours_by_channel.items():
        parts.append(f'<channel id="{channel_id}"><display-name>{channel_id}</display-name></channel>')
        start = NOW - timedelta(hours=1)
        stop = NOW + timedelta(hours=hours)
        parts.append(
            f'<programme channel="{channel_id}" start="{start:%Y%m%d%H%M%S} +0000" '
            f'stop="{stop:%Y%m%d%H%M%S} +0000"><title>x</title></programme>'
        )
    parts.append("</tv>")
    return "".join(parts).encode("utf-8")


class SourceLimitedCoverageTest(unittest.TestCase):
    def test_red_bull_requires_twelve_hours(self) -> None:
        main = {"RedBullWorldEnglish.int", "RedBullChileEspanol.cl", "AutenticHistory.de"}
        self.assertEqual(
            timedelta(hours=12), update_m3u.epg_required_coverage("RedBullWorldEnglish.int", main)
        )
        self.assertEqual(
            timedelta(hours=24), update_m3u.epg_required_coverage("AutenticHistory.de", main)
        )

    def test_pending_uses_source_limit(self) -> None:
        data = guide({
            "RedBullWorldEnglish.int": 16,  # lo que publica su fuente: no es pendiente
            "RedBullChileEspanol.cl": 8,  # bajo el mínimo de 12 h: sí
            "AutenticHistory.de": 16,  # canal normal: exige 24 h
        })
        scope = ["RedBullWorldEnglish.int", "RedBullChileEspanol.cl", "AutenticHistory.de"]
        pending, details = update_m3u.epg_assembled_pending(data, scope, set(scope), NOW)
        self.assertEqual(["RedBullChileEspanol.cl", "AutenticHistory.de"], pending)
        self.assertEqual(12.0, details["RedBullChileEspanol.cl"]["requiredHours"])
        self.assertEqual(24.0, details["AutenticHistory.de"]["requiredHours"])


class WhaleSignatureTest(unittest.TestCase):
    def test_signing_keys_are_read_from_player_script(self) -> None:
        script = 'let{secretKey:t,accessKey:n}={secretKey:"00aa11bb22cc33dd44",accessKey:"ffee00dd11cc22bb33"}'
        self.assertEqual(
            ("ffee00dd11cc22bb33", "00aa11bb22cc33dd44"), autentic.whale_signing_keys(script)
        )
        self.assertIsNone(autentic.whale_signing_keys("sin claves"))

    def test_authorization_matches_player_formula(self) -> None:
        path = "/api/device/v2/browser/epg"
        expected = base64.b64encode(
            hmac.new(b"secreto", f"/livetv{path}1700".encode(), hashlib.sha1).digest()
        ).decode()
        self.assertEqual(
            f"acceso:{expected}:1700", autentic.whale_authorization(path, "acceso", "secreto", 1700)
        )


if __name__ == "__main__":
    unittest.main()
