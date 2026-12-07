"""Switches for the Sentry USB integration."""

from typing import Any

from homeassistant.components.switch import (
    DOMAIN as SWITCH_DOMAIN,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbControlEntity, async_remove_entity

# One change is one command to the car.
PARALLEL_UPDATES = 1

CHARGING = SwitchEntityDescription(key="charging", translation_key="charging")
SENTRY_MODE = SwitchEntityDescription(key="sentry_mode", translation_key="sentry_mode")

# Values of ``car.charging_state`` while the car is taking or about to take
# power.
_CHARGING = ("charging", "starting")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches the owner allows."""
    status = entry.runtime_data.data
    if status.car.enabled and status.controls.charging:
        async_add_entities([SentryUsbChargingSwitch(entry.runtime_data, CHARGING)])
    else:
        async_remove_entity(hass, entry, SWITCH_DOMAIN, CHARGING.key)
    if status.car.enabled and status.controls.sentry:
        async_add_entities([SentryUsbSentrySwitch(entry.runtime_data, SENTRY_MODE)])
    else:
        async_remove_entity(hass, entry, SWITCH_DOMAIN, SENTRY_MODE.key)


class SentryUsbChargingSwitch(SentryUsbControlEntity, SwitchEntity):
    """Starts and stops charging.

    The car only takes these while it is awake with the cable connected;
    otherwise the command fails with the device's reason.
    """

    @property
    def is_on(self) -> bool | None:
        """Return whether the car is charging."""
        if (state := self.coordinator.data.car.charging_state) is None:
            return None
        return state in _CHARGING

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start charging."""
        await self._async_send("start_charging", charging_state="starting")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop charging."""
        await self._async_send("stop_charging", charging_state="stopped")


class SentryUsbSentrySwitch(SentryUsbControlEntity, SwitchEntity):
    """Turns Sentry Mode on and off."""

    @property
    def is_on(self) -> bool | None:
        """Return whether Sentry Mode is on."""
        return self.coordinator.data.car.sentry_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn Sentry Mode on."""
        await self._async_send("sentry_on", sentry_mode=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn Sentry Mode off."""
        await self._async_send("sentry_off", sentry_mode=False)
