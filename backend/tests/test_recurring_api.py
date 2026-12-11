from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
import uuid
import pytest
from tests.conftest import make_es256_token
from app.services.recurrence_scheduler import (
    advance_occurrence_date,
    compute_next_due_and_status,
    project_upcoming_dates,
)
from app.services.recurring_worker_service import process_due_recurring_schedules
from app.utils.supabase_rest import SupabaseRestError

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"

CAT_RENT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_SALARY = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_OTHER = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

CATEGORIES_SEED = {
    CAT_RENT: {"id": CAT_RENT, "user_id": None, "name": "Rent", "icon": "home", "color": "#DC2626", "type": "expense", "is_default": True},
    CAT_SALARY: {"id": CAT_SALARY, "user_id": None, "name": "Salary", "icon": "briefcase", "color": "#16A34A", "type": "income", "is_default": True},
    CAT_OTHER: {"id": CAT_OTHER, "user_id": None, "name": "Other", "icon": "circle-dot", "color": "#64748B", "type": "both", "is_default": True},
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


def _install_recurring_stateful_db(monkeypatch, token_to_user, *, fixed_today=date(2026, 12, 11)):
    """Stateful multi-user PostgreSQL + RLS + worker RPC simulator for Phase 7 tests."""
    state = {
        "recurring_transactions": [],
        "recurring_occurrences": [],
        "recurring_reminders": [],
        "transactions": [],
        "budgets": [],
        "budget_alerts": [],
        "notification_preferences": {
            USER_A: {"id": str(uuid.uuid4()), "user_id": USER_A, "budget_alerts_enabled": True, "recurring_reminders_enabled": True},
            USER_B: {"id": str(uuid.uuid4()), "user_id": USER_B, "budget_alerts_enabled": True, "recurring_reminders_enabled": True},
        },
        "inject_rpc_failure_once": False,
    }

    monkeypatch.setattr("app.services.recurring_service._today_in_tz", lambda _tz: fixed_today)
    monkeypatch.setattr("app.services.recurring_worker_service._today_in_tz", lambda _tz: fixed_today)
    monkeypatch.setattr("app.services.budget_service._get_today_for_user", lambda _ctx: (fixed_today, "Asia/Kolkata"))
    monkeypatch.setattr("app.services.recurring_worker_service.get_service_role_token", lambda: SERVICE_TOKEN)

    def _filter_rows(table_rows, params, uid):
        p_list = list(params.items()) if isinstance(params, dict) else list(params or [])
        out = [r for r in table_rows if (uid is None or r.get("user_id") == uid)]
        for k, v in p_list:
            if k in ("select", "order"):
                continue
            if k == "id" and v.startswith("eq."):
                out = [r for r in out if r["id"] == v[3:]]
            elif k == "user_id" and v.startswith("eq."):
                out = [r for r in out if r["user_id"] == v[3:]]
            elif k == "recurring_transaction_id" and v.startswith("eq."):
                out = [r for r in out if r["recurring_transaction_id"] == v[3:]]
            elif k == "status" and v.startswith("eq."):
                out = [r for r in out if r["status"] == v[3:]]
            elif k == "transaction_type" and v.startswith("eq."):
                out = [r for r in out if r["transaction_type"] == v[3:]]
            elif k == "generation_mode" and v.startswith("eq."):
                out = [r for r in out if r["generation_mode"] == v[3:]]
            elif k == "recurrence_frequency" and v.startswith("eq."):
                out = [r for r in out if r["recurrence_frequency"] == v[3:]]
            elif k == "scheduled_date":
                if v.startswith("eq."):
                    out = [r for r in out if r["scheduled_date"] == v[3:]]
                elif v.startswith("gte."):
                    out = [r for r in out if r["scheduled_date"] >= v[4:]]
                elif v.startswith("lte."):
                    out = [r for r in out if r["scheduled_date"] <= v[4:]]
            elif k == "next_due_date" and v == "not.is.null":
                out = [r for r in out if r.get("next_due_date") is not None]
            elif k == "days_before" and v.startswith("eq."):
                out = [r for r in out if int(r["days_before"]) == int(v[3:])]
            elif k == "attempt_count" and v.startswith("lt."):
                out = [r for r in out if int(r.get("attempt_count") or 0) < int(v[3:])]
            elif k == "next_retry_at" and v.startswith("lte."):
                out = [r for r in out if r.get("next_retry_at") is not None and r["next_retry_at"] <= v[4:]]
            elif k == "is_read" and v.startswith("eq."):
                want = v[3:] == "true"
                out = [r for r in out if bool(r.get("is_read")) is want]
        return out

    def fake_rest_get(table, access_token, *, params=None, range_header=None, count_exact=False):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        if table == "categories":
            rows = [c for c in CATEGORIES_SEED.values() if c["is_default"] or c["user_id"] == uid]
            p_dict = dict(params or [])
            if "id" in p_dict and p_dict["id"].startswith("eq."):
                rows = [c for c in rows if c["id"] == p_dict["id"][3:]]
            return rows, len(rows)

        if table == "notification_preferences":
            p_dict = dict(params or [])
            target_uid = p_dict.get("user_id", "").replace("eq.", "") or uid
            pref = state["notification_preferences"].get(target_uid)
            return ([pref] if pref else []), (1 if pref else 0)

        rows = _filter_rows(state[table], params, uid)
        if table == "recurring_transactions":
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

        if table == "recurring_occurrences":
            for o in state["recurring_occurrences"]:
                if o["recurring_transaction_id"] == json_body["recurring_transaction_id"] and o["scheduled_date"] == json_body["scheduled_date"]:
                    raise SupabaseRestError("CONFLICT", "Duplicate occurrence", 409)
        if table == "recurring_reminders":
            for r in state["recurring_reminders"]:
                if (
                    r["recurring_transaction_id"] == json_body["recurring_transaction_id"]
                    and r["scheduled_date"] == json_body["scheduled_date"]
                    and int(r["days_before"]) == int(json_body["days_before"])
                ):
                    raise SupabaseRestError("CONFLICT", "Duplicate reminder", 409)

        rec = {
            "id": str(uuid.uuid4()),
            **json_body,
            "user_id": uid,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        if table == "recurring_occurrences":
            rec.setdefault("attempt_count", 0)
            rec.setdefault("error_message", None)
            rec.setdefault("next_retry_at", None)
            rec.setdefault("processed_at", None)
            rec.setdefault("transaction_id", None)
        if table == "recurring_reminders":
            rec.setdefault("is_read", False)
            rec.setdefault("read_at", None)
        if table == "budget_alerts":
            rec.setdefault("is_read", False)
            rec.setdefault("read_at", None)

        state[table].append(rec)
        return [rec]

    def fake_rest_patch(table, access_token, *, params, json_body):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        if table == "notification_preferences":
            target_uid = (params.get("user_id") or "").replace("eq.", "") or uid
            pref = state["notification_preferences"].setdefault(target_uid, {"id": str(uuid.uuid4()), "user_id": target_uid})
            pref.update(json_body)
            return [pref]
        rows = _filter_rows(state[table], params, uid)
        for r in rows:
            r.update(json_body)
            r["updated_at"] = datetime.now(timezone.utc).isoformat()
        return rows

    def fake_rest_delete(table, access_token, *, params):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        matches = _filter_rows(state[table], params, uid)
        match_ids = {m["id"] for m in matches}
        state[table] = [r for r in state[table] if r["id"] not in match_ids]
        if table == "recurring_transactions":
            # Replicate PostgreSQL ON DELETE SET NULL on transactions + CASCADE on occurrences/reminders
            for t in state["transactions"]:
                if t.get("recurring_transaction_id") in match_ids:
                    t["recurring_transaction_id"] = None
            state["recurring_occurrences"] = [o for o in state["recurring_occurrences"] if o["recurring_transaction_id"] not in match_ids]
            state["recurring_reminders"] = [r for r in state["recurring_reminders"] if r["recurring_transaction_id"] not in match_ids]
        return matches

    def fake_rest_rpc(function_name, access_token, *, params=None):
        is_service = access_token == SERVICE_TOKEN
        uid = None if is_service else token_to_user[access_token]
        params = params or {}

        if function_name == "execute_recurring_occurrence":
            if state["inject_rpc_failure_once"]:
                state["inject_rpc_failure_once"] = False
                raise SupabaseRestError("UPSTREAM_UNAVAILABLE", "Transient database timeout", 503)

            rid = params["p_recurring_id"]
            sdate = params["p_scheduled_date"]
            sched = next((r for r in state["recurring_transactions"] if r["id"] == rid and (uid is None or r["user_id"] == uid)), None)
            if not sched:
                raise SupabaseRestError("NOT_FOUND", "Schedule not found", 404)

            existing_occ = next(
                (o for o in state["recurring_occurrences"] if o["recurring_transaction_id"] == rid and o["scheduled_date"] == sdate),
                None,
            )
            if existing_occ and existing_occ["status"] in ("generated", "skipped"):
                return [{"created": False, "occurrence_id": existing_occ["id"], "transaction_id": existing_occ.get("transaction_id")}]

            txn_id = str(uuid.uuid4())
            txn = {
                "id": txn_id,
                "user_id": sched["user_id"],
                "category_id": params.get("p_override_category_id") or sched["category_id"],
                "recurring_transaction_id": sched["id"],
                "title": params.get("p_override_title") or sched["title"],
                "description": sched.get("description"),
                "amount": str(params.get("p_override_amount") or sched["amount"]),
                "transaction_type": sched["transaction_type"],
                "transaction_date": params.get("p_override_txn_date") or sdate,
                "payment_method": sched["payment_method"],
                "transaction_channel": sched["transaction_channel"],
                "notes": sched.get("notes"),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            state["transactions"].append(txn)

            now_iso = datetime.now(timezone.utc).isoformat()
            if existing_occ:
                existing_occ.update(
                    {
                        "transaction_id": txn_id,
                        "status": "generated",
                        "error_message": None,
                        "next_retry_at": None,
                        "processed_at": now_iso,
                    }
                )
                occ_id = existing_occ["id"]
            else:
                occ_id = str(uuid.uuid4())
                state["recurring_occurrences"].append(
                    {
                        "id": occ_id,
                        "recurring_transaction_id": sched["id"],
                        "user_id": sched["user_id"],
                        "scheduled_date": sdate,
                        "transaction_id": txn_id,
                        "status": "generated",
                        "attempt_count": 0,
                        "error_message": None,
                        "next_retry_at": None,
                        "processed_at": now_iso,
                    }
                )

            sched["last_generated_date"] = sdate
            sched["next_due_date"] = params.get("p_next_due_date")
            sched["status"] = params.get("p_next_status", "active")
            return [{"created": True, "occurrence_id": occ_id, "transaction_id": txn_id}]

        if function_name == "budgets_with_spending":
            target_uid = uid
            out = []
            for b in state["budgets"]:
                if target_uid and b["user_id"] != target_uid:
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
                cat = CATEGORIES_SEED.get(b["category_id"]) if b["category_id"] else None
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

        if function_name == "analytics_totals":
            s_d = params.get("p_start_date")
            e_d = params.get("p_end_date")
            rows = [
                t
                for t in state["transactions"]
                if (uid is None or t["user_id"] == uid)
                and (not s_d or t["transaction_date"] >= s_d)
                and (not e_d or t["transaction_date"] <= e_d)
            ]
            inc = sum((Decimal(t["amount"]) for t in rows if t["transaction_type"] == "income"), Decimal("0.00"))
            exp = sum((Decimal(t["amount"]) for t in rows if t["transaction_type"] == "expense"), Decimal("0.00"))
            return [
                {
                    "total_income": f"{inc:.2f}",
                    "total_expenses": f"{exp:.2f}",
                    "income_count": sum(1 for t in rows if t["transaction_type"] == "income"),
                    "expense_count": sum(1 for t in rows if t["transaction_type"] == "expense"),
                    "total_count": len(rows),
                }
            ]

        if function_name == "analytics_time_series":
            return []

        raise AssertionError(f"Unexpected RPC {function_name}")

    for mod in (
        "app.services.recurring_service",
        "app.services.recurring_worker_service",
        "app.services.transaction_service",
        "app.services.budget_service",
        "app.services.analytics_service",
    ):
        monkeypatch.setattr(f"{mod}.rest_get", fake_rest_get, raising=False)
        monkeypatch.setattr(f"{mod}.rest_post", fake_rest_post, raising=False)
        monkeypatch.setattr(f"{mod}.rest_patch", fake_rest_patch, raising=False)
        monkeypatch.setattr(f"{mod}.rest_delete", fake_rest_delete, raising=False)
        monkeypatch.setattr(f"{mod}.rest_rpc", fake_rest_rpc, raising=False)

    return state


def test_recurrence_date_rules_month_end_leap_year_custom_and_end_date():
    # Daily, Weekly, Biweekly
    assert advance_occurrence_date(anchor_date=date(2026, 12, 1), current_date=date(2026, 12, 1), frequency="daily") == date(2026, 12, 2)
    assert advance_occurrence_date(anchor_date=date(2026, 12, 1), current_date=date(2026, 12, 1), frequency="weekly") == date(2026, 12, 8)
    assert advance_occurrence_date(anchor_date=date(2026, 12, 1), current_date=date(2026, 12, 1), frequency="biweekly") == date(2026, 12, 15)

    # Monthly Jan 31 -> Feb 28 (non-leap) -> Mar 31 (NO DRIFT!) -> Apr 30
    anchor = date(2026, 1, 31)
    feb = advance_occurrence_date(anchor_date=anchor, current_date=anchor, frequency="monthly")
    assert feb == date(2026, 2, 28)
    mar = advance_occurrence_date(anchor_date=anchor, current_date=feb, frequency="monthly")
    assert mar == date(2026, 3, 31)
    apr = advance_occurrence_date(anchor_date=anchor, current_date=mar, frequency="monthly")
    assert apr == date(2026, 4, 30)

    # Quarterly & Half-yearly
    assert advance_occurrence_date(anchor_date=date(2026, 1, 15), current_date=date(2026, 1, 15), frequency="quarterly") == date(2026, 4, 15)
    assert advance_occurrence_date(anchor_date=date(2026, 1, 15), current_date=date(2026, 1, 15), frequency="half_yearly") == date(2026, 7, 15)

    # Leap-year yearly recurrence: Feb 29, 2024 -> Feb 28, 2025 -> ... -> Feb 29, 2028
    leap_anchor = date(2024, 2, 29)
    y25 = advance_occurrence_date(anchor_date=leap_anchor, current_date=leap_anchor, frequency="yearly")
    y26 = advance_occurrence_date(anchor_date=leap_anchor, current_date=y25, frequency="yearly")
    y27 = advance_occurrence_date(anchor_date=leap_anchor, current_date=y26, frequency="yearly")
    y28 = advance_occurrence_date(anchor_date=leap_anchor, current_date=y27, frequency="yearly")
    assert (y25, y26, y27, y28) == (date(2025, 2, 28), date(2026, 2, 28), date(2027, 2, 28), date(2028, 2, 29))

    # Custom intervals
    assert advance_occurrence_date(anchor_date=date(2026, 1, 1), current_date=date(2026, 1, 1), frequency="custom", interval=10, unit="days") == date(2026, 1, 11)
    assert advance_occurrence_date(anchor_date=date(2026, 1, 1), current_date=date(2026, 1, 1), frequency="custom", interval=2, unit="years") == date(2028, 1, 1)

    # End date completion
    next_due, status = compute_next_due_and_status(
        start_date=date(2026, 12, 1),
        current_due_date=date(2026, 12, 10),
        end_date=date(2026, 12, 12),
        frequency="weekly",
    )
    assert (next_due, status) == (None, "completed")

    # Calendar projection
    projected = project_upcoming_dates(
        start_date=date(2026, 12, 1),
        next_due_date=date(2026, 12, 1),
        end_date=date(2026, 12, 20),
        frequency="weekly",
        window_start=date(2026, 12, 1),
        window_end=date(2026, 12, 31),
    )
    assert projected == [date(2026, 12, 1), date(2026, 12, 8), date(2026, 12, 15)]


def test_worker_auto_generation_idempotency_retry_budget_and_analytics_integration(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    state = _install_recurring_stateful_db(monkeypatch, {token_a: USER_A}, fixed_today=date(2026, 12, 11))
    headers = {"Authorization": f"Bearer {token_a}"}

    # Setup Phase 6 monthly Rent budget ₹10,000 so auto-generated Rent expense triggers budget + 100% alert
    state["budgets"].append(
        {
            "id": str(uuid.uuid4()),
            "user_id": USER_A,
            "category_id": CAT_RENT,
            "amount": "10000.00",
            "period": "monthly",
            "start_date": "2026-12-01",
            "end_date": "2026-12-31",
        }
    )

    # Create Auto Monthly Rent (₹12,000, due 2026-12-05) & Auto Monthly Salary (₹75,000, due 2026-12-01)
    rent_res = client.post(
        "/api/recurring-transactions",
        headers=headers,
        json={
            "title": "House Rent",
            "amount": "12000.00",
            "transaction_type": "expense",
            "category_id": CAT_RENT,
            "payment_method": "net_banking",
            "transaction_channel": "online",
            "recurrence_frequency": "monthly",
            "start_date": "2026-12-05",
            "generation_mode": "auto",
            "reminder_days_before": 1,
        },
    )
    assert rent_res.status_code == 201

    sal_res = client.post(
        "/api/recurring-transactions",
        headers=headers,
        json={
            "title": "Monthly Salary",
            "amount": "75000.00",
            "transaction_type": "income",
            "category_id": CAT_SALARY,
            "payment_method": "bank_transfer",
            "transaction_channel": "online",
            "recurrence_frequency": "monthly",
            "start_date": "2026-12-01",
            "generation_mode": "auto",
            "reminder_days_before": None,
        },
    )
    assert sal_res.status_code == 201

    # Simulate transient failure on first occurrence -> worker records failed occurrence with retry time
    state["inject_rpc_failure_once"] = True
    with app.app_context():
        pass1 = process_due_recurring_schedules(now_utc=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc))
    assert pass1["failed_count"] == 1
    assert pass1["generated_count"] == 1  # Second schedule succeeded despite first failing

    # Retry pass after backoff elapsed -> failed occurrence retries and succeeds (both transactions now exist!)
    with app.app_context():
        pass2 = process_due_recurring_schedules(now_utc=datetime(2026, 12, 11, 11, 0, tzinfo=timezone.utc))
    assert pass2["retried_success_count"] == 1
    assert len(state["transactions"]) == 2

    # Concurrent / duplicate worker execution -> generates ZERO duplicates!
    with app.app_context():
        pass3 = process_due_recurring_schedules(now_utc=datetime(2026, 12, 11, 11, 5, tzinfo=timezone.utc))
    assert pass3["generated_count"] == 0
    assert pass3["retried_success_count"] == 0
    assert len(state["transactions"]) == 2

    # Verify Phase 5 Analytics reflects generated Income (₹75,000) and Expense (₹12,000)
    monkeypatch.setattr("app.services.analytics_service._get_today_for_user", lambda _ctx: (date(2026, 12, 11), "Asia/Kolkata"))
    an_res = client.get("/api/analytics/summary?period=this_month", headers=headers)
    assert an_res.status_code == 200
    assert an_res.get_json()["data"]["metrics"]["total_income"] == "75000.00"
    assert an_res.get_json()["data"]["metrics"]["total_expenses"] == "12000.00"

    # Verify Phase 6 Budget reflects ₹12,000 Rent expense -> Exceeded + threshold alerts generated!
    b_summary = client.get("/api/budgets/summary", headers=headers).get_json()["data"]
    assert b_summary["total_spent"] == "12000.00"
    assert b_summary["exceeded_budgets_count"] == 1


def test_manual_mode_confirm_skip_postpone_pause_resume_cancel_delete_reminders(client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    state = _install_recurring_stateful_db(monkeypatch, {token_a: USER_A}, fixed_today=date(2026, 12, 11))
    headers = {"Authorization": f"Bearer {token_a}"}

    # Manual Netflix subscription starting 2026-12-10 with reminder 3 days before (Dec 10 <= Dec 11 -> due & in reminder window)
    sched = client.post(
        "/api/recurring-transactions",
        headers=headers,
        json={
            "title": "Netflix Subscription",
            "amount": "649.00",
            "transaction_type": "expense",
            "category_id": CAT_OTHER,
            "payment_method": "credit_card",
            "transaction_channel": "online",
            "recurrence_frequency": "monthly",
            "start_date": "2026-12-10",
            "generation_mode": "manual",
            "reminder_days_before": 3,
        },
    ).get_json()["data"]
    sid = sched["id"]

    # Manual mode MUST NOT create a transaction before confirmation
    assert len(state["transactions"]) == 0
    upcoming = client.get("/api/recurring-transactions/upcoming", headers=headers).get_json()["data"]
    assert upcoming["counts"]["pending_count"] == 1

    # Confirm occurrence with edited amount ₹699.00 -> creates 1 transaction and advances next_due_date to 2027-01-10
    conf = client.post(
        f"/api/recurring-transactions/{sid}/confirm",
        headers=headers,
        json={"scheduled_date": "2026-12-10", "amount": "699.00"},
    )
    assert conf.status_code == 201
    assert len(state["transactions"]) == 1
    assert state["transactions"][0]["amount"] == "699.00"
    assert conf.get_json()["data"]["schedule"]["next_due_date"] == "2027-01-10"

    # Re-confirming the exact same date fails with 409 DUPLICATE_OCCURRENCE
    dup_conf = client.post(
        f"/api/recurring-transactions/{sid}/confirm",
        headers=headers,
        json={"scheduled_date": "2026-12-10"},
    )
    assert dup_conf.status_code == 409

    # Skip Jan 10 occurrence -> advances to Feb 10 without creating transaction
    skip_res = client.post(f"/api/recurring-transactions/{sid}/skip", headers=headers, json={})
    assert skip_res.status_code == 200
    assert skip_res.get_json()["data"]["schedule"]["next_due_date"] == "2027-02-10"
    assert len(state["transactions"]) == 1

    # Postpone Feb 10 -> Feb 15
    post_res = client.post(
        f"/api/recurring-transactions/{sid}/postpone",
        headers=headers,
        json={"new_due_date": "2027-02-15"},
    )
    assert post_res.status_code == 200
    assert post_res.get_json()["data"]["next_due_date"] == "2027-02-15"

    # Pause & Resume
    assert client.post(f"/api/recurring-transactions/{sid}/pause", headers=headers).get_json()["data"]["status"] == "paused"
    assert client.post(f"/api/recurring-transactions/{sid}/resume", headers=headers).get_json()["data"]["status"] == "active"

    # Edit schedule (future_only) MUST NOT rewrite the past ₹699.00 transaction
    client.patch(
        f"/api/recurring-transactions/{sid}",
        headers=headers,
        json={"apply_scope": "future_only", "amount": "799.00"},
    )
    assert state["transactions"][0]["amount"] == "699.00"

    # Cancel -> stops future generation (next_due_date=None) without deleting past transaction
    cancel_res = client.post(f"/api/recurring-transactions/{sid}/cancel", headers=headers).get_json()["data"]
    assert cancel_res["status"] == "cancelled"
    assert cancel_res["next_due_date"] is None
    assert len(state["transactions"]) == 1

    # Delete schedule -> preserves past transaction cleanly (recurring_transaction_id set NULL)
    assert client.delete(f"/api/recurring-transactions/{sid}", headers=headers).status_code == 200
    assert len(state["transactions"]) == 1
    assert state["transactions"][0]["recurring_transaction_id"] is None


def test_recurring_channel_validation_security_and_cross_user_isolation(client, ec_keypair, monkeypatch):
    assert client.get("/api/recurring-transactions").status_code == 401
    assert client.post("/api/recurring-transactions", json={}).status_code == 401

    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A)
    token_b = make_es256_token(private_key, sub=USER_B)
    _install_recurring_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B})
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Reject Cash + Online (invalid payment-channel combination)
    bad_channel = client.post(
        "/api/recurring-transactions",
        headers=headers_a,
        json={
            "title": "Cash Maid",
            "amount": "2000.00",
            "transaction_type": "expense",
            "category_id": CAT_OTHER,
            "payment_method": "cash",
            "transaction_channel": "online",
            "recurrence_frequency": "monthly",
            "start_date": "2026-12-01",
        },
    )
    assert bad_channel.status_code == 400
    assert bad_channel.get_json()["error"]["code"] == "INVALID_PAYMENT_CHANNEL"

    # Reject user_id spoofing
    spoof = client.post(
        "/api/recurring-transactions",
        headers=headers_a,
        json={
            "user_id": USER_B,
            "title": "Spoof",
            "amount": "500.00",
            "transaction_type": "expense",
            "category_id": CAT_OTHER,
            "payment_method": "cash",
            "transaction_channel": "offline",
            "recurrence_frequency": "monthly",
            "start_date": "2026-12-01",
        },
    )
    assert spoof.status_code == 400

    # Valid Cash + Offline schedule owned by USER_A
    ok_res = client.post(
        "/api/recurring-transactions",
        headers=headers_a,
        json={
            "title": "Local Gym",
            "amount": "1500.00",
            "transaction_type": "expense",
            "category_id": CAT_OTHER,
            "payment_method": "cash",
            "transaction_channel": "offline",
            "recurrence_frequency": "monthly",
            "start_date": "2026-12-11",
            "reminder_days_before": 0,
        },
    )
    assert ok_res.status_code == 201
    sid = ok_res.get_json()["data"]["id"]

    # Reminder deduplication on repeated calls
    r1 = client.get("/api/recurring-transactions/reminders", headers=headers_a).get_json()["data"]
    r2 = client.get("/api/recurring-transactions/reminders", headers=headers_a).get_json()["data"]
    assert len(r1["reminders"]) == 1
    assert len(r2["reminders"]) == 1

    # Cross-user isolation: USER_B gets 404 on every endpoint targeting USER_A's schedule
    assert client.get(f"/api/recurring-transactions/{sid}", headers=headers_b).status_code == 404
    assert client.patch(f"/api/recurring-transactions/{sid}", headers=headers_b, json={"amount": "100.00"}).status_code == 404
    assert client.post(f"/api/recurring-transactions/{sid}/pause", headers=headers_b).status_code == 404
    assert client.post(f"/api/recurring-transactions/{sid}/confirm", headers=headers_b, json={}).status_code == 404
    assert client.delete(f"/api/recurring-transactions/{sid}", headers=headers_b).status_code == 404
