"""Data update coordinator for the Sentry USB integration."""

from collections.abc import Awaitable, Callable
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_HOST,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    SentryUsbAuthenticationError,
    SentryUsbClient,
    SentryUsbConnectionError,
    SentryUsbError,
    SentryUsbInfo,
    SentryUsbIntegrationDisabledError,
    SentryUsbStatus,
)
from .const import DOMAIN, LOGGER, SCAN_INTERVAL

try:
    # Logs "unavailable" once at info level instead of an error. The car
    # driving away several times a day is normal, not a fault.
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:  # Home Assistant releases without UpdateFailedUnreachable
    UpdateFailedUnreachable = UpdateFailed  # type: ignore[assignment, misc]

type SentryUsbConfigEntry = ConfigEntry[SentryUsbCoordinator]


class SentryUsbCoordinator(DataUpdateCoordinator[SentryUsbStatus]):
    """Poll one Sentry USB device."""

    config_entry: SentryUsbConfigEntry
    info: SentryUsbInfo

    def __init__(self, hass: HomeAssistant, config_entry: SentryUsbConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=config_entry.options.get(
                    CONF_SCAN_INTERVAL, SCAN_INTERVAL.total_seconds()
                )
            ),
        )
        assert config_entry.unique_id is not None
        self.device_id = config_entry.unique_id
        self.client = SentryUsbClient(
            config_entry.data[CONF_HOST],
            config_entry.data[CONF_PORT],
            session=async_get_clientsession(hass),
            access_key=config_entry.data.get(CONF_ACCESS_TOKEN),
        )

    async def _async_setup(self) -> None:
        """Read what the device says about itself, once per setup."""
        self.info = await self._async_fetch(self.client.get_info)
        self._check_device_id(self.info.id)

    async def _async_update_data(self) -> SentryUsbStatus:
        """Fetch the current status."""
        status = await self._async_fetch(self.client.get_status)
        self._check_device_id(status.id)

        if (previous := self.data) is not None:
            if status.car.enabled != previous.car.enabled:
                # The car entities only exist while car access is enabled.
                LOGGER.debug("Car access changed on the device, reloading")
                self.hass.config_entries.async_schedule_reload(
                    self.config_entry.entry_id
                )
            if status.controls != previous.controls:
                # The control entities only exist while the owner allows them.
                LOGGER.debug("Allowed controls changed on the device, reloading")
                self.hass.config_entries.async_schedule_reload(
                    self.config_entry.entry_id
                )
            if status.version != previous.version:
                self._update_device_version(status.version)

        return status

    async def _async_fetch[T](self, fetch: Callable[[], Awaitable[T]]) -> T:
        """Call the client and translate its errors for Home Assistant."""
        try:
            return await fetch()
        except SentryUsbConnectionError as err:
            # Expected whenever the car is away: entities become unavailable.
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        except SentryUsbAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_auth",
            ) from err
        except SentryUsbIntegrationDisabledError as err:
            # Turned off on the device after setup. Signing in again would
            # not help, so this must not start reauthentication.
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="integration_disabled",
            ) from err
        except SentryUsbError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_response",
                translation_placeholders={"error": str(err)},
            ) from err

    def _check_device_id(self, device_id: str) -> None:
        """Fail the update when another device answers at this address."""
        if device_id != self.device_id:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="wrong_device",
            )

    def _update_device_version(self, version: str | None) -> None:
        """Keep the software version of the device entry current."""
        device_registry = dr.async_get(self.hass)
        if device := device_registry.async_get_device_by_identifier(
            (DOMAIN, self.device_id), self.config_entry.entry_id
        ):
            device_registry.async_update_device(device.id, sw_version=version)
