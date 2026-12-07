"""Tests for the Sentry USB config flow."""

from collections.abc import Generator
from ipaddress import ip_address
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohttp import ClientConnectionError
import pytest
from yarl import URL

from custom_components.sentryusb.const import CLIENT_NAME, DOMAIN
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from . import (
    ACCESS_KEY,
    DEVICE_ID,
    DISABLED_BODY,
    HOST,
    INFO_URL,
    PAIR_URL,
    PASSWORD,
    PORT,
    USERNAME,
    info_response,
)

pytestmark = pytest.mark.usefixtures("mock_setup_entry")

CREDENTIALS = {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}


TITLE_DISCOVERED = "Sentry USB (sentryusb)"


@pytest.fixture(autouse=True)
def no_discovery_retry_delay() -> Generator[None]:
    """Do not wait between the attempts to reach a discovered device."""
    with patch("custom_components.sentryusb.config_flow.DISCOVERY_RETRY_DELAY", 0):
        yield


def zeroconf_info() -> ZeroconfServiceInfo:
    """Return what the device announces for its phone apps."""
    return ZeroconfServiceInfo(
        ip_address=ip_address(HOST),
        ip_addresses=[ip_address(HOST)],
        port=PORT,
        hostname="sentryusb.local.",
        type="_sentryusb._tcp.local.",
        name="sentryusb._sentryusb._tcp.local.",
        # Meant for the phone apps; none of it is used.
        properties={"version": "1.0.0", "path": "/api", "suffix": "A1B2"},
    )


async def start_zeroconf(
    hass: HomeAssistant, discovery_info: ZeroconfServiceInfo | None = None
) -> dict[str, Any]:
    """Start a flow for a discovered device."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=discovery_info or zeroconf_info(),
    )


async def start_user(hass: HomeAssistant, host: str = HOST) -> dict[str, Any]:
    """Start a manual flow and submit an address."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: host, CONF_PORT: PORT}
    )


async def test_zeroconf_without_login(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_setup_entry: AsyncMock,
) -> None:
    """A discovered device without a login only needs a confirmation."""
    aioclient_mock.get(INFO_URL, json=info_response())

    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"] == {"name": TITLE_DISCOVERED}

    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1
    assert flows[0]["context"]["unique_id"] == DEVICE_ID
    assert flows[0]["context"]["title_placeholders"] == {"name": TITLE_DISCOVERED}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE_DISCOVERED
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}
    assert result["result"].unique_id == DEVICE_ID
    assert len(mock_setup_entry.mock_calls) == 1


async def test_zeroconf_with_login(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_setup_entry: AsyncMock,
) -> None:
    """A discovered device with a login asks to sign in and keeps only the key."""
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.post(PAIR_URL, json={"access_key": ACCESS_KEY})

    result = await start_zeroconf(hass)
    assert result["step_id"] == "discovery_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "auth"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE_DISCOVERED
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_PORT: PORT,
        CONF_ACCESS_TOKEN: ACCESS_KEY,
    }
    assert result["result"].unique_id == DEVICE_ID
    assert PASSWORD not in str(result["result"].as_dict())
    assert len(mock_setup_entry.mock_calls) == 1

    method, url, body, _headers = aioclient_mock.mock_calls[-1]
    assert (method, str(url)) == ("POST", PAIR_URL)
    assert body == {
        "username": USERNAME,
        "password": PASSWORD,
        "client_name": CLIENT_NAME,
    }


@pytest.mark.parametrize(
    ("pair_response", "error"),
    [
        ({"status": 401, "json": {"error": "Wrong password"}}, "invalid_auth"),
        ({"status": 401, "text": "Unauthorized"}, "invalid_auth"),
        ({"status": 404, "json": DISABLED_BODY}, "integration_disabled"),
        ({"status": 429, "json": {"error": "Locked out"}}, "too_many_attempts"),
        ({"status": 200, "json": {"unexpected": True}}, "unknown"),
        ({"exc": ClientConnectionError()}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
    ],
)
async def test_sign_in_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
    pair_response: dict[str, Any],
    error: str,
) -> None:
    """A failed sign-in shows an error, and the user can try again."""
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.post(PAIR_URL, **pair_response)

    result = await start_zeroconf(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "auth"
    assert result["errors"] == {"base": error}
    assert PASSWORD not in caplog.text

    aioclient_mock.clear_requests()
    aioclient_mock.post(PAIR_URL, json={"access_key": ACCESS_KEY})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_ACCESS_TOKEN] == ACCESS_KEY


async def test_sign_in_not_needed(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A device whose login was removed meanwhile is added without a key."""
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.post(PAIR_URL, status=409, json={"error": "No web login"})

    result = await start_zeroconf(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}


@pytest.mark.parametrize(
    ("info_mock", "reason", "requests"),
    [
        # Integration turned off, or an older Sentry USB: dropped at once.
        ({"status": 404, "json": DISABLED_BODY}, "integration_disabled", 1),
        # Everything else is tried a few times first.
        ({"exc": ClientConnectionError()}, "cannot_connect", 3),
        ({"exc": TimeoutError()}, "cannot_connect", 3),
        ({"status": 404, "text": "<html>Not Found</html>"}, "cannot_connect", 3),
        ({"status": 200, "text": "<html>Hello</html>"}, "cannot_connect", 3),
        ({"status": 200, "json": {"name": "No id"}}, "cannot_connect", 3),
        ({"status": 401, "json": {"error": "Unauthorized"}}, "cannot_connect", 3),
    ],
)
async def test_zeroconf_dropped_quietly(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    info_mock: dict[str, Any],
    reason: str,
    requests: int,
) -> None:
    """A discovered device that cannot be used shows nothing under Discovered.

    Dropping it leaves nothing behind, so a later announcement works.
    """
    aioclient_mock.get(INFO_URL, **info_mock)

    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert aioclient_mock.call_count == requests
    assert hass.config_entries.flow.async_progress() == []

    aioclient_mock.clear_requests()
    aioclient_mock.get(INFO_URL, json=info_response())
    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"


async def test_zeroconf_api_not_ready_yet(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A device that announces itself before its API answers is still found."""
    answers = iter(
        [
            AiohttpClientMockResponse(
                "get", URL(INFO_URL), exc=ClientConnectionError()
            ),
            AiohttpClientMockResponse(
                "get", URL(INFO_URL), status=503, text="Starting"
            ),
            AiohttpClientMockResponse("get", URL(INFO_URL), json=info_response()),
        ]
    )

    async def next_answer(*args: Any) -> AiohttpClientMockResponse:
        return next(answers)

    aioclient_mock.get(INFO_URL, side_effect=next_answer)

    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert aioclient_mock.call_count == 3


@pytest.mark.parametrize(
    ("name", "hostname", "title"),
    [
        (
            "garage-pi._sentryusb._tcp.local.",
            "garage-pi.local.",
            "Sentry USB (garage-pi)",
        ),
        ("_sentryusb._tcp.local.", "garage-pi.local.", "Sentry USB (garage-pi)"),
        ("_sentryusb._tcp.local.", "", "Sentry USB"),
    ],
)
async def test_zeroconf_title(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    name: str,
    hostname: str,
    title: str,
) -> None:
    """The title carries the announced hostname, when there is one."""
    aioclient_mock.get(INFO_URL, json=info_response())

    discovery_info = zeroconf_info()
    discovery_info.name = name
    discovery_info.hostname = hostname
    result = await start_zeroconf(hass, discovery_info)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title


async def test_zeroconf_already_configured_updates_address(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A known device announcing a new address updates the stored address."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(
        "http://192.168.1.77:8080/api/integration/v1/info", json=info_response()
    )

    discovery_info = zeroconf_info()
    discovery_info.ip_address = ip_address("192.168.1.77")
    discovery_info.ip_addresses = [discovery_info.ip_address]
    discovery_info.port = 8080
    result = await start_zeroconf(hass, discovery_info)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data == {
        CONF_HOST: "192.168.1.77",
        CONF_PORT: 8080,
        CONF_ACCESS_TOKEN: ACCESS_KEY,
    }


async def test_zeroconf_already_configured_same_address(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A known device announcing itself again changes nothing."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(INFO_URL, json=info_response())

    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_HOST] == HOST


async def test_zeroconf_announced_twice(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A second announcement of the same device adds no second discovery."""
    aioclient_mock.get(INFO_URL, json=info_response())

    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.FORM

    result = await start_zeroconf(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_in_progress"
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_zeroconf_without_port(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """An announcement without a port uses the default web port."""
    aioclient_mock.get(INFO_URL, json=info_response())

    discovery_info = zeroconf_info()
    discovery_info.port = None
    result = await start_zeroconf(hass, discovery_info)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}


async def test_user_without_login(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_setup_entry: AsyncMock,
) -> None:
    """Entering the address of a device without a login adds it."""
    aioclient_mock.get(INFO_URL, json=info_response())

    result = await start_user(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Sentry USB"
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}
    assert result["result"].unique_id == DEVICE_ID
    assert len(mock_setup_entry.mock_calls) == 1


async def test_user_with_login(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Entering the address of a device with a login asks to sign in."""
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.post(PAIR_URL, json={"access_key": ACCESS_KEY})

    result = await start_user(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "auth"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_PORT: PORT,
        CONF_ACCESS_TOKEN: ACCESS_KEY,
    }


@pytest.mark.parametrize(
    "address",
    [f"http://{HOST}/", f"http://{HOST}:80/setup", f"  {HOST}/ ", f"https://{HOST}"],
)
async def test_user_pasted_address(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, address: str
) -> None:
    """A pasted web address is reduced to its host."""
    aioclient_mock.get(INFO_URL, json=info_response())

    result = await start_user(hass, address)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}


async def test_user_pasted_address_with_port(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A port in a pasted web address wins over the port field."""
    aioclient_mock.get(
        f"http://{HOST}:8080/api/integration/v1/info", json=info_response()
    )

    result = await start_user(hass, f"http://{HOST}:8080/")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: 8080}


@pytest.mark.parametrize("address", ["not a host", "http://[broken", "http://"])
async def test_user_invalid_address(hass: HomeAssistant, address: str) -> None:
    """An address that cannot be used is reported as a connection failure."""
    result = await start_user(hass, address)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.parametrize(
    ("info_mock", "error"),
    [
        ({"exc": ClientConnectionError()}, "cannot_connect"),
        ({"status": 404, "json": DISABLED_BODY}, "integration_disabled"),
        ({"status": 404, "text": "<html>Not Found</html>"}, "cannot_connect"),
        ({"status": 500, "json": {"error": "Boom"}}, "cannot_connect"),
        ({"status": 401, "json": {"error": "Unauthorized"}}, "cannot_connect"),
    ],
)
async def test_user_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    info_mock: dict[str, Any],
    error: str,
) -> None:
    """An address that cannot be used shows why, and can be corrected."""
    aioclient_mock.get(INFO_URL, **info_mock)

    result = await start_user(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": error}

    aioclient_mock.clear_requests()
    aioclient_mock.get(INFO_URL, json=info_response())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_already_configured_updates_address(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Entering a new address of a known device updates the stored address."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(
        "http://192.168.1.77/api/integration/v1/info", json=info_response()
    )

    result = await start_user(hass, "192.168.1.77")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_HOST] == "192.168.1.77"
    assert mock_config_entry.data[CONF_ACCESS_TOKEN] == ACCESS_KEY


async def test_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Signing in again replaces the stored key."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.post(PAIR_URL, json={"access_key": "susb_new_key"})

    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {}
    assert result["description_placeholders"]["name"] == "Sentry USB"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    # The key held until now is handed over, so the device drops it and
    # does not list this Home Assistant twice.
    _method, _url, body, _headers = aioclient_mock.mock_calls[-1]
    assert body["replaces"] == ACCESS_KEY
    assert mock_config_entry.data == {
        CONF_HOST: HOST,
        CONF_PORT: PORT,
        CONF_ACCESS_TOKEN: "susb_new_key",
    }
    assert PASSWORD not in str(mock_config_entry.as_dict())


@pytest.mark.parametrize(
    ("info_mock", "pair_mock", "error"),
    [
        ({"exc": ClientConnectionError()}, {}, "cannot_connect"),
        ({"status": 404, "json": DISABLED_BODY}, {}, "integration_disabled"),
        (
            {"json": info_response(auth_required=True)},
            {"status": 401, "json": {"error": "Wrong password"}},
            "invalid_auth",
        ),
        (
            {"json": info_response(auth_required=True)},
            {"status": 404, "json": DISABLED_BODY},
            "integration_disabled",
        ),
        (
            {"json": info_response(auth_required=True)},
            {"exc": ClientConnectionError()},
            "cannot_connect",
        ),
    ],
)
async def test_reauth_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    info_mock: dict[str, Any],
    pair_mock: dict[str, Any],
    error: str,
) -> None:
    """A failed sign-in keeps the old key, and the user can try again."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(INFO_URL, **info_mock)
    aioclient_mock.post(PAIR_URL, **pair_mock)

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": error}
    assert mock_config_entry.data[CONF_ACCESS_TOKEN] == ACCESS_KEY

    aioclient_mock.clear_requests()
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.post(PAIR_URL, json={"access_key": "susb_new_key"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_ACCESS_TOKEN] == "susb_new_key"


async def test_reauth_login_removed(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A device whose login was removed drops the stored key."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(INFO_URL, json=info_response())
    aioclient_mock.post(PAIR_URL, status=409, json={"error": "No web login"})

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data == {CONF_HOST: HOST, CONF_PORT: PORT}


async def test_reauth_other_device_answers(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Never send the login to a different device at the stored address."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(INFO_URL, json=info_response(id="ffffffffff"))

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert aioclient_mock.call_count == 1
    assert mock_config_entry.data[CONF_ACCESS_TOKEN] == ACCESS_KEY
