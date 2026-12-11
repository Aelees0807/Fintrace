import calendar
from datetime import date, timedelta

RECURRENCE_FREQUENCIES = (
    "daily",
    "weekly",
    "biweekly",
    "monthly",
    "quarterly",
    "half_yearly",
    "yearly",
    "custom",
)

RECURRENCE_UNITS = ("days", "weeks", "months", "years")
GENERATION_MODES = ("auto", "manual")
RECURRING_STATUSES = ("active", "paused", "cancelled", "completed")
REMINDER_DAYS_ALLOWED = (0, 1, 3, 7)

FIXED_FREQUENCY_SPECS: dict[str, tuple[int, str]] = {
    "daily": (1, "days"),
    "weekly": (1, "weeks"),
    "biweekly": (2, "weeks"),
    "monthly": (1, "months"),
    "quarterly": (3, "months"),
    "half_yearly": (6, "months"),
    "yearly": (1, "years"),
}


def resolve_interval_and_unit(
    frequency: str,
    interval: int | None = None,
    unit: str | None = None,
) -> tuple[int, str]:
    if frequency in FIXED_FREQUENCY_SPECS:
        return FIXED_FREQUENCY_SPECS[frequency]
    if frequency == "custom":
        eff_interval = max(1, int(interval or 1))
        eff_unit = (unit or "months").strip().lower()
        if eff_unit not in RECURRENCE_UNITS:
            raise ValueError(f"Unsupported custom recurrence unit: {eff_unit}")
        return eff_interval, eff_unit
    raise ValueError(f"Unsupported recurrence frequency: {frequency}")


def advance_occurrence_date(
    *,
    anchor_date: date,
    current_date: date,
    frequency: str,
    interval: int = 1,
    unit: str = "months",
) -> date:
    """
    Advance from `current_date` by one recurrence step without date drift.
    Month-end rules anchor to `anchor_date.day` (e.g. Jan 31 -> Feb 28/29 -> Mar 31).
    """
    eff_interval, eff_unit = resolve_interval_and_unit(frequency, interval, unit)

    if eff_unit == "days":
        return current_date + timedelta(days=eff_interval)
    if eff_unit == "weeks":
        return current_date + timedelta(days=7 * eff_interval)

    months_step = eff_interval if eff_unit == "months" else eff_interval * 12
    total_months = current_date.year * 12 + (current_date.month - 1) + months_step
    target_year = total_months // 12
    target_month = (total_months % 12) + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    target_day = min(anchor_date.day, max_day)
    return date(target_year, target_month, target_day)


def compute_next_due_and_status(
    *,
    start_date: date,
    current_due_date: date,
    end_date: date | None,
    frequency: str,
    interval: int = 1,
    unit: str = "months",
) -> tuple[date | None, str]:
    """Advance due date and transition schedule to 'completed' if past end_date."""
    candidate = advance_occurrence_date(
        anchor_date=start_date,
        current_date=current_due_date,
        frequency=frequency,
        interval=interval,
        unit=unit,
    )
    if end_date is not None and candidate > end_date:
        return None, "completed"
    return candidate, "active"


def project_upcoming_dates(
    *,
    start_date: date,
    next_due_date: date | None,
    end_date: date | None,
    frequency: str,
    interval: int = 1,
    unit: str = "months",
    window_start: date,
    window_end: date,
    max_items: int = 60,
) -> list[date]:
    """Project upcoming occurrence dates in [window_start, window_end] for calendar display."""
    if next_due_date is None or window_end < window_start:
        return []

    results: list[date] = []
    cur: date | None = next_due_date
    guard = 0
    while cur is not None and cur <= window_end and guard < 400 and len(results) < max_items:
        guard += 1
        if end_date is not None and cur > end_date:
            break
        if cur >= window_start:
            results.append(cur)
        cur = advance_occurrence_date(
            anchor_date=start_date,
            current_date=cur,
            frequency=frequency,
            interval=interval,
            unit=unit,
        )
    return results
