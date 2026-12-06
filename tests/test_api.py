"""Tests for the Sentry USB API client."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from aiohttp import ClientConnectionError
import pytest

from custom_components.sentryusb.api import (
    SentryUsbAuthenticationError,
    SentryUsbClient,
    SentryUsbConnectionError,
    SentryUsbError,
    SentryUsbInfo,
    SentryUsbIntegrationDisabledError,
    SentryUsbNoLoginError,
    SentryUsbRateLimitedError,
    SentryUsbResponseError,
    SentryUsbStatus,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import (
    ACCESS_KEY,
    DEVICE_ID,
    DISABLED_BODY,
    HOST,
    INFO_URL,
    PAIR_URL,
    PASSWORD,
    STATUS_URL,
    USERNAME,
    info_response,
    status_response,
)


def client(hass: HomeAssistant, **kwargs: Any) -> SentryUsbClient:
    """Return a client using the mocked session."""
    return SentryUsbClient(HOST, session=async_get_clientsession(hass), **kwargs)


async def test_get_info(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The info answer is parsed, and asked for without an access key."""
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))

    info = await client(hass, access_key=ACCESS_KEY).get_info()
    assert info == SentryUsbInfo(
        id=DEVICE_ID,
        name="Sentry USB",
        version="v2026.49.4",
        model="Raspberry Pi 5 Model B Rev 1.0",
        api=1,
        auth_required=True,
        car_enabled=True,
    )
    assert "Authorization" not in aioclient_mock.mock_calls[0][3]


async def test_get_info_with_nulls(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Only the id is needed; everything else may be null."""
    aioclient_mock.get(INFO_URL, json=dict.fromkeys(info_response()) | {"id": "abc"})

    info = await client(hass).get_info()
    assert info == SentryUsbInfo(
        id="abc",
        name="Sentry USB",
        version=None,
        model=None,
        api=None,
        auth_required=False,
        car_enabled=False,
    )


async def test_get_status(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The status answer is parsed, and asked for with the access key."""
    aioclient_mock.get(
        STATUS_URL,
        json=status_response(
            car={"data_updated_at": "2026-12-05T11:15:00+01:00"},
            pi={"last_archive_at": "2026-12-05T08:02:11"},
        ),
    )

    status = await client(hass, access_key=ACCESS_KEY).get_status()
    assert isinstance(status, SentryUsbStatus)
    assert status.id == DEVICE_ID
    assert status.updated_at == datetime(2026, 12, 5, 10, 15, 30, tzinfo=UTC)
    assert status.car.battery_level == 72
    assert status.car.range_km == 351.4
    assert status.car.charging_state == "charging"
    assert status.car.bluetooth_connected is True
    assert status.car.data_updated_at == datetime(
        2026, 12, 5, 11, 15, tzinfo=timezone(timedelta(hours=1))
    )
    # A timestamp without an offset is read as UTC.
    assert status.pi.last_archive_at == datetime(2026, 12, 5, 8, 2, 11, tzinfo=UTC)
    assert status.pi.snapshot_count == 12
    assert status.pi.latest_version == "v2026.49.4"
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {ACCESS_KEY}"


async def test_check_update(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The update check is a POST with the key, or without one when there is none."""
    url = f"{STATUS_URL.removesuffix('/status')}/check-update"
    aioclient_mock.post(url, json={"update_available": False})

    await client(hass, access_key=ACCESS_KEY).check_update()
    method, called, _, headers = aioclient_mock.mock_calls[0]
    assert (method, str(called)) == ("POST", url)
    assert headers["Authorization"] == f"Bearer {ACCESS_KEY}"

    await client(hass).check_update()
    assert "Authorization" not in aioclient_mock.mock_calls[1][3]


async def test_pair(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Pairing returns the key and uses it for later status requests."""
    aioclient_mock.post(PAIR_URL, json={"access_key": ACCESS_KEY})
    aioclient_mock.get(STATUS_URL, json=status_response())

    sentry_usb = client(hass)
    assert await sentry_usb.pair(USERNAME, PASSWORD, "Home Assistant") == ACCESS_KEY
    await sentry_usb.get_status()
    assert aioclient_mock.mock_calls[1][3]["Authorization"] == f"Bearer {ACCESS_KEY}"


@pytest.mark.parametrize(
    ("mock", "error"),
    [
        ({"exc": ClientConnectionError()}, SentryUsbConnectionError),
        ({"exc": TimeoutError()}, SentryUsbConnectionError),
        ({"exc": OSError()}, SentryUsbConnectionError),
        ({"status": 401, "json": {"error": "No"}}, SentryUsbAuthenticationError),
        ({"status": 401, "text": ""}, SentryUsbAuthenticationError),
        ({"status": 404, "json": DISABLED_BODY}, SentryUsbIntegrationDisabledError),
        ({"status": 404, "text": "Not Found"}, SentryUsbResponseError),
        ({"status": 404, "json": ["error"]}, SentryUsbResponseError),
        ({"status": 409, "json": {"error": "No login"}}, SentryUsbNoLoginError),
        ({"status": 429, "json": {"error": "Locked"}}, SentryUsbRateLimitedError),
        ({"status": 500, "json": {"error": "Boom"}}, SentryUsbResponseError),
        ({"status": 200, "text": "not json"}, SentryUsbResponseError),
        ({"status": 200, "json": [1, 2]}, SentryUsbResponseError),
        ({"status": 200, "json": {}}, SentryUsbResponseError),
    ],
)
async def test_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock: dict[str, Any],
    error: type[SentryUsbError],
) -> None:
    """Each kind of failure has its own exception."""
    aioclient_mock.get(INFO_URL, **mock)
    aioclient_mock.get(STATUS_URL, **mock)
    aioclient_mock.post(PAIR_URL, **mock)

    sentry_usb = client(hass)
    with pytest.raises(error):
        await sentry_usb.get_info()
    with pytest.raises(error):
        await sentry_usb.get_status()
    with pytest.raises(error) as exc_info:
        await sentry_usb.pair(USERNAME, PASSWORD, "Home Assistant")
    assert PASSWORD not in str(exc_info.value)


async def test_invalid_address(hass: HomeAssistant) -> None:
    """An address that cannot be a host is a connection error."""
    sentry_usb = SentryUsbClient("not a host", session=async_get_clientsession(hass))
    with pytest.raises(SentryUsbConnectionError):
        await sentry_usb.get_info()
