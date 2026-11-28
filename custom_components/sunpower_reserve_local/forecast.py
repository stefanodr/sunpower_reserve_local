"""Read-only battery forecast (habit-based consumption + solar forecast).

Home Assistant independent. Nothing here ever writes to the inverter: it only
reads the values already polled and simulates the charge hour by hour.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from statistics import mean
from typing import Any

PROFILE_DAYS = 35
MIN_SAMPLE_SECONDS = 1800  # an hour counts as a sample only if >= 30 min covered
FALLBACK_LOAD_W = 400.0
FULL_THRESHOLD = 99.95


def _slot(when: datetime) -> datetime:
    return when.replace(minute=0, second=0, microsecond=0)


class LoadProfile:
    """Average house consumption per hour, learned day by day."""

    def __init__(self, saved: dict[str, Any] | None = None) -> None:
        # "YYYY-MM-DD" -> "hour" -> [energy Wh, seconds covered]
        self.days: dict[str, dict[str, list[float]]] = {
            day: {h: [float(v[0]), float(v[1])] for h, v in hours.items()}
            for day, hours in (saved or {}).items()
        }

    def to_dict(self) -> dict[str, Any]:
        return self.days

    def learn(self, now: datetime, power_w: float, seconds: float) -> None:
        """Add `power_w` held for `seconds` (interval ending at `now`)."""
        mid = now - timedelta(seconds=seconds / 2)
        slot = self.days.setdefault(mid.strftime("%Y-%m-%d"), {}).setdefault(
            str(mid.hour), [0.0, 0.0]
        )
        slot[0] += max(power_w, 0.0) * seconds / 3600
        slot[1] += seconds
        for day in sorted(self.days)[:-PROFILE_DAYS]:
            del self.days[day]

    def seed(self, day: str, hour: int, mean_w: float) -> None:
        """Import an hourly mean (e.g. from long-term statistics) if unknown."""
        hours = self.days.setdefault(day, {})
        if str(hour) not in hours:
            hours[str(hour)] = [mean_w, 3600.0]

    def habit_w(self, when: datetime) -> float | None:
        """Typical consumption (W) at this hour: same weekday, else same kind
        of day (weekday/weekend), else any day. Today is never used."""
        today = when.strftime("%Y-%m-%d")
        samples: list[tuple[int, float]] = []
        for day, hours in self.days.items():
            slot = hours.get(str(when.hour))
            if day >= today or not slot or slot[1] < MIN_SAMPLE_SECONDS:
                continue
            weekday = datetime.strptime(day, "%Y-%m-%d").weekday()
            samples.append((weekday, slot[0] / slot[1] * 3600))
        wd = when.weekday()
        same = [w for d, w in samples if d == wd]
        if len(same) >= 2:
            return mean(same)
        kind = [w for d, w in samples if (d >= 5) == (wd >= 5)]
        if len(kind) >= 2:
            return mean(kind)
        return mean(w for _, w in samples) if samples else None

    def overall_mean_w(self) -> float | None:
        values = [
            slot[0] / slot[1] * 3600
            for hours in self.days.values()
            for slot in hours.values()
            if slot[1] >= MIN_SAMPLE_SECONDS
        ]
        return mean(values) if values else None

    def full_days(self) -> int:
        """Days with at least 12 usable hours."""
        return sum(
            1
            for hours in self.days.values()
            if sum(1 for s in hours.values() if s[1] >= MIN_SAMPLE_SECONDS) >= 12
        )


def integrate(start: datetime, end: datetime, power_w: Callable[[datetime], float]) -> float:
    """Energy in kWh between `start` and `end`, power constant per clock hour."""
    total, t = 0.0, start
    while t < end:
        nxt = min(_slot(t) + timedelta(hours=1), end)
        total += power_w(_slot(t)) * (nxt - t).total_seconds() / 3600 / 1000
        t = nxt
    return total


def simulate(
    now: datetime,
    soc: float,
    capacity: float,
    reserve: float,
    pv_kw: dict[datetime, float],
    load_w: Callable[[datetime], float],
    hours: int = 24,
) -> dict[str, Any]:
    """Hour-by-hour charge forecast. Returns points and key instants."""
    points = [(now, soc)]
    reserve_time = full_time = None
    t, s, end = now, soc, now + timedelta(hours=hours)
    while t < end:
        slot = _slot(t)
        nxt = slot + timedelta(hours=1)
        frac = (nxt - t).total_seconds() / 3600
        net_kwh = (pv_kw.get(slot, 0.0) * 1000 - load_w(slot)) / 1000 * frac
        floor = min(s, reserve)
        new = min(100.0, max(floor, s + net_kwh / capacity * 100))
        if reserve_time is None and s > reserve + 0.05 and new <= reserve + 0.05:
            reserve_time = t + (nxt - t) * ((s - reserve) / (s - new))
        if full_time is None and s < FULL_THRESHOLD and new >= FULL_THRESHOLD:
            full_time = t + (nxt - t) * ((100 - s) / (new - s))
        t, s = nxt, new
        points.append((t, round(s, 1)))
    return {"points": points, "reserve_time": reserve_time, "full_time": full_time}


def soc_at(points: list[tuple[datetime, float]], when: datetime) -> float | None:
    """Forecast charge at the first computed point at or after `when`."""
    for t, s in points:
        if t >= when:
            return s
    return None


def round_to_minutes(value: datetime | None, minutes: int = 5) -> datetime | None:
    """Round an instant to `minutes` so the sensor does not change every poll."""
    if value is None:
        return None
    step = minutes * 60
    ts = round(value.timestamp() / step) * step
    return datetime.fromtimestamp(ts, value.tzinfo)
