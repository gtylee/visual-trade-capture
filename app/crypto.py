"""JWE transport helpers using jwcrypto (RSA-OAEP-256 + A256GCM)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from jwcrypto import jwe, jwk


ROOT = Path(__file__).resolve().parents[1]
KEY_PATH = Path(os.getenv("VTC_PRIVATE_KEY_PATH", ROOT / "keys" / "dev-private.pem"))


def load_or_create_private_key() -> jwk.JWK:
    """Create a local development key once, outside source control."""
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if KEY_PATH.exists():
        return jwk.JWK.from_pem(KEY_PATH.read_bytes())
    key = jwk.JWK.generate(kty="RSA", size=2048)
    KEY_PATH.write_bytes(key.export_to_pem(private_key=True, password=None))
    try:
        KEY_PATH.chmod(0o600)
    except OSError:
        pass
    return key


def public_jwk(private_key: jwk.JWK) -> dict[str, Any]:
    return json.loads(private_key.export_public())


def encrypt_envelope(envelope: dict[str, Any], private_key: jwk.JWK) -> str:
    recipient = jwk.JWK.from_json(private_key.export_public())
    token = jwe.JWE(
        plaintext=json.dumps(envelope, separators=(",", ":")).encode("utf-8"),
        protected=json.dumps({"alg": "RSA-OAEP-256", "enc": "A256GCM", "typ": "JWE"}),
    )
    token.add_recipient(recipient)
    return token.serialize(compact=True)


def decrypt_envelope(compact_jwe: str, private_key: jwk.JWK) -> dict[str, Any]:
    token = jwe.JWE()
    token.deserialize(compact_jwe, key=private_key)
    value = json.loads(token.payload.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Decrypted envelope must be a JSON object.")
    return value
