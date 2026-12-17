from datetime import datetime, timezone
import logging
from typing import Any
import uuid
from app.services.insights.anomaly_detector import detect_spending_anomalies
from app.services.insights.context_loader import (
    get_cached_result,
    invalidate_user_insights_cache,
    load_financial_context,
    set_cached_result,
)
from app.services.insights.financial_health import calculate_financial_health
from app.services.insights.recommendation_engine import generate_smart_recommendations
from app.services.insights.savings_analyzer import analyze_savings_and_habits
from app.services.insights.spending_analyzer import analyze_spending_patterns
from app.utils.supabase_rest import SupabaseRestError, rest_get, rest_patch, rest_post

logger = logging.getLogger("fintrace.insights.orchestrator")


def _validate_uuid(raw: str | None, field: str = "insight_id") -> str:
    try:
        return str(uuid.UUID(str(raw).strip()))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", f"Invalid {field} UUID.", 400) from exc


def _persist_insights_deduplicated(
    user_ctx: dict[str, Any],
    candidates: list[dict[str, Any]],
    *,
    period_start: str,
    period_end: str,
) -> list[dict[str, Any]]:
    """
    Persist generated insights cleanly into public.financial_insights using dedup_key.
    Respects user's read & dismissed flags without regenerating duplicate records.
    """
    token = user_ctx["access_token"]
    uid = user_ctx["id"]

    try:
        existing_rows, _ = rest_get(
            "financial_insights",
            token,
            params=[
                ("user_id", f"eq.{uid}"),
                ("select", "*"),
                ("order", "generated_at.desc"),
            ],
            range_header="0-199",
        )
    except SupabaseRestError as exc:
        if exc.status_code >= 500 or exc.code == "UPSTREAM_ERROR":
            logger.debug("Skipping insight persistence: %s", exc.code)
            return []
        raise

    existing_keys = {row["dedup_key"] for row in existing_rows if row.get("dedup_key")}
    to_insert: list[dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for cand in candidates:
        dkey = cand.get("dedup_key")
        if not dkey or dkey in existing_keys:
            continue
        existing_keys.add(dkey)
        to_insert.append(
            {
                "user_id": uid,
                "insight_type": cand["insight_type"],
                "dedup_key": dkey,
                "title": str(cand["title"])[:200],
                "description": str(cand["description"])[:1200],
                "evidence": cand.get("evidence") or {},
                "priority": cand.get("priority") or "informational",
                "confidence": round(float(cand.get("confidence") or 0.8), 2),
                "related_category_id": cand.get("related_category_id"),
                "related_transaction_id": cand.get("related_transaction_id"),
                "related_budget_id": cand.get("related_budget_id"),
                "action_url": cand.get("action_url"),
                "period_start": cand.get("period_start") or period_start,
                "period_end": cand.get("period_end") or period_end,
                "generated_at": now_iso,
            }
        )

    for row in to_insert:
        try:
            inserted = rest_post("financial_insights", token, json_body=row)
            if inserted:
                existing_rows.insert(0, inserted[0])
        except SupabaseRestError as exc:
            if exc.status_code != 409:
                logger.debug("Insight persistence warning: %s", exc.code)

    return existing_rows


def _build_full_analysis(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    ctx = load_financial_context(user_ctx, query)
    uid = user_ctx["id"]
    p_start = ctx["date_range"]["start_date"]
    p_end = ctx["date_range"]["end_date"]

    patterns = analyze_spending_patterns(user_ctx, query, context=ctx)
    anomalies = detect_spending_anomalies(user_ctx, query, context=ctx)
    savings = analyze_savings_and_habits(user_ctx, query, context=ctx)
    recs = generate_smart_recommendations(
        user_ctx,
        query,
        context=ctx,
        patterns_result=patterns,
        anomalies_result=anomalies,
        savings_result=savings,
    )
    health = calculate_financial_health(user_ctx, query, context=ctx, savings_result=savings)

    candidates: list[dict[str, Any]] = []
    candidates.extend(patterns.get("patterns", []))
    candidates.extend(anomalies.get("anomalies", []))
    candidates.extend(anomalies.get("weekly_spikes", []))
    candidates.extend(savings.get("observations", []))
    candidates.extend(recs.get("recommendations", []))
    if health.get("available"):
        candidates.append(
            {
                "dedup_key": f"health:{p_start}:{p_end}",
                "insight_type": "financial_health",
                "title": f"Financial Health Indicator: {health['score']}/100 ({health['band']})",
                "description": health["formula_summary"],
                "evidence": {
                    "score": health["score"],
                    "previous_score": health["previous_score"],
                    "band": health["band"],
                },
                "priority": "informational" if health["score"] >= 60 else "medium",
                "confidence": 0.90,
                "action_url": "/insights",
            }
        )

    history = _persist_insights_deduplicated(
        user_ctx,
        candidates,
        period_start=p_start,
        period_end=p_end,
    )

    bundle = {
        "date_range": ctx["date_range"],
        "spending_patterns": patterns,
        "anomalies": anomalies,
        "savings_analysis": savings,
        "recommendations": recs,
        "financial_health": health,
        "history": history,
    }
    set_cached_result(uid, f"overview:{query.get('period', 'this_month')}", p_start, p_end, bundle)
    return bundle


def get_insights_overview(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    include_dismissed = (query.get("include_dismissed") or "").strip().lower() == "true"
    ctx_probe = None

    # Use shared cache when exact date window matches & user data version hasn't changed
    if query.get("start_date") and query.get("end_date"):
        cached = get_cached_result(
            user_ctx["id"],
            f"overview:{query.get('period', 'custom')}",
            query["start_date"],
            query["end_date"],
        )
        if cached is not None:
            history = _fetch_history_rows(user_ctx, include_dismissed=include_dismissed)
            return {**cached, "history": history}

    bundle = _build_full_analysis(user_ctx, query)
    history = _fetch_history_rows(user_ctx, include_dismissed=include_dismissed)
    return {**bundle, "history": history}


def _fetch_history_rows(user_ctx: dict[str, Any], *, include_dismissed: bool = False) -> list[dict[str, Any]]:
    params: list[tuple[str, str]] = [
        ("user_id", f"eq.{user_ctx['id']}"),
        ("select", "*"),
        ("order", "is_read.asc,generated_at.desc"),
    ]
    if not include_dismissed:
        params.append(("is_dismissed", "eq.false"))
    try:
        rows, _ = rest_get("financial_insights", user_ctx["access_token"], params=params, range_header="0-99")
        return rows
    except SupabaseRestError:
        return []


def get_spending_patterns(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    return analyze_spending_patterns(user_ctx, query)


def get_anomalies(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    return detect_spending_anomalies(user_ctx, query)


def get_savings_analysis(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    return analyze_savings_and_habits(user_ctx, query)


def get_recommendations(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    return generate_smart_recommendations(user_ctx, query)


def get_financial_health(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    return calculate_financial_health(user_ctx, query)


def mark_insight_read(user_ctx: dict[str, Any], insight_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(insight_id)
    patched = rest_patch(
        "financial_insights",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={
            "is_read": True,
            "read_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Financial insight not found.", 404)
    invalidate_user_insights_cache(user_ctx["id"])
    return patched[0]


def dismiss_insight(user_ctx: dict[str, Any], insight_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(insight_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    patched = rest_patch(
        "financial_insights",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={
            "is_dismissed": True,
            "dismissed_at": now_iso,
            "is_read": True,
            "read_at": now_iso,
        },
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Financial insight not found.", 404)
    invalidate_user_insights_cache(user_ctx["id"])
    return patched[0]
