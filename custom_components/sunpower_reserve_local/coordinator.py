"""Data update coordinator (read-only Modbus polling)."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HOUSE_OFFSET,
    CONF_PV_OFFSET,
    CONF_SCAN_INTERVAL,
    CONF_SOLAR_TODAY,
    CONF_SOLAR_TOMORROW,
    CONF_UNIT,
    CONF_BACKUP_RESERVE,
    CONF_USABLE_CAPACITY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_BACKUP_RESERVE,
    DEFAULT_USABLE_CAPACITY,
    DOMAIN,
)
from .energy import EnergyAccumulator
from .forecast import (
    FALLBACK_LOAD_W,
    LoadProfile,
    integrate,
    round_to_minutes,
    simulate,
    soc_at,
)
from .modbus import ModbusError, ReadOnlyModbusClient
from .registers import BLOCK_SIZE, BLOCKS, STATIC_ADDRESSES, STATIC_BLOCKS, decode

STATIC_REFRESH_SECONDS = 3600

_LOGGER = logging.getLogger(__name__)


class SunPowerReserveCoordinator(DataUpdateCoordinator[dict[str, float | str | None]]):
    """Poll the inverter over Modbus TCP (function code 3 only)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=interval),
        )
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._entry = entry
        self._static: dict[int, int] = {}
        self._static_ts: float | None = None
        self._energy = EnergyAccumulator(max_gap=3 * interval)
        self._configure_energy()
        self._profile = LoadProfile()
        self._pred_log: dict[str, dict] = {}
        self._last_load: tuple[float, float] | None = None
        self.forecast_attributes: dict = {}
        self.client = ReadOnlyModbusClient(
            entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_UNIT]
        )

    async def async_load_state(self) -> None:
        """Restore integrated totals and period baselines."""
        saved = await self._store.async_load()
        self._energy = EnergyAccumulator(self._energy.max_gap, saved)
        self._configure_energy()
        forecast = (saved or {}).get("forecast", {})
        self._profile = LoadProfile(forecast.get("profile"))
        self._pred_log = dict(forecast.get("log", {}))

    def _storage_data(self) -> dict:
        return {
            **self._energy.to_dict(),
            "forecast": {"profile": self._profile.to_dict(), "log": self._pred_log},
        }

    async def async_seed_profile(self) -> None:
        """Bootstrap the consumption habits from the last 14 days of statistics."""
        if self._profile.full_days() >= 3:
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import (
                statistics_during_period,
            )

            entity_id = er.async_get(self.hass).async_get_entity_id(
                "sensor", DOMAIN, f"{self._entry.entry_id}_house_load"
            )
            if not entity_id:
                return
            start = dt_util.utcnow() - timedelta(days=14)
            stats = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass, start, None, {entity_id}, "hour", None, {"mean"},
            )
            for row in stats.get(entity_id, []):
                mean_w = row.get("mean")
                begin = row["start"]
                if isinstance(begin, (int, float)):
                    begin = dt_util.utc_from_timestamp(begin)
                begin = dt_util.as_local(begin)
                if mean_w is not None:
                    self._profile.seed(begin.strftime("%Y-%m-%d"), begin.hour, float(mean_w))
        except Exception:  # noqa: BLE001 - seeding is best effort
            _LOGGER.debug("Could not seed the consumption profile", exc_info=True)

    def _solar_slots(self) -> dict[datetime, float] | None:
        """Hourly PV forecast (kW) from the optional Solcast sensors."""
        slots: dict[datetime, float] = {}
        configured = False
        for key in (CONF_SOLAR_TODAY, CONF_SOLAR_TOMORROW):
            entity_id = self._entry.options.get(key)
            if not entity_id:
                continue
            configured = True
            state = self.hass.states.get(entity_id)
            if state is None:
                continue
            for item in state.attributes.get("detailedHourly") or []:
                try:
                    start = item["period_start"]
                    if isinstance(start, str):
                        start = dt_util.parse_datetime(start)
                    start = dt_util.as_local(start).replace(
                        minute=0, second=0, microsecond=0
                    )
                    slots[start] = float(item["pv_estimate"])
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
        return slots if configured else None

    def _learn_load(self, power: float | None, now: datetime, mono: float) -> None:
        if power is None:
            self._last_load = None
            return
        if self._last_load is not None:
            dt = mono - self._last_load[0]
            if 0 < dt <= self._energy.max_gap:
                self._profile.learn(now, (self._last_load[1] + power) / 2, dt)
        self._last_load = (mono, power)

    def _update_forecast(self, data: dict, now: datetime) -> None:
        """Read-only simulation of the battery charge for the next 24 hours."""
        keys = (
            "forecast_soc_midnight", "forecast_reserve_time", "forecast_full_time",
            "forecast_house_energy_today", "forecast_pv_energy_today",
        )
        soc = data.get("battery_soc")
        if soc is None:
            data.update(dict.fromkeys(keys))
            return
        fallback = self._profile.overall_mean_w() or FALLBACK_LOAD_W

        def load_w(slot: datetime) -> float:
            habit = self._profile.habit_w(slot)
            return fallback if habit is None else habit

        solar = self._solar_slots()
        pv_kw = solar or {}
        result = simulate(
            now, float(soc), self._energy.usable_capacity,
            self._energy.backup_reserve, pv_kw, load_w,
        )
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        points = result["points"]
        data["forecast_soc_midnight"] = soc_at(points, midnight)
        data["forecast_reserve_time"] = round_to_minutes(result["reserve_time"])
        data["forecast_full_time"] = round_to_minutes(result["full_time"])
        house = data.get("house_energy_daily")
        data["forecast_house_energy_today"] = (
            None if house is None else round(house + integrate(now, midnight, load_w), 1)
        )
        pv = data.get("pv_energy_daily")
        data["forecast_pv_energy_today"] = (
            None
            if solar is None or pv is None
            else round(pv + integrate(now, midnight, lambda s: pv_kw.get(s, 0.0) * 1000), 1)
        )
        # daily check of the forecast against reality (prediction made after 07:00)
        today = now.strftime("%Y-%m-%d")
        if now.hour >= 7 and today not in self._pred_log and now.hour < 23:
            self._pred_log[today] = {
                "predicted_23": soc_at(points, now.replace(hour=23, minute=0, second=0, microsecond=0)),
                "actual_23": None,
            }
            for day in sorted(self._pred_log)[:-30]:
                del self._pred_log[day]
        entry = self._pred_log.get(today)
        if now.hour >= 23 and entry and entry["actual_23"] is None:
            entry["actual_23"] = round(float(soc), 1)
        self.forecast_attributes = {
            "hourly": [{"time": t.isoformat(), "charge": s} for t, s in points],
            "profile_days": self._profile.full_days(),
            "solar_forecast": solar is not None,
            "check_23h": dict(sorted(self._pred_log.items())[-7:]),
        }

    def _configure_energy(self) -> None:
        options = self._entry.options
        self._energy.offsets = {
            "pv_energy": float(options.get(CONF_PV_OFFSET, 0.0)),
            "house_energy": float(options.get(CONF_HOUSE_OFFSET, 0.0)),
        }
        self._energy.usable_capacity = float(
            options.get(CONF_USABLE_CAPACITY, DEFAULT_USABLE_CAPACITY)
        )
        self._energy.backup_reserve = float(
            options.get(CONF_BACKUP_RESERVE, DEFAULT_BACKUP_RESERVE)
        )

    async def async_save_state(self) -> None:
        """Persist totals immediately (called on unload)."""
        await self._store.async_save(self._storage_data())

    async def _async_update_data(self) -> dict[str, float | str | None]:
        try:
            now_mono = time.monotonic()
            read_static = (
                self._static_ts is None
                or now_mono - self._static_ts > STATIC_REFRESH_SECONDS
            )
            blocks = BLOCKS + STATIC_BLOCKS if read_static else BLOCKS
            registers, refused = await self.client.read_blocks(blocks, BLOCK_SIZE)
        except ModbusError as err:
            raise UpdateFailed(f"Inverter not reachable: {err}") from err
        if refused:
            _LOGGER.debug("Blocks refused by the inverter: %s", [hex(a) for a in refused])
        if not registers:
            raise UpdateFailed("No data received from the inverter")
        if read_static:
            self._static_ts = now_mono
            self._static.update({a: v for a, v in registers.items() if a in STATIC_ADDRESSES})
        data = decode({**self._static, **registers})
        now = dt_util.now()
        self._energy.update(data, now, time.monotonic())
        self._learn_load(data.get("house_load"), now, time.monotonic())
        self._update_forecast(data, now)
        self._store.async_delay_save(self._storage_data, 60)
        return data
