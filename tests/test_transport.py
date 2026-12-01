import time

from fastapi.testclient import TestClient

from app import main
from app.crypto import encrypt_envelope
from app.scenarios import SCENARIO_BY_ID


client = TestClient(main.app)


def test_encrypted_deep_link_round_trip():
    extraction = SCENARIO_BY_ID["fx-spot-01"]["expected"].model_dump(mode="json")
    link_response = client.post("/api/link", json={"extraction": extraction})
    assert link_response.status_code == 200
    url = link_response.json()["url"]
    token = url.split("#", 1)[1]
    consume_response = client.post("/api/consume", json={"token": token})
    assert consume_response.status_code == 200
    assert consume_response.json()["extraction"]["trades"][0]["trade_id"] == "SPOT-01"


def test_consumer_rejects_expired_and_wrong_destination_envelopes():
    now = int(time.time())
    expired = {
        "schema_version": "1.0", "destination": "visual-trade-booking",
        "issued_at": now - 20, "expires_at": now - 1, "request_id": "expired",
        "payload": SCENARIO_BY_ID["fx-spot-01"]["expected"].model_dump(mode="json"),
    }
    expired_token = encrypt_envelope(expired, main.private_key)
    assert client.post("/api/consume", json={"token": expired_token}).status_code == 410

    wrong = {**expired, "destination": "another-app", "issued_at": now, "expires_at": now + 60}
    wrong_token = encrypt_envelope(wrong, main.private_key)
    response = client.post("/api/consume", json={"token": wrong_token})
    assert response.status_code == 400


def test_deep_link_refuses_non_agreed_conversations():
    extraction = SCENARIO_BY_ID["indicative-only"]["expected"].model_dump(mode="json")
    response = client.post("/api/link", json={"extraction": extraction})
    assert response.status_code == 409
