"""Tests for the Sentry USB buttons."""

from typing import Any

import pytest

from custom_components.sentryusb.const import DOMAIN
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import (
    ACCESS_KEY,
    BASE_URL,
    DISABLED_BODY,
    STATUS_URL,
    setup_integration,
    status_response,
)

CHECK_UPDATE_URL = f"{BASE_URL}/check-update"
BUTTON = "button.sentry_usb_check_for_updates"
UPDATE = "binary_sensor.sentry_usb_update_available"


async def press(hass: HomeAssistant) -> None:
    """Press the Check for updates button."""
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: BUTTON}, blocking=True
    )
    await hass.async_block_till_done()


async def test_check_for_updates(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """A press asks the device to check, then shows what it found."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    entry = entity_registry.async_get(BUTTON)
    assert entry.translation_key == "check_update"
    assert entry.entity_category is EntityCategory.DIAGNOSTIC
    assert hass.states.get(UPDATE).state == STATE_OFF

    aioclient_mock.clear_requests()
    aioclient_mock.post(
        CHECK_UPDATE_URL,
        json={"update_available": True, "latest_version": "v2026.50.1"},
    )
    aioclient_mock.get(
        STATUS_URL,
        json=status_response(
            pi={"update_available": True, "latest_version": "v2026.50.1"}
        ),
    )
    await press(hass)

    method, url, _, headers = aioclient_mock.mock_calls[0]
    assert (method, str(url)) == ("POST", CHECK_UPDATE_URL)
    assert headers["Authorization"] == f"Bearer {ACCESS_KEY}"
    # The status is read again right away instead of at the next poll.
    assert aioclient_mock.mock_calls[1][0] == "GET"
    assert hass.states.get(UPDATE).state == STATE_ON


@pytest.mark.parametrize(
    ("mock", "message"),
    [
        (
            {"status": 502, "json": {"error": "GitHub did not answer."}},
            "GitHub did not answer.",
        ),
        ({"exc": TimeoutError()}, "not reachable"),
        ({"status": 404, "json": DISABLED_BODY}, "turned off"),
    ],
)
async def test_a_failed_check_says_why(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    mock: dict[str, Any],
    message: str,
) -> None:
    """A check that did not work is an error with the reason."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    aioclient_mock.post(CHECK_UPDATE_URL, **mock)

    with pytest.raises(HomeAssistantError, match=message):
        await press(hass)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_a_rejected_key_asks_to_sign_in_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A 401 on the check starts reauthentication."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    aioclient_mock.post(CHECK_UPDATE_URL, status=401, json={"error": "Sign in again"})

    with pytest.raises(HomeAssistantError, match="Sign in again"):
        await press(hass)
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
