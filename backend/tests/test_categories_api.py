from types import SimpleNamespace
from tests.conftest import make_es256_token

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"
CAT_DEFAULT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_CUSTOM_A = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_CUSTOM_B = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def test_get_categories_aggregates_counts_and_decimal_totals(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    def fake_rest_get(table, access_token, **kwargs):
        if table == "categories":
            return [
                {"id": CAT_DEFAULT, "user_id": None, "name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True},
                {"id": CAT_CUSTOM_A, "user_id": USER_A, "name": "Coffee", "icon": "coffee", "color": "#B45309", "type": "expense", "is_default": False},
            ], None
        return [
            {"category_id": CAT_DEFAULT, "amount": "100.25"},
            {"category_id": CAT_DEFAULT, "amount": "49.75"},
        ], None

    monkeypatch.setattr("app.services.category_service.rest_get", fake_rest_get)

    res = client.get("/api/categories", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert len(data) == 2
    assert data[0]["transaction_count"] == 2
    assert data[0]["total_amount"] == "150.00"


def test_create_custom_category_and_reject_duplicate(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    monkeypatch.setattr(
        "app.services.category_service.rest_get",
        lambda *args, **kwargs: ([{"id": CAT_DEFAULT, "name": "Food", "type": "expense"}], None),
    )
    monkeypatch.setattr(
        "app.services.category_service.rest_post",
        lambda table, access_token, *, json_body: [{"id": CAT_CUSTOM_A, **json_body}],
    )

    dup = client.post(
        "/api/categories",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "food", "type": "expense", "icon": "utensils", "color": "#EA580C"},
    )
    assert dup.status_code == 409
    assert dup.get_json()["error"]["code"] == "DUPLICATE_CATEGORY"

    ok = client.post(
        "/api/categories",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Pet Care", "type": "expense", "icon": "heart-pulse", "color": "#EC4899"},
    )
    assert ok.status_code == 201
    assert ok.get_json()["data"]["is_default"] is False


def test_prevent_modifying_or_deleting_global_default_category(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    monkeypatch.setattr(
        "app.services.category_service.rest_get",
        lambda *args, **kwargs: (
            [{"id": CAT_DEFAULT, "user_id": None, "name": "Food", "type": "expense", "is_default": True}],
            None,
        ),
    )

    res_patch = client.patch(
        f"/api/categories/{CAT_DEFAULT}",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Renamed Food"},
    )
    assert res_patch.status_code == 403

    res_del = client.delete(f"/api/categories/{CAT_DEFAULT}", headers={"Authorization": f"Bearer {token}"})
    assert res_del.status_code == 403


def test_delete_in_use_category_requires_reassignment_and_supports_safe_move(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    def fake_rest_get(table, access_token, *, params=None, **kwargs):
        if table == "categories":
            param_dict = dict(params or [])
            if param_dict.get("id") == f"eq.{CAT_DEFAULT}":
                return [{"id": CAT_DEFAULT, "user_id": None, "name": "Other", "type": "both", "is_default": True}], None
            return [{"id": CAT_CUSTOM_A, "user_id": USER_A, "name": "Coffee", "type": "expense", "is_default": False}], None
        return [{"id": "txn-1", "transaction_type": "expense"}, {"id": "txn-2", "transaction_type": "expense"}], None

    monkeypatch.setattr("app.services.category_service.rest_get", fake_rest_get)
    monkeypatch.setattr(
        "app.services.category_service.rest_patch",
        lambda *args, **kwargs: [{"id": "txn-1"}, {"id": "txn-2"}],
    )
    monkeypatch.setattr(
        "app.services.category_service.rest_delete",
        lambda *args, **kwargs: [{"id": CAT_CUSTOM_A}],
    )

    blocked = client.delete(f"/api/categories/{CAT_CUSTOM_A}", headers={"Authorization": f"Bearer {token}"})
    assert blocked.status_code == 409
    assert blocked.get_json()["error"]["code"] == "CATEGORY_IN_USE"
    assert blocked.get_json()["error"]["details"]["transaction_count"] == 2

    reassigned = client.delete(
        f"/api/categories/{CAT_CUSTOM_A}?reassign_to={CAT_DEFAULT}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert reassigned.status_code == 200
    assert reassigned.get_json()["data"]["reassigned_count"] == 2


def test_cross_user_category_modification_blocked(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_b = make_es256_token(private_key, sub=USER_B)

    monkeypatch.setattr("app.services.category_service.rest_get", lambda *args, **kwargs: ([], None))

    assert client.patch(
        f"/api/categories/{CAT_CUSTOM_A}",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"name": "Hijack"},
    ).status_code == 404
