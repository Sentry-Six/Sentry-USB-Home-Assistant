"""Buttons for the Sentry USB integration."""

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import (
    SentryUsbAuthenticationError,
    SentryUsbConnectionError,
    SentryUsbError,
    SentryUsbIntegrationDisabledError,
)
from .const import DOMAIN
from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbEntity

# One press is one request to the device.
PARALLEL_UPDATES = 1

CHECK_UPDATE = ButtonEntityDescription(
    key="check_update",
    translation_key="check_update",
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities([SentryUsbCheckUpdateButton(entry.runtime_data, CHECK_UPDATE)])


class SentryUsbCheckUpdateButton(SentryUsbEntity, ButtonEntity):
    """Asks Sentry USB to check for a new release now.

    Sentry USB reports the result of its last update check. How often it
    checks by itself is set on the device; this button is for checking on
    demand. It installs nothing.
    """

    async def async_press(self) -> None:
        """Ask the device to check, then read what it found."""
        try:
            await self.coordinator.client.check_update()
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
        except SentryUsbError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="check_update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_request_refresh()
