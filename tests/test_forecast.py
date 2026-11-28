"""Pure tests of the read-only forecast (no Home Assistant needed)."""

from datetime import datetime, timedelta, timezone

from custom_components.sunpower_reserve_local.forecast import (
    LoadProfile, integrate, round_to_minutes, simulate, soc_at,
)

TZ = timezone(timedelta(hours=1))


def _profile(weekday_w=400, weekend_w=600, spike_hour=None):
    p = LoadProfile()
    for i in range(1, 15):
        day = datetime(2026, 11, i, tzinfo=TZ)
        w = weekend_w if day.weekday() >= 5 else weekday_w
        for h in range(24):
            p.seed(day.strftime("%Y-%m-%d"), h, w + (500 if h == spike_hour else 0))
    return p


def test_habit_same_weekday_and_fallbacks():
    p = _profile()
    sat = datetime(2026, 11, 28, 12, tzinfo=TZ)   # Saturday
    mon = datetime(2026, 11, 30, 12, tzinfo=TZ)   # Monday
    assert round(p.habit_w(sat)) == 600
    assert round(p.habit_w(mon)) == 400
    assert LoadProfile().habit_w(mon) is None


def test_today_is_not_used_for_habits():
    p = _profile()
    p.seed("2026-11-28", 12, 5000)
    assert round(p.habit_w(datetime(2026, 11, 28, 12, tzinfo=TZ))) == 600


def test_learn_accumulates_and_needs_coverage():
    p = LoadProfile()
    t = datetime(2026, 11, 20, 10, 0, 30, tzinfo=TZ)
    for _ in range(120):                       # 30 min at 500 W
        t += timedelta(seconds=15)
        p.learn(t, 500, 15)
    assert round(p.days["2026-11-20"]["10"][0]) == 250
    assert p.habit_w(datetime(2026, 11, 21, 10, tzinfo=TZ)) is not None


def test_simulate_night_reaches_reserve():
    now = datetime(2026, 11, 28, 22, 0, tzinfo=TZ)
    res = simulate(now, 38.0, 9.576, 10, {}, lambda s: 450, hours=24)
    # (38-10)% of 9.576 kWh = 2.68 kWh / 0.45 kW ~ 5.96 h
    assert res["reserve_time"] is not None
    assert abs((res["reserve_time"] - now).total_seconds() / 3600 - 5.96) < 0.05
    assert min(s for _, s in res["points"]) >= 10   # never below the reserve
    assert res["full_time"] is None


def test_simulate_day_charges_to_full_with_pv():
    now = datetime(2026, 11, 29, 8, 0, tzinfo=TZ)
    pv = {datetime(2026, 11, 29, h, tzinfo=TZ): 2.0 for h in range(9, 15)}
    res = simulate(now, 10.0, 9.576, 10, pv, lambda s: 400, hours=24)
    assert res["full_time"] is not None
    assert soc_at(res["points"], datetime(2026, 11, 30, 0, tzinfo=TZ)) is not None


def test_never_writes_below_current_when_already_under_reserve():
    now = datetime(2026, 11, 28, 22, 0, tzinfo=TZ)
    res = simulate(now, 9.6, 9.576, 10, {}, lambda s: 450, hours=3)
    assert all(s <= 9.6 for _, s in res["points"])


def test_integrate_partial_hour_and_rounding():
    now = datetime(2026, 11, 28, 22, 30, tzinfo=TZ)
    end = datetime(2026, 11, 29, 0, 0, tzinfo=TZ)
    assert round(integrate(now, end, lambda s: 1000), 2) == 1.5
    r = round_to_minutes(datetime(2026, 11, 28, 23, 52, 40, tzinfo=TZ))
    assert (r.hour, r.minute) == (23, 55)
