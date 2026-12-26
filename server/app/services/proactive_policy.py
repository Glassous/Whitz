"""Pure, replayable policy. A review is an opportunity, never a scheduled send."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
from statistics import median
from typing import Iterable

PRESETS = {
    "off": {"daily_limit": 0, "min_interval_hours": 24},
    "low": {"daily_limit": 1, "min_interval_hours": 10},
    "medium": {"daily_limit": 2, "min_interval_hours": 4},
    "high": {"daily_limit": 4, "min_interval_hours": 2},
}
MULTIPLIER = {"low": 0.8, "medium": 1.0, "high": 1.15}
STOP = 0.12
RESUME = 0.25
MIN_GAP = timedelta(minutes=45)
MAX_ROLLING = 6
SESSION_GAP = timedelta(minutes=30)


@dataclass(frozen=True)
class Signal:
    at: datetime
    kind: str  # main, side, positive, missed
    conversation: str = ""


@dataclass
class Rhythm:
    main: float = 0
    side: float = 0
    response: float = 1
    period: float = 3
    silent: bool = True
    at: datetime | None = None
    hours: Counter = field(default_factory=Counter)
    last_human: datetime | None = None

    @property
    def activity(self) -> float:
        return min(1.0, self.main + self.side) * self.response

    def strength(self, frequency: str) -> float:
        if self.silent:
            return 0
        return min(1.0, self.activity * MULTIPLIER.get(frequency, 0))

    def advance(self, now: datetime) -> None:
        if self.at and now > self.at:
            decay = 2 ** (-(now - self.at).total_seconds() / (172800 * self.period))
            self.main *= decay
            self.side *= decay
        self.at = now
        if self.activity < STOP:
            self.silent = True

    def observation(self) -> timedelta:
        return timedelta(hours=max(12, min(72, self.period * 12)))

    def review_at(self, now: datetime, frequency: str, tz: tzinfo, *, jitter: float = 0,
                  skips: int = 0) -> datetime | None:
        level = self.strength(frequency)
        if not level:
            return None
        delay = (12 - 10 * level) * (1 + min(3, skips) * 0.5)
        target = now + timedelta(hours=delay, minutes=jitter)
        if sum(self.hours.values()) >= 4:
            # Prefer familiar local hours. Work in UTC across DST transitions.
            choices = [target + timedelta(hours=i) for i in range(7)]
            peak = max(self.hours.values())
            target = max(choices, key=lambda t: (
                self.hours[t.astimezone(tz).hour] / peak - (t - target).total_seconds() / 28800
            ))
        return target


def replay(signals: Iterable[Signal], now: datetime, tz: tzinfo) -> Rhythm:
    """Recompute from evidence so a late reaction can undo a missed-response penalty."""
    rhythm = Rhythm()
    dates: list[date] = []
    last: dict[str, datetime] = {}
    continued: set[str] = set()
    cutoff = now - timedelta(weeks=8)
    for event in sorted(signals, key=lambda x: x.at):
        when = event.at
        if when > now:
            break
        rhythm.advance(when)
        local = when.astimezone(tz)
        if event.kind == "missed":
            rhythm.response *= 0.65
            rhythm.advance(when)
            continue
        if event.kind == "positive":
            rhythm.main += 0.12
            rhythm.response += (1 - rhythm.response) * 0.5
            rhythm.hours[local.hour] += int(when >= cutoff)
        else:
            key = event.conversation or event.kind
            start = key not in last or when - last[key] >= SESSION_GAP
            last[key] = when
            if start:
                continued.discard(key)
            if event.kind == "side":
                if start:
                    rhythm.side = min(0.08, rhythm.side + 0.03)
            elif event.kind == "main":
                day = local.date()
                if not dates or day != dates[-1]:
                    dates = [d for d in dates if (day - d).days <= 56]
                    dates.append(day)
                    if len(dates) >= 4:
                        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
                        rhythm.period = max(1, min(14, median(gaps)))
                    else:
                        rhythm.period = 3
                if start:
                    rhythm.main += 0.12
                    rhythm.hours[local.hour] += int(when >= cutoff)
                elif key not in continued:
                    continued.add(key)
                    rhythm.main += 0.16
                    rhythm.response += (1 - rhythm.response) * 0.25
        rhythm.main = min(1.0, rhythm.main)
        rhythm.last_human = when
        if rhythm.activity >= RESUME:
            rhythm.silent = False
    rhythm.advance(now)
    return rhythm


def in_shadow(uid) -> bool:
    from app.core.config import get_settings
    settings = get_settings()
    return settings.proactive_shadow or uid.int % 100 >= settings.proactive_rollout_percent


def legacy_limits(cfg) -> bool:
    return bool(getattr(cfg, "legacy_limits", False) or (cfg.daily_limit == 0 and cfg.frequency != "off"))


def active_topics(cfg) -> list[str]:
    if (not cfg.enabled or cfg.frequency not in MULTIPLIER or cfg.daily_limit == 0
            or not (cfg.categories or {}).get("checkin", True)):
        return []
    return list(cfg.topics or [])


def next_allowed(now: datetime, tz: tzinfo, start: str, end: str) -> datetime:
    """Find first real allowed minute, even when a clock change skips the quiet end."""
    def minutes(value: str, fallback: int) -> int:
        try:
            h, m = (int(v) for v in value.split(":")[:2])
            if 0 <= h < 24 and 0 <= m < 60:
                return h * 60 + m
        except (ValueError, AttributeError):
            pass
        return fallback

    lo, hi = minutes(start, 1380), minutes(end, 480)
    span = (hi - lo) % 1440
    result = now.astimezone(timezone.utc)
    for _ in range(60 * 27):
        local = result.astimezone(tz)
        if (local.hour * 60 + local.minute - lo) % 1440 >= span:
            break
        result = result.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return result
