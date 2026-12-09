from types import SimpleNamespace
from tests.conftest import make_es256_token


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def test_get_me_uses_user_jwt_for_rls(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    uid = "11111111-1111-4111-8111-111111111111"
    token = make_es256_token(private_key, sub=uid)

    captured = {}

    def fake_httpx_get(url, headers=None, params=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["params"] = params
        return SimpleNamespace(
            status_code=200,
            json=lambda: [
                {
                    "id": uid,
                    "full_name": "Alice Tester",
                    "email": "alice@example.com",
                    "avatar_url": None,
                    "currency": "INR",
                    "date_format": "DD MMM YYYY",
                    "timezone": "Asia/Kolkata",
                }
            ],
        )

    monkeypatch.setattr("app.services.auth_service.httpx.get", fake_httpx_get)

    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.get_json()["data"]["full_name"] == "Alice Tester"
    assert captured["headers"]["Authorization"] == f"Bearer {token}"
    assert captured["params"]["id"] == f"eq.{uid}"


def test_patch_me_updates_permitted_fields(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    uid = "11111111-1111-4111-8111-111111111111"
    token = make_es256_token(private_key, sub=uid)

    def fake_httpx_patch(url, headers=None, params=None, json=None, timeout=None):
        return SimpleNamespace(
            status_code=200,
            json=lambda: [
                {
                    "id": uid,
                    "full_name": json.get("full_name", "Alice Updated"),
                    "email": "alice@example.com",
                    "avatar_url": None,
                    "currency": json.get("currency", "USD"),
                    "date_format": "YYYY-MM-DD",
                    "timezone": "Asia/Kolkata",
                }
            ],
        )

    monkeypatch.setattr("app.services.auth_service.httpx.patch", fake_httpx_patch)

    res = client.patch(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Alice Updated", "currency": "USD", "date_format": "YYYY-MM-DD"},
    )
    assert res.status_code == 200
    assert res.get_json()["data"]["currency"] == "USD"


def test_patch_me_rejects_arbitrary_user_id_and_protected_fields(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key)

    for bad_payload in [
        {"user_id": "22222222-2222-4222-8222-222222222222"},
        {"id": "22222222-2222-4222-8222-222222222222"},
        {"email": "spoofed@example.com"},
        {"currency": "INVALID"},
        {"full_name": "   "},
        {"avatar_url": "javascript:alert(1)"},
    ]:
        res = client.patch(
            "/api/users/me",
            headers={"Authorization": f"Bearer {token}"},
            json=bad_payload,
        )
        assert res.status_code == 400
        assert res.get_json()["error"]["code"] == "VALIDATION_ERROR"
