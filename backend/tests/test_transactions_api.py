from types import SimpleNamespace
import pytest
from tests.conftest import make_es256_token

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"
CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_SALARY = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_OTHER = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
TXN_ID = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _sample_row(
    *,
    txn_id=TXN_ID,
    user_id=USER_A,
    category_id=CAT_FOOD,
    txn_type="expense",
    payment_method="upi",
    channel="online",
    amount="450.00",
    title="Groceries",
):
    return {
        "id": txn_id,
        "user_id": user_id,
        "category_id": category_id,
        "category": {"id": category_id, "name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True},
        "title": title,
        "description": "Weekly groceries",
        "amount": amount,
        "transaction_type": txn_type,
        "transaction_date": "2026-12-10",
        "payment_method": payment_method,
        "transaction_channel": channel,
        "notes": None,
        "created_at": "2026-12-10T10:00:00Z",
        "updated_at": "2026-12-10T10:00:00Z",
    }


def test_list_transactions_supports_filters_search_and_pagination(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    captured = {}

    def fake_rest_get(table, access_token, *, params=None, range_header=None, count_exact=False):
        captured["table"] = table
        captured["params"] = params
        captured["range_header"] = range_header
        captured["count_exact"] = count_exact
        return [_sample_row()], 25

    monkeypatch.setattr("app.services.transaction_service.rest_get", fake_rest_get)

    res = client.get(
        f"/api/transactions?page=2&per_page=5&q=grocer&transaction_type=expense&category_id={CAT_FOOD}"
        "&payment_method=upi&transaction_channel=online&start_date=2026-12-01&end_date=2026-12-31"
        "&sort_by=amount&sort_order=asc",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert len(body["data"]) == 1
    assert body["meta"] == {"page": 2, "per_page": 5, "total": 25, "total_pages": 5}
    assert captured["range_header"] == "5-9"
    assert ("user_id", f"eq.{USER_A}") in captured["params"]
    assert ("transaction_type", "eq.expense") in captured["params"]
    assert ("payment_method", "eq.upi") in captured["params"]
    assert ("transaction_channel", "eq.online") in captured["params"]


@pytest.mark.parametrize(
    "txn_type,cat_id,method,channel,expected_status",
    [
        ("expense", CAT_OTHER, "upi", "online", 201),
        ("expense", CAT_OTHER, "upi", "offline", 400),
        ("expense", CAT_OTHER, "cash", "offline", 201),
        ("expense", CAT_OTHER, "cash", "online", 400),
        ("expense", CAT_OTHER, "debit_card", "online", 201),
        ("expense", CAT_OTHER, "debit_card", "offline", 400),
        ("expense", CAT_OTHER, "credit_card", "online", 201),
        ("expense", CAT_OTHER, "credit_card", "offline", 400),
        ("expense", CAT_OTHER, "net_banking", "online", 201),
        ("expense", CAT_OTHER, "net_banking", "offline", 400),
        ("expense", CAT_OTHER, "bank_transfer", "online", 201),
        ("expense", CAT_OTHER, "bank_transfer", "offline", 400),
        ("expense", CAT_OTHER, "other", "online", 201),
        ("expense", CAT_OTHER, "other", "offline", 201),
        ("income", CAT_OTHER, "upi", "online", 201),
        ("income", CAT_OTHER, "upi", "offline", 400),
        ("income", CAT_OTHER, "cash", "offline", 201),
        ("income", CAT_OTHER, "cash", "online", 400),
        ("income", CAT_OTHER, "debit_card", "online", 201),
        ("income", CAT_OTHER, "debit_card", "offline", 400),
        ("income", CAT_OTHER, "credit_card", "online", 201),
        ("income", CAT_OTHER, "credit_card", "offline", 400),
        ("income", CAT_OTHER, "net_banking", "online", 201),
        ("income", CAT_OTHER, "net_banking", "offline", 400),
        ("income", CAT_OTHER, "bank_transfer", "online", 201),
        ("income", CAT_OTHER, "bank_transfer", "offline", 400),
        ("income", CAT_OTHER, "other", "online", 201),
        ("income", CAT_OTHER, "other", "offline", 201),
    ],
)
def test_payment_method_channel_mapping_all_combinations(
    client, ec_keypair, monkeypatch, txn_type, cat_id, method, channel, expected_status
):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    def fake_rest_get(table, access_token, *, params=None, range_header=None, count_exact=False):
        if table == "categories":
            return [{"id": cat_id, "user_id": None, "name": "Other", "type": "both", "is_default": True}], None
        return [_sample_row(category_id=cat_id, txn_type=txn_type, payment_method=method, channel=channel)], None

    monkeypatch.setattr("app.services.transaction_service.rest_get", fake_rest_get)
    monkeypatch.setattr(
        "app.services.transaction_service.rest_post",
        lambda table, access_token, *, json_body: [{"id": TXN_ID, **json_body}],
    )

    res = client.post(
        "/api/transactions",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Mapping Test",
            "amount": "150.00",
            "transaction_type": txn_type,
            "category_id": cat_id,
            "transaction_date": "2026-12-10",
            "payment_method": method,
            "transaction_channel": channel,
        },
    )
    assert res.status_code == expected_status
    if expected_status == 400:
        assert res.get_json()["error"]["code"] == "INVALID_PAYMENT_CHANNEL"


def test_create_transaction_rejects_invalid_inputs_and_user_id_injection(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    for bad_payload in [
        # Zero amount
        {
            "title": "Bad",
            "amount": "0",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-10",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
        # Three decimal places
        {
            "title": "Bad",
            "amount": "12.345",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-10",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
        # Invalid type
        {
            "title": "Bad",
            "amount": "100.00",
            "transaction_type": "transfer",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-10",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
        # Arbitrary user_id injection
        {
            "user_id": USER_B,
            "title": "Spoof",
            "amount": "100.00",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-10",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
    ]:
        res = client.post(
            "/api/transactions",
            headers={"Authorization": f"Bearer {token}"},
            json=bad_payload,
        )
        assert res.status_code == 400


def test_create_transaction_rejects_incompatible_category(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    monkeypatch.setattr(
        "app.services.transaction_service.rest_get",
        lambda table, access_token, **kwargs: (
            [{"id": CAT_SALARY, "user_id": None, "name": "Salary", "type": "income", "is_default": True}],
            None,
        ),
    )

    res = client.post(
        "/api/transactions",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Lunch",
            "amount": "250.00",
            "transaction_type": "expense",
            "category_id": CAT_SALARY,
            "transaction_date": "2026-12-10",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
    )
    assert res.status_code == 400
    assert res.get_json()["error"]["code"] == "INCOMPATIBLE_CATEGORY"


def test_patch_recalculates_channel_when_payment_method_changes(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token = make_es256_token(private_key, sub=USER_A)

    state = {"row": _sample_row(payment_method="upi", channel="online")}

    def fake_rest_get(table, access_token, **kwargs):
        return [state["row"]], None

    def fake_rest_patch(table, access_token, *, params, json_body):
        state["row"] = {**state["row"], **json_body}
        return [state["row"]]

    monkeypatch.setattr("app.services.transaction_service.rest_get", fake_rest_get)
    monkeypatch.setattr("app.services.transaction_service.rest_patch", fake_rest_patch)

    # Updating payment_method to cash without passing transaction_channel auto-updates channel to offline
    res = client.patch(
        f"/api/transactions/{TXN_ID}",
        headers={"Authorization": f"Bearer {token}"},
        json={"payment_method": "cash"},
    )
    assert res.status_code == 200
    assert res.get_json()["data"]["payment_method"] == "cash"
    assert res.get_json()["data"]["transaction_channel"] == "offline"

    # Explicit inconsistent channel is still rejected
    bad = client.patch(
        f"/api/transactions/{TXN_ID}",
        headers={"Authorization": f"Bearer {token}"},
        json={"payment_method": "upi", "transaction_channel": "offline"},
    )
    assert bad.status_code == 400
    assert bad.get_json()["error"]["code"] == "INVALID_PAYMENT_CHANNEL"


def test_cross_user_transaction_access_and_delete_return_404(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_b = make_es256_token(private_key, sub=USER_B)

    monkeypatch.setattr("app.services.transaction_service.rest_get", lambda *args, **kwargs: ([], None))
    monkeypatch.setattr("app.services.transaction_service.rest_delete", lambda *args, **kwargs: [])

    assert client.get(f"/api/transactions/{TXN_ID}", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.delete(f"/api/transactions/{TXN_ID}", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404


def test_transactions_require_authentication(client):
    assert client.get("/api/transactions").status_code == 401
    assert client.post("/api/transactions", json={}).status_code == 401
