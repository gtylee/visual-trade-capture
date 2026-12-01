import base64
import json

import pytest

from app import crypto


def test_jwe_round_trip_and_standard_algorithms(tmp_path, monkeypatch):
    monkeypatch.setattr(crypto, "KEY_PATH", tmp_path / "dev-private.pem")
    private = crypto.load_or_create_private_key()
    envelope = {"destination": "visual-trade-booking", "payload": {"notional": "1000000"}}
    compact = crypto.encrypt_envelope(envelope, private)
    assert compact.count(".") == 4
    header = json.loads(base64.urlsafe_b64decode(compact.split(".")[0] + "=="))
    assert header["alg"] == "RSA-OAEP-256"
    assert header["enc"] == "A256GCM"
    assert crypto.decrypt_envelope(compact, private) == envelope
    assert private.export_public() not in compact


def test_tampered_jwe_fails_authentication(tmp_path, monkeypatch):
    monkeypatch.setattr(crypto, "KEY_PATH", tmp_path / "dev-private.pem")
    private = crypto.load_or_create_private_key()
    compact = crypto.encrypt_envelope({"value": "unchanged"}, private)
    parts = compact.split(".")
    parts[3] = ("A" if parts[3][0] != "A" else "B") + parts[3][1:]
    with pytest.raises(Exception):
        crypto.decrypt_envelope(".".join(parts), private)
