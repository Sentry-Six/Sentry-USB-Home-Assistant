"""Base entity for the Sentry USB integration."""

from dataclasses import replace
from typing import Any

from yarl import URL

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import (
    SentryUsbAuthenticationError,
    SentryUsbConnectionError,
    SentryUsbError,
    SentryUsbIntegrationDisabledError,
    SentryUsbNotAllowedError,
)
from .const import DOMAIN, MANUFACTURER
from .coordinator import SentryUsbConfigEntry, SentryUsbCoordinator


@callback
def async_remove_entity(
    hass: HomeAssistant, entry: SentryUsbConfigEntry, platform: str, key: str
) -> None:
    """Remove a control entity the owner no longer allows.

    Without this an entity that is not set up any more would stay in Home
    Assistant as unavailable.
    """
    registry = er.async_get(hass)
    unique_id = f"{entry.runtime_data.device_id}_{key}"
    if entity_id := registry.async_get_entity_id(platform, DOMAIN, unique_id):
        registry.async_remove(entity_id)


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


class SentryUsbControlEntity(SentryUsbEntity):
    """An entity that sends commands to the car through Sentry USB."""

    async def _async_send(
        self, command: str, value: float | None = None, **car: Any
    ) -> None:
        """Send a command, then show its result without waiting for a poll.

        ``car`` names the car values the command changes. The device reads
        the car again after a command, which can take a while; the next
        status replaces these values with what the car reports.
        """
        try:
            await self.coordinator.client.send_command(command, value)
        except SentryUsbConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        except SentryUsbAuthenticationError as err:
            self.coordinator.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_auth",
            ) from err
        except SentryUsbIntegrationDisabledError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="integration_disabled",
            ) from err
        except SentryUsbNotAllowedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_not_allowed",
            ) from err
        except SentryUsbError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        if car:
            status = self.coordinator.data
            self.coordinator.async_set_updated_data(
                replace(status, car=replace(status.car, **car))
            )
