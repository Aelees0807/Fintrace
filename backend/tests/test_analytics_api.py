from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from types import SimpleNamespace
import pytest
from tests.conftest import make_es256_token

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"

CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_TRAVEL = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_SALARY = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
CAT_FREELANCE = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"

CATEGORIES_META = {
    CAT_FOOD: {"name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense"},
    CAT_TRAVEL: {"name": "Travel", "icon": "plane", "color": "#0284C7", "type": "expense"},
    CAT_SALARY: {"name": "Salary", "icon": "briefcase", "color": "#16A34A", "type": "income"},
    CAT_FREELANCE: {"name": "Freelancing", "icon": "laptop", "color": "#0D9488", "type": "income"},
}


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _install_ledger_rpc_mock(monkeypatch, transactions, token_to_user, *, fixed_today=date(2026, 12, 10)):
    """Simulate SQL SECURITY INVOKER RPC execution isolated strictly by caller JWT."""
    monkeypatch.setattr(
        "app.services.analytics_service._get_today_for_user",
        lambda _ctx: (fixed_today, "Asia/Kolkata"),
    )

    def _filtered_rows(access_token, start_date_str, end_date_str):
        uid = token_to_user[access_token]
        start_d = date.fromisoformat(start_date_str) if start_date_str else None
        end_d = date.fromisoformat(end_date_str) if end_date_str else None
        out = []
        for t in transactions:
            if t["user_id"] != uid:
                continue
            d = date.fromisoformat(t["transaction_date"])
            if start_d and d < start_d:
                continue
            if end_d and d > end_d:
                continue
            out.append(t)
        return out

    def fake_rest_rpc(function_name, access_token, *, params=None):
        params = params or {}
        rows = _filtered_rows(access_token, params.get("p_start_date"), params.get("p_end_date"))

        if function_name == "analytics_totals":
            inc = sum((Decimal(r["amount"]) for r in rows if r["transaction_type"] == "income"), Decimal("0.00"))
            exp = sum((Decimal(r["amount"]) for r in rows if r["transaction_type"] == "expense"), Decimal("0.00"))
            return [
                {
                    "total_income": str(inc.quantize(Decimal("0.01"))),
                    "total_expenses": str(exp.quantize(Decimal("0.01"))),
                    "income_count": sum(1 for r in rows if r["transaction_type"] == "income"),
                    "expense_count": sum(1 for r in rows if r["transaction_type"] == "expense"),
                    "total_count": len(rows),
                }
            ]

        if function_name == "analytics_time_series":
            gran = params.get("p_granularity", "monthly")
            buckets = {}
            for r in rows:
                d = date.fromisoformat(r["transaction_date"])
                if gran == "daily":
                    b = d
                elif gran == "weekly":
                    b = d - timedelta(days=d.weekday())
                elif gran == "yearly":
                    b = date(d.year, 1, 1)
                else:
                    b = date(d.year, d.month, 1)
                b_key = b.isoformat()
                if b_key not in buckets:
                    buckets[b_key] = {"income": Decimal("0.00"), "expenses": Decimal("0.00"), "count": 0}
                if r["transaction_type"] == "income":
                    buckets[b_key]["income"] += Decimal(r["amount"])
                else:
                    buckets[b_key]["expenses"] += Decimal(r["amount"])
                buckets[b_key]["count"] += 1
            return [
                {
                    "bucket_start": k,
                    "income": str(v["income"].quantize(Decimal("0.01"))),
                    "expenses": str(v["expenses"].quantize(Decimal("0.01"))),
                    "transaction_count": v["count"],
                }
                for k, v in sorted(buckets.items())
            ]

        if function_name == "analytics_category_breakdown":
            txn_type = params.get("p_type", "expense")
            grouped = {}
            for r in rows:
                if r["transaction_type"] != txn_type:
                    continue
                cid = r["category_id"]
                if cid not in grouped:
                    meta = CATEGORIES_META[cid]
                    grouped[cid] = {
                        "category_id": cid,
                        "name": meta["name"],
                        "icon": meta["icon"],
                        "color": meta["color"],
                        "type": meta["type"],
                        "total_amount": Decimal("0.00"),
                        "transaction_count": 0,
                    }
                grouped[cid]["total_amount"] += Decimal(r["amount"])
                grouped[cid]["transaction_count"] += 1
            res = sorted(grouped.values(), key=lambda x: (-x["total_amount"], x["name"]))
            return [{**item, "total_amount": str(item["total_amount"].quantize(Decimal("0.01")))} for item in res]

        if function_name == "analytics_payment_method_breakdown":
            grouped = {}
            for r in rows:
                pm = r["payment_method"]
                if pm not in grouped:
                    grouped[pm] = {
                        "payment_method": pm,
                        "income": Decimal("0.00"),
                        "expenses": Decimal("0.00"),
                        "total_volume": Decimal("0.00"),
                        "income_count": 0,
                        "expense_count": 0,
                        "transaction_count": 0,
                    }
                amt = Decimal(r["amount"])
                if r["transaction_type"] == "income":
                    grouped[pm]["income"] += amt
                    grouped[pm]["income_count"] += 1
                else:
                    grouped[pm]["expenses"] += amt
                    grouped[pm]["expense_count"] += 1
                grouped[pm]["total_volume"] += amt
                grouped[pm]["transaction_count"] += 1
            return [
                {
                    **v,
                    "income": str(v["income"].quantize(Decimal("0.01"))),
                    "expenses": str(v["expenses"].quantize(Decimal("0.01"))),
                    "total_volume": str(v["total_volume"].quantize(Decimal("0.01"))),
                }
                for v in sorted(grouped.values(), key=lambda x: -x["total_volume"])
            ]

        if function_name == "analytics_channel_breakdown":
            grouped = {}
            for r in rows:
                ch = r["transaction_channel"]
                if ch not in grouped:
                    grouped[ch] = {
                        "transaction_channel": ch,
                        "income": Decimal("0.00"),
                        "expenses": Decimal("0.00"),
                        "total_volume": Decimal("0.00"),
                        "income_count": 0,
                        "expense_count": 0,
                        "transaction_count": 0,
                    }
                amt = Decimal(r["amount"])
                if r["transaction_type"] == "income":
                    grouped[ch]["income"] += amt
                    grouped[ch]["income_count"] += 1
                else:
                    grouped[ch]["expenses"] += amt
                    grouped[ch]["expense_count"] += 1
                grouped[ch]["total_volume"] += amt
                grouped[ch]["transaction_count"] += 1
            return [
                {
                    **v,
                    "income": str(v["income"].quantize(Decimal("0.01"))),
                    "expenses": str(v["expenses"].quantize(Decimal("0.01"))),
                    "total_volume": str(v["total_volume"].quantize(Decimal("0.01"))),
                }
                for v in grouped.values()
            ]

        raise AssertionError(f"Unexpected RPC call: {function_name}")

    monkeypatch.setattr("app.services.analytics_service.rest_rpc", fake_rest_rpc)


SAMPLE_TRANSACTIONS = [
    # USER_A — December 2026 (up to 2026-12-10)
    # Income: 75000.10 + 12500.20 = 87500.30 (precision test: .10 + .20 = .30!)
    {
        "user_id": USER_A,
        "transaction_type": "income",
        "category_id": CAT_SALARY,
        "amount": "75000.10",
        "transaction_date": "2026-12-01",
        "payment_method": "bank_transfer",
        "transaction_channel": "online",
    },
    {
        "user_id": USER_A,
        "transaction_type": "income",
        "category_id": CAT_FREELANCE,
        "amount": "12500.20",
        "transaction_date": "2026-12-05",
        "payment_method": "upi",
        "transaction_channel": "online",
    },
    # Expenses in Dec 2026: 12000.55 + 3000.45 + 5000.00 = 20001.00
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_FOOD,
        "amount": "12000.55",
        "transaction_date": "2026-12-03",
        "payment_method": "upi",
        "transaction_channel": "online",
    },
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_FOOD,
        "amount": "3000.45",
        "transaction_date": "2026-12-07",
        "payment_method": "cash",
        "transaction_channel": "offline",
    },
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_TRAVEL,
        "amount": "5000.00",
        "transaction_date": "2026-12-09",
        "payment_method": "credit_card",
        "transaction_channel": "online",
    },
    # USER_A — Future transaction (2026-12-25) that MUST NEVER be included in this_month / all_time <= today
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_FOOD,
        "amount": "99999.99",
        "transaction_date": "2026-12-25",
        "payment_method": "upi",
        "transaction_channel": "online",
    },
    # USER_A — November 2026 (Previous month comparison): Income 70000.00, Expense 40000.00 (Food 25000, Travel 15000)
    {
        "user_id": USER_A,
        "transaction_type": "income",
        "category_id": CAT_SALARY,
        "amount": "70000.00",
        "transaction_date": "2026-11-01",
        "payment_method": "bank_transfer",
        "transaction_channel": "online",
    },
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_FOOD,
        "amount": "25000.00",
        "transaction_date": "2026-11-12",
        "payment_method": "upi",
        "transaction_channel": "online",
    },
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_TRAVEL,
        "amount": "15000.00",
        "transaction_date": "2026-11-20",
        "payment_method": "debit_card",
        "transaction_channel": "online",
    },
    # USER_A — October 2026 (Negative savings month: Income 10000.00, Expense 14000.00 -> Savings -4000.00)
    {
        "user_id": USER_A,
        "transaction_type": "income",
        "category_id": CAT_SALARY,
        "amount": "10000.00",
        "transaction_date": "2026-10-01",
        "payment_method": "bank_transfer",
        "transaction_channel": "online",
    },
    {
        "user_id": USER_A,
        "transaction_type": "expense",
        "category_id": CAT_TRAVEL,
        "amount": "14000.00",
        "transaction_date": "2026-10-15",
        "payment_method": "other",
        "transaction_channel": "offline",
    },
    # USER_B — Isolated user data (must never leak to USER_A)
    {
        "user_id": USER_B,
        "transaction_type": "income",
        "category_id": CAT_SALARY,
        "amount": "500000.00",
        "transaction_date": "2026-12-02",
        "payment_method": "bank_transfer",
        "transaction_channel": "online",
    },
]


def test_summary_exact_decimal_precision_comparison_and_future_exclusion(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_b = make_es256_token(private_key, sub=USER_B)
    _install_ledger_rpc_mock(monkeypatch, SAMPLE_TRANSACTIONS, {token_a: USER_A, token_b: USER_B})

    res = client.get("/api/analytics/summary?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert res.status_code == 200
    data = res.get_json()["data"]

    # Manual check for Dec 2026 (excluding Dec 25 future txn and USER_B):
    # Income: 75000.10 + 12500.20 = 87500.30
    # Expenses: 12000.55 + 3000.45 + 5000.00 = 20001.00
    # Balance = Savings = 67499.30
    # Savings rate = (67499.30 / 87500.30) * 100 = 77.1417926567... -> 77.14
    metrics = data["metrics"]
    assert metrics["total_income"] == "87500.30"
    assert metrics["total_expenses"] == "20001.00"
    assert metrics["balance"] == "67499.30"
    assert metrics["savings"] == "67499.30"
    assert metrics["savings_rate"] == "77.14"

    # Overall balance (Oct + Nov + Dec up to today, excluding Dec 25 future txn):
    # Income: 10000 + 70000 + 87500.30 = 167500.30
    # Expenses: 14000 + 40000 + 20001.00 = 74001.00
    # Overall Balance = 93499.30
    assert metrics["overall_balance"] == "93499.30"

    # Comparison against Nov 2026 (Income 70000.00, Expense 40000.00, Savings 30000.00):
    assert data["date_range"]["comparison_start_date"] == "2026-11-01"
    assert data["date_range"]["comparison_end_date"] == "2026-11-30"
    assert data["previous_metrics"]["total_income"] == "70000.00"
    assert data["previous_metrics"]["total_expenses"] == "40000.00"
    assert data["changes"]["income_change_pct"] == 25.0
    assert data["changes"]["expenses_change_pct"] == -50.0


def test_breakdowns_and_savings_trend_negative_and_positive(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    _install_ledger_rpc_mock(monkeypatch, SAMPLE_TRANSACTIONS, {token_a: USER_A})

    # 1. Expense Category Breakdown (Dec 2026): Food 15001.00 (75.00%), Travel 5000.00 (25.00%)
    cat_res = client.get(
        "/api/analytics/category-breakdown?period=this_month",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert cat_res.status_code == 200
    cats = cat_res.get_json()["data"]["categories"]
    assert cats[0]["name"] == "Food"
    assert cats[0]["amount"] == "15001.00"
    assert cats[0]["percentage"] == "75.00"
    assert cats[0]["transaction_count"] == 2
    assert cats[1]["name"] == "Travel"
    assert cats[1]["amount"] == "5000.00"
    assert cats[1]["percentage"] == "25.00"

    # 2. Income Category Breakdown (Dec 2026)
    inc_cat_res = client.get(
        "/api/analytics/income-category-breakdown?period=this_month",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert inc_cat_res.status_code == 200
    inc_cats = inc_cat_res.get_json()["data"]["categories"]
    assert [c["name"] for c in inc_cats] == ["Salary", "Freelancing"]
    assert inc_cats[0]["amount"] == "75000.10"

    # 3. Payment Method Breakdown (Dec 2026) — all 7 methods returned
    pm_res = client.get(
        "/api/analytics/payment-method-breakdown?period=this_month",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert pm_res.status_code == 200
    methods = {m["payment_method"]: m for m in pm_res.get_json()["data"]["methods"]}
    assert len(methods) == 7
    assert methods["bank_transfer"]["income"] == "75000.10"
    assert methods["upi"]["expenses"] == "12000.55"
    assert methods["upi"]["income"] == "12500.20"
    assert methods["cash"]["expenses"] == "3000.45"
    assert methods["credit_card"]["expenses"] == "5000.00"
    assert methods["debit_card"]["transaction_count"] == 0

    # 4. Online vs Offline Channel Breakdown (Dec 2026)
    ch_res = client.get(
        "/api/analytics/channel-breakdown?period=this_month",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert ch_res.status_code == 200
    channels = ch_res.get_json()["data"]["channels"]
    # Online expenses: 12000.55 + 5000.00 = 17000.55 (85.00%); Offline: 3000.45 (15.00%)
    assert channels["online"]["expenses"] == "17000.55"
    assert channels["online"]["expense_percentage"] == "85.00"
    assert channels["offline"]["expenses"] == "3000.45"
    assert channels["offline"]["expense_percentage"] == "15.00"

    # 5. Savings Trend across Last 3 Months (Oct = -4000.00, Nov = +30000.00, Dec = +67499.30)
    sav_res = client.get(
        "/api/analytics/savings-trend?period=last_3_months&group_by=monthly",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert sav_res.status_code == 200
    sav_data = sav_res.get_json()["data"]
    assert sav_data["negative_buckets"] == 1
    assert sav_data["positive_buckets"] == 2
    by_bucket = {s["bucket_start"]: s for s in sav_data["series"]}
    assert by_bucket["2026-10-01"]["savings"] == "-4000.00"
    assert by_bucket["2026-10-01"]["is_positive"] is False
    assert by_bucket["2026-11-01"]["savings"] == "30000.00"
    assert by_bucket["2026-11-01"]["is_positive"] is True
    assert by_bucket["2026-12-01"]["savings"] == "67499.30"


def test_insights_engine_handles_real_data_and_empty_history(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_empty = make_es256_token(private_key, sub="33333333-3333-4333-8333-333333333333")
    _install_ledger_rpc_mock(
        monkeypatch,
        SAMPLE_TRANSACTIONS,
        {token_a: USER_A, token_empty: "33333333-3333-4333-8333-333333333333"},
    )

    # Real user insights
    res = client.get("/api/analytics/insights?period=this_month", headers={"Authorization": f"Bearer {token_a}"})
    assert res.status_code == 200
    body = res.get_json()["data"]
    assert body["insufficient_data"] is False
    titles = " | ".join(item["title"] for item in body["insights"])
    assert "decreased by 50.00%" in titles
    assert "Food" in titles
    assert "UPI than Credit Card" in titles
    assert "savings improved" in titles
    assert "not financial advice" in body["disclaimer"].lower()

    # Empty user history -> safe zero metrics, no fabricated insights
    empty_sum = client.get("/api/analytics/summary?period=this_month", headers={"Authorization": f"Bearer {token_empty}"})
    assert empty_sum.status_code == 200
    assert empty_sum.get_json()["data"]["has_data"] is False
    assert empty_sum.get_json()["data"]["metrics"]["savings_rate"] == "0.00"

    empty_ins = client.get("/api/analytics/insights?period=this_month", headers={"Authorization": f"Bearer {token_empty}"})
    assert empty_ins.status_code == 200
    assert empty_ins.get_json()["data"]["insufficient_data"] is True
    assert empty_ins.get_json()["data"]["insights"] == []


def test_zero_income_negative_savings_and_cross_user_isolation(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_b = make_es256_token(private_key, sub=USER_B)

    zero_inc_ledger = [
        {
            "user_id": USER_A,
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "amount": "1250.75",
            "transaction_date": "2026-12-04",
            "payment_method": "cash",
            "transaction_channel": "offline",
        },
        {
            "user_id": USER_B,
            "transaction_type": "income",
            "category_id": CAT_SALARY,
            "amount": "90000.00",
            "transaction_date": "2026-12-04",
            "payment_method": "bank_transfer",
            "transaction_channel": "online",
        },
    ]
    _install_ledger_rpc_mock(monkeypatch, zero_inc_ledger, {token_a: USER_A, token_b: USER_B})

    # Even if attacker passes user_id=USER_B in query params, backend strictly isolates to JWT sub USER_A
    res = client.get(
        f"/api/analytics/summary?period=this_month&user_id={USER_B}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res.status_code == 200
    metrics = res.get_json()["data"]["metrics"]
    assert metrics["total_income"] == "0.00"
    assert metrics["total_expenses"] == "1250.75"
    assert metrics["balance"] == "-1250.75"
    assert metrics["savings"] == "-1250.75"
    assert metrics["savings_rate"] == "0.00"


@pytest.mark.parametrize(
    "period",
    [
        "this_week",
        "this_month",
        "last_month",
        "last_3_months",
        "last_6_months",
        "this_year",
        "last_year",
    ],
)
def test_all_date_range_presets_succeed(client, ec_keypair, monkeypatch, period):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    _install_ledger_rpc_mock(monkeypatch, SAMPLE_TRANSACTIONS, {token_a: USER_A})

    res = client.get(f"/api/analytics/summary?period={period}", headers={"Authorization": f"Bearer {token_a}"})
    assert res.status_code == 200
    assert res.get_json()["data"]["date_range"]["period"] == period


def test_invalid_date_ranges_granularity_and_unauthorized_access(client, ec_keypair, monkeypatch):
    # Unauthenticated calls rejected on all 8 endpoints
    for path in [
        "/api/analytics/summary",
        "/api/analytics/income-expense-trend",
        "/api/analytics/category-breakdown",
        "/api/analytics/income-category-breakdown",
        "/api/analytics/payment-method-breakdown",
        "/api/analytics/channel-breakdown",
        "/api/analytics/savings-trend",
        "/api/analytics/insights",
    ]:
        assert client.get(path).status_code == 401

    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)

    # Unverified email blocked with 403
    unverified = make_es256_token(private_key, sub=USER_A, email_verified=False)
    assert client.get("/api/analytics/summary", headers={"Authorization": f"Bearer {unverified}"}).status_code == 403

    token_a = make_es256_token(private_key, sub=USER_A)
    _install_ledger_rpc_mock(monkeypatch, SAMPLE_TRANSACTIONS, {token_a: USER_A})

    for bad_query in [
        "/api/analytics/summary?period=custom",
        "/api/analytics/summary?period=custom&start_date=2026-12-10&end_date=2026-12-01",
        "/api/analytics/summary?period=custom&start_date=2026-12-01&end_date=2026-12-20",
        "/api/analytics/summary?period=custom&start_date=2026-02-30&end_date=2026-03-01",
        "/api/analytics/summary?period=decade",
        "/api/analytics/income-expense-trend?group_by=hourly",
        "/api/analytics/category-breakdown?type=transfer",
    ]:
        res = client.get(bad_query, headers={"Authorization": f"Bearer {token_a}"})
        assert res.status_code == 400
        assert res.get_json()["error"]["code"] == "VALIDATION_ERROR"
