"""Tests for setting up Sentry USB and for its coordinator."""

import logging
from typing import Any

from aiohttp import ClientConnectionError
from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.sentryusb.const import DOMAIN, SCAN_INTERVAL
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_ACCESS_TOKEN, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, update_coordinator
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import (
    ACCESS_KEY,
    DEVICE_ID,
    DISABLED_BODY,
    HOST,
    INFO_URL,
    STATUS_URL,
    info_response,
    setup_integration,
    status_response,
)

BATTERY = "sensor.sentry_usb_battery_level"
STORAGE = "sensor.sentry_usb_storage_free"


async def next_update(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    aioclient_mock: AiohttpClientMocker,
    **status_mock: Any,
) -> None:
    """Let the next poll get the given answer."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(STATUS_URL, **status_mock)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def error_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """Return what was logged as a warning or worse by the integration."""
    return [
        record
        for record in caplog.records
        if record.levelno >= logging.WARNING and record.name.endswith(DOMAIN)
    ]


def reauth_flows(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return the reauthentication flows in progress."""
    return [
        flow
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if flow["context"]["source"] == SOURCE_REAUTH
    ]


async def test_setup_and_unload(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """The entry sets up, creates one device and unloads again."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    # The status request carries the access key, the info request does not.
    requests = {str(url): headers for _, url, _, headers in aioclient_mock.mock_calls}
    assert requests[STATUS_URL]["Authorization"] == f"Bearer {ACCESS_KEY}"
    assert "Authorization" not in requests[INFO_URL]

    devices = dr.async_entries_for_config_entry(
        device_registry, mock_config_entry.entry_id
    )
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, DEVICE_ID)}
    assert device.manufacturer == "Sentry Six"
    assert device.name == "Sentry USB"
    assert device.model == "Raspberry Pi 5 Model B Rev 1.0"
    assert device.sw_version == "v2026.49.4"
    assert device.configuration_url == f"http://{HOST}"

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_without_access_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A device without a login is polled without an Authorization header."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DEVICE_ID, data={"host": HOST, "port": 80}
    )
    await setup_integration(hass, entry, aioclient_mock)
    assert entry.state is ConfigEntryState.LOADED
    assert all(
        "Authorization" not in headers for _, _, _, headers in aioclient_mock.mock_calls
    )


@pytest.mark.parametrize(
    "info_mock",
    [
        {"exc": ClientConnectionError()},
        {"exc": TimeoutError()},
        {"status": 404, "json": DISABLED_BODY},
        {"status": 500, "text": "Boom"},
        {"json": info_response(id="ffffffffff")},
    ],
)
async def test_setup_retries_while_device_is_away(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    info_mock: dict[str, Any],
) -> None:
    """Setup is retried later, without asking to sign in again."""
    aioclient_mock.get(INFO_URL, **info_mock)
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert reauth_flows(hass) == []


async def test_setup_with_rejected_key(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A rejected key at setup asks the user to sign in again."""
    aioclient_mock.get(INFO_URL, json=info_response(auth_required=True))
    aioclient_mock.get(STATUS_URL, status=401, json={"error": "Unauthorized"})
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert len(reauth_flows(hass)) == 1


@pytest.mark.parametrize(
    "status_mock",
    [{"exc": ClientConnectionError()}, {"exc": TimeoutError()}],
)
async def test_unavailable_while_car_is_away(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    status_mock: dict[str, Any],
) -> None:
    """Entities are unavailable while the device is gone and come back after."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    assert hass.states.get(BATTERY).state == "72"

    await next_update(hass, freezer, aioclient_mock, **status_mock)
    assert hass.states.get(BATTERY).state == STATE_UNAVAILABLE
    assert hass.states.get(STORAGE).state == STATE_UNAVAILABLE
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert reauth_flows(hass) == []

    # Home Assistant releases with UpdateFailedUnreachable note this at info
    # level. Older ones log one error. Either way it is logged only once.
    errors = error_records(caplog)
    assert len(errors) == (
        0 if hasattr(update_coordinator, "UpdateFailedUnreachable") else 1
    )
    await next_update(hass, freezer, aioclient_mock, **status_mock)
    assert hass.states.get(BATTERY).state == STATE_UNAVAILABLE
    assert error_records(caplog) == errors

    await next_update(
        hass,
        freezer,
        aioclient_mock,
        json=status_response(car={"battery_level": 71}),
    )
    assert hass.states.get(BATTERY).state == "71"
    assert hass.states.get(STORAGE).state == "187.3"


async def test_rejected_key_starts_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A 401 after setup makes entities unavailable and asks to sign in again."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    assert reauth_flows(hass) == []

    await next_update(
        hass, freezer, aioclient_mock, status=401, json={"error": "Unauthorized"}
    )
    assert hass.states.get(BATTERY).state == STATE_UNAVAILABLE

    flows = reauth_flows(hass)
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"
    assert flows[0]["context"]["entry_id"] == mock_config_entry.entry_id
    # The old key stays until the user has signed in again.
    assert mock_config_entry.data[CONF_ACCESS_TOKEN] == ACCESS_KEY


async def test_integration_turned_off_on_device(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A 404 after setup says why in the log and does not ask to sign in."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)

    await next_update(hass, freezer, aioclient_mock, status=404, json=DISABLED_BODY)
    assert hass.states.get(BATTERY).state == STATE_UNAVAILABLE
    assert hass.states.get(STORAGE).state == STATE_UNAVAILABLE
    assert reauth_flows(hass) == []
    assert (
        "The Home Assistant integration is turned off on this Sentry USB" in caplog.text
    )

    await next_update(hass, freezer, aioclient_mock, json=status_response())
    assert hass.states.get(BATTERY).state == "72"


@pytest.mark.parametrize(
    "status_mock",
    [
        {"json": status_response(id="ffffffffff")},
        {"status": 200, "text": "<html>Hello</html>"},
        {"status": 200, "json": {"version": "no id"}},
        {"status": 502, "text": "Bad Gateway"},
        {"status": 500, "json": {"error": "Boom"}},
    ],
)
async def test_unusable_answers(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    status_mock: dict[str, Any],
) -> None:
    """Another device or a broken answer makes entities unavailable."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)

    await next_update(hass, freezer, aioclient_mock, **status_mock)
    assert hass.states.get(BATTERY).state == STATE_UNAVAILABLE
    assert reauth_flows(hass) == []


async def test_car_access_turned_on_later(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Turning on car access on the device adds the car entities."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        info=info_response(car_enabled=False),
        status=status_response(car={"enabled": False}),
    )
    assert hass.states.get(BATTERY) is None
    assert hass.states.get(STORAGE).state == "187.3"

    aioclient_mock.clear_requests()
    aioclient_mock.get(INFO_URL, json=info_response())
    aioclient_mock.get(STATUS_URL, json=status_response())
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(BATTERY).state == "72"


async def test_software_version_follows_updates(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    device_registry: dr.DeviceRegistry,
) -> None:
    """The device entry shows the new version after a Sentry USB update."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)

    await next_update(
        hass, freezer, aioclient_mock, json=status_response(version="v2026.50.0")
    )
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, DEVICE_ID), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.sw_version == "v2026.50.0"
    assert hass.states.get("sensor.sentry_usb_installed_version").state == "v2026.50.0"
