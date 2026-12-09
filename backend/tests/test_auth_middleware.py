from types import SimpleNamespace
import base64
import json
from tests.conftest import make_es256_token


def _mock_jwks_with_public_key(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def test_missing_authorization_header_returns_401(client):
    res = client.get("/api/users/me")
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "UNAUTHORIZED"


def test_malformed_token_returns_401(client):
    res = client.get("/api/users/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "INVALID_TOKEN"


def test_alg_none_token_rejected(client):
    header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"sub": "11111111-1111-4111-8111-111111111111"}).encode()).decode().rstrip("=")
    unsigned = f"{header}.{payload}."
    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {unsigned}"})
    assert res.status_code == 401


def test_expired_token_returns_401(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_jwks_with_public_key(monkeypatch, public_key)
    token = make_es256_token(private_key, exp_delta_minutes=-5)
    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "TOKEN_EXPIRED"


def test_invalid_signature_returns_401(client, ec_keypair, other_ec_private_key, monkeypatch):
    _, public_key = ec_keypair
    _mock_jwks_with_public_key(monkeypatch, public_key)
    bad_token = make_es256_token(other_ec_private_key)
    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {bad_token}"})
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "INVALID_TOKEN"


def test_wrong_issuer_returns_401(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_jwks_with_public_key(monkeypatch, public_key)
    token = make_es256_token(private_key, iss="https://wrong-issuer.supabase.co/auth/v1")
    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_wrong_audience_returns_401(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_jwks_with_public_key(monkeypatch, public_key)
    token = make_es256_token(private_key, aud="anon")
    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_unverified_email_returns_403(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_jwks_with_public_key(monkeypatch, public_key)
    token = make_es256_token(private_key, email_verified=False)
    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403
    assert res.get_json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


def test_valid_token_authenticates_user(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_jwks_with_public_key(monkeypatch, public_key)
    uid = "11111111-1111-4111-8111-111111111111"
    token = make_es256_token(private_key, sub=uid)

    monkeypatch.setattr(
        "app.routes.users.get_current_user_profile",
        lambda user_ctx: {"id": user_ctx["id"], "email": user_ctx["email"], "full_name": "Alice Tester"},
    )

    res = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.get_json()["data"]["id"] == uid
