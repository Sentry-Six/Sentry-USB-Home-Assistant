"""Tests for the Sentry USB integration."""

from typing import Any

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

DEVICE_ID = "a1b2c3d4e5"
HOST = "192.168.1.50"
PORT = 80
ACCESS_KEY = "susb_test_key"
USERNAME = "test-user"
PASSWORD = "test-password"

BASE_URL = f"http://{HOST}/api/integration/v1"
INFO_URL = f"{BASE_URL}/info"
STATUS_URL = f"{BASE_URL}/status"
PAIR_URL = f"{BASE_URL}/pair"

DISABLED_BODY = {"error": "The Home Assistant integration is turned off"}


def info_response(**overrides: Any) -> dict[str, Any]:
    """Return an answer of the info route."""
    return {
        "id": DEVICE_ID,
        "name": "Sentry USB",
        "version": "v2026.49.4",
        "model": "Raspberry Pi 5 Model B Rev 1.0",
        "api": 1,
        "auth_required": False,
        "car_enabled": True,
        **overrides,
    }


def status_response(
    *,
    car: dict[str, Any] | None = None,
    pi: dict[str, Any] | None = None,
    controls: dict[str, Any] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Return an answer of the status route."""
    return {
        "id": DEVICE_ID,
        "version": "v2026.49.4",
        "updated_at": "2026-12-05T10:15:30Z",
        "controls": {
            "charging": False,
            "climate": False,
            "sentry": False,
            **(controls or {}),
        },
        "car": {
            "enabled": True,
            "battery_level": 72,
            "charge_limit": 80,
            "charging_state": "charging",
            "range_km": 351.4,
            "charger_power_kw": 11,
            "inside_temp_c": 21.5,
            "outside_temp_c": 4.0,
            "sentry_mode": True,
            "charge_port_open": True,
            "charging_amps": 16,
            "max_charging_amps": 32,
            "climate_on": False,
            "climate_target_temp_c": 21.0,
            "tire_pressure_fl_bar": 2.9,
            "tire_pressure_fr_bar": 2.9,
            "tire_pressure_rl_bar": 2.85,
            "tire_pressure_rr_bar": 2.8,
            "odometer_km": 48213.7,
            "bluetooth_connected": True,
            "data_updated_at": "2026-12-05T10:15:00Z",
            **(car or {}),
        },
        "pi": {
            "archive_state": "idle",
            "last_archive_at": "2026-12-05T08:02:11Z",
            "storage_free_gb": 187.3,
            "storage_used_percent": 41,
            "snapshot_count": 12,
            "update_available": False,
            "latest_version": "v2026.49.4",
            **(pi or {}),
        },
        **overrides,
    }


async def setup_integration(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    *,
    info: dict[str, Any] | None = None,
    status: dict[str, Any] | None = None,
) -> None:
    """Set up the integration against a mocked device."""
    aioclient_mock.get(INFO_URL, json=info or info_response())
    aioclient_mock.get(STATUS_URL, json=status or status_response())
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
