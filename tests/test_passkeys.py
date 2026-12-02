"""Story 5: a stop from the web app needs Ivan's passkey, registered once with a code created on the server."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import investment_bot.passkeys as passkeys
from investment_bot.passkeys import PasskeyError, Passkeys, new_registration_code
from investment_bot.web import create_app

NAME = "A: pullback 4h + open interest"


@pytest.fixture
def authenticator(monkeypatch):
    """Stands in for the phone: the library's checks pass only for the challenge the server issued."""
    def registration(credential, expected_challenge, **_):
        if passkeys.base64url_to_bytes(credential["challenge"]) != expected_challenge:
            raise ValueError("wrong challenge")
        return SimpleNamespace(credential_id=b"phone", credential_public_key=b"key", sign_count=0)

    def authentication(credential, expected_challenge, credential_current_sign_count, **_):
        if passkeys.base64url_to_bytes(credential["challenge"]) != expected_challenge:
            raise ValueError("wrong challenge")
        return SimpleNamespace(new_sign_count=credential_current_sign_count + 1)

    monkeypatch.setattr(passkeys, "verify_registration_response", registration)
    monkeypatch.setattr(passkeys, "verify_authentication_response", authentication)


def register(store, code):
    started = store.registration_options(code)
    store.verify_registration(started["request_id"], code, {"challenge": started["options"]["challenge"]})


def test_a_passkey_is_registered_only_with_a_valid_code(tmp_path, authenticator):
    store = Passkeys(tmp_path, "bot.example.ts.net", "https://bot.example.ts.net")
    with pytest.raises(PasskeyError):
        store.registration_options("12345678")

    code = new_registration_code(tmp_path)
    register(store, code)

    assert store.registered()
    with pytest.raises(PasskeyError):  # the code is used up
        store.registration_options(code)


def test_a_confirmation_is_for_one_action_used_once(tmp_path, authenticator):
    store = Passkeys(tmp_path, "bot.example.ts.net", "https://bot.example.ts.net")
    register(store, new_registration_code(tmp_path))

    started = store.action_options({"action": "stop", "configuration": NAME, "policy": "close"})
    phone = {"rawId": "cGhvbmU", "challenge": started["options"]["challenge"]}

    assert store.verify_action(started["request_id"], phone)["action"] == "stop"
    with pytest.raises(PasskeyError):
        store.verify_action(started["request_id"], phone)


def test_a_confirmation_expires(tmp_path, authenticator):
    clock = [1000.0]
    store = Passkeys(tmp_path, "bot.example.ts.net", "https://bot.example.ts.net", clock=lambda: clock[0])
    register(store, new_registration_code(tmp_path, now=1000.0))
    started = store.action_options({"action": "stop", "configuration": NAME, "policy": "close"})
    clock[0] += 121

    with pytest.raises(PasskeyError):
        store.verify_action(started["request_id"], {"rawId": "cGhvbmU", "challenge": started["options"]["challenge"]})


def test_the_web_app_stops_a_configuration_only_after_the_passkey(tmp_path, authenticator):
    (tmp_path / "state.json").write_text(json.dumps({"configurations": {NAME: {}}}))
    client = TestClient(create_app(tmp_path, rp_id="bot.example.ts.net", origin="https://bot.example.ts.net"))
    code = new_registration_code(tmp_path)
    started = client.post("/api/passkey/register/options", json={"code": code}).json()
    assert client.post("/api/passkey/register/verify", json={
        "request_id": started["request_id"], "code": code,
        "credential": {"challenge": started["options"]["challenge"]}}).status_code == 200

    asked = client.post("/api/control/options", json={"action": "stop", "configuration": "A", "policy": "freeze"}).json()
    assert not (tmp_path / "stops.json").exists()  # nothing happens before the passkey

    refused = client.post("/api/control/verify", json={"request_id": "made-up", "credential": {}})
    assert refused.status_code == 403
    done = client.post("/api/control/verify", json={
        "request_id": asked["request_id"], "credential": {"rawId": "cGhvbmU", "challenge": asked["options"]["challenge"]}})
    assert done.status_code == 200 and "parada" in done.json()["message"]
    assert json.loads((tmp_path / "stops.json").read_text())[NAME]["policy"] == "freeze"
