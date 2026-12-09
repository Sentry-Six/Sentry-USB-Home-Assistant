"""Diagnostics for the Sentry USB integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import SentryUsbConfigEntry

# The Wi-Fi name and address say where the device is on the owner's network.
TO_REDACT = {CONF_ACCESS_TOKEN, CONF_HOST, "wifi_ssid", "wifi_ip"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SentryUsbConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "info": asdict(coordinator.info),
        "status": async_redact_data(asdict(coordinator.data), TO_REDACT),
    }
