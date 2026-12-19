"""Config flow for the Sentry USB integration."""

import asyncio
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import (
    DEFAULT_PORT,
    SentryUsbAuthenticationError,
    SentryUsbClient,
    SentryUsbConnectionError,
    SentryUsbError,
    SentryUsbInfo,
    SentryUsbIntegrationDisabledError,
    SentryUsbNoLoginError,
    SentryUsbRateLimitedError,
)
from .const import (
    CLIENT_NAME,
    DOMAIN,
    LOGGER,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    SCAN_INTERVAL,
)

# The device announces itself as soon as it joins the Wi-Fi, a little before
# its API answers after a restart. A discovered device is therefore asked a
# few times before the discovery is dropped.
DISCOVERY_ATTEMPTS = 3
DISCOVERY_RETRY_DELAY = 10

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
    }
)

STEP_AUTH_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): TextSelector(
            TextSelectorConfig(autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(
                type=TextSelectorType.PASSWORD, autocomplete="current-password"
            )
        ),
    }
)


def _split_address(host: str, port: int) -> tuple[str, int]:
    """Accept a pasted web address such as http://192.168.1.20:8080/."""
    host = host.strip()
    if "://" in host:
        try:
            url = URL(host)
        except ValueError:
            return host, port
        if url.host:
            return url.host, url.explicit_port or port
    return host.rstrip("/"), port


def _discovered_hostname(discovery_info: ZeroconfServiceInfo) -> str:
    """Return the hostname a discovered device announced, if any."""
    # The instance name of the announcement is the hostname.
    instance, separator, _ = discovery_info.name.partition(f".{discovery_info.type}")
    if separator and instance:
        return instance
    return discovery_info.hostname.removesuffix(".").removesuffix(".local")


class SentryUsbConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sentry USB."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SentryUsbOptionsFlow:
        """Return the options flow: the gear on the integration's page."""
        return SentryUsbOptionsFlow()

    _host: str
    _port: int
    _info: SentryUsbInfo
    _name: str

    def _client(self) -> SentryUsbClient:
        """Return a client for the device this flow is about."""
        return SentryUsbClient(
            self._host, self._port, session=async_get_clientsession(self.hass)
        )

    async def _async_get_info(self, errors: dict[str, str]) -> SentryUsbInfo | None:
        """Ask the device about itself, filling errors when that fails."""
        try:
            return await self._client().get_info()
        except SentryUsbIntegrationDisabledError:
            errors["base"] = "integration_disabled"
        except SentryUsbError as err:
            # Not reachable, or not a Sentry USB with the integration API.
            LOGGER.debug("No usable answer from %s: %s", self._host, err)
            errors["base"] = "cannot_connect"
        return None

    async def _async_pair(
        self,
        user_input: Mapping[str, Any],
        errors: dict[str, str],
        replaces: str | None = None,
    ) -> tuple[bool, str | None]:
        """Sign in to the device and return whether it worked, and the key.

        The username and password are used for this one request only. They
        are never stored and never logged. Only the returned key is kept.
        A device without a login needs no key: (True, None).
        """
        try:
            access_key = await self._client().pair(
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                CLIENT_NAME,
                replaces,
            )
        except SentryUsbNoLoginError:
            return True, None
        except SentryUsbAuthenticationError:
            errors["base"] = "invalid_auth"
        except SentryUsbRateLimitedError:
            errors["base"] = "too_many_attempts"
        except SentryUsbIntegrationDisabledError:
            errors["base"] = "integration_disabled"
        except SentryUsbConnectionError:
            errors["base"] = "cannot_connect"
        except SentryUsbError:
            # The device's error text is left out of the log on purpose: it
            # answers a request that carried the username and password.
            LOGGER.warning("Sentry USB gave an unexpected answer to the sign-in")
            errors["base"] = "unknown"
        else:
            return True, access_key
        return False, None

    def _async_create(self, access_key: str | None) -> ConfigFlowResult:
        """Create the config entry."""
        data: dict[str, Any] = {CONF_HOST: self._host, CONF_PORT: self._port}
        if access_key is not None:
            data[CONF_ACCESS_TOKEN] = access_key
        return self.async_create_entry(title=self._name, data=data)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow started by the user: enter the address by hand."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._host, self._port = _split_address(
                user_input[CONF_HOST], user_input[CONF_PORT]
            )
            if info := await self._async_get_info(errors):
                await self.async_set_unique_id(info.id)
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: self._host, CONF_PORT: self._port}
                )
                self._name = info.name
                if info.auth_required:
                    return await self.async_step_auth()
                return self._async_create(None)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a device that announced itself on the network.

        The announcement is the one the Sentry USB phone apps use. Its TXT
        records say nothing Home Assistant needs, so everything comes from
        the device's info route.
        """
        self._host = discovery_info.host
        self._port = discovery_info.port or DEFAULT_PORT
        info = await self._async_get_discovered_info()

        await self.async_set_unique_id(info.id)
        # The device gets a new address from time to time. Keep the stored
        # one current, which also retries setup right away when the car
        # has just come home.
        self._abort_if_unique_id_configured(
            updates={CONF_HOST: self._host, CONF_PORT: self._port}
        )

        self._info = info
        hostname = _discovered_hostname(discovery_info)
        self._name = f"{info.name} ({hostname})" if hostname else info.name
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_discovery_confirm()

    async def _async_get_discovered_info(self) -> SentryUsbInfo:
        """Ask a discovered device about itself, or drop the discovery.

        Older Sentry USB versions, and devices with the Home Assistant
        integration turned off, announce the same service. They are dropped
        without showing anything. Nothing is remembered about a dropped
        discovery, so the next announcement is looked at afresh.
        """
        for attempt in range(DISCOVERY_ATTEMPTS):
            if attempt:
                await asyncio.sleep(DISCOVERY_RETRY_DELAY)
            try:
                return await self._client().get_info()
            except SentryUsbIntegrationDisabledError as err:
                raise AbortFlow("integration_disabled") from err
            except SentryUsbError as err:
                LOGGER.debug(
                    "Discovered device at %s did not answer (attempt %s): %s",
                    self._host,
                    attempt + 1,
                    err,
                )
        raise AbortFlow("cannot_connect")

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to confirm adding the discovered device."""
        if user_input is not None:
            if self._info.auth_required:
                return await self.async_step_auth()
            return self._async_create(None)

        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"name": self._name},
        )

    async def async_step_auth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in to a device that has a web login."""
        errors: dict[str, str] = {}
        if user_input is not None:
            paired, access_key = await self._async_pair(user_input, errors)
            if paired:
                return self._async_create(access_key)

        return self.async_show_form(
            step_id="auth",
            data_schema=self.add_suggested_values_to_schema(
                STEP_AUTH_DATA_SCHEMA,
                {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME)},
            ),
            description_placeholders={"name": self._name},
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle the device no longer accepting the stored access key."""
        self._host = entry_data[CONF_HOST]
        self._port = entry_data[CONF_PORT]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again and replace the stored access key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None and (info := await self._async_get_info(errors)):
            await self.async_set_unique_id(info.id)
            self._abort_if_unique_id_mismatch(reason="wrong_device")
            paired, access_key = await self._async_pair(
                user_input, errors, entry.data.get(CONF_ACCESS_TOKEN)
            )
            if paired:
                data: dict[str, Any] = {CONF_HOST: self._host, CONF_PORT: self._port}
                if access_key is not None:
                    data[CONF_ACCESS_TOKEN] = access_key
                return self.async_update_reload_and_abort(entry, data=data)

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                STEP_AUTH_DATA_SCHEMA,
                {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME)},
            ),
            description_placeholders={"name": entry.title},
            errors=errors,
        )


class SentryUsbOptionsFlow(OptionsFlowWithReload):
    """Options for one Sentry USB: how often it is asked for its status."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options; the entry reloads with them."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])}
            )
        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, int(SCAN_INTERVAL.total_seconds())
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    )
                }
            ),
        )
