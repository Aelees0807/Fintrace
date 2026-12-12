import calendar
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.services.analytics_service import _month_bounds, _subtract_months


def _resolve_tz(tz_name: str | None):
    cleaned = (tz_name or "Asia/Kolkata").strip() or "Asia/Kolkata"
    try:
        return ZoneInfo(cleaned), cleaned
    except ZoneInfoNotFoundError:
        try:
            return ZoneInfo("Asia/Kolkata"), "Asia/Kolkata"
        except ZoneInfoNotFoundError:
            return timezone(timedelta(hours=5, minutes=30)), "Asia/Kolkata"


def _parse_time_str(delivery_time: str | None) -> time:
    raw = (delivery_time or "09:00:00").strip()
    parts = [int(p) for p in raw.split(":")]
    hh = parts[0] if len(parts) > 0 else 9
    mm = parts[1] if len(parts) > 1 else 0
    ss = parts[2] if len(parts) > 2 else 0
    return time(hour=hh, minute=mm, second=ss)


def compute_next_scheduled_at(
    *,
    frequency: str,
    weekday: int | None = None,
    day_of_month: int | None = None,
    month_of_year: int | None = None,
    delivery_time: str = "09:00:00",
    tz_name: str = "Asia/Kolkata",
    after_utc: datetime | None = None,
) -> datetime:
    """
    Compute the next scheduled UTC timestamp strictly after `after_utc` in `tz_name`.
    - Weekly: ISO weekday 1..7 (Mon..Sun).
    - Monthly: `day_of_month` 1..31 clamped cleanly to last day of short months (e.g. Feb 28/29).
    - Yearly: `month_of_year` 1..12 and `day_of_month` 1..31 clamped cleanly on Feb 29 non-leap years.
    """
    tz, _ = _resolve_tz(tz_name)
    ref_utc = after_utc or datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)
    local_now = ref_utc.astimezone(tz)
    t_obj = _parse_time_str(delivery_time)

    if frequency == "weekly":
        target_wd = max(1, min(7, int(weekday or 1)))  # 1=Mon..7=Sun
        cur_wd = local_now.isoweekday()
        days_ahead = (target_wd - cur_wd) % 7
        candidate_date = local_now.date() + timedelta(days=days_ahead)
        candidate_dt = datetime.combine(candidate_date, t_obj, tzinfo=tz)
        if candidate_dt <= local_now:
            candidate_dt += timedelta(days=7)
        return candidate_dt.astimezone(timezone.utc)

    if frequency == "monthly":
        dom = max(1, min(31, int(day_of_month or 1)))
        y, m = local_now.year, local_now.month
        max_d = calendar.monthrange(y, m)[1]
        candidate_dt = datetime(y, m, min(dom, max_d), t_obj.hour, t_obj.minute, t_obj.second, tzinfo=tz)
        if candidate_dt <= local_now:
            m = m + 1
            if m > 12:
                y += 1
                m = 1
            max_d = calendar.monthrange(y, m)[1]
            candidate_dt = datetime(y, m, min(dom, max_d), t_obj.hour, t_obj.minute, t_obj.second, tzinfo=tz)
        return candidate_dt.astimezone(timezone.utc)

    if frequency == "yearly":
        moy = max(1, min(12, int(month_of_year or 1)))
        dom = max(1, min(31, int(day_of_month or 1)))
        y = local_now.year
        max_d = calendar.monthrange(y, moy)[1]
        candidate_dt = datetime(y, moy, min(dom, max_d), t_obj.hour, t_obj.minute, t_obj.second, tzinfo=tz)
        if candidate_dt <= local_now:
            y += 1
            max_d = calendar.monthrange(y, moy)[1]
            candidate_dt = datetime(y, moy, min(dom, max_d), t_obj.hour, t_obj.minute, t_obj.second, tzinfo=tz)
        return candidate_dt.astimezone(timezone.utc)

    raise ValueError(f"Unsupported report schedule frequency: {frequency}")


def compute_reporting_period(
    *,
    frequency: str,
    coverage_period: str = "previous_period",
    scheduled_utc: datetime,
    tz_name: str = "Asia/Kolkata",
) -> tuple[date, date]:
    """Determine (period_start, period_end) covered by a scheduled email delivery."""
    tz, _ = _resolve_tz(tz_name)
    sched_utc = scheduled_utc if scheduled_utc.tzinfo else scheduled_utc.replace(tzinfo=timezone.utc)
    local_d = sched_utc.astimezone(tz).date()

    if coverage_period == "current_to_date":
        if frequency == "weekly":
            return local_d - timedelta(days=local_d.weekday()), local_d
        if frequency == "monthly":
            return local_d.replace(day=1), local_d
        return date(local_d.year, 1, 1), local_d

    # Default: previous completed period
    if frequency == "weekly":
        end_d = local_d - timedelta(days=1)
        return end_d - timedelta(days=6), end_d
    if frequency == "monthly":
        py, pm = _subtract_months(local_d.year, local_d.month, 1)
        return _month_bounds(py, pm)
    return date(local_d.year - 1, 1, 1), date(local_d.year - 1, 12, 31)
