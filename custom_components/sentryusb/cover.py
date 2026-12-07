"""Covers for the Sentry USB integration."""

from typing import Any

from homeassistant.components.cover import (
    DOMAIN as COVER_DOMAIN,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityDescription,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbControlEntity, async_remove_entity

# One change is one command to the car.
PARALLEL_UPDATES = 1

CHARGE_PORT = CoverEntityDescription(
    key="charge_port",
    translation_key="charge_port",
    device_class=CoverDeviceClass.DOOR,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the charge port, when the owner allows charging controls."""
    status = entry.runtime_data.data
    if status.car.enabled and status.controls.charging:
        async_add_entities([SentryUsbChargePort(entry.runtime_data, CHARGE_PORT)])
    else:
        async_remove_entity(hass, entry, COVER_DOMAIN, CHARGE_PORT.key)


class SentryUsbChargePort(SentryUsbControlEntity, CoverEntity):
    """The charge port door."""

    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE

    @property
    def is_closed(self) -> bool | None:
        """Return whether the charge port is closed, None when not known."""
        if (is_open := self.coordinator.data.car.charge_port_open) is None:
            return None
        return not is_open

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the charge port."""
        await self._async_send("open_charge_port", charge_port_open=True)

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close the charge port."""
        await self._async_send("close_charge_port", charge_port_open=False)
