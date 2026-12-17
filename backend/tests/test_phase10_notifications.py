import copy
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
import uuid
import pytest
from tests.conftest import make_es256_token
from app.services.notification_service import (
    dispatch_notification,
    is_within_quiet_hours,
)
from app.services.notification_worker_service import process_notification_deliveries_and_cleanup
from app.services.recurring_worker_service import process_due_recurring_schedules
from app.utils.supabase_rest import SupabaseRestError

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"
CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
SERVICE_TOKEN = "service-role-secret-token"


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _install_phase10_stateful_db(monkeypatch, token_to_user, *, app):
    monkeypatch.setitem(app.config, "SUPABASE_SERVICE_ROLE_KEY", SERVICE_TOKEN)
    monkeypatch.setitem(app.config, "RESEND_API_KEY", "re_test_key")
    monkeypatch.setitem(app.config, "REPORT_FROM_EMAIL", "alerts@fintrace.test")

    state = {
        "now": datetime(2026, 12, 17, 17, 0, tzinfo=timezone.utc),  # 22:30 IST (Asia/Kolkata)
        "fail_email": False,
        "sent_emails": [],
        "profiles": {
            USER_A: {
                "id": USER_A,
                "full_name": "Aelees Bhuva",
                "email": "aelees07@gmail.com",
                "currency": "INR",
                "timezone": "Asia/Kolkata",
            },
            USER_B: {
                "id": USER_B,
                "full_name": "Priya Nair",
                "email": "priya@example.com",
                "currency": "INR",
                "timezone": "Asia/Kolkata",
            },
        },
        "notification_preferences": [
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "in_app_enabled": True,
                "email_enabled": True,
                "transaction_notifications": True,
                "budget_alerts": True,
                "recurring_reminders": True,
                "report_notifications": True,
                "security_notifications": True,
                "optional_activity_notifications": False,
                "email_budget_alerts": True,
                "email_recurring_reminders": True,
                "email_report_notifications": True,
                "email_security_events": True,
                "budget_alerts_enabled": True,
                "recurring_reminders_enabled": True,
                "reminder_days_before": [0, 1, 3],
                "timezone": "Asia/Kolkata",
                "preferred_language": "en",
                "quiet_hours_enabled": False,
                "quiet_hours_start": "22:00:00",
                "quiet_hours_end": "07:00:00",
                "retention_days": 90,
            }
        ],
        "notifications": [],
        "notification_delivery_logs": [],
        "recurring_transactions": [],
        "recurring_occurrences": [],
        "recurring_reminders": [],
        "transactions": [],
        "budgets": [],
        "budget_alerts": [],
        "categories": [
            {"id": CAT_FOOD, "user_id": None, "name": "Food", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True}
        ],
    }

    def _fake_send_notification_email(**kwargs):
        if state["fail_email"]:
            raise SupabaseRestError("EMAIL_DELIVERY_FAILED", "Simulated Resend outage", 502)
        state["sent_emails"].append(kwargs)
        return {"message_id": f"email_{uuid.uuid4().hex[:10]}"}

    monkeypatch.setattr("app.services.notification_service.send_notification_email", _fake_send_notification_email)
    monkeypatch.setattr("app.services.notification_worker_service.send_notification_email", _fake_send_notification_email)
    monkeypatch.setattr("app.services.recurring_worker_service.get_service_role_token", lambda: SERVICE_TOKEN)
    monkeypatch.setattr("app.services.notification_worker_service.get_service_role_token", lambda: SERVICE_TOKEN)

    def _parse_params(params):
        return list(params.items()) if isinstance(params, dict) else list(params or [])

    def _fake_get(table, token, *, params=None, range_header=None, count_exact=False):
        uid = None if token == SERVICE_TOKEN else token_to_user[token]
        p_list = _parse_params(params)

        if table == "profiles":
            rows = list(state["profiles"].values())
            for k, v in p_list:
                if k == "id" and v.startswith("eq."):
                    rows = [r for r in rows if r["id"] == v[3:]]
            return copy.deepcopy(rows), len(rows)

        rows = list(state.get(table, []))
        if uid is not None:
            rows = [r for r in rows if r.get("user_id") == uid]

        for k, v in p_list:
            if k in ("select", "order", "limit"):
                continue
            if k == "or" and "expires_at" in v:
                now_iso = state["now"].isoformat()
                rows = [
                    r for r in rows
                    if not r.get("expires_at")
                    or datetime.fromisoformat(str(r["expires_at"]).replace("Z", "+00:00"))
                    > datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
                ]
                continue
            if k == "id" and v.startswith("eq."):
                rows = [r for r in rows if r["id"] == v[3:]]
            elif k == "user_id" and v.startswith("eq."):
                rows = [r for r in rows if r.get("user_id") == v[3:]]
            elif k == "category" and v.startswith("eq."):
                rows = [r for r in rows if r.get("category") == v[3:]]
            elif k == "priority" and v.startswith("eq."):
                rows = [r for r in rows if r.get("priority") == v[3:]]
            elif k == "is_read" and v.startswith("eq."):
                want = v[3:] == "true"
                rows = [r for r in rows if bool(r.get("is_read")) is want]
            elif k == "channel" and v.startswith("eq."):
                rows = [r for r in rows if r.get("channel") == v[3:]]
            elif k == "status" and v.startswith("in.("):
                allowed = set(v[4:-1].split(","))
                rows = [r for r in rows if r.get("status") in allowed]
            elif k == "status" and v.startswith("eq."):
                rows = [r for r in rows if r.get("status") == v[3:]]
            elif k == "generation_mode" and v.startswith("eq."):
                rows = [r for r in rows if r.get("generation_mode") == v[3:]]
            elif k == "retry_count" and v.startswith("lt."):
                rows = [r for r in rows if int(r.get("retry_count") or 0) < int(v[3:])]
            elif k == "recurring_transaction_id" and v.startswith("eq."):
                rows = [r for r in rows if r.get("recurring_transaction_id") == v[3:]]
            elif k == "scheduled_date" and v.startswith("eq."):
                rows = [r for r in rows if str(r.get("scheduled_date")) == v[3:]]
            elif k == "days_before" and v.startswith("eq."):
                rows = [r for r in rows if int(r.get("days_before")) == int(v[3:])]

        for k, v in p_list:
            if k == "order" and "is_read.asc,created_at.desc" in v:
                rows.sort(key=lambda r: (bool(r.get("is_read")), -datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")).timestamp()))

        total = len(rows)
        if range_header and "-" in range_header:
            a, b = range_header.split("-", 1)
            rows = rows[int(a):int(b) + 1]
        for k, v in p_list:
            if k == "limit":
                rows = rows[:int(v)]
        return copy.deepcopy(rows), total

    def _fake_post(table, token, *, json_body):
        items = json_body if isinstance(json_body, list) else [json_body]
        created = []
        for item in items:
            rec = dict(item)
            if table in ("notifications", "notification_delivery_logs") and rec.get("idempotency_key"):
                if any(r.get("idempotency_key") == rec["idempotency_key"] for r in state[table]):
                    raise SupabaseRestError("CONFLICT", "Duplicate idempotency_key", 409)
            if table == "recurring_reminders":
                if any(
                    r["recurring_transaction_id"] == rec["recurring_transaction_id"]
                    and str(r["scheduled_date"]) == str(rec["scheduled_date"])
                    and int(r["days_before"]) == int(rec["days_before"])
                    for r in state["recurring_reminders"]
                ):
                    raise SupabaseRestError("CONFLICT", "Duplicate reminder", 409)

            rec.setdefault("id", str(uuid.uuid4()))
            rec.setdefault("created_at", state["now"].isoformat())
            rec.setdefault("is_read", False)
            if table == "notification_preferences":
                if "budget_alerts" in rec:
                    rec["budget_alerts_enabled"] = rec["budget_alerts"]
                if "recurring_reminders" in rec:
                    rec["recurring_reminders_enabled"] = rec["recurring_reminders"]
            state[table].append(rec)
            created.append(copy.deepcopy(rec))
        return created

    def _fake_patch(table, token, *, params, json_body):
        uid = None if token == SERVICE_TOKEN else token_to_user[token]
        p_list = _parse_params(params)
        updated = []
        for row in state[table]:
            if uid is not None and row.get("user_id") != uid:
                continue
            ok = True
            for k, v in p_list:
                if v.startswith("eq."):
                    val = v[3:]
                    if k == "is_read":
                        if bool(row.get(k)) != (val == "true"):
                            ok = False
                    elif str(row.get(k)) != val:
                        ok = False
            if ok:
                row.update(copy.deepcopy(json_body))
                if table == "notification_preferences":
                    if "budget_alerts" in json_body:
                        row["budget_alerts_enabled"] = bool(json_body["budget_alerts"])
                    if "recurring_reminders" in json_body:
                        row["recurring_reminders_enabled"] = bool(json_body["recurring_reminders"])
                updated.append(copy.deepcopy(row))
        return updated

    def _fake_delete(table, token, *, params):
        uid = None if token == SERVICE_TOKEN else token_to_user[token]
        p_list = _parse_params(params)
        kept = []
        deleted = []
        for row in state[table]:
            if uid is not None and row.get("user_id") != uid:
                kept.append(row)
                continue
            ok = True
            for k, v in p_list:
                if v.startswith("eq."):
                    val = v[3:]
                    if k == "is_read":
                        if bool(row.get(k)) != (val == "true"):
                            ok = False
                    elif str(row.get(k)) != val:
                        ok = False
                elif k == "expires_at" and v.startswith("lte."):
                    cutoff = datetime.fromisoformat(v[4:].replace("Z", "+00:00"))
                    exp = row.get("expires_at")
                    if not exp or datetime.fromisoformat(str(exp).replace("Z", "+00:00")) > cutoff:
                        ok = False
            if ok:
                deleted.append(copy.deepcopy(row))
            else:
                kept.append(row)
        state[table] = kept
        return deleted

    for mod in (
        "app.services.notification_service",
        "app.services.notification_worker_service",
        "app.services.recurring_worker_service",
    ):
        monkeypatch.setattr(f"{mod}.rest_get", _fake_get, raising=False)
        monkeypatch.setattr(f"{mod}.rest_post", _fake_post, raising=False)
        monkeypatch.setattr(f"{mod}.rest_patch", _fake_patch, raising=False)
        monkeypatch.setattr(f"{mod}.rest_delete", _fake_delete, raising=False)

    return state


def test_notification_crud_filters_priorities_idempotency_and_cross_user_isolation(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A, email="aelees07@gmail.com")
    token_b = make_es256_token(private_key, sub=USER_B, email="priya@example.com")
    state = _install_phase10_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B}, app=app)

    # Unauthenticated check
    assert client.get("/api/notifications").status_code == 401

    user_a_ctx = {"id": USER_A, "access_token": token_a, "email": "aelees07@gmail.com", "full_name": "Aelees"}
    with app.app_context():
        r1 = dispatch_notification(
            user_a_ctx,
            category="budgets",
            priority="critical",
            title="Food budget exceeded",
            message="Exceeded monthly budget cap.",
            action_url="/budgets",
            idempotency_key="budget-100-dec",
            send_email=True,
        )
        assert r1["created"] is True
        assert r1["email_status"] == "sent"

        # Duplicate prevention via idempotency_key
        dup = dispatch_notification(
            user_a_ctx,
            category="budgets",
            priority="critical",
            title="Food budget exceeded",
            message="Exceeded monthly budget cap.",
            idempotency_key="budget-100-dec",
            send_email=True,
        )
        assert dup["created"] is False and dup["duplicate"] is True
        assert len(state["sent_emails"]) == 1  # No duplicate email!

        dispatch_notification(
            user_a_ctx,
            category="reports",
            priority="informational",
            title="Monthly report ready",
            message="Your monthly financial report is ready.",
        )

    # Unread count & category filtering
    unread_resp = client.get("/api/notifications/unread-count", headers={"Authorization": f"Bearer {token_a}"})
    assert unread_resp.status_code == 200
    assert unread_resp.get_json()["data"]["unread_count"] == 2

    budget_list = client.get("/api/notifications?category=budgets", headers={"Authorization": f"Bearer {token_a}"})
    assert budget_list.status_code == 200
    b_items = budget_list.get_json()["data"]["notifications"]
    assert len(b_items) == 1 and b_items[0]["priority"] == "critical"
    nid_budget = b_items[0]["id"]

    # Cross-user isolation: User B cannot view, mark read, or delete User A's notification
    assert client.get("/api/notifications", headers={"Authorization": f"Bearer {token_b}"}).get_json()["data"]["notifications"] == []
    assert client.patch(f"/api/notifications/{nid_budget}/read", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.delete(f"/api/notifications/{nid_budget}", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404

    # Mark single read -> unread count drops to 1
    assert client.patch(f"/api/notifications/{nid_budget}/read", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    assert client.get("/api/notifications/unread-count", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]["unread_count"] == 1

    # Clear read removes only read item, keeping remaining unread item
    clr = client.delete("/api/notifications/read", headers={"Authorization": f"Bearer {token_a}"})
    assert clr.status_code == 200 and clr.get_json()["data"]["deleted_count"] == 1
    assert len(state["notifications"]) == 1

    # Mark all read & delete individual
    assert client.patch("/api/notifications/read-all", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    assert client.get("/api/notifications/unread-count", headers={"Authorization": f"Bearer {token_a}"}).get_json()["data"]["unread_count"] == 0
    rem_id = state["notifications"][0]["id"]
    assert client.delete(f"/api/notifications/{rem_id}", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    assert state["notifications"] == []


def test_preferences_mandatory_security_quiet_hours_timezone_retry_and_retention(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A, email="aelees07@gmail.com")
    state = _install_phase10_stateful_db(monkeypatch, {token_a: USER_A}, app=app)

    # 1. Default timezone is Asia/Kolkata
    pref_get = client.get("/api/notifications/preferences", headers={"Authorization": f"Bearer {token_a}"})
    assert pref_get.status_code == 200
    assert pref_get.get_json()["data"]["timezone"] == "Asia/Kolkata"

    # 2. Cannot disable mandatory security alerts
    bad_sec = client.patch(
        "/api/notifications/preferences",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"security_notifications": False},
    )
    assert bad_sec.status_code == 400
    assert client.patch(
        "/api/notifications/preferences",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"email_security_events": False},
    ).status_code == 400

    # 3. Enable overnight quiet hours (22:00-07:00 IST) and disable email_budget_alerts
    upd = client.patch(
        "/api/notifications/preferences",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
            "email_budget_alerts": False,
            "reminder_days_before": [0, 7],
            "retention_days": 30,
        },
    )
    assert upd.status_code == 200
    assert upd.get_json()["data"]["reminder_days_before"] == [0, 7]

    user_a_ctx = {"id": USER_A, "access_token": token_a, "email": "aelees07@gmail.com", "full_name": "Aelees"}

    # Check quiet hours calculation directly (22:30 IST -> quiet, resume 07:00 IST = 01:30 UTC next day)
    quiet, resume_utc = is_within_quiet_hours(
        state["now"], enabled=True, tz_name="Asia/Kolkata", start_str="22:00:00", end_str="07:00:00"
    )
    assert quiet is True and resume_utc == datetime(2026, 12, 18, 1, 30, tzinfo=timezone.utc)

    with app.app_context():
        # Disabled category email must NOT send or queue email
        r_disabled = dispatch_notification(
            user_a_ctx,
            category="budgets",
            priority="warning",
            title="Budget 90%",
            message="90% used.",
            send_email=True,
            now_utc=state["now"],
        )
        assert r_disabled["created"] is True and r_disabled["email_status"] == "not_requested"

        # Mandatory security email bypasses quiet hours & sends immediately
        r_sec = dispatch_notification(
            user_a_ctx,
            category="security",
            priority="critical",
            title="All Expenses Deleted",
            message="Security notice.",
            force_security=True,
            send_email=True,
            now_utc=state["now"],
        )
        assert r_sec["email_status"] == "sent"
        assert len(state["sent_emails"]) == 1

        # Enabled recurring reminder email during quiet hours gets DEFERRED until 07:00 IST
        r_rem = dispatch_notification(
            user_a_ctx,
            category="reminders",
            priority="informational",
            title="Upcoming Rent",
            message="Rent due in 7 days.",
            send_email=True,
            now_utc=state["now"],
        )
        assert r_rem["email_status"] == "deferred"
        assert len(state["sent_emails"]) == 1  # Still 1; not sent during quiet hours!

        # Run worker during quiet hours -> still stays deferred
        w_early = process_notification_deliveries_and_cleanup(now_utc=state["now"] + timedelta(minutes=10))
        assert w_early["emails_sent"] == 0

        # Advance past 07:00 IST (02:00 UTC next day) with temporary Resend outage -> schedules retry
        after_quiet = datetime(2026, 12, 18, 2, 0, tzinfo=timezone.utc)
        state["fail_email"] = True
        w_fail = process_notification_deliveries_and_cleanup(now_utc=after_quiet)
        assert w_fail["failed_retries"] == 1
        assert len(state["sent_emails"]) == 1

        # Advance past 2-minute backoff with Resend recovered -> sends cleanly
        state["fail_email"] = False
        w_ok = process_notification_deliveries_and_cleanup(now_utc=after_quiet + timedelta(minutes=5))
        assert w_ok["emails_sent"] == 1
        assert len(state["sent_emails"]) == 2

        # Purge expired notifications past 30-day retention
        assert len(state["notifications"]) == 3
        w_purge = process_notification_deliveries_and_cleanup(now_utc=after_quiet + timedelta(days=35))
        assert w_purge["expired_deleted"] == 3
        assert len(state["notifications"]) == 0


def test_worker_multi_timing_reminders_respects_timezone_and_preferences(app, monkeypatch):
    monkeypatch.setitem(app.config, "SUPABASE_SERVICE_ROLE_KEY", SERVICE_TOKEN)
    state = _install_phase10_stateful_db(monkeypatch, {}, app=app)

    # Set next_due_date to 2026-12-24 (7 days from 2026-12-17 in Asia/Kolkata)
    # Schedule leaves reminder_days_before=None -> inherits user preference [0, 1, 3, 7]
    state["notification_preferences"][0]["reminder_days_before"] = [0, 7]
    state["recurring_transactions"].append(
        {
            "id": str(uuid.uuid4()),
            "user_id": USER_A,
            "title": "Health Insurance",
            "amount": "5000.00",
            "transaction_type": "expense",
            "category_id": CAT_FOOD,
            "payment_method": "upi",
            "transaction_channel": "online",
            "recurrence_frequency": "yearly",
            "recurrence_interval": 1,
            "recurrence_unit": "years",
            "start_date": "2026-12-24",
            "end_date": None,
            "next_due_date": "2026-12-24",
            "generation_mode": "manual",
            "reminder_days_before": None,
            "status": "active",
            "timezone": "Asia/Kolkata",
        }
    )

    with app.app_context():
        # 2026-12-17 18:40 UTC = 2026-12-18 00:10 IST -> 6 days before -> matches 7-day reminder window!
        utc_evening = datetime(2026, 12, 17, 18, 40, tzinfo=timezone.utc)
        stats1 = process_due_recurring_schedules(now_utc=utc_evening)
        assert stats1["reminders_created"] == 1
        assert any(n["category"] == "reminders" and "Health Insurance" in n["title"] for n in state["notifications"])

        # Running worker again for the same window does NOT duplicate notifications
        stats2 = process_due_recurring_schedules(now_utc=utc_evening + timedelta(minutes=5))
        assert stats2["reminders_created"] == 0
        assert sum(1 for n in state["notifications"] if n["category"] == "reminders") == 1
