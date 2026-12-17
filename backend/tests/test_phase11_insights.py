import copy
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import uuid
import pytest
from tests.conftest import make_es256_token
from app.services.insights.context_loader import invalidate_user_insights_cache

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"

CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_SHOPPING = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_RENT = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
CAT_SALARY = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"

CATEGORIES_SEED = [
    {"id": CAT_FOOD, "user_id": None, "name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True},
    {"id": CAT_SHOPPING, "user_id": None, "name": "Shopping", "icon": "shopping-bag", "color": "#8B5CF6", "type": "expense", "is_default": True},
    {"id": CAT_RENT, "user_id": None, "name": "Rent", "icon": "home", "color": "#0284C7", "type": "expense", "is_default": True},
    {"id": CAT_SALARY, "user_id": None, "name": "Salary", "icon": "briefcase", "color": "#16A34A", "type": "income", "is_default": True},
]


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _install_insights_stateful_db(monkeypatch, token_to_user, *, today_val=date(2026, 12, 17)):
    invalidate_user_insights_cache(USER_A)
    invalidate_user_insights_cache(USER_B)

    state = {
        "profiles": {
            USER_A: {"id": USER_A, "full_name": "Aelees Bhuva", "email": "aelees07@gmail.com", "timezone": "Asia/Kolkata"},
            USER_B: {"id": USER_B, "full_name": "Priya Nair", "email": "priya@example.com", "timezone": "Asia/Kolkata"},
        },
        "categories": copy.deepcopy(CATEGORIES_SEED),
        "transactions": [],
        "budgets": [],
        "budget_alerts": [],
        "recurring_transactions": [],
        "financial_insights": [],
        "notification_preferences": [],
    }

    monkeypatch.setattr("app.services.analytics_service._get_today_for_user", lambda _ctx: (today_val, "Asia/Kolkata"))
    monkeypatch.setattr("app.services.budget_service._get_today_for_user", lambda _ctx: (today_val, "Asia/Kolkata"))
    monkeypatch.setattr("app.services.recurring_service._today_in_tz", lambda _tz: today_val)

    def _parse_params(params):
        return list(params.items()) if isinstance(params, dict) else list(params or [])

    def _filter_txns(uid, sd=None, ed=None, ttype=None):
        rows = [t for t in state["transactions"] if t["user_id"] == uid]
        if sd:
            rows = [t for t in rows if t["transaction_date"] >= sd]
        if ed:
            rows = [t for t in rows if t["transaction_date"] <= ed]
        if ttype:
            rows = [t for t in rows if t["transaction_type"] == ttype]
        return rows

    def _fake_get(table, token, *, params=None, range_header=None, count_exact=False):
        uid = token_to_user[token]
        p_list = _parse_params(params)

        if table == "profiles":
            return [state["profiles"][uid]] if uid in state["profiles"] else [], 1
        if table == "categories":
            rows = [c for c in state["categories"] if c.get("is_default") or c.get("user_id") == uid]
            return copy.deepcopy(rows), len(rows)

        rows = [r for r in state.get(table, []) if r.get("user_id") == uid]
        for k, v in p_list:
            if k in ("select", "order", "limit"):
                continue
            if k == "id" and v.startswith("eq."):
                rows = [r for r in rows if r["id"] == v[3:]]
            elif k == "transaction_type" and v.startswith("eq."):
                rows = [r for r in rows if r["transaction_type"] == v[3:]]
            elif k == "transaction_date" and v.startswith("gte."):
                rows = [r for r in rows if r["transaction_date"] >= v[4:]]
            elif k == "transaction_date" and v.startswith("lte."):
                rows = [r for r in rows if r["transaction_date"] <= v[4:]]
            elif k == "is_dismissed" and v.startswith("eq."):
                want = v[3:] == "true"
                rows = [r for r in rows if bool(r.get("is_dismissed")) is want]
            elif k == "status" and v.startswith("eq."):
                rows = [r for r in rows if r.get("status") == v[3:]]

        if range_header and "-" in range_header:
            a, b = range_header.split("-", 1)
            rows = rows[int(a):int(b) + 1]
        return copy.deepcopy(rows), len(rows)

    def _fake_post(table, token, *, json_body):
        uid = token_to_user[token]
        rec = dict(json_body)
        if table == "financial_insights" and rec.get("dedup_key"):
            if any(r["user_id"] == uid and r.get("dedup_key") == rec["dedup_key"] for r in state["financial_insights"]):
                from app.utils.supabase_rest import SupabaseRestError
                raise SupabaseRestError("CONFLICT", "Duplicate dedup_key", 409)
        rec.setdefault("id", str(uuid.uuid4()))
        rec.setdefault("user_id", uid)
        rec.setdefault("is_read", False)
        rec.setdefault("is_dismissed", False)
        rec.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
        state[table].append(rec)
        return [copy.deepcopy(rec)]

    def _fake_patch(table, token, *, params, json_body):
        uid = token_to_user[token]
        p_list = _parse_params(params)
        updated = []
        for row in state[table]:
            if row.get("user_id") != uid:
                continue
            ok = True
            for k, v in p_list:
                if v.startswith("eq.") and str(row.get(k)) != v[3:]:
                    ok = False
            if ok:
                row.update(copy.deepcopy(json_body))
                updated.append(copy.deepcopy(row))
        return updated

    def _fake_rpc(fn_name, token, *, params=None):
        uid = token_to_user[token]
        params = params or {}
        sd = params.get("p_start_date")
        ed = params.get("p_end_date")

        if fn_name == "analytics_totals":
            rows = _filter_txns(uid, sd, ed)
            inc = sum((Decimal(t["amount"]) for t in rows if t["transaction_type"] == "income"), Decimal("0.00"))
            exp = sum((Decimal(t["amount"]) for t in rows if t["transaction_type"] == "expense"), Decimal("0.00"))
            return [{
                "total_income": f"{inc:.2f}",
                "total_expenses": f"{exp:.2f}",
                "income_count": sum(1 for t in rows if t["transaction_type"] == "income"),
                "expense_count": sum(1 for t in rows if t["transaction_type"] == "expense"),
                "total_count": len(rows),
            }]

        if fn_name == "analytics_category_breakdown":
            ttype = params.get("p_type", "expense")
            rows = _filter_txns(uid, sd, ed, ttype)
            grouped = {}
            for t in rows:
                cid = t["category_id"]
                grouped.setdefault(cid, {"amt": Decimal("0.00"), "cnt": 0})
                grouped[cid]["amt"] += Decimal(t["amount"])
                grouped[cid]["cnt"] += 1
            cat_map = {c["id"]: c for c in state["categories"]}
            out = []
            for cid, agg in grouped.items():
                c = cat_map[cid]
                out.append({
                    "category_id": cid,
                    "name": c["name"],
                    "icon": c["icon"],
                    "color": c["color"],
                    "type": c["type"],
                    "total_amount": f"{agg['amt']:.2f}",
                    "transaction_count": agg["cnt"],
                })
            out.sort(key=lambda r: Decimal(r["total_amount"]), reverse=True)
            return out

        if fn_name == "analytics_payment_method_breakdown":
            rows = _filter_txns(uid, sd, ed)
            grouped = {}
            for t in rows:
                pm = t["payment_method"]
                grouped.setdefault(pm, {"inc": Decimal("0.00"), "exp": Decimal("0.00"), "cnt": 0, "exp_cnt": 0})
                if t["transaction_type"] == "income":
                    grouped[pm]["inc"] += Decimal(t["amount"])
                else:
                    grouped[pm]["exp"] += Decimal(t["amount"])
                    grouped[pm]["exp_cnt"] += 1
                grouped[pm]["cnt"] += 1
            return [
                {
                    "payment_method": pm,
                    "income": f"{v['inc']:.2f}",
                    "expenses": f"{v['exp']:.2f}",
                    "total_volume": f"{v['inc'] + v['exp']:.2f}",
                    "transaction_count": v["cnt"],
                    "expense_count": v["exp_cnt"],
                }
                for pm, v in grouped.items()
            ]

        if fn_name == "analytics_channel_breakdown":
            rows = _filter_txns(uid, sd, ed)
            out = []
            for ch in ("online", "offline"):
                sub = [t for t in rows if t["transaction_channel"] == ch]
                inc = sum((Decimal(t["amount"]) for t in sub if t["transaction_type"] == "income"), Decimal("0.00"))
                exp = sum((Decimal(t["amount"]) for t in sub if t["transaction_type"] == "expense"), Decimal("0.00"))
                out.append({
                    "transaction_channel": ch,
                    "income": f"{inc:.2f}",
                    "expenses": f"{exp:.2f}",
                    "total_volume": f"{inc + exp:.2f}",
                    "transaction_count": len(sub),
                    "expense_count": sum(1 for t in sub if t["transaction_type"] == "expense"),
                })
            return out

        if fn_name == "analytics_time_series":
            gran = params.get("p_granularity", "monthly")
            rows = _filter_txns(uid, sd, ed)
            buckets = {}
            for t in rows:
                td = date.fromisoformat(t["transaction_date"])
                if gran == "weekly":
                    b_d = td.fromordinal(td.toordinal() - td.weekday())
                elif gran == "daily":
                    b_d = td
                else:
                    b_d = td.replace(day=1)
                bk = b_d.isoformat()
                buckets.setdefault(bk, {"inc": Decimal("0.00"), "exp": Decimal("0.00"), "cnt": 0})
                if t["transaction_type"] == "income":
                    buckets[bk]["inc"] += Decimal(t["amount"])
                else:
                    buckets[bk]["exp"] += Decimal(t["amount"])
                buckets[bk]["cnt"] += 1
            return [
                {"bucket_start": bk, "income": f"{v['inc']:.2f}", "expenses": f"{v['exp']:.2f}", "transaction_count": v["cnt"]}
                for bk, v in sorted(buckets.items())
            ]

        if fn_name == "budgets_with_spending":
            out = []
            cat_map = {c["id"]: c for c in state["categories"]}
            for b in state["budgets"]:
                if b["user_id"] != uid:
                    continue
                matched = [
                    t for t in _filter_txns(uid, b["start_date"], b["end_date"], "expense")
                    if b["category_id"] is None or t["category_id"] == b["category_id"]
                ]
                spent = sum((Decimal(t["amount"]) for t in matched), Decimal("0.00"))
                c = cat_map.get(b["category_id"]) if b["category_id"] else None
                out.append({
                    **b,
                    "category_name": c["name"] if c else None,
                    "category_icon": c["icon"] if c else None,
                    "category_color": c["color"] if c else None,
                    "spent_amount": f"{spent:.2f}",
                    "transaction_count": len(matched),
                })
            return out

        raise AssertionError(f"Unexpected RPC {fn_name}")

    for mod in (
        "app.services.analytics_service",
        "app.services.budget_service",
        "app.services.recurring_service",
        "app.services.insights.context_loader",
        "app.services.insights.insight_orchestrator",
    ):
        monkeypatch.setattr(f"{mod}.rest_get", _fake_get, raising=False)
        monkeypatch.setattr(f"{mod}.rest_post", _fake_post, raising=False)
        monkeypatch.setattr(f"{mod}.rest_patch", _fake_patch, raising=False)
        monkeypatch.setattr(f"{mod}.rest_rpc", _fake_rpc, raising=False)

    return state


def test_spending_patterns_anomalies_and_recommendations_verified_dataset(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_b = make_es256_token(private_key, sub=USER_B)
    state = _install_insights_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B})

    # Unauthenticated check
    assert client.get("/api/insights").status_code == 401

    # Manually verified dataset for User A:
    # Previous month (Nov 2026): Income = 100,000, Food = 2,000 (2 txns)
    # Current month (Dec 2026): Income = 100,000; Food baseline ~200/txn (10 txns across weekdays), PLUS 1 outlier Food expense = 3,500
    # Wait: Total Dec Food = 10*200 + 3,500 = 5,500 (+175% vs Nov!)
    # Plus recurring Rent = 20,000 (excluded from anomaly detector despite large size!)
    # Total Dec expenses = 25,500 -> Net Savings = 74,500 (74.50% savings rate)
    state["transactions"].extend([
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_SALARY, "title": "Nov Salary", "amount": "100000.00", "transaction_type": "income", "transaction_date": "2026-11-01", "payment_method": "bank_transfer", "transaction_channel": "online", "recurring_transaction_id": None},
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_FOOD, "title": "Nov Food 1", "amount": "1000.00", "transaction_type": "expense", "transaction_date": "2026-11-10", "payment_method": "upi", "transaction_channel": "online", "recurring_transaction_id": None},
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_FOOD, "title": "Nov Food 2", "amount": "1000.00", "transaction_type": "expense", "transaction_date": "2026-11-20", "payment_method": "upi", "transaction_channel": "online", "recurring_transaction_id": None},
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_SALARY, "title": "Dec Salary", "amount": "100000.00", "transaction_type": "income", "transaction_date": "2026-12-01", "payment_method": "bank_transfer", "transaction_channel": "online", "recurring_transaction_id": None},
    ])

    for i in range(10):
        day = 2 + i
        state["transactions"].append({
            "id": str(uuid.uuid4()),
            "user_id": USER_A,
            "category_id": CAT_FOOD,
            "title": f"Lunch #{i+1}",
            "amount": "200.00",
            "transaction_type": "expense",
            "transaction_date": f"2026-12-{day:02d}",
            "payment_method": "upi",
            "transaction_channel": "online",
            "recurring_transaction_id": None,
        })

    outlier_id = str(uuid.uuid4())
    state["transactions"].append({
        "id": outlier_id,
        "user_id": USER_A,
        "category_id": CAT_FOOD,
        "title": "Team Dinner Banquet",
        "amount": "3500.00",
        "transaction_type": "expense",
        "transaction_date": "2026-12-15",
        "payment_method": "credit_card",
        "transaction_channel": "online",
        "recurring_transaction_id": None,
    })

    rec_id = str(uuid.uuid4())
    state["recurring_transactions"].append({
        "id": rec_id,
        "user_id": USER_A,
        "title": "Flat Rent",
        "amount": "20000.00",
        "transaction_type": "expense",
        "category_id": CAT_RENT,
        "payment_method": "net_banking",
        "transaction_channel": "online",
        "recurrence_frequency": "monthly",
        "recurrence_interval": 1,
        "recurrence_unit": "months",
        "start_date": "2026-12-01",
        "status": "active",
    })
    state["transactions"].append({
        "id": str(uuid.uuid4()),
        "user_id": USER_A,
        "category_id": CAT_RENT,
        "title": "Dec Rent",
        "amount": "20000.00",
        "transaction_type": "expense",
        "transaction_date": "2026-12-05",
        "payment_method": "net_banking",
        "transaction_channel": "online",
        "recurring_transaction_id": rec_id,
    })

    # Exceeded budget on Food (limit 4000 vs 5500 spent = 137.50%)
    state["budgets"].append({
        "id": str(uuid.uuid4()),
        "user_id": USER_A,
        "category_id": CAT_FOOD,
        "amount": "4000.00",
        "period": "monthly",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
    })

    # 1. Spending patterns endpoint
    pat_resp = client.get("/api/insights/spending-patterns?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert pat_resp.status_code == 200
    pat_data = pat_resp.get_json()["data"]
    assert pat_data["insufficient_data"] is False
    assert pat_data["sufficient_weekday_history"] is True
    assert pat_data["metrics"]["total_expenses"] == "25500.00"
    assert pat_data["metrics"]["average_daily_spending"] == "1500.00"  # 25500 / 17 days = 1500.00 exact!
    food_trend = next(c for c in pat_data["category_trends"] if c["category_id"] == CAT_FOOD)
    assert food_trend["current_amount"] == "5500.00"
    assert food_trend["previous_amount"] == "2000.00"
    assert food_trend["change_pct"] == 175.0
    assert any("UPI" in p["title"] for p in pat_data["patterns"])
    assert any("online spending is higher" in p["title"] for p in pat_data["patterns"])

    # 2. Anomaly detector: flags outlier Food tx (3500 vs median 200), excludes recurring Rent (20000)!
    anom_resp = client.get("/api/insights/anomalies?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert anom_resp.status_code == 200
    anom_data = anom_resp.get_json()["data"]
    flagged_ids = [a["related_transaction_id"] for a in anom_data["anomalies"]]
    assert outlier_id in flagged_ids
    assert len(flagged_ids) == 1  # Recurring Rent is NOT flagged!

    # 3. Savings & Financial Health
    sav_resp = client.get("/api/insights/savings-analysis?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert sav_resp.status_code == 200
    sav_m = sav_resp.get_json()["data"]["metrics"]
    assert sav_m["net_savings"] == "74500.00"
    assert sav_m["savings_rate"] == "74.50"
    assert sav_m["recurring_burden_pct"] == "78.43"  # 20000 / 25500 = 78.43%

    health_resp = client.get("/api/insights/financial-health?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert health_resp.status_code == 200
    h_data = health_resp.get_json()["data"]
    assert h_data["available"] is True
    # Exact hand-checked score:
    # Savings Rate 74.5% (>=30%) = 30.0
    # Expense-to-Income 25.5% (<=60%) = 20.0
    # Budget Adherence 0% (1/1 exceeded) = 0.0
    # Recurring Burden 78.43% (>75%) = 0.0
    # Consistency 2/2 months = 15.0 -> Total = 65!
    assert h_data["score"] == 65
    assert "credit" in h_data["disclaimer"].lower()

    # 4. Smart Recommendations & Full Overview Persistence + Deduplication
    ov1 = client.get("/api/insights?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert ov1.status_code == 200
    ov1_data = ov1.get_json()["data"]
    recs = ov1_data["recommendations"]["recommendations"]
    assert any("Food" in r["title"] for r in recs)
    assert any("recurring" in r["title"].lower() for r in recs)

    saved_count_after_1 = len(state["financial_insights"])
    assert saved_count_after_1 > 0

    # Calling /api/insights again does NOT duplicate persisted rows!
    ov2 = client.get("/api/insights?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert ov2.status_code == 200
    assert len(state["financial_insights"]) == saved_count_after_1

    # Mark read & dismiss & cross-user isolation
    first_insight_id = state["financial_insights"][0]["id"]
    assert client.patch(f"/api/insights/{first_insight_id}/read", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.patch(f"/api/insights/{first_insight_id}/dismiss", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404

    assert client.patch(f"/api/insights/{first_insight_id}/read", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    assert client.patch(f"/api/insights/{first_insight_id}/dismiss", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    active_ids = [r["id"] for r in client.get("/api/insights?period=this_month", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]["history"]]
    assert first_insight_id not in active_ids


def test_insufficient_data_zero_income_and_negative_savings_safety(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    state = _install_insights_stateful_db(monkeypatch, {token_a: USER_A})

    # 1. Empty history -> insufficient_data everywhere, Financial Health score = None
    ov_empty = client.get("/api/insights?period=this_month", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]
    assert ov_empty["spending_patterns"]["insufficient_data"] is True
    assert ov_empty["anomalies"]["insufficient_data"] is True
    assert ov_empty["financial_health"]["available"] is False
    assert ov_empty["financial_health"]["score"] is None

    # 2. Zero income + 2 expenses (< 14d / < 10 txns) -> no weekday hallucination, zero_income & negative_savings handled safely
    state["transactions"].extend([
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_FOOD, "title": "Snack", "amount": "150.00", "transaction_type": "expense", "transaction_date": "2026-12-16", "payment_method": "cash", "transaction_channel": "offline", "recurring_transaction_id": None},
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_SHOPPING, "title": "Book", "amount": "450.00", "transaction_type": "expense", "transaction_date": "2026-12-17", "payment_method": "upi", "transaction_channel": "online", "recurring_transaction_id": None},
    ])
    invalidate_user_insights_cache(USER_A)

    pat_small = client.get("/api/insights/spending-patterns?period=this_month", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]
    assert pat_small["sufficient_weekday_history"] is False
    assert pat_small["metrics"]["highest_spending_weekday"] is None

    sav_zero = client.get("/api/insights/savings-analysis?period=this_month", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]
    assert sav_zero["metrics"]["zero_income"] is True
    assert sav_zero["metrics"]["negative_savings"] is True
    assert sav_zero["metrics"]["net_savings"] == "-600.00"
    assert sav_zero["metrics"]["expense_to_income_ratio"] is None

    # 3. Deficit with positive income: Income 1000, Expenses 1500 -> Net Savings -500 (-50.00% savings rate)
    state["transactions"].extend([
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_SALARY, "title": "Freelance", "amount": "1000.00", "transaction_type": "income", "transaction_date": "2026-12-16", "payment_method": "upi", "transaction_channel": "online", "recurring_transaction_id": None},
        {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_SHOPPING, "title": "Shoes", "amount": "900.00", "transaction_type": "expense", "transaction_date": "2026-12-17", "payment_method": "upi", "transaction_channel": "online", "recurring_transaction_id": None},
    ])
    invalidate_user_insights_cache(USER_A)

    sav_def = client.get("/api/insights/savings-analysis?period=this_month", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]
    assert sav_def["metrics"]["zero_income"] is False
    assert sav_def["metrics"]["negative_savings"] is True
    assert sav_def["metrics"]["net_savings"] == "-500.00"
    assert sav_def["metrics"]["savings_rate"] == "-50.00"
    assert any("exceeded your income" in o["title"] for o in sav_def["observations"])
