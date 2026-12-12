"""Decrypt Elitebet www API AES-256-GCM envelopes.

Key material is derived from a static passphrase shipped in the site's Next.js bundle
(module 75040 in ``_app-*.js``); see Project ``docs/investigation.md`` Experiment 006.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Passphrase observed in elitebet.com.au client bundle (not a secret credential).
_BUNDLE_PASSPHRASE = b"gbB5kWCkg29w=Ega3fsV"
AES_KEY = hashlib.sha256(_BUNDLE_PASSPHRASE).digest()


def decrypt_envelope(envelope: dict[str, Any]) -> dict[str, Any]:
    """Decrypt a wire JSON object with ``resp`` or ``payload``, plus ``iv`` and ``tag``."""
    iv = base64.b64decode(envelope["iv"])
    body_b64 = envelope.get("resp") or envelope.get("payload")
    if not body_b64:
        msg = "envelope missing resp/payload"
        raise KeyError(msg)
    ciphertext = base64.b64decode(body_b64) + base64.b64decode(envelope["tag"])
    plain = AESGCM(AES_KEY).decrypt(iv, ciphertext, None)
    return json.loads(plain)


def build_encrypted_request(payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Build www API wire JSON and ``x-api-key`` header (base64 IV).

    Outbound requests use ``payload`` (not ``resp``); inbound responses use ``resp``.
    """
    envelope = encrypt_envelope(payload)
    wire = {
        "payload": envelope["resp"],
        "iv": envelope["iv"],
        "tag": envelope["tag"],
        "tm": int(time.time() * 1000),
    }
    return wire, envelope["iv"]


def encrypt_envelope(payload: dict[str, Any], iv: bytes | None = None) -> dict[str, str]:
    """Encrypt a JSON payload into the Elitebet wire envelope (for tests/replay)."""
    if iv is None:
        iv = os.urandom(12)
    if len(iv) != 12:
        msg = "IV must be 12 bytes for AES-GCM"
        raise ValueError(msg)
    body = json.dumps(payload, separators=(",", ":")).encode()
    encrypted = AESGCM(AES_KEY).encrypt(iv, body, None)
    resp, tag = encrypted[:-16], encrypted[-16:]
    return {
        "resp": base64.b64encode(resp).decode(),
        "iv": base64.b64encode(iv).decode(),
        "tag": base64.b64encode(tag).decode(),
    }


def load_json_path(path: Path) -> dict[str, Any]:
    """Load JSON from disk; decrypt if the file is an encrypted envelope."""
    raw = json.loads(path.read_text())
    if isinstance(raw, dict) and {"resp", "iv", "tag"}.issubset(raw.keys()):
        return decrypt_envelope(raw)
    return raw


def decrypt_file(path: Path) -> dict[str, Any]:
    """Compatibility helper matching ``captures/decrypt-elitebet-envelope.py``."""
    return decrypt_envelope(json.loads(path.read_text()))