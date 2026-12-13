"""Cifrado de los informes de la TV (2026-12-13, pedido del usuario: «Haz que la info vaya
encriptada»).

El repo es público: la TV cifra cada informe con la llave pública (``data/tv-reports-public.pem``,
la misma que trae VibeM3U) y solo los workflows la descifran, con la llave privada en el secreto
``TV_REPORTS_PRIVATE_KEY``. El resumen acumulado (``data/tv-stats.enc.json``) también va cifrado.

Formato: ``{"v": 1, "alg": "RSA-OAEP-256+A256GCM", "key": b64, "iv": b64, "data": b64}``:
llave AES-256 al azar envuelta con RSA-OAEP (SHA-256, MGF1 SHA-256) y el JSON cifrado con
AES-GCM (IV de 12 bytes; la etiqueta de 16 bytes va al final de ``data``, como en Java).
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_KEY_PATH = ROOT / "data" / "tv-reports-public.pem"
ALG = "RSA-OAEP-256+A256GCM"
SECRET_ENV = "TV_REPORTS_PRIVATE_KEY"


def _primitives():
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    oaep = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    return serialization, oaep, AESGCM


def available() -> bool:
    try:
        _primitives()
        return True
    except ImportError:
        return False


def encrypt(value, public_pem: bytes | None = None) -> dict:
    serialization, oaep, AESGCM = _primitives()
    public = serialization.load_pem_public_key(public_pem or PUBLIC_KEY_PATH.read_bytes())
    key, iv = AESGCM.generate_key(bit_length=256), os.urandom(12)
    data = AESGCM(key).encrypt(iv, json.dumps(value, ensure_ascii=False).encode("utf-8"), None)
    return {"v": 1, "alg": ALG, "key": base64.b64encode(public.encrypt(key, oaep)).decode(),
            "iv": base64.b64encode(iv).decode(), "data": base64.b64encode(data).decode()}


def decrypt(document: dict, private_pem: bytes):
    serialization, oaep, AESGCM = _primitives()
    if document.get("v") != 1 or document.get("alg") != ALG:
        raise ValueError("formato de cifrado desconocido")
    private = serialization.load_pem_private_key(private_pem, password=None)
    key = private.decrypt(base64.b64decode(document["key"]), oaep)
    plain = AESGCM(key).decrypt(base64.b64decode(document["iv"]), base64.b64decode(document["data"]), None)
    return json.loads(plain.decode("utf-8"))


def private_key_from_env() -> bytes | None:
    value = os.environ.get(SECRET_ENV, "").strip()
    return value.encode() if value else None
