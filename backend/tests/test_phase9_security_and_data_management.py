import copy
import csv
from datetime import datetime, timedelta, timezone
import io
import json
import logging
from types import SimpleNamespace
import uuid
import pytest
from tests.conftest import make_es256_token
from app.services.security_service import (
    compute_otp_hash,
    constant_time_hash_equals,
    generate_six_digit_otp,
    mask_email,
)
from app.utils.supabase_rest import SupabaseRestError

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"

CAT_FOOD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CAT_SALARY = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
CAT_CUSTOM_A = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

SERVICE_TOKEN = "service-role-secret-token"


def _mock_auth(monkeypatch, public_key):
    fake_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(
        "app.middleware.authentication._get_jwks_client",
        lambda _url, _anon: fake_client,
    )


def _install_phase9_stateful_db(monkeypatch, token_to_user, *, app):
    monkeypatch.setitem(app.config, "SUPABASE_SERVICE_ROLE_KEY", SERVICE_TOKEN)
    monkeypatch.setitem(app.config, "OTP_HASH_SECRET", "phase9-test-hmac-secret")

    now = datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc)
    state = {
        "now": now,
        "fail_email": False,
        "fail_delete_db": False,
        "fail_restore_db": False,
        "sent_otp_emails": [],
        "profiles": {
            USER_A: {
                "id": USER_A,
                "full_name": "Aelees Bhuva",
                "email": "aelees07@gmail.com",
                "currency": "INR",
                "date_format": "DD MMM YYYY",
                "timezone": "Asia/Kolkata",
            },
            USER_B: {
                "id": USER_B,
                "full_name": "Priya Nair",
                "email": "priya@example.com",
                "currency": "INR",
                "date_format": "DD MMM YYYY",
                "timezone": "Asia/Kolkata",
            },
        },
        "categories": [
            {"id": CAT_FOOD, "user_id": None, "name": "Food & Dining", "icon": "utensils", "color": "#EA580C", "type": "expense", "is_default": True},
            {"id": CAT_SALARY, "user_id": None, "name": "Salary", "icon": "briefcase", "color": "#16A34A", "type": "income", "is_default": True},
            {"id": CAT_CUSTOM_A, "user_id": USER_A, "name": "Coffee Club", "icon": "coffee", "color": "#B45309", "type": "expense", "is_default": False},
        ],
        "budgets": [
            {"id": str(uuid.uuid4()), "user_id": USER_A, "category_id": CAT_FOOD, "amount": "12000.00", "period": "monthly", "start_date": "2026-12-01", "end_date": "2026-12-31"},
            {"id": str(uuid.uuid4()), "user_id": USER_B, "category_id": CAT_FOOD, "amount": "8000.00", "period": "monthly", "start_date": "2026-12-01", "end_date": "2026-12-31"},
        ],
        "recurring_transactions": [
            {
                "id": "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
                "user_id": USER_A,
                "title": "Rent Autopay",
                "description": "Monthly flat rent",
                "notes": None,
                "amount": "18000.00",
                "transaction_type": "expense",
                "category_id": CAT_FOOD,
                "payment_method": "upi",
                "transaction_channel": "online",
                "recurrence_frequency": "monthly",
                "recurrence_interval": 1,
                "recurrence_unit": "months",
                "start_date": "2026-12-01",
                "end_date": None,
                "next_due_date": "2027-01-01",
                "last_generated_date": "2026-12-01",
                "generation_mode": "auto",
                "reminder_days_before": 1,
                "status": "active",
                "timezone": "Asia/Kolkata",
            }
        ],
        "transactions": [
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "category_id": CAT_FOOD,
                "recurring_transaction_id": "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
                "title": "Generated Rent Expense",
                "description": "Auto recurring",
                "amount": "18000.00",
                "transaction_type": "expense",
                "transaction_date": "2026-12-01",
                "payment_method": "upi",
                "transaction_channel": "online",
                "notes": None,
                "created_at": "2026-12-01T09:00:00+00:00",
            },
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "category_id": CAT_CUSTOM_A,
                "recurring_transaction_id": None,
                "title": "=SUM(A1:A2) Cafe Bill",
                "description": "Espresso",
                "amount": "450.00",
                "transaction_type": "expense",
                "transaction_date": "2026-12-10",
                "payment_method": "cash",
                "transaction_channel": "offline",
                "notes": "Morning coffee",
                "created_at": "2026-12-10T09:00:00+00:00",
            },
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "category_id": CAT_SALARY,
                "recurring_transaction_id": None,
                "title": "December Salary",
                "description": "Payroll",
                "amount": "95000.00",
                "transaction_type": "income",
                "transaction_date": "2026-12-05",
                "payment_method": "bank_transfer",
                "transaction_channel": "online",
                "notes": None,
                "created_at": "2026-12-05T09:00:00+00:00",
            },
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_B,
                "category_id": CAT_FOOD,
                "recurring_transaction_id": None,
                "title": "User B Dinner",
                "description": None,
                "amount": "999.00",
                "transaction_type": "expense",
                "transaction_date": "2026-12-09",
                "payment_method": "upi",
                "transaction_channel": "online",
                "notes": None,
                "created_at": "2026-12-09T19:00:00+00:00",
            },
        ],
        "report_preferences": [
            {
                "id": str(uuid.uuid4()),
                "user_id": USER_A,
                "enabled": True,
                "frequency": "monthly",
                "report_type": "complete",
                "delivery_day": 1,
                "weekday": None,
                "day_of_month": 1,
                "month_of_year": None,
                "delivery_time": "09:00:00",
                "timezone": "Asia/Kolkata",
                "recipient_email": "aelees07@gmail.com",
                "report_format": "pdf",
                "coverage_period": "previous_period",
            }
        ],
        "otp_verifications": [],
    }

    def _current_time():
        return state["now"]

    # Controllable datetime in security_service so expiry/cooldown tests are instant and deterministic
    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return state["now"].replace(tzinfo=None)
            return state["now"].astimezone(tz)

    monkeypatch.setattr("app.services.security_service.datetime", FakeDateTime)

    def _fake_send_otp_email(**kwargs):
        if state["fail_email"]:
            raise SupabaseRestError("EMAIL_DELIVERY_FAILED", "Resend failed", 502)
        state["sent_otp_emails"].append(kwargs)
        return {"message_id": f"msg_{uuid.uuid4().hex[:10]}"}

    monkeypatch.setattr("app.services.security_service.send_security_otp_email", _fake_send_otp_email)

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
            return rows, len(rows)

        if table == "categories":
            rows = [r for r in state["categories"] if r.get("is_default") or r.get("user_id") == uid]
            return rows, len(rows)

        rows = list(state.get(table, []))
        if uid is not None:
            rows = [r for r in rows if r.get("user_id") == uid]

        for k, v in p_list:
            if k in ("select", "order", "limit"):
                continue
            if k == "id" and v.startswith("eq."):
                rows = [r for r in rows if r["id"] == v[3:]]
            elif k == "user_id" and v.startswith("eq."):
                rows = [r for r in rows if r.get("user_id") == v[3:]]
            elif k == "purpose" and v.startswith("eq."):
                rows = [r for r in rows if r.get("purpose") == v[3:]]
            elif k == "transaction_type" and v.startswith("eq."):
                rows = [r for r in rows if r.get("transaction_type") == v[3:]]
            elif k == "created_at" and v.startswith("gte."):
                cutoff = datetime.fromisoformat(v[4:].replace("Z", "+00:00"))
                rows = [
                    r for r in rows
                    if datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")) >= cutoff
                ]
            elif k == "consumed_at" and v == "not.is.null":
                rows = [r for r in rows if r.get("consumed_at") is not None]

        for k, v in p_list:
            if k == "order" and "desc" in v:
                field = v.split(".")[0]
                rows.sort(key=lambda r: str(r.get(field) or ""), reverse=True)
            elif k == "order" and "asc" in v:
                field = v.split(".")[0]
                rows.sort(key=lambda r: str(r.get(field) or ""))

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
            rec.setdefault("id", str(uuid.uuid4()))
            rec.setdefault("created_at", _current_time().isoformat())
            rec.setdefault("consumed_at", None)
            rec.setdefault("verified_at", None)
            rec.setdefault("invalidated_at", None)
            rec.setdefault("authorization_token_hash", None)
            rec.setdefault("authorization_expires_at", None)
            rec.setdefault("deleted_expense_count", None)
            state[table].append(rec)
            created.append(copy.deepcopy(rec))
        return created

    def _fake_patch(table, token, *, params, json_body):
        p_list = _parse_params(params)
        updated = []
        for row in state[table]:
            ok = True
            for k, v in p_list:
                if v.startswith("eq.") and row.get(k) != v[3:]:
                    ok = False
                elif v == "is.null" and row.get(k) is not None:
                    ok = False
            if ok:
                row.update(copy.deepcopy(json_body))
                updated.append(copy.deepcopy(row))
        return updated

    def _fake_rpc(fn_name, token, *, params=None):
        params = params or {}
        if fn_name == "verify_otp_challenge_atomic":
            cid = params["p_challenge_id"]
            uid = params["p_user_id"]
            purpose = params["p_purpose"]
            otp_hash = params["p_otp_hash"]
            auth_hash = params["p_auth_token_hash"]
            ttl = int(params.get("p_auth_ttl_seconds") or 300)

            row = next(
                (r for r in state["otp_verifications"] if r["id"] == cid and r["user_id"] == uid and r["purpose"] == purpose),
                None,
            )
            if not row:
                return [{"verified": False, "reason": "OTP_NOT_FOUND", "attempts_used": 0, "max_attempts": 5, "authorization_expires_at": None}]
            if row.get("consumed_at"):
                return [{"verified": False, "reason": "OTP_ALREADY_CONSUMED", "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": None}]
            if row.get("invalidated_at"):
                return [{"verified": False, "reason": "OTP_INVALIDATED", "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": None}]
            if row.get("verified_at"):
                return [{"verified": False, "reason": "OTP_ALREADY_VERIFIED", "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": None}]

            exp_dt = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
            if exp_dt <= _current_time():
                row["invalidated_at"] = _current_time().isoformat()
                return [{"verified": False, "reason": "OTP_EXPIRED", "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": None}]

            if row["attempts"] >= row["max_attempts"]:
                row["invalidated_at"] = _current_time().isoformat()
                return [{"verified": False, "reason": "MAX_ATTEMPTS_EXCEEDED", "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": None}]

            if row["otp_hash"].lower() != otp_hash.lower():
                row["attempts"] += 1
                reason = "INVALID_OTP"
                if row["attempts"] >= row["max_attempts"]:
                    row["invalidated_at"] = _current_time().isoformat()
                    reason = "MAX_ATTEMPTS_EXCEEDED"
                return [{"verified": False, "reason": reason, "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": None}]

            auth_exp = (_current_time() + timedelta(seconds=ttl)).isoformat()
            row["verified_at"] = _current_time().isoformat()
            row["authorization_token_hash"] = auth_hash.lower()
            row["authorization_expires_at"] = auth_exp
            return [{"verified": True, "reason": "VERIFIED", "attempts_used": row["attempts"], "max_attempts": row["max_attempts"], "authorization_expires_at": auth_exp}]

        if fn_name == "execute_delete_all_expenses_atomic":
            uid = params["p_user_id"]
            cid = params["p_challenge_id"]
            auth_hash = params["p_auth_token_hash"]
            purpose = params["p_purpose"]

            snapshot = copy.deepcopy(state)
            row = next(
                (r for r in state["otp_verifications"] if r["id"] == cid and r["user_id"] == uid and r["purpose"] == purpose),
                None,
            )
            if not row:
                return [{"deleted": False, "reason": "INVALID_AUTHORIZATION", "deleted_expenses_count": 0, "preserved_income_count": 0, "executed_at": None}]
            if row.get("consumed_at"):
                return [{"deleted": False, "reason": "AUTHORIZATION_ALREADY_CONSUMED", "deleted_expenses_count": 0, "preserved_income_count": 0, "executed_at": None}]
            if row.get("invalidated_at"):
                return [{"deleted": False, "reason": "AUTHORIZATION_INVALIDATED", "deleted_expenses_count": 0, "preserved_income_count": 0, "executed_at": None}]
            if not row.get("verified_at") or not row.get("authorization_token_hash"):
                return [{"deleted": False, "reason": "OTP_NOT_VERIFIED", "deleted_expenses_count": 0, "preserved_income_count": 0, "executed_at": None}]
            if row["authorization_token_hash"].lower() != auth_hash.lower():
                return [{"deleted": False, "reason": "INVALID_AUTHORIZATION", "deleted_expenses_count": 0, "preserved_income_count": 0, "executed_at": None}]
            auth_exp = datetime.fromisoformat(str(row["authorization_expires_at"]).replace("Z", "+00:00"))
            if auth_exp <= _current_time():
                row["invalidated_at"] = _current_time().isoformat()
                return [{"deleted": False, "reason": "AUTHORIZATION_EXPIRED", "deleted_expenses_count": 0, "preserved_income_count": 0, "executed_at": None}]

            row["consumed_at"] = _current_time().isoformat()

            if state["fail_delete_db"]:
                # Simulate full SQL transaction rollback: revert consumed_at and keep all transactions intact
                state.clear()
                state.update(snapshot)
                raise SupabaseRestError("UPSTREAM_ERROR", "Database transaction failed and rolled back.", 502)

            before_user_expenses = [t for t in state["transactions"] if t["user_id"] == uid and t["transaction_type"] == "expense"]
            state["transactions"] = [t for t in state["transactions"] if not (t["user_id"] == uid and t["transaction_type"] == "expense")]
            income_left = sum(1 for t in state["transactions"] if t["user_id"] == uid and t["transaction_type"] == "income")
            row["deleted_expense_count"] = len(before_user_expenses)
            return [{"deleted": True, "reason": "DELETED", "deleted_expenses_count": len(before_user_expenses), "preserved_income_count": income_left, "executed_at": _current_time().isoformat()}]

        if fn_name == "restore_fintrace_backup_atomic":
            uid = params["p_user_id"]
            snapshot = copy.deepcopy(state)
            if state["fail_restore_db"]:
                state.clear()
                state.update(snapshot)
                raise SupabaseRestError("UPSTREAM_ERROR", "Database restore failed and rolled back.", 502)

            cat_map = {}
            cat_ins = cat_skip = bud_ins = bud_skip = rec_ins = rec_skip = txn_ins = txn_skip = pref_ins = pref_skip = 0

            for cat in params.get("p_categories") or []:
                match = next(
                    (
                        c for c in state["categories"]
                        if (c.get("is_default") or c.get("user_id") == uid)
                        and c["name"].strip().lower() == cat["name"].strip().lower()
                        and c["type"] == cat["type"]
                    ),
                    None,
                )
                if match:
                    cat_skip += 1
                    cat_map[cat["id"]] = match["id"]
                else:
                    nid = str(uuid.uuid4())
                    state["categories"].append({
                        "id": nid,
                        "user_id": uid,
                        "name": cat["name"],
                        "icon": cat["icon"],
                        "color": cat["color"],
                        "type": cat["type"],
                        "is_default": False,
                    })
                    cat_ins += 1
                    cat_map[cat["id"]] = nid

            for b in params.get("p_budgets") or []:
                cid = cat_map.get(b.get("category_id"), b.get("category_id")) if b.get("category_id") else None
                dup = any(
                    eb["user_id"] == uid and eb.get("category_id") == cid
                    and eb["start_date"] <= b["end_date"] and eb["end_date"] >= b["start_date"]
                    for eb in state["budgets"]
                )
                if dup:
                    bud_skip += 1
                else:
                    state["budgets"].append({
                        "id": str(uuid.uuid4()),
                        "user_id": uid,
                        "category_id": cid,
                        "amount": b["amount"],
                        "period": b["period"],
                        "start_date": b["start_date"],
                        "end_date": b["end_date"],
                    })
                    bud_ins += 1

            rec_map = {}
            for r in params.get("p_recurring") or []:
                cid = cat_map.get(r["category_id"], r["category_id"])
                match = next(
                    (
                        er for er in state["recurring_transactions"]
                        if er["user_id"] == uid
                        and er["title"].strip().lower() == r["title"].strip().lower()
                        and er["amount"] == r["amount"]
                        and er["transaction_type"] == r["transaction_type"]
                        and er["recurrence_frequency"] == r["recurrence_frequency"]
                        and er["start_date"] == r["start_date"]
                    ),
                    None,
                )
                if match:
                    rec_skip += 1
                    rec_map[r["id"]] = match["id"]
                else:
                    nid = str(uuid.uuid4())
                    rec_copy = dict(r)
                    rec_copy["id"] = nid
                    rec_copy["user_id"] = uid
                    rec_copy["category_id"] = cid
                    state["recurring_transactions"].append(rec_copy)
                    rec_ins += 1
                    rec_map[r["id"]] = nid

            for t in params.get("p_transactions") or []:
                cid = cat_map.get(t["category_id"], t["category_id"])
                dup = any(
                    et["user_id"] == uid
                    and et["title"].strip().lower() == t["title"].strip().lower()
                    and et["amount"] == t["amount"]
                    and et["transaction_type"] == t["transaction_type"]
                    and et["transaction_date"] == t["transaction_date"]
                    and et["payment_method"] == t["payment_method"]
                    and et["category_id"] == cid
                    for et in state["transactions"]
                )
                if dup:
                    txn_skip += 1
                else:
                    state["transactions"].append({
                        "id": str(uuid.uuid4()),
                        "user_id": uid,
                        "category_id": cid,
                        "recurring_transaction_id": rec_map.get(t.get("recurring_transaction_id")),
                        "title": t["title"],
                        "description": t.get("description"),
                        "amount": t["amount"],
                        "transaction_type": t["transaction_type"],
                        "transaction_date": t["transaction_date"],
                        "payment_method": t["payment_method"],
                        "transaction_channel": t["transaction_channel"],
                        "notes": t.get("notes"),
                        "created_at": _current_time().isoformat(),
                    })
                    txn_ins += 1

            return {
                "inserted": {
                    "categories": cat_ins,
                    "budgets": bud_ins,
                    "recurring_transactions": rec_ins,
                    "transactions": txn_ins,
                    "report_preferences": pref_ins,
                },
                "skipped": {
                    "categories": cat_skip,
                    "budgets": bud_skip,
                    "recurring_transactions": rec_skip,
                    "transactions": txn_skip,
                    "report_preferences": pref_skip,
                },
            }

        raise AssertionError(f"Unexpected RPC {fn_name}")

    for mod in (
        "app.services.security_service",
        "app.services.data_management_service",
    ):
        monkeypatch.setattr(f"{mod}.rest_get", _fake_get, raising=False)
        monkeypatch.setattr(f"{mod}.rest_post", _fake_post, raising=False)
        monkeypatch.setattr(f"{mod}.rest_patch", _fake_patch, raising=False)
        monkeypatch.setattr(f"{mod}.rest_rpc", _fake_rpc, raising=False)

    return state


def test_otp_generation_hashing_validation_and_never_logged(app, client, ec_keypair, monkeypatch, caplog):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A, email="aelees07@gmail.com")
    state = _install_phase9_stateful_db(monkeypatch, {token_a: USER_A}, app=app)

    assert mask_email("aelees07@gmail.com") == "ael***@gmail.com"
    assert mask_email("ab@test.com") == "a***@test.com"

    with app.app_context():
        otp = generate_six_digit_otp()
        assert len(otp) == 6 and otp.isdigit()
        digest = compute_otp_hash(USER_A, "DELETE_ALL_EXPENSES", otp)
        assert len(digest) == 64
        assert digest != otp
        assert constant_time_hash_equals(digest, digest.upper())

    caplog.set_level(logging.DEBUG)
    resp = client.post(
        "/api/security/otp/request",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"purpose": "DELETE_ALL_EXPENSES"},
    )
    assert resp.status_code == 201
    data = resp.get_json()["data"]
    assert data["masked_email"] == "ael***@gmail.com"
    assert "otp" not in data and "otp_hash" not in data

    sent_otp = state["sent_otp_emails"][0]["otp_code"]
    assert len(sent_otp) == 6 and sent_otp.isdigit()
    # Critical security check: OTP must NEVER appear in logs or HTTP response
    assert sent_otp not in caplog.text
    assert sent_otp not in resp.get_data(as_text=True)

    # Reject non-6-digit OTPs and invalid purposes
    bad_purpose = client.post(
        "/api/security/otp/request",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"purpose": "TRANSFER_FUNDS"},
    )
    assert bad_purpose.status_code == 400

    bad_otp_fmt = client.post(
        "/api/security/otp/verify",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"challenge_id": data["challenge_id"], "otp": "12ab"},
    )
    assert bad_otp_fmt.status_code == 400


def test_otp_expiry_attempt_limit_cooldown_rate_limit_and_email_failure(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A, email="aelees07@gmail.com")
    token_b = make_es256_token(private_key, sub=USER_B, email="priya@example.com")
    state = _install_phase9_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B}, app=app)

    # 1. Email delivery failure must invalidate challenge and reject request
    state["fail_email"] = True
    fail_resp = client.post(
        "/api/security/otp/request",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"purpose": "DELETE_ALL_EXPENSES"},
    )
    assert fail_resp.status_code == 502
    assert state["otp_verifications"][-1]["invalidated_at"] is not None
    state["fail_email"] = False

    # Clear recent rows for clean rate/cooldown sequence
    state["otp_verifications"].clear()

    # 2. Request OTP & verify resend cooldown (60s)
    r1 = client.post(
        "/api/security/otp/request",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"purpose": "DELETE_ALL_EXPENSES"},
    )
    assert r1.status_code == 201
    c1 = r1.get_json()["data"]["challenge_id"]
    otp1 = state["sent_otp_emails"][-1]["otp_code"]

    r_cool = client.post(
        "/api/security/otp/request",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"purpose": "DELETE_ALL_EXPENSES"},
    )
    assert r_cool.status_code == 429
    assert r_cool.get_json()["error"]["code"] == "OTP_RESEND_COOLDOWN"

    # 3. Cross-user verification blocked even if challenge_id is known
    cross_verify = client.post(
        "/api/security/otp/verify",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"challenge_id": c1, "otp": otp1},
    )
    assert cross_verify.status_code == 404

    # 4. Five wrong attempts invalidate challenge
    wrong_otp = "000000" if otp1 != "000000" else "999999"
    for i in range(4):
        v = client.post(
            "/api/security/otp/verify",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"challenge_id": c1, "otp": wrong_otp},
        )
        assert v.status_code == 400
        assert v.get_json()["error"]["details"]["attempts_remaining"] == 4 - i

    v5 = client.post(
        "/api/security/otp/verify",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"challenge_id": c1, "otp": wrong_otp},
    )
    assert v5.status_code == 429
    assert v5.get_json()["error"]["code"] == "MAX_ATTEMPTS_EXCEEDED"

    # Correct OTP fails once invalidated
    v_after_max = client.post(
        "/api/security/otp/verify",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"challenge_id": c1, "otp": otp1},
    )
    assert v_after_max.status_code == 410

    # 5. Re-issue after 61s invalidates prior challenge & enforces 5-minute expiry
    state["now"] += timedelta(seconds=61)
    r2 = client.post(
        "/api/security/otp/request",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"purpose": "DELETE_ALL_EXPENSES"},
    )
    assert r2.status_code == 201
    c2 = r2.get_json()["data"]["challenge_id"]
    otp2 = state["sent_otp_emails"][-1]["otp_code"]

    state["now"] += timedelta(minutes=5, seconds=1)
    v_exp = client.post(
        "/api/security/otp/verify",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"challenge_id": c2, "otp": otp2},
    )
    assert v_exp.status_code == 410
    assert v_exp.get_json()["error"]["code"] == "OTP_EXPIRED"

    # 6. Resend rate limit (max 4 requests within 15m window -> 2 used so far, +2 succeed, 5th blocked)
    state["now"] += timedelta(seconds=61)
    assert client.post("/api/security/otp/request", headers={"Authorization": f"Bearer {token_a}"}, json={"purpose": "DELETE_ALL_EXPENSES"}).status_code == 201
    state["now"] += timedelta(seconds=61)
    assert client.post("/api/security/otp/request", headers={"Authorization": f"Bearer {token_a}"}, json={"purpose": "DELETE_ALL_EXPENSES"}).status_code == 201
    state["now"] += timedelta(seconds=61)
    r_limit = client.post("/api/security/otp/request", headers={"Authorization": f"Bearer {token_a}"}, json={"purpose": "DELETE_ALL_EXPENSES"})
    assert r_limit.status_code == 429
    assert r_limit.get_json()["error"]["code"] == "OTP_RATE_LIMIT_EXCEEDED"


def test_atomic_expense_deletion_preserves_income_recurring_budgets_and_blocks_reuse(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A, email="aelees07@gmail.com")
    token_b = make_es256_token(private_key, sub=USER_B, email="priya@example.com")
    state = _install_phase9_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B}, app=app)

    # Unauthorized & invalid authorization rejections
    assert client.post("/api/transactions/delete-all-expenses", json={"authorization_id": f"{uuid.uuid4()}.{'x'*32}"}).status_code == 401
    assert client.post(
        "/api/transactions/delete-all-expenses",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"authorization_id": "invalid-ref"},
    ).status_code == 400

    # Request & verify OTP
    req = client.post("/api/security/otp/request", headers={"Authorization": f"Bearer {token_a}"}, json={"purpose": "DELETE_ALL_EXPENSES"})
    cid = req.get_json()["data"]["challenge_id"]
    otp = state["sent_otp_emails"][-1]["otp_code"]

    ver = client.post("/api/security/otp/verify", headers={"Authorization": f"Bearer {token_a}"}, json={"challenge_id": cid, "otp": otp})
    assert ver.status_code == 200
    auth_id = ver.get_json()["data"]["authorization_id"]

    # OTP verification itself is single-use
    ver_reuse = client.post("/api/security/otp/verify", headers={"Authorization": f"Bearer {token_a}"}, json={"challenge_id": cid, "otp": otp})
    assert ver_reuse.status_code == 409

    # Cross-user attempt with User A's authorization_id fails
    cross_del = client.post(
        "/api/transactions/delete-all-expenses",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"authorization_id": auth_id},
    )
    assert cross_del.status_code == 403

    # Simulated DB failure rolls back transaction cleanly (expenses untouched, authorization still unconsumed)
    state["fail_delete_db"] = True
    rollback_resp = client.post(
        "/api/transactions/delete-all-expenses",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"authorization_id": auth_id},
    )
    assert rollback_resp.status_code == 502
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A and t["transaction_type"] == "expense") == 2
    state["fail_delete_db"] = False

    # Valid atomic deletion executes cleanly
    del_resp = client.post(
        "/api/transactions/delete-all-expenses",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"authorization_id": auth_id},
    )
    assert del_resp.status_code == 200
    del_data = del_resp.get_json()["data"]
    assert del_data["deleted_expenses_count"] == 2
    assert del_data["preserved_income_count"] == 1
    assert del_data["message"] == "All expense transactions have been successfully deleted."

    # Verify strict preservation invariants:
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A and t["transaction_type"] == "expense") == 0
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A and t["transaction_type"] == "income") == 1
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_B) == 1  # User B isolated!
    assert len(state["budgets"]) == 2
    assert len(state["recurring_transactions"]) == 1
    assert len(state["categories"]) == 3
    assert len(state["report_preferences"]) == 1

    # Reusing consumed authorization_id must fail (single-use atomic guarantee)
    reuse_del = client.post(
        "/api/transactions/delete-all-expenses",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"authorization_id": auth_id},
    )
    assert reuse_del.status_code == 409
    assert reuse_del.get_json()["error"]["code"] == "AUTHORIZATION_ALREADY_CONSUMED"


def test_backup_generation_export_validation_duplicate_handling_and_restore(app, client, ec_keypair, monkeypatch):
    private_key, public_key = ec_keypair
    _mock_auth(monkeypatch, public_key)
    token_a = make_es256_token(private_key, sub=USER_A, email="aelees07@gmail.com")
    token_b = make_es256_token(private_key, sub=USER_B, email="priya@example.com")
    state = _install_phase9_stateful_db(monkeypatch, {token_a: USER_A, token_b: USER_B}, app=app)

    # 1. JSON Backup contains user's records & excludes sensitive secrets
    b_resp = client.get("/api/data-management/backup", headers={"Authorization": f"Bearer {token_a}"})
    assert b_resp.status_code == 200
    backup_doc = json.loads(b_resp.get_data(as_text=True))
    assert backup_doc["backup_version"] == "1.0"
    assert backup_doc["counts"]["transactions"] == 3  # Only User A's txns, never User B's
    assert "otp_verifications" not in backup_doc["data"]
    raw_txt = b_resp.get_data(as_text=True).lower()
    assert "otp_hash" not in raw_txt and "access_token" not in raw_txt and "password" not in raw_txt

    # 2. CSV Personal Data Export applies spreadsheet formula sanitization
    csv_resp = client.get("/api/data-management/export?format=csv", headers={"Authorization": f"Bearer {token_a}"})
    assert csv_resp.status_code == 200
    csv_rows = list(csv.reader(io.StringIO(csv_resp.get_data(as_text=True).lstrip("\ufeff"))))
    titles = [r[2] for r in csv_rows[1:]]
    assert "'=SUM(A1:A2) Cafe Bill" in titles

    # 3. Validation failures: invalid JSON upload, wrong extension, unsupported version, bad amount, missing category, oversized
    assert client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        data={"file": (io.BytesIO(b"{not-json"), "backup.txt")},
        content_type="multipart/form-data",
    ).status_code == 400

    assert client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        data={"file": (io.BytesIO(b"{bad json"), "backup.json")},
        content_type="multipart/form-data",
    ).status_code == 400

    bad_ver = copy.deepcopy(backup_doc)
    bad_ver["backup_version"] = "9.9"
    assert client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": bad_ver},
    ).status_code == 400

    bad_amt = copy.deepcopy(backup_doc)
    bad_amt["data"]["transactions"][0]["amount"] = "-25.00"
    assert client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": bad_amt},
    ).status_code == 400

    missing_cat = copy.deepcopy(backup_doc)
    missing_cat["data"]["transactions"][0]["category_id"] = str(uuid.uuid4())
    assert client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": missing_cat},
    ).status_code == 400

    monkeypatch.setitem(app.config, "MAX_BACKUP_BYTES", 512)
    assert client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": backup_doc},
    ).status_code == 413
    monkeypatch.setitem(app.config, "MAX_BACKUP_BYTES", 5 * 1024 * 1024)

    # 4. Duplicate preview detects existing records and aborts when conflict_mode='error'
    dup_preview = client.post(
        "/api/data-management/restore/preview",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": backup_doc, "conflict_mode": "skip"},
    )
    assert dup_preview.status_code == 200
    assert dup_preview.get_json()["data"]["summary"]["transactions"]["duplicates_skipped"] == 3

    conflict_commit = client.post(
        "/api/data-management/restore",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": backup_doc, "conflict_mode": "error", "confirm": True},
    )
    assert conflict_commit.status_code == 409

    # 5. Simulate deleting User A's expenses, test rollback on restore failure, then restore cleanly!
    state["transactions"] = [t for t in state["transactions"] if not (t["user_id"] == USER_A and t["transaction_type"] == "expense")]
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A and t["transaction_type"] == "expense") == 0

    state["fail_restore_db"] = True
    failed_restore = client.post(
        "/api/data-management/restore",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": backup_doc, "conflict_mode": "skip", "confirm": True},
    )
    assert failed_restore.status_code == 502
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A and t["transaction_type"] == "expense") == 0
    state["fail_restore_db"] = False

    # Restore succeeds and imports only the 2 missing expense transactions (skipping existing salary income)
    ok_restore = client.post(
        "/api/data-management/restore",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"backup": backup_doc, "conflict_mode": "skip", "confirm": True},
    )
    assert ok_restore.status_code == 200
    res_data = ok_restore.get_json()["data"]["result"]
    assert res_data["inserted"]["transactions"] == 2
    assert res_data["skipped"]["transactions"] == 1
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A and t["transaction_type"] == "expense") == 2

    # 6. Cross-user isolation: restoring User A's backup under User B binds records ONLY to User B, never modifies User A
    user_a_before = sum(1 for t in state["transactions"] if t["user_id"] == USER_A)
    restore_b = client.post(
        "/api/data-management/restore",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"backup": backup_doc, "conflict_mode": "skip", "confirm": True},
    )
    assert restore_b.status_code == 200
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_A) == user_a_before
    assert sum(1 for t in state["transactions"] if t["user_id"] == USER_B) == 4
