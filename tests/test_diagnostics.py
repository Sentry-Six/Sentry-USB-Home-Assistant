"""Tests for the Sentry USB diagnostics."""

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from . import ACCESS_KEY, DEVICE_ID, HOST, setup_integration


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Diagnostics carry the device data without the access key and host."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)

    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, mock_config_entry
    )

    assert diagnostics["entry"]["data"] == {
        "host": REDACTED,
        "port": 80,
        "access_token": REDACTED,
    }
    assert ACCESS_KEY not in str(diagnostics)
    assert HOST not in str(diagnostics)

    assert diagnostics["info"] == {
        "id": DEVICE_ID,
        "name": "Sentry USB",
        "version": "v2026.49.4",
        "model": "Raspberry Pi 5 Model B Rev 1.0",
        "api": 1,
        "auth_required": False,
        "car_enabled": True,
    }
    assert diagnostics["status"]["car"]["battery_level"] == 72
    # The Wi-Fi name and address are left out; the other readings stay.
    assert diagnostics["status"]["pi"]["wifi_ssid"] == REDACTED
    assert diagnostics["status"]["pi"]["wifi_ip"] == REDACTED
    assert diagnostics["status"]["pi"]["cpu_temp_c"] == 49.0
    assert "192.0.2.10" not in str(diagnostics)
    assert (
        diagnostics["status"]["car"]["data_updated_at"] == "2026-12-05T10:15:00+00:00"
    )
    assert diagnostics["status"]["pi"]["archive_state"] == "idle"
