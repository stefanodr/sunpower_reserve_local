"""Constants for SunPower Reserve Local."""

DOMAIN = "sunpower_reserve_local"

CONF_UNIT = "unit"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_PORT = 502
DEFAULT_UNIT = 85
DEFAULT_SCAN_INTERVAL = 15
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 300
CONF_PV_OFFSET = "pv_energy_offset"
CONF_HOUSE_OFFSET = "house_energy_offset"
CONF_USABLE_CAPACITY = "battery_usable_capacity"
DEFAULT_USABLE_CAPACITY = 9.576
CONF_BACKUP_RESERVE = "battery_backup_reserve"
DEFAULT_BACKUP_RESERVE = 10  # % kept by the battery for the backup line

CONF_SOLAR_TODAY = "solar_forecast_today"
CONF_SOLAR_TOMORROW = "solar_forecast_tomorrow"
