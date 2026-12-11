from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import uuid
import pytest
from tests.conftest import make_es256_token
from app.utils.supabase_rest import SupabaseRestError

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"

CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_SHOPPING = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_SALARY = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

CATEGORIES_SEED = {
    CAT_FOOD: {"id": CAT_FOOD, "user_id": None, "name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True},
    CAT_SHOPPING: {"id": CAT_SHOPPING, "user_id": None, "name": "Shopping", "icon": "shopping-bag", "color": "#DB2777", "type": "expense", "is_default": True},
    CAT_SALARY: {"id": CAT_SALARY, "user_id": None, "name": "Salary", "icon": "briefcase", "color": "#16A34A", "type": "income", "is_default": True},
}


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _install_stateful_db(monkeypatch, token_to_user, *, fixed_today=date(2026, 12, 11)):
    """Stateful multi-user in-memory simulator mimicking PostgreSQL + RLS + SQL RPCs."""
    state = {
        "budgets": [],
        "transactions": [],
        "budget_alerts": [],
        "notification_preferences": {
            USER_A: {"id": str(uuid.uuid4()), "user_id": USER_A, "budget_alerts_enabled": True},
            USER_B: {"id": str(uuid.uuid4()), "user_id": USER_B, "budget_alerts_enabled": True},
        },
    }

    monkeypatch.setattr(
        "app.services.budget_service._get_today_for_user",
        lambda _ctx: (fixed_today, "Asia/Kolkata"),
    )

    def _apply_filters(rows, params, uid_field="user_id", uid=None):
        p_list = list(params.items()) if isinstance(params, dict) else list(params or [])
        out = [r for r in rows if (uid is None or r.get(uid_field) == uid)]
        for k, v in p_list:
            if k in ("select", "order"):
                continue
            if k == "id":
                if v.startswith("eq."):
                    out = [r for r in out if r["id"] == v[3:]]
                elif v.startswith("neq."):
                    out = [r for r in out if r["id"] != v[4:]]
            elif k == "user_id" and v.startswith("eq."):
                out = [r for r in out if r["user_id"] == v[3:]]
            elif k == "budget_id" and v.startswith("eq."):
                out = [r for r in out if r["budget_id"] == v[3:]]
            elif k == "category_id":
                if v == "is.null":
                    out = [r for r in out if r.get("category_id") is None]
                elif v.startswith("eq."):
                    out = [r for r in out if r.get("category_id") == v[3:]]
            elif k == "transaction_type" and v.startswith("eq."):
                out = [r for r in out if r["transaction_type"] == v[3:]]
            elif k == "is_read" and v.startswith("eq."):
                want = v[3:] == "true"
                out = [r for r in out if bool(r.get("is_read")) is want]
            elif k == "start_date" and v.startswith("lte."):
                out = [r for r in out if r["start_date"] <= v[4:]]
            elif k == "end_date" and v.startswith("gte."):
                out = [r for r in out if r["end_date"] >= v[4:]]
            elif k == "transaction_date":
                if v.startswith("gte."):
                    out = [r for r in out if r["transaction_date"] >= v[4:]]
                elif v.startswith("lte."):
                    out = [r for r in out if r["transaction_date"] <= v[4:]]
        return out

    def fake_rest_get(table, access_token, *, params=None, range_header=None, count_exact=False):
        uid = token_to_user[access_token]
        if table == "categories":
            rows = _apply_filters(list(CATEGORIES_SEED.values()), params, uid_field="user_id", uid=None)
            rows = [c for c in rows if c["is_default"] or c["user_id"] == uid]
            return rows, len(rows)

        if table == "notification_preferences":
            pref = state["notification_preferences"].get(uid)
            return ([pref] if pref else []), (1 if pref else 0)

        if table == "transactions":
            rows = _apply_filters(state["transactions"], params, uid=uid)
            enriched = [
                {**r, "category": CATEGORIES_SEED.get(r["category_id"])}
                for r in sorted(rows, key=lambda x: x["transaction_date"], reverse=True)
            ]
            return enriched, len(enriched)

        if table == "budgets":
            rows = _apply_filters(state["budgets"], params, uid=uid)
            return rows, len(rows)

        if table == "budget_alerts":
            rows = _apply_filters(state["budget_alerts"], params, uid=uid)
            rows = sorted(rows, key=lambda x: (x["is_read"], x["created_at"]), reverse=False)
            total = len(rows)
            if range_header and "-" in range_header:
                s, e = range_header.split("-", 1)
                rows = rows[int(s) : int(e) + 1]
            return rows, total

        raise AssertionError(f"Unexpected rest_get table: {table}")

    def fake_rest_post(table, access_token, *, json_body):
        uid = token_to_user[access_token]
        if table == "budgets":
            # Enforce overlap constraint like PostgreSQL trigger
            for b in state["budgets"]:
                if (
                    b["user_id"] == uid
                    and b["category_id"] == json_body.get("category_id")
                    and b["start_date"] <= json_body["end_date"]
                    and b["end_date"] >= json_body["start_date"]
                ):
                    raise SupabaseRestError("OVERLAPPING_BUDGET", "Overlapping budget.", 409)
            rec = {
                "id": str(uuid.uuid4()),
                "user_id": uid,
                "category_id": json_body.get("category_id"),
                "amount": str(json_body["amount"]),
                "period": json_body["period"],
                "start_date": json_body["start_date"],
                "end_date": json_body["end_date"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            state["budgets"].append(rec)
            return [rec]

        if table == "transactions":
            rec = {
                "id": str(uuid.uuid4()),
                **json_body,
                "user_id": uid,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            state["transactions"].append(rec)
            return [rec]

        if table == "budget_alerts":
            for a in state["budget_alerts"]:
                if (
                    a["budget_id"] == json_body["budget_id"]
                    and a["threshold_pct"] == json_body["threshold_pct"]
                    and a["period_start"] == json_body["period_start"]
                    and a["period_end"] == json_body["period_end"]
                ):
                    raise SupabaseRestError("CONFLICT", "Duplicate alert.", 409)
            rec = {
                "id": str(uuid.uuid4()),
                **json_body,
                "user_id": uid,
                "is_read": False,
                "read_at": None,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            state["budget_alerts"].append(rec)
            return [rec]

        raise AssertionError(f"Unexpected rest_post table: {table}")

    def fake_rest_patch(table, access_token, *, params, json_body):
        uid = token_to_user[access_token]
        if table == "notification_preferences":
            pref = state["notification_preferences"].setdefault(uid, {"id": str(uuid.uuid4()), "user_id": uid})
            pref.update(json_body)
            return [pref]

        rows = _apply_filters(state[table], params, uid=uid)
        updated = []
        for r in rows:
            r.update(json_body)
            r["updated_at"] = datetime.now(timezone.utc).isoformat()
            updated.append(r)
        return updated

    def fake_rest_delete(table, access_token, *, params):
        uid = token_to_user[access_token]
        matches = _apply_filters(state[table], params, uid=uid)
        match_ids = {m["id"] for m in matches}
        state[table] = [r for r in state[table] if r["id"] not in match_ids]
        if table == "budgets":
            state["budget_alerts"] = [a for a in state["budget_alerts"] if a["budget_id"] not in match_ids]
        return matches

    def fake_rest_rpc(function_name, access_token, *, params=None):
        uid = token_to_user[access_token]
        params = params or {}
        if function_name == "budgets_with_spending":
            out = []
            for b in state["budgets"]:
                if b["user_id"] != uid:
                    continue
                if params.get("p_period") and b["period"] != params["p_period"]:
                    continue
                if params.get("p_category_id") and b["category_id"] != params["p_category_id"]:
                    continue
                if params.get("p_start_date") and b["end_date"] < params["p_start_date"]:
                    continue
                if params.get("p_end_date") and b["start_date"] > params["p_end_date"]:
                    continue

                matching_txns = [
                    t
                    for t in state["transactions"]
                    if t["user_id"] == uid
                    and t["transaction_type"] == "expense"
                    and b["start_date"] <= t["transaction_date"] <= b["end_date"]
                    and (b["category_id"] is None or t["category_id"] == b["category_id"])
                ]
                spent = sum((Decimal(str(t["amount"])) for t in matching_txns), Decimal("0.00"))
                cat = CATEGORIES_SEED.get(b["category_id"]) if b["category_id"] else None
                out.append(
                    {
                        **b,
                        "category_name": cat["name"] if cat else None,
                        "category_icon": cat["icon"] if cat else None,
                        "category_color": cat["color"] if cat else None,
                        "spent_amount": str(spent.quantize(Decimal("0.01"))),
                        "transaction_count": len(matching_txns),
                    }
                )
            return out

        if function_name == "analytics_time_series":
            start_d = params.get("p_start_date")
            end_d = params.get("p_end_date")
            buckets = {}
            for t in state["transactions"]:
                if t["user_id"] != uid:
                    continue
                if start_d and t["transaction_date"] < start_d:
                    continue
                if end_d and t["transaction_date"] > end_d:
                    continue
                m_key = f"{t['transaction_date'][:7]}-01"
                if m_key not in buckets:
                    buckets[m_key] = {"income": Decimal("0.00"), "expenses": Decimal("0.00"), "count": 0}
                if t["transaction_type"] == "income":
                    buckets[m_key]["income"] += Decimal(str(t["amount"]))
                else:
                    buckets[m_key]["expenses"] += Decimal(str(t["amount"]))
                buckets[m_key]["count"] += 1
            return [
                {
                    "bucket_start": k,
                    "income": str(v["income"].quantize(Decimal("0.01"))),
                    "expenses": str(v["expenses"].quantize(Decimal("0.01"))),
                    "transaction_count": v["count"],
                }
                for k, v in sorted(buckets.items())
            ]

        raise AssertionError(f"Unexpected RPC: {function_name}")

    for mod in ("app.services.budget_service", "app.services.transaction_service"):
        monkeypatch.setattr(f"{mod}.rest_get", fake_rest_get, raising=False)
        monkeypatch.setattr(f"{mod}.rest_post", fake_rest_post, raising=False)
        monkeypatch.setattr(f"{mod}.rest_patch", fake_rest_patch, raising=False)
        monkeypatch.setattr(f"{mod}.rest_delete", fake_rest_delete, raising=False)
        monkeypatch.setattr(f"{mod}.rest_rpc", fake_rest_rpc, raising=False)

    return state


def test_budget_crud_zero_spend_income_exclusion_and_overall_vs_category_no_double_counting(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    _install_stateful_db(monkeypatch, {token_a: USER_A})
    headers = {"Authorization": f"Bearer {token_a}"}

    # 1. Create Overall Monthly Budget (₹20,000.00) & Food Category Monthly Budget (₹5,000.00)
    res_overall = client.post(
        "/api/budgets",
        headers=headers,
        json={
            "budget_type": "overall",
            "amount": "20000.00",
            "period": "monthly",
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
        },
    )
    assert res_overall.status_code == 201
    overall = res_overall.get_json()["data"]
    assert overall["spent_amount"] == "0.00"
    assert overall["utilization_pct"] == "0.00"
    assert overall["status"] == "healthy"

    res_food = client.post(
        "/api/budgets",
        headers=headers,
        json={
            "budget_type": "category",
            "category_id": CAT_FOOD,
            "amount": "5000.00",
            "period": "monthly",
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
        },
    )
    assert res_food.status_code == 201
    food_budget_id = res_food.get_json()["data"]["id"]

    # 2. Record an INCOME transaction of ₹75,000 -> MUST BE EXCLUDED from expense budgets
    res_inc = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "December Salary",
            "amount": "75000.00",
            "transaction_type": "income",
            "category_id": CAT_SALARY,
            "transaction_date": "2026-12-02",
            "payment_method": "bank_transfer",
            "transaction_channel": "online",
        },
    )
    assert res_inc.status_code == 201

    # 3. Record Food Expense ₹3,500.00 (70% of Food budget) and Shopping Expense ₹1,500.00
    res_exp_food = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Groceries",
            "amount": "3500.00",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-05",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
    )
    assert res_exp_food.status_code == 201

    res_exp_shop = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Shoes",
            "amount": "1500.00",
            "transaction_type": "expense",
            "category_id": CAT_SHOPPING,
            "transaction_date": "2026-12-06",
            "payment_method": "debit_card",
            "transaction_channel": "online",
        },
    )
    assert res_exp_shop.status_code == 201

    # Check Food budget: 3500 / 5000 = 70.00% -> warning
    food_b = client.get(f"/api/budgets/{food_budget_id}", headers=headers).get_json()["data"]
    assert food_b["spent_amount"] == "3500.00"
    assert food_b["remaining_amount"] == "1500.00"
    assert food_b["utilization_pct"] == "70.00"
    assert food_b["status"] == "warning"

    # Check Summary: Total Budget = ₹20,000 (overall), Total Spent = ₹5,000 (NOT double-counted as ₹8,500!)
    summary = client.get("/api/budgets/summary", headers=headers).get_json()["data"]
    assert summary["total_budget"] == "20000.00"
    assert summary["total_spent"] == "5000.00"
    assert summary["remaining_amount"] == "15000.00"
    assert summary["utilization_percentage"] == "25.00"
    assert summary["active_budgets_count"] == 2
    assert summary["exceeded_budgets_count"] == 0

    # Update Food budget amount to ₹6,000 -> utilization drops to 58.33% (healthy)
    upd = client.patch(f"/api/budgets/{food_budget_id}", headers=headers, json={"amount": "6000.00"})
    assert upd.status_code == 200
    assert upd.get_json()["data"]["utilization_pct"] == "58.33"
    assert upd.get_json()["data"]["status"] == "healthy"

    # Delete Food budget -> succeeds cleanly
    d_res = client.delete(f"/api/budgets/{food_budget_id}", headers=headers)
    assert d_res.status_code == 200
    assert client.get(f"/api/budgets/{food_budget_id}", headers=headers).status_code == 404


def test_transaction_edit_category_change_date_change_delete_and_alerts_deduplication(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    _install_stateful_db(monkeypatch, {token_a: USER_A})
    headers = {"Authorization": f"Bearer {token_a}"}

    # Weekly Food budget: ₹1,000 (Dec 07 - Dec 13) + Monthly Shopping budget: ₹2,000 (Dec 01 - Dec 31)
    food_b = client.post(
        "/api/budgets",
        headers=headers,
        json={
            "budget_type": "category",
            "category_id": CAT_FOOD,
            "amount": "1000.00",
            "period": "weekly",
            "start_date": "2026-12-07",
            "end_date": "2026-12-13",
        },
    ).get_json()["data"]

    shop_b = client.post(
        "/api/budgets",
        headers=headers,
        json={
            "budget_type": "category",
            "category_id": CAT_SHOPPING,
            "amount": "2000.00",
            "period": "monthly",
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
        },
    ).get_json()["data"]

    # Add Food expense ₹920.00 -> crosses 70% AND 90% -> critical + 2 alerts created
    txn = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Dinner",
            "amount": "920.00",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-08",
            "payment_method": "upi",
            "transaction_channel": "online",
        },
    ).get_json()["data"]

    alerts_1 = client.get("/api/budgets/alerts", headers=headers).get_json()["data"]
    assert len(alerts_1["alerts"]) == 2
    assert {a["threshold_pct"] for a in alerts_1["alerts"]} == {70, 90}

    # Polling alerts multiple times MUST NOT duplicate alerts
    alerts_2 = client.get("/api/budgets/alerts", headers=headers).get_json()["data"]
    assert len(alerts_2["alerts"]) == 2

    # Edit transaction amount to ₹1,300.00 -> budget exceeded by ₹300.00 -> 100% alert added (total 3 alerts, no duplicates!)
    client.patch(f"/api/transactions/{txn['id']}", headers=headers, json={"amount": "1300.00"})
    food_after_exceed = client.get(f"/api/budgets/{food_b['id']}", headers=headers).get_json()["data"]
    assert food_after_exceed["status"] == "exceeded"
    assert food_after_exceed["exceeded_amount"] == "300.00"
    assert food_after_exceed["remaining_amount"] == "-300.00"

    alerts_3 = client.get("/api/budgets/alerts", headers=headers).get_json()["data"]
    assert [a["threshold_pct"] for a in sorted(alerts_3["alerts"], key=lambda x: x["threshold_pct"])] == [70, 90, 100]

    # Mark one alert read
    alert_id = alerts_3["alerts"][0]["id"]
    mark_res = client.patch(f"/api/budgets/alerts/{alert_id}/read", headers=headers)
    assert mark_res.status_code == 200
    assert mark_res.get_json()["data"]["is_read"] is True

    # Change transaction category from Food -> Shopping:
    # Food drops to ₹0 (alerts cleared), Shopping jumps to ₹1,300 (65% healthy)
    client.patch(f"/api/transactions/{txn['id']}", headers=headers, json={"category_id": CAT_SHOPPING})
    food_after_cat_move = client.get(f"/api/budgets/{food_b['id']}", headers=headers).get_json()["data"]
    shop_after_cat_move = client.get(f"/api/budgets/{shop_b['id']}", headers=headers).get_json()["data"]
    assert food_after_cat_move["spent_amount"] == "0.00"
    assert shop_after_cat_move["spent_amount"] == "1300.00"
    assert client.get("/api/budgets/alerts", headers=headers).get_json()["data"]["alerts"] == []

    # Change transaction date outside Shopping Dec window (2026-11-25) -> Shopping drops to ₹0
    client.patch(f"/api/transactions/{txn['id']}", headers=headers, json={"transaction_date": "2026-11-25"})
    assert client.get(f"/api/budgets/{shop_b['id']}", headers=headers).get_json()["data"]["spent_amount"] == "0.00"

    # Move date back inside Dec and then DELETE transaction -> Shopping rises then resets to ₹0
    client.patch(f"/api/transactions/{txn['id']}", headers=headers, json={"transaction_date": "2026-12-10"})
    assert client.get(f"/api/budgets/{shop_b['id']}", headers=headers).get_json()["data"]["spent_amount"] == "1300.00"
    client.delete(f"/api/transactions/{txn['id']}", headers=headers)
    assert client.get(f"/api/budgets/{shop_b['id']}", headers=headers).get_json()["data"]["spent_amount"] == "0.00"


def test_budget_validation_overlap_alert_toggle_and_cross_user_isolation(client, ec_keypair, monkeypatch):
    # Unauthenticated access rejected
    assert client.get("/api/budgets").status_code == 401
    assert client.get("/api/budgets/summary").status_code == 401
    assert client.get("/api/budgets/alerts").status_code == 401

    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_b = make_es256_token(private_key, sub=USER_B)
    _install_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B})
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Reject income category on category budget
    bad_cat = client.post(
        "/api/budgets",
        headers=headers_a,
        json={
            "budget_type": "category",
            "category_id": CAT_SALARY,
            "amount": "5000.00",
            "period": "monthly",
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
        },
    )
    assert bad_cat.status_code == 400
    assert bad_cat.get_json()["error"]["code"] == "INCOMPATIBLE_CATEGORY"

    # Reject invalid amount, bad dates, and user_id spoofing
    for bad_body in [
        {"budget_type": "overall", "amount": "0", "period": "monthly", "start_date": "2026-12-01", "end_date": "2026-12-31"},
        {"budget_type": "overall", "amount": "100.123", "period": "monthly", "start_date": "2026-12-01", "end_date": "2026-12-31"},
        {"budget_type": "overall", "amount": "1000.00", "period": "custom", "start_date": "2026-12-20", "end_date": "2026-12-10"},
        {"user_id": USER_B, "budget_type": "overall", "amount": "1000.00", "period": "monthly", "start_date": "2026-12-01", "end_date": "2026-12-31"},
    ]:
        assert client.post("/api/budgets", headers=headers_a, json=bad_body).status_code == 400

    # Create quarterly budget + verify overlapping budget returns 409 OVERLAPPING_BUDGET
    b_res = client.post(
        "/api/budgets",
        headers=headers_a,
        json={
            "budget_type": "category",
            "category_id": CAT_FOOD,
            "amount": "1000.00",
            "period": "quarterly",
            "start_date": "2026-10-01",
            "end_date": "2026-12-31",
        },
    )
    assert b_res.status_code == 201
    budget_a_id = b_res.get_json()["data"]["id"]

    overlap = client.post(
        "/api/budgets",
        headers=headers_a,
        json={
            "budget_type": "category",
            "category_id": CAT_FOOD,
            "amount": "500.00",
            "period": "custom",
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
        },
    )
    assert overlap.status_code == 409
    assert overlap.get_json()["error"]["code"] == "OVERLAPPING_BUDGET"

    # Cross-user isolation: USER_B cannot view, progress-check, patch, or delete USER_A's budget
    assert client.get(f"/api/budgets/{budget_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/budgets/{budget_a_id}/progress", headers=headers_b).status_code == 404
    assert client.patch(f"/api/budgets/{budget_a_id}", headers=headers_b, json={"amount": "200.00"}).status_code == 404
    assert client.delete(f"/api/budgets/{budget_a_id}", headers=headers_b).status_code == 404

    # Disable budget alerts preference -> spending at 80% does NOT create alert
    pref_res = client.patch(
        "/api/budgets/alerts/preferences",
        headers=headers_a,
        json={"budget_alerts_enabled": False},
    )
    assert pref_res.status_code == 200
    assert pref_res.get_json()["data"]["budget_alerts_enabled"] is False

    client.post(
        "/api/transactions",
        headers=headers_a,
        json={
            "title": "Paused Alert Meal",
            "amount": "800.00",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "transaction_date": "2026-12-09",
            "payment_method": "cash",
            "transaction_channel": "offline",
        },
    )
    alerts_paused = client.get("/api/budgets/alerts", headers=headers_a).get_json()["data"]
    assert alerts_paused["budget_alerts_enabled"] is False
    assert alerts_paused["alerts"] == []
