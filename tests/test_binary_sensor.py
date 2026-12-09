"""Tests for the Sentry USB binary sensors."""

from typing import Any

import pytest

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import DEVICE_ID, info_response, setup_integration, status_response

BLUETOOTH = "binary_sensor.sentry_usb_bluetooth_link"
UPDATE = "binary_sensor.sentry_usb_update_available"


@pytest.mark.parametrize(
    ("car", "pi", "bluetooth", "update"),
    [
        ({}, {}, STATE_ON, STATE_OFF),
        (
            {"bluetooth_connected": False},
            {"update_available": True, "latest_version": "v2026.50.0"},
            STATE_OFF,
            STATE_ON,
        ),
        (
            {"bluetooth_connected": None},
            {"update_available": None},
            STATE_UNKNOWN,
            STATE_UNKNOWN,
        ),
        (
            {"bluetooth_connected": "yes"},
            {"update_available": 1},
            STATE_UNKNOWN,
            STATE_UNKNOWN,
        ),
    ],
)
async def test_binary_sensors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    car: dict[str, Any],
    pi: dict[str, Any],
    bluetooth: str,
    update: str,
) -> None:
    """The binary sensors show the device's values, including unknown ones."""
    await setup_integration(
        hass, mock_config_entry, aioclient_mock, status=status_response(car=car, pi=pi)
    )

    state = hass.states.get(BLUETOOTH)
    assert state.state == bluetooth
    assert state.attributes[ATTR_DEVICE_CLASS] == BinarySensorDeviceClass.CONNECTIVITY

    state = hass.states.get(UPDATE)
    assert state.state == update
    assert state.attributes[ATTR_DEVICE_CLASS] == BinarySensorDeviceClass.UPDATE

    for entity_id, key in (
        (BLUETOOTH, "bluetooth_connected"),
        (UPDATE, "update_available"),
    ):
        entry = entity_registry.async_get(entity_id)
        assert entry.unique_id == f"{DEVICE_ID}_{key}"
        assert entry.translation_key == key
        assert entry.entity_category is EntityCategory.DIAGNOSTIC


async def test_drives_active(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Drives active follows the device, and needs a device that reports it."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(pi={"drives_active": False}),
    )
    entry = entity_registry.async_get("binary_sensor.sentry_usb_drives_active")
    assert entry.unique_id == f"{DEVICE_ID}_drives_active"
    assert entry.entity_category is EntityCategory.DIAGNOSTIC
    assert hass.states.get(entry.entity_id).state == "off"


async def test_no_drives_active_on_an_older_device(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A device that does not report its own readings has no such sensor."""
    status = status_response()
    for key in ("uptime_s", "drives_active"):
        del status["pi"][key]
    await setup_integration(hass, mock_config_entry, aioclient_mock, status=status)
    assert hass.states.get("binary_sensor.sentry_usb_drives_active") is None
    assert hass.states.get(UPDATE) is not None


async def test_no_bluetooth_sensor_without_car_access(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The Bluetooth link sensor is not created when car access is off."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        info=info_response(car_enabled=False),
        status=status_response(car={"enabled": False}),
    )
    assert hass.states.get(BLUETOOTH) is None
    assert hass.states.get(UPDATE).state == STATE_OFF
