"""Tests for the car controls: charge limit, charging switch and climate."""

from typing import Any

import pytest

from custom_components.sentryusb.const import DOMAIN, SCAN_INTERVAL
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    DOMAIN as CLIMATE_DOMAIN,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.components.cover import DOMAIN as COVER_DOMAIN
from homeassistant.components.number import (
    ATTR_VALUE,
    DOMAIN as NUMBER_DOMAIN,
    SERVICE_SET_VALUE,
)
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_TEMPERATURE,
    SERVICE_CLOSE_COVER,
    SERVICE_OPEN_COVER,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import ACCESS_KEY, BASE_URL, STATUS_URL, setup_integration, status_response

COMMAND_URL = f"{BASE_URL}/command"
LIMIT = "number.sentry_usb_charge_limit"
CHARGING = "switch.sentry_usb_charging"
CLIMATE = "climate.sentry_usb_climate"
AMPS = "number.sentry_usb_charging_current"
PORT = "cover.sentry_usb_charge_port"
SENTRY = "switch.sentry_usb_sentry_mode"
ALLOWED = {"charging": True, "climate": True, "sentry": True}


def last_command(aioclient_mock: AiohttpClientMocker) -> dict[str, Any]:
    """Return the body of the last command sent to the device."""
    method, url, body, headers = aioclient_mock.mock_calls[-1]
    assert (method, str(url)) == ("POST", COMMAND_URL)
    assert headers["Authorization"] == f"Bearer {ACCESS_KEY}"
    return body


async def test_no_controls_unless_the_owner_allows_them(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A device that allows nothing, or is too old to say, has no controls."""
    status = status_response()
    del status["controls"]
    await setup_integration(hass, mock_config_entry, aioclient_mock, status=status)
    for entity_id in (LIMIT, CHARGING, CLIMATE, AMPS, PORT, SENTRY):
        assert hass.states.get(entity_id) is None


async def test_each_permission_brings_its_own_entities(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Charging controls come without climate, and the other way round."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls={"charging": True}),
    )
    assert hass.states.get(LIMIT).state == "80"
    assert hass.states.get(CHARGING).state == STATE_ON
    assert hass.states.get(AMPS).state == "16"
    assert hass.states.get(PORT).state == "open"
    assert hass.states.get(CLIMATE) is None
    assert hass.states.get(SENTRY) is None


async def test_no_controls_without_car_access(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """With Bluetooth telemetry off there is no car to control."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(car={"enabled": False}, controls=ALLOWED),
    )
    for entity_id in (LIMIT, CHARGING, CLIMATE):
        assert hass.states.get(entity_id) is None


async def test_set_charge_limit(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Setting the number sends the limit and shows it at once."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    state = hass.states.get(LIMIT)
    assert (state.attributes["min"], state.attributes["max"]) == (50, 100)

    aioclient_mock.post(COMMAND_URL, json={"ok": True})
    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: LIMIT, ATTR_VALUE: 90},
        blocking=True,
    )
    assert last_command(aioclient_mock) == {"command": "set_charge_limit", "value": 90}
    # Shown before the device has read the car again.
    assert hass.states.get(LIMIT).state == "90"
    assert hass.states.get("sensor.sentry_usb_charge_limit").state == "90"


async def test_charging_switch(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The switch stops and starts charging."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    aioclient_mock.post(COMMAND_URL, json={"ok": True})

    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: CHARGING}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "stop_charging"}
    assert hass.states.get(CHARGING).state == STATE_OFF

    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: CHARGING}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "start_charging"}
    assert hass.states.get(CHARGING).state == STATE_ON


async def test_climate(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The climate entity turns the climate on and sets the temperature."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    state = hass.states.get(CLIMATE)
    assert state.state == HVACMode.OFF
    assert state.attributes["current_temperature"] == 21.5
    assert state.attributes[ATTR_TEMPERATURE] == 21.0
    assert (state.attributes["min_temp"], state.attributes["max_temp"]) == (15, 28)

    aioclient_mock.post(COMMAND_URL, json={"ok": True})
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: CLIMATE, ATTR_HVAC_MODE: HVACMode.HEAT_COOL},
        blocking=True,
    )
    assert last_command(aioclient_mock) == {"command": "climate_on"}
    assert hass.states.get(CLIMATE).state == HVACMode.HEAT_COOL

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: CLIMATE, ATTR_TEMPERATURE: 22.5},
        blocking=True,
    )
    assert last_command(aioclient_mock) == {
        "command": "set_climate_temperature",
        "value": 22.5,
    }
    assert hass.states.get(CLIMATE).attributes[ATTR_TEMPERATURE] == 22.5

    await hass.services.async_call(
        CLIMATE_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: CLIMATE}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "climate_off"}
    assert hass.states.get(CLIMATE).state == HVACMode.OFF


@pytest.mark.parametrize(
    ("status", "body", "translation_key"),
    [
        (403, {"error": "Charging controls are turned off"}, "command_not_allowed"),
        (409, {"error": "charging controls require a fresh sample"}, "command_failed"),
        (502, {"error": "charging command failed: timeout"}, "command_failed"),
        (
            404,
            {"error": "The Home Assistant integration is turned off"},
            "integration_disabled",
        ),
    ],
)
async def test_a_refused_command_says_why(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    status: int,
    body: dict[str, str],
    translation_key: str,
) -> None:
    """A command the device or the car refuses is an error, and nothing changes."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    aioclient_mock.post(COMMAND_URL, status=status, json=body)
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            NUMBER_DOMAIN,
            SERVICE_SET_VALUE,
            {ATTR_ENTITY_ID: LIMIT, ATTR_VALUE: 90},
            blocking=True,
        )
    assert raised.value.translation_domain == DOMAIN
    assert raised.value.translation_key == translation_key
    assert hass.states.get(LIMIT).state == "80"


async def test_a_rejected_key_starts_signing_in_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A command with a key the device no longer accepts asks to sign in."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    aioclient_mock.post(COMMAND_URL, status=401, json={"error": "not valid"})
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            SWITCH_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: CHARGING}, blocking=True
        )
    assert raised.value.translation_key == "invalid_auth"
    await hass.async_block_till_done()
    assert any(
        flow["context"]["source"] == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress()
    )


async def test_turning_a_permission_off_removes_its_entities(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """When the owner turns a control off, its entities go away for good."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    assert entity_registry.async_get(CLIMATE) is not None

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/info", json={"id": mock_config_entry.unique_id})
    aioclient_mock.get(
        STATUS_URL,
        json=status_response(
            controls={"charging": True, "climate": False, "sentry": True}
        ),
    )
    async_fire_time_changed(hass, dt_util.utcnow() + SCAN_INTERVAL)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get(CLIMATE) is None
    assert entity_registry.async_get(CLIMATE) is None
    assert hass.states.get(LIMIT).state == "80"


async def test_charging_current_follows_what_the_car_allows(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The current goes up to the car's own maximum for this charger."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    state = hass.states.get(AMPS)
    assert (state.attributes["min"], state.attributes["max"]) == (1, 32)

    aioclient_mock.post(COMMAND_URL, json={"ok": True})
    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: AMPS, ATTR_VALUE: 24},
        blocking=True,
    )
    assert last_command(aioclient_mock) == {"command": "set_charging_amps", "value": 24}
    assert hass.states.get(AMPS).state == "24"


async def test_charge_port(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The cover closes and opens the charge port."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls=ALLOWED),
    )
    aioclient_mock.post(COMMAND_URL, json={"ok": True})

    await hass.services.async_call(
        COVER_DOMAIN, SERVICE_CLOSE_COVER, {ATTR_ENTITY_ID: PORT}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "close_charge_port"}
    assert hass.states.get(PORT).state == "closed"

    await hass.services.async_call(
        COVER_DOMAIN, SERVICE_OPEN_COVER, {ATTR_ENTITY_ID: PORT}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "open_charge_port"}
    assert hass.states.get(PORT).state == "open"


async def test_sentry_mode_switch(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The switch turns Sentry Mode off and on, with its own permission."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(controls={"sentry": True}),
    )
    assert hass.states.get(SENTRY).state == STATE_ON
    assert hass.states.get(LIMIT) is None
    aioclient_mock.post(COMMAND_URL, json={"ok": True})

    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_OFF, {ATTR_ENTITY_ID: SENTRY}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "sentry_off"}
    assert hass.states.get(SENTRY).state == STATE_OFF

    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: SENTRY}, blocking=True
    )
    assert last_command(aioclient_mock) == {"command": "sentry_on"}
    assert hass.states.get(SENTRY).state == STATE_ON
