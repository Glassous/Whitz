"""Solar & Chinese lunar festival calendar engine with manual year overrides."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

try:
    from lunar_python import Solar  # type: ignore[import-untyped]
except Exception:  # pragma: no cover - surfaced clearly at runtime/tests if dep missing
    Solar = None


@dataclass(frozen=True)
class CalendarMatch:
    period: str
    local_date: date
    label: str
    overridden: bool = False
    years: int | None = None


def parse_hhmm(raw: str | None, fallback: tuple[int, int]) -> tuple[int, int]:
    try:
        parts = (raw or "").strip().split(":")
        h, m = int(parts[0]), int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except Exception:
        pass
    return fallback


def is_in_time_window(now_local: datetime, start_str: str, end_str: str) -> bool:
    """Return True if `now_local` falls inside [start, end), supporting overnight windows."""
    sh, sm = parse_hhmm(start_str, (9, 0))
    eh, em = parse_hhmm(end_str, (21, 0))
    cur_min = now_local.hour * 60 + now_local.minute
    start_min = sh * 60 + sm
    end_min = eh * 60 + em
    if start_min == end_min:
        return True
    if start_min < end_min:
        return start_min <= cur_min < end_min
    return cur_min >= start_min or cur_min < end_min


def _safe_month_day(year: int, month: int, day: int) -> date:
    """Handle Feb 29 smoothly in non-leap years by falling back to Feb 28."""
    try:
        return date(year, month, day)
    except ValueError:
        if month == 2 and day == 29:
            return date(year, 2, 28)
        raise


def _parse_iso_date(raw: Any) -> date | None:
    if not raw:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    try:
        return date.fromisoformat(str(raw).strip()[:10])
    except ValueError:
        return None


def lunar_label_for_date(d: date) -> str:
    if Solar is None:
        return d.isoformat()
    lunar = Solar.fromYmd(d.year, d.month, d.day).getLunar()
    month_name = lunar.getMonthInChinese()
    day_name = lunar.getDayInChinese()
    return f"农历{month_name}月{day_name}"


def _matches_override(local_date: date, overrides: dict[str, Any] | None) -> tuple[bool, bool]:
    """Return (has_override_for_year, matches_today)."""
    if not isinstance(overrides, dict):
        return False, False
    raw = overrides.get(str(local_date.year))
    if not raw:
        return False, False
    override_date = _parse_iso_date(raw)
    if override_date is None:
        return False, False
    return True, override_date == local_date


def match_trigger_on_date(
    trigger: Any,
    local_date: date,
    *,
    user_birthday: date | None = None,
    user_created_date: date | None = None,
    last_user_message_at: datetime | None = None,
    now_utc: datetime | None = None,
) -> CalendarMatch | None:
    """Evaluate whether a trigger matches `local_date` (for calendar preview or a specific user)."""
    ttype = (getattr(trigger, "trigger_type", None) or "").strip().lower()
    rule = getattr(trigger, "calendar_rule", None) or {}
    overrides = getattr(trigger, "date_overrides", None) or {}

    if ttype in ("solar", "lunar"):
        has_override, is_match = _matches_override(local_date, overrides)
        if has_override:
            if not is_match:
                return None
            return CalendarMatch(
                period=str(local_date.year),
                local_date=local_date,
                label=lunar_label_for_date(local_date) if ttype == "lunar" else local_date.isoformat(),
                overridden=True,
            )

    if ttype == "solar":
        month = int(rule.get("month") or 0)
        day = int(rule.get("day") or 0)
        if 1 <= month <= 12 and 1 <= day <= 31:
            target = _safe_month_day(local_date.year, month, day)
            if target == local_date:
                return CalendarMatch(period=str(local_date.year), local_date=local_date, label=local_date.isoformat())
        return None

    if ttype == "lunar":
        if Solar is None:
            return None
        if rule.get("lunar_eve"):
            tomorrow = local_date + timedelta(days=1)
            tmr_lunar = Solar.fromYmd(tomorrow.year, tomorrow.month, tomorrow.day).getLunar()
            if tmr_lunar.getMonth() == 1 and tmr_lunar.getDay() == 1:
                return CalendarMatch(
                    period=str(tomorrow.year),
                    local_date=local_date,
                    label=f"除夕（{lunar_label_for_date(local_date)}）",
                )
            return None
        l_month = int(rule.get("lunar_month") or 0)
        l_day = int(rule.get("lunar_day") or 0)
        match_leap = bool(rule.get("match_leap", False))
        if 1 <= l_month <= 12 and 1 <= l_day <= 30:
            lunar = Solar.fromYmd(local_date.year, local_date.month, local_date.day).getLunar()
            cur_month = int(lunar.getMonth())
            cur_day = int(lunar.getDay())
            if cur_day != l_day:
                return None
            if cur_month == l_month or (match_leap and abs(cur_month) == l_month):
                return CalendarMatch(
                    period=str(local_date.year),
                    local_date=local_date,
                    label=lunar_label_for_date(local_date),
                )
        return None

    if ttype == "birthday":
        if user_birthday is None:
            return None
        target = _safe_month_day(local_date.year, user_birthday.month, user_birthday.day)
        if target == local_date:
            years = max(0, local_date.year - user_birthday.year) if user_birthday.year < local_date.year else None
            return CalendarMatch(period=str(local_date.year), local_date=local_date, label="生日", years=years)
        return None

    if ttype == "anniversary":
        if user_created_date is None:
            return None
        years = local_date.year - user_created_date.year
        if years < 1:
            return None
        target = _safe_month_day(local_date.year, user_created_date.month, user_created_date.day)
        if target == local_date:
            return CalendarMatch(
                period=str(local_date.year),
                local_date=local_date,
                label=f"相伴第 {years} 周年",
                years=years,
            )
        return None

    if ttype == "reactivation":
        inactive_days = max(3, int(rule.get("inactive_days") or 14))
        if last_user_message_at is None or now_utc is None:
            return None
        last_aware = (
            last_user_message_at
            if last_user_message_at.tzinfo is not None
            else last_user_message_at.replace(tzinfo=now_utc.tzinfo)
        )
        if (now_utc - last_aware) >= timedelta(days=inactive_days):
            return CalendarMatch(
                period=f"{local_date.year}-{local_date.month:02d}",
                local_date=local_date,
                label=f"久未活跃（≥{inactive_days}天）",
            )
        return None

    if ttype == "manual":
        sched = _parse_iso_date(getattr(trigger, "schedule_date", None))
        if sched is not None and sched == local_date:
            return CalendarMatch(period=sched.isoformat(), local_date=local_date, label="定时活动")
        return None

    return None


def pick_highest_priority(
    candidates: list[tuple[Any, CalendarMatch]],
) -> tuple[Any, CalendarMatch] | None:
    """When multiple triggers fire on the same day, emit only the highest-priority one."""
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda item: (-int(getattr(item[0], "priority", 50) or 0), str(getattr(item[0], "slug", ""))),
    )[0]


def preview_upcoming_triggers(
    triggers: list[Any],
    *,
    start_date: date,
    days: int = 90,
) -> list[dict[str, Any]]:
    """Build a calendar preview of upcoming solar/lunar/manual triggers for Admin review."""
    span = max(1, min(int(days or 90), 370))
    events: list[dict[str, Any]] = []
    for offset in range(span):
        day = start_date + timedelta(days=offset)
        for tr in triggers:
            ttype = (getattr(tr, "trigger_type", None) or "").lower()
            if ttype not in ("solar", "lunar", "manual"):
                continue
            hit = match_trigger_on_date(tr, day)
            if hit is None:
                continue
            events.append(
                {
                    "date": day.isoformat(),
                    "year": str(day.year),
                    "lunar_label": lunar_label_for_date(day),
                    "trigger_id": str(getattr(tr, "id", "")),
                    "slug": getattr(tr, "slug", ""),
                    "name": getattr(tr, "name", ""),
                    "category": getattr(tr, "category", "festival"),
                    "trigger_type": ttype,
                    "theme": getattr(tr, "theme", "campaign_brand"),
                    "emoji": getattr(tr, "emoji", "✨"),
                    "priority": int(getattr(tr, "priority", 50) or 50),
                    "enabled": bool(getattr(tr, "enabled", True)),
                    "overridden": hit.overridden,
                    "send_window": f"{getattr(tr, 'send_window_start', '09:00')}–{getattr(tr, 'send_window_end', '21:00')}",
                }
            )
    events.sort(key=lambda e: (e["date"], -e["priority"], e["slug"]))
    return events
