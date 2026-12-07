"""Numbers for the Sentry USB integration."""

from homeassistant.components.number import (
    DOMAIN as NUMBER_DOMAIN,
    NumberEntity,
    NumberEntityDescription,
)
from homeassistant.const import PERCENTAGE, UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbControlEntity, async_remove_entity

# One change is one command to the car.
PARALLEL_UPDATES = 1

CHARGE_LIMIT = NumberEntityDescription(
    key="charge_limit_control",
    translation_key="charge_limit",
    native_min_value=50,
    native_max_value=100,
    native_step=1,
    native_unit_of_measurement=PERCENTAGE,
)

CHARGING_CURRENT = NumberEntityDescription(
    key="charging_current",
    translation_key="charging_current",
    native_min_value=1,
    native_step=1,
    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
)

# The most a car takes on alternating current, for when it has not said.
MAX_AMPS = 48


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the charging numbers, when the owner allows charging controls."""
    status = entry.runtime_data.data
    if status.car.enabled and status.controls.charging:
        async_add_entities(
            [
                SentryUsbChargeLimit(entry.runtime_data, CHARGE_LIMIT),
                SentryUsbChargingCurrent(entry.runtime_data, CHARGING_CURRENT),
            ]
        )
    else:
        async_remove_entity(hass, entry, NUMBER_DOMAIN, CHARGE_LIMIT.key)
        async_remove_entity(hass, entry, NUMBER_DOMAIN, CHARGING_CURRENT.key)


class SentryUsbChargeLimit(SentryUsbControlEntity, NumberEntity):
    """The car's charge limit."""

    @property
    def native_value(self) -> float | None:
        """Return the charge limit the car last reported."""
        return self.coordinator.data.car.charge_limit

    async def async_set_native_value(self, value: float) -> None:
        """Set the charge limit on the car."""
        limit = round(value)
        await self._async_send("set_charge_limit", limit, charge_limit=limit)


class SentryUsbChargingCurrent(SentryUsbControlEntity, NumberEntity):
    """The current the car charges with.

    The car only reports and takes it while it is awake with the cable
    connected; otherwise the value is unknown and a change fails with the
    device's reason.
    """

    @property
    def native_value(self) -> float | None:
        """Return the charging current the car is set to."""
        return self.coordinator.data.car.charging_amps

    @property
    def native_max_value(self) -> float:
        """Return the most the car allows on this charger."""
        return self.coordinator.data.car.max_charging_amps or MAX_AMPS

    async def async_set_native_value(self, value: float) -> None:
        """Set the charging current on the car."""
        amps = round(value)
        await self._async_send("set_charging_amps", amps, charging_amps=amps)
