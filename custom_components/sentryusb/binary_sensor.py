"""Binary sensors for the Sentry USB integration."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import SentryUsbStatus
from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbEntity

# The coordinator fetches the data, so updates need no limit.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SentryUsbBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describes a Sentry USB binary sensor."""

    is_on_fn: Callable[[SentryUsbStatus], bool | None]


CAR_BINARY_SENSORS: tuple[SentryUsbBinarySensorEntityDescription, ...] = (
    SentryUsbBinarySensorEntityDescription(
        key="bluetooth_connected",
        translation_key="bluetooth_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda status: status.car.bluetooth_connected,
    ),
)

PI_BINARY_SENSORS: tuple[SentryUsbBinarySensorEntityDescription, ...] = (
    SentryUsbBinarySensorEntityDescription(
        key="update_available",
        translation_key="update_available",
        device_class=BinarySensorDeviceClass.UPDATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda status: status.pi.update_available,
    ),
)

# Reported by Sentry USB v2026.50.5 and newer.
PI_DETAIL_BINARY_SENSORS: tuple[SentryUsbBinarySensorEntityDescription, ...] = (
    SentryUsbBinarySensorEntityDescription(
        key="drives_active",
        translation_key="drives_active",
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda status: status.pi.drives_active,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    descriptions = PI_BINARY_SENSORS
    if coordinator.data.car.enabled:
        descriptions = CAR_BINARY_SENSORS + PI_BINARY_SENSORS
    if coordinator.data.pi.details:
        descriptions += PI_DETAIL_BINARY_SENSORS
    async_add_entities(
        SentryUsbBinarySensor(coordinator, description) for description in descriptions
    )


class SentryUsbBinarySensor(SentryUsbEntity, BinarySensorEntity):
    """A Sentry USB binary sensor."""

    entity_description: SentryUsbBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """Return the state, None when the device does not know it."""
        return self.entity_description.is_on_fn(self.coordinator.data)
