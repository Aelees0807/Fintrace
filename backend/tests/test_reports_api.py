from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import io
from types import SimpleNamespace
import uuid
import openpyxl
import pytest
from tests.conftest import make_es256_token
from app.services.report_scheduler import compute_next_scheduled_at, compute_reporting_period
from app.services.report_worker_service import process_due_scheduled_reports
from app.utils.supabase_rest import SupabaseRestError

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"

CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_SALARY = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

CATEGORIES_SEED = {
    CAT_FOOD: {"id": CAT_FOOD, "user_id": None, "name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True},
    CAT_SALARY: {"id": CAT_SALARY, "user_id": None, "name": "Salary", "icon": "briefcase", "color": "#16A34A", "type": "income", "is_default": True},
}

SERVICE_TOKEN = "service-role-secret-token"


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _install_reports_stateful_db(monkeypatch, token_to_user, *, tmp_path, sample_txns=None):
    state = {
        "profiles": {
            USER_A: {"id": USER_A, "full_name": "Aarav Patel", "email": "aarav@example.com", "currency": "INR", "timezone": "Asia/Kolkata"},
            USER_B: {"id": USER_B, "full_name": "Priya Nair", "email": "priya@example.com", "currency": "INR", "timezone": "Asia/Kolkata"},
        },
        "transactions": list(sample_txns or []),
        "budgets": [
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "category_id": CAT_FOOD,
                "amount": "10000.00",
                "period": "monthly",
                "start_date": "2026-12-01",
                "end_date": "2026-12-31",
            }
        ],
        "recurring_transactions": [],
        "recurring_occurrences": [],
        "recurring_reminders": [],
        "generated_reports": [],
        "report_preferences": [],
        "report_logs": [],
        "notification_preferences": {
            USER_A: {"id": str(uuid.uuid4()), "user_id": USER_A, "budget_alerts_enabled": True, "recurring_reminders_enabled": True},
        },
        "sent_emails": [],
        "fail_email_once": False,
    }

    monkeypatch.setattr("app.services.report_data_service._today_in_tz", lambda _tz: date(2026, 12, 12))
    monkeypatch.setattr("app.services.budget_service._get_today_for_user", lambda _ctx: (date(2026, 12, 12), "Asia/Kolkata"))
    monkeypatch.setattr("app.services.recurring_service._today_in_tz", lambda _tz: date(2026, 12, 12))
    monkeypatch.setattr("app.services.report_worker_service.get_service_role_token", lambda: SERVICE_TOKEN)

    def _filter_rows(rows, params, uid):
        p_list = list(params.items()) if isinstance(params, dict) else list(params or [])
        out = [r for r in rows if (uid is None or r.get("user_id") == uid)]
        for k, v in p_list:
            if k in ("select", "order"):
                continue
            if k == "id" and v.startswith("eq."):
                out = [r for r in out if r["id"] == v[3:]]
            elif k == "user_id" and v.startswith("eq."):
                out = [r for r in out if r["user_id"] == v[3:]]
            elif k == "report_type" and v.startswith("eq."):
                out = [r for r in out if r.get("report_type") == v[3:]]
            elif k == "export_format" and v.startswith("eq."):
                out = [r for r in out if r.get("export_format") == v[3:]]
            elif k == "transaction_type" and v.startswith("eq."):
                out = [r for r in out if r["transaction_type"] == v[3:]]
            elif k == "category_id" and v.startswith("eq."):
                out = [r for r in out if r.get("category_id") == v[3:]]
            elif k == "payment_method" and v.startswith("eq."):
                out = [r for r in out if r["payment_method"] == v[3:]]
            elif k == "transaction_channel" and v.startswith("eq."):
                out = [r for r in out if r["transaction_channel"] == v[3:]]
            elif k == "transaction_date":
                if v.startswith("gte."):
                    out = [r for r in out if r["transaction_date"] >= v[4:]]
                elif v.startswith("lte."):
                    out = [r for r in out if r["transaction_date"] <= v[4:]]
            elif k == "amount":
                if v.startswith("gte."):
                    out = [r for r in out if Decimal(str(r["amount"])) >= Decimal(v[4:])]
                elif v.startswith("lte."):
                    out = [r for r in out if Decimal(str(r["amount"])) <= Decimal(v[4:])]
            elif k == "enabled" and v.startswith("eq."):
                out = [r for r in out if bool(r.get("enabled")) is (v[3:] == "true")]
            elif k == "status" and v.startswith("eq."):
                out = [r for r in out if r.get("status") == v[3:]]
            elif k == "retry_count" and v.startswith("lt."):
                out = [r for r in out if int(r.get("retry_count") or 0) < int(v[3:])]
            elif k == "next_run_at":
                if v == "not.is.null":
                    out = [r for r in out if r.get("next_run_at") is not None]
                elif v.startswith("lte."):
                    out = [r for r in out if r.get("next_run_at") and r["next_run_at"] <= v[4:]]
            elif k == "next_retry_at" and v.startswith("lte."):
                out = [r for r in out if r.get("next_retry_at") and r["next_retry_at"] <= v[4:]]
        return out

    def fake_rest_get(table, access_token, *, params=None, range_header=None, count_exact=False):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        if table == "profiles":
            p_dict = dict(params or [])
            target_uid = p_dict.get("id", "").replace("eq.", "") or uid
            prof = state["profiles"].get(target_uid)
            return ([prof] if prof else []), (1 if prof else 0)
        if table == "notification_preferences":
            p_dict = dict(params or [])
            target_uid = p_dict.get("user_id", "").replace("eq.", "") or uid
            pref = state["notification_preferences"].get(target_uid)
            return ([pref] if pref else []), (1 if pref else 0)
        rows = _filter_rows(state[table], params, uid)
        if table == "transactions":
            rows = [{**r, "category": CATEGORIES_SEED.get(r["category_id"])} for r in rows]
        total = len(rows)
        if range_header and "-" in range_header:
            s, e = range_header.split("-", 1)
            rows = rows[int(s) : int(e) + 1]
        return rows, total

    def fake_rest_post(table, access_token, *, json_body):
        is_service = access_token == SERVICE_TOKEN
        uid = json_body.get("user_id") if is_service else token_to_user[access_token]
        now_iso = datetime.now(timezone.utc).isoformat()
        if table == "report_logs":
            for existing in state["report_logs"]:
                if existing["idempotency_key"] == json_body["idempotency_key"]:
                    raise SupabaseRestError("CONFLICT", "Duplicate report delivery", 409)
        rec = {"id": str(uuid.uuid4()), **json_body, "user_id": uid, "created_at": now_iso, "updated_at": now_iso}
        state[table].append(rec)
        return [rec]

    def fake_rest_patch(table, access_token, *, params, json_body):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        rows = _filter_rows(state[table], params, uid)
        for r in rows:
            r.update(json_body)
            r["updated_at"] = datetime.now(timezone.utc).isoformat()
        return rows

    def fake_rest_delete(table, access_token, *, params):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        matches = _filter_rows(state[table], params, uid)
        mids = {m["id"] for m in matches}
        state[table] = [r for r in state[table] if r["id"] not in mids]
        return matches

    def fake_rest_rpc(function_name, access_token, *, params=None):
        uid = None if access_token == SERVICE_TOKEN else token_to_user[access_token]
        if function_name == "budgets_with_spending":
            out = []
            for b in state["budgets"]:
                if uid and b["user_id"] != uid:
                    continue
                matching = [
                    t
                    for t in state["transactions"]
                    if t["user_id"] == b["user_id"]
                    and t["transaction_type"] == "expense"
                    and b["start_date"] <= t["transaction_date"] <= b["end_date"]
                    and (b["category_id"] is None or t["category_id"] == b["category_id"])
                ]
                spent = sum((Decimal(t["amount"]) for t in matching), Decimal("0.00"))
                cat = CATEGORIES_SEED.get(b["category_id"])
                out.append(
                    {
                        **b,
                        "category_name": cat["name"] if cat else None,
                        "category_icon": cat["icon"] if cat else None,
                        "category_color": cat["color"] if cat else None,
                        "spent_amount": f"{spent:.2f}",
                        "transaction_count": len(matching),
                    }
                )
            return out
        return []

    def fake_send_report_email(**kwargs):
        if state["fail_email_once"]:
            state["fail_email_once"] = False
            raise SupabaseRestError("EMAIL_DELIVERY_FAILED", "Temporary Resend outage", 502)
        state["sent_emails"].append(kwargs)
        return {"message_id": f"msg-{len(state['sent_emails'])}", "attached": True}

    for mod in (
        "app.services.report_service",
        "app.services.report_data_service",
        "app.services.report_worker_service",
        "app.services.budget_service",
        "app.services.recurring_service",
    ):
        monkeypatch.setattr(f"{mod}.rest_get", fake_rest_get, raising=False)
        monkeypatch.setattr(f"{mod}.rest_post", fake_rest_post, raising=False)
        monkeypatch.setattr(f"{mod}.rest_patch", fake_rest_patch, raising=False)
        monkeypatch.setattr(f"{mod}.rest_delete", fake_rest_delete, raising=False)
        monkeypatch.setattr(f"{mod}.rest_rpc", fake_rest_rpc, raising=False)

    monkeypatch.setattr("app.services.report_service.send_report_email", fake_send_report_email)
    monkeypatch.setattr("app.services.report_worker_service.send_report_email", fake_send_report_email)

    return state


def _make_sample_transactions():
    txns = [
        {
            "id": str(uuid.uuid4()),
            "user_id": USER_A,
            "category_id": CAT_SALARY,
            "title": "December Salary",
            "description": "Tech Corp Payroll",
            "amount": "125000.00",
            "transaction_type": "income",
            "transaction_date": "2026-12-01",
            "payment_method": "bank_transfer",
            "transaction_channel": "online",
            "notes": None,
        },
        {
            "id": str(uuid.uuid4()),
            "user_id": USER_A,
            "category_id": CAT_FOOD,
            "title": "=HYPERLINK(\"http://evil\",\"Groceries\")",
            "description": "AT&T Snacks <special> & groceries with comma, included",
            "amount": "2500.50",
            "transaction_type": "expense",
            "transaction_date": "2026-12-05",
            "payment_method": "upi",
            "transaction_channel": "online",
            "notes": "+123 formula test",
        },
        {
            "id": str(uuid.uuid4()),
            "user_id": USER_A,
            "category_id": CAT_FOOD,
            "title": "Bakery Cash",
            "description": "Local bakery",
            "amount": "499.50",
            "transaction_type": "expense",
            "transaction_date": "2026-12-06",
            "payment_method": "cash",
            "transaction_channel": "offline",
            "notes": None,
        },
        {
            "id": str(uuid.uuid4()),
            "user_id": USER_B,
            "category_id": CAT_SALARY,
            "title": "User B Secret Salary",
            "description": "Confidential",
            "amount": "900000.00",
            "transaction_type": "income",
            "transaction_date": "2026-12-02",
            "payment_method": "bank_transfer",
            "transaction_channel": "online",
            "notes": None,
        },
    ]
    return txns


def test_pdf_excel_csv_generation_formula_injection_and_multipage(app, client, ec_keypair, monkeypatch, tmp_path):
    app.config["REPORT_STORAGE_DIR"] = str(tmp_path)
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)

    # Include 75 rows to guarantee multi-page PDF rendering as well!
    txns = _make_sample_transactions()
    for i in range(75):
        txns.append(
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "category_id": CAT_FOOD,
                "title": f"Cafe Item #{i + 1}",
                "description": "Daily coffee long wrapping line check for PDF table boundary validation",
                "amount": "100.00",
                "transaction_type": "expense",
                "transaction_date": "2026-12-08",
                "payment_method": "upi",
                "transaction_channel": "online",
                "notes": None,
            }
        )

    _install_reports_stateful_db(monkeypatch, {token_a: USER_A}, tmp_path=tmp_path, sample_txns=txns)
    headers = {"Authorization": f"Bearer {token_a}"}

    # 1. Generate Complete Financial PDF (multi-page)
    pdf_res = client.post(
        "/api/reports/generate",
        headers=headers,
        json={"report_type": "complete", "export_format": "pdf", "period_preset": "monthly"},
    )
    assert pdf_res.status_code == 201
    pdf_body = pdf_res.get_json()["data"]
    # Manual check: Income 125000.00, Expense = 2500.50 + 499.50 + 75*100 = 10500.00, Savings = 114500.00
    assert pdf_body["preview"]["summary"]["total_income"] == "125000.00"
    assert pdf_body["preview"]["summary"]["total_expenses"] == "10500.00"
    assert pdf_body["preview"]["summary"]["savings"] == "114500.00"
    assert pdf_body["preview"]["budget_performance"]["included"] is True

    dl_pdf = client.get(f"/api/reports/{pdf_body['report']['id']}/download", headers=headers)
    assert dl_pdf.status_code == 200
    assert dl_pdf.mimetype == "application/pdf"
    assert dl_pdf.data.startswith(b"%PDF")
    assert len(dl_pdf.data) > 4000

    # 2. Generate Excel Workbook (multi-sheet + formulas)
    xl_res = client.post(
        "/api/reports/generate",
        headers=headers,
        json={"report_type": "complete", "export_format": "excel", "period_preset": "monthly"},
    )
    assert xl_res.status_code == 201
    dl_xl = client.get(f"/api/reports/{xl_res.get_json()['data']['report']['id']}/download", headers=headers)
    assert dl_xl.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(dl_xl.data))
    assert set(wb.sheetnames) >= {
        "Financial Summary",
        "Transactions",
        "Expense Breakdown",
        "Income Breakdown",
        "Budget Performance",
        "Recurring Transactions",
    }
    assert wb["Transactions"].freeze_panes == "A2"

    # 3. Generate Filtered CSV (Cash + Offline + formula injection check)
    csv_res = client.post(
        "/api/reports/generate",
        headers=headers,
        json={
            "report_type": "expense",
            "export_format": "csv",
            "period_preset": "monthly",
            "payment_method": "upi",
            "min_amount": "2000.00",
        },
    )
    assert csv_res.status_code == 201
    assert csv_res.get_json()["data"]["preview"]["summary"]["transaction_count"] == 1
    dl_csv = client.get(f"/api/reports/{csv_res.get_json()['data']['report']['id']}/download", headers=headers)
    csv_text = dl_csv.data.decode("utf-8-sig")
    # Formula injection neutralized with leading apostrophe
    assert "'=HYPERLINK" in csv_text
    assert "'+123 formula test" in csv_text

    # 4. Empty dataset PDF renders cleanly without crashing
    empty_res = client.post(
        "/api/reports/generate",
        headers=headers,
        json={
            "report_type": "complete",
            "export_format": "pdf",
            "period_preset": "custom",
            "start_date": "2020-01-01",
            "end_date": "2020-01-31",
        },
    )
    assert empty_res.status_code == 201
    assert empty_res.get_json()["data"]["preview"]["summary"]["row_count"] == 0
    dl_empty = client.get(f"/api/reports/{empty_res.get_json()['data']['report']['id']}/download", headers=headers)
    assert dl_empty.data.startswith(b"%PDF")


def test_report_scheduler_rules_timezone_month_end_and_leap_year():
    # Weekly (Monday 09:00 Asia/Kolkata = 03:30 UTC) from Saturday Dec 12 -> Monday Dec 14 03:30 UTC
    ref = datetime(2026, 12, 12, 6, 0, tzinfo=timezone.utc)
    next_w = compute_next_scheduled_at(
        frequency="weekly",
        weekday=1,
        delivery_time="09:00:00",
        tz_name="Asia/Kolkata",
        after_utc=ref,
    )
    assert next_w == datetime(2026, 12, 14, 3, 30, tzinfo=timezone.utc)

    # Monthly 31st -> Jan 31 clamps to Feb 28 in non-leap year 2026
    jan31_ref = datetime(2026, 1, 31, 4, 0, tzinfo=timezone.utc)
    next_m = compute_next_scheduled_at(
        frequency="monthly",
        day_of_month=31,
        delivery_time="09:00:00",
        tz_name="Asia/Kolkata",
        after_utc=jan31_ref,
    )
    assert next_m.astimezone(timezone(timedelta(hours=5, minutes=30))).date() == date(2026, 2, 28)

    # Yearly Feb 29 -> 2025 clamps to Feb 28; 2028 leap year lands on Feb 29
    feb29_2024 = datetime(2024, 2, 29, 10, 0, tzinfo=timezone.utc)
    next_y25 = compute_next_scheduled_at(
        frequency="yearly",
        month_of_year=2,
        day_of_month=29,
        delivery_time="09:00:00",
        tz_name="UTC",
        after_utc=feb29_2024,
    )
    assert next_y25.date() == date(2025, 2, 28)

    # Coverage period resolution
    p_start, p_end = compute_reporting_period(
        frequency="monthly",
        coverage_period="previous_period",
        scheduled_utc=datetime(2026, 12, 1, 3, 30, tzinfo=timezone.utc),
        tz_name="Asia/Kolkata",
    )
    assert (p_start, p_end) == (date(2026, 11, 1), date(2026, 11, 30))


def test_scheduled_email_worker_idempotency_retry_disabled_and_send_test(app, client, ec_keypair, monkeypatch, tmp_path):
    app.config["REPORT_STORAGE_DIR"] = str(tmp_path)
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    state = _install_reports_stateful_db(
        monkeypatch, {token_a: USER_A}, tmp_path=tmp_path, sample_txns=_make_sample_transactions()
    )
    headers = {"Authorization": f"Bearer {token_a}"}

    # Reject invalid email address
    bad_email = client.post(
        "/api/reports/preferences",
        headers=headers,
        json={"recipient_email": "not-an-email", "frequency": "monthly"},
    )
    assert bad_email.status_code == 400

    # Create valid schedule (initially enabled, then we manually simulate due slot)
    sched_res = client.post(
        "/api/reports/preferences",
        headers=headers,
        json={
            "report_type": "complete",
            "frequency": "monthly",
            "day_of_month": 1,
            "delivery_time": "09:00:00",
            "timezone": "Asia/Kolkata",
            "recipient_email": "aarav@example.com",
            "export_format": "pdf",
            "is_enabled": True,
        },
    )
    assert sched_res.status_code == 201
    sched_id = sched_res.get_json()["data"]["id"]

    # Send Test triggers mock Resend delivery
    test_send = client.post(f"/api/reports/preferences/{sched_id}/send-test", headers=headers)
    assert test_send.status_code == 200
    assert test_send.get_json()["data"]["sent"] is True
    assert len(state["sent_emails"]) == 1

    # Simulate schedule due at 2026-12-01T03:30:00Z with one transient failure -> logs 'failed' for retry
    state["report_preferences"][0]["next_run_at"] = "2026-12-01T03:30:00+00:00"
    state["fail_email_once"] = True
    with app.app_context():
        p1 = process_due_scheduled_reports(now_utc=datetime(2026, 12, 1, 3, 35, tzinfo=timezone.utc))
    assert p1["failed_count"] == 1
    assert state["report_logs"][0]["status"] == "failed"

    # Retry pass after backoff elapsed -> succeeds cleanly without sending duplicate!
    with app.app_context():
        p2 = process_due_scheduled_reports(now_utc=datetime(2026, 12, 1, 3, 45, tzinfo=timezone.utc))
    assert p2["retried_sent_count"] == 1
    assert state["report_logs"][0]["status"] == "sent"
    assert len(state["sent_emails"]) == 2

    # Concurrent duplicate claim on the same slot is blocked cleanly by idempotency_key
    state["report_preferences"][0]["next_run_at"] = "2026-12-01T03:30:00+00:00"
    with app.app_context():
        p3 = process_due_scheduled_reports(now_utc=datetime(2026, 12, 1, 3, 46, tzinfo=timezone.utc))
    assert p3["skipped_duplicates"] == 1
    assert len(state["sent_emails"]) == 2

    # Disabled schedule must not send
    client.patch(f"/api/reports/preferences/{sched_id}", headers=headers, json={"is_enabled": False})
    state["report_preferences"][0]["next_run_at"] = "2026-12-01T03:30:00+00:00"
    with app.app_context():
        p4 = process_due_scheduled_reports(now_utc=datetime(2026, 12, 1, 3, 47, tzinfo=timezone.utc))
    assert p4["schedules_scanned"] == 0


def test_reports_security_unauthorized_cross_user_and_validation(app, client, ec_keypair, monkeypatch, tmp_path):
    app.config["REPORT_STORAGE_DIR"] = str(tmp_path)
    # 1. Unauthenticated requests rejected
    for path in ["/api/reports", "/api/reports/preferences", "/api/reports/history"]:
        assert client.get(path).status_code == 401
    assert client.post("/api/reports/generate", json={}).status_code == 401

    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_b = make_es256_token(private_key, sub=USER_B)
    _install_reports_stateful_db(
        monkeypatch, {token_a: USER_A, token_b: USER_B}, tmp_path=tmp_path, sample_txns=_make_sample_transactions()
    )
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Generate report & schedule owned by USER_A
    rep_a = client.post(
        "/api/reports/generate",
        headers=headers_a,
        json={"report_type": "complete", "export_format": "csv", "period_preset": "monthly"},
    ).get_json()["data"]["report"]["id"]
    sched_a = client.post(
        "/api/reports/preferences",
        headers=headers_a,
        json={"recipient_email": "aarav@example.com"},
    ).get_json()["data"]["id"]

    # Cross-user access & download blocked with 404
    assert client.get(f"/api/reports/{rep_a}", headers=headers_b).status_code == 404
    assert client.get(f"/api/reports/{rep_a}/download", headers=headers_b).status_code == 404
    assert client.patch(f"/api/reports/preferences/{sched_a}", headers=headers_b, json={"is_enabled": False}).status_code == 404
    assert client.delete(f"/api/reports/preferences/{sched_a}", headers=headers_b).status_code == 404
    assert client.post(f"/api/reports/preferences/{sched_a}/send-test", headers=headers_b).status_code == 404

    # Invalid filter combination rejected
    assert (
        client.post(
            "/api/reports/generate",
            headers=headers_a,
            json={"report_type": "expense", "export_format": "pdf", "transaction_type": "income"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/reports/generate",
            headers=headers_a,
            json={"report_type": "complete", "export_format": "pdf", "min_amount": "500.00", "max_amount": "100.00"},
        ).status_code
        == 400
    )
