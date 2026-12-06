"""Base entity for the Sentry USB integration."""

from yarl import URL

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import SentryUsbCoordinator


class SentryUsbEntity(CoordinatorEntity[SentryUsbCoordinator]):
    """An entity of a Sentry USB device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SentryUsbCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_id}_{description.key}"
        entry_data = coordinator.config_entry.data
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id)},
            manufacturer=MANUFACTURER,
            name=coordinator.info.name,
            model=coordinator.info.model,
            sw_version=coordinator.data.version,
            configuration_url=str(
                URL.build(
                    scheme="http",
                    host=entry_data[CONF_HOST],
                    port=entry_data[CONF_PORT],
                )
            ),
        )
