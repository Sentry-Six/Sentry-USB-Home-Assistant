"""Tests for the Sentry USB sensors."""

from typing import Any

import pytest

from custom_components.sentryusb.const import CHARGING_STATES
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    PERCENTAGE,
    STATE_UNKNOWN,
    EntityCategory,
    UnitOfInformation,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import DEVICE_ID, info_response, setup_integration, status_response

DIAGNOSTIC = EntityCategory.DIAGNOSTIC
MEASUREMENT = SensorStateClass.MEASUREMENT

# key: (state, device class, unit, state class, entity category)
CAR_SENSORS: dict[str, tuple[str, str | None, str | None, str | None, Any]] = {
    "battery_level": ("72", SensorDeviceClass.BATTERY, PERCENTAGE, MEASUREMENT, None),
    "charge_limit": ("80", None, PERCENTAGE, MEASUREMENT, None),
    "charging_state": ("charging", SensorDeviceClass.ENUM, None, None, None),
    "range": (
        "351.4",
        SensorDeviceClass.DISTANCE,
        UnitOfLength.KILOMETERS,
        MEASUREMENT,
        None,
    ),
    "charger_power": (
        "11",
        SensorDeviceClass.POWER,
        UnitOfPower.KILO_WATT,
        MEASUREMENT,
        None,
    ),
    "inside_temperature": (
        "21.5",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        MEASUREMENT,
        None,
    ),
    "outside_temperature": (
        "4.0",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        MEASUREMENT,
        None,
    ),
    "tire_pressure_front_left": (
        "2.9",
        SensorDeviceClass.PRESSURE,
        UnitOfPressure.BAR,
        MEASUREMENT,
        None,
    ),
    "tire_pressure_front_right": (
        "2.9",
        SensorDeviceClass.PRESSURE,
        UnitOfPressure.BAR,
        MEASUREMENT,
        None,
    ),
    "tire_pressure_rear_left": (
        "2.85",
        SensorDeviceClass.PRESSURE,
        UnitOfPressure.BAR,
        MEASUREMENT,
        None,
    ),
    "tire_pressure_rear_right": (
        "2.8",
        SensorDeviceClass.PRESSURE,
        UnitOfPressure.BAR,
        MEASUREMENT,
        None,
    ),
    "odometer": (
        "48213.7",
        SensorDeviceClass.DISTANCE,
        UnitOfLength.KILOMETERS,
        SensorStateClass.TOTAL_INCREASING,
        None,
    ),
    "car_data_updated": (
        "2026-12-05T10:15:00+00:00",
        SensorDeviceClass.TIMESTAMP,
        None,
        None,
        DIAGNOSTIC,
    ),
}

PI_SENSORS: dict[str, tuple[str, str | None, str | None, str | None, Any]] = {
    "archive_state": ("idle", SensorDeviceClass.ENUM, None, None, DIAGNOSTIC),
    "last_archive": (
        "2026-12-05T08:02:11+00:00",
        SensorDeviceClass.TIMESTAMP,
        None,
        None,
        DIAGNOSTIC,
    ),
    "storage_free": (
        "187.3",
        SensorDeviceClass.DATA_SIZE,
        UnitOfInformation.GIGABYTES,
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "storage_used": ("41", None, PERCENTAGE, MEASUREMENT, DIAGNOSTIC),
    "snapshot_count": ("12", None, None, MEASUREMENT, DIAGNOSTIC),
    "installed_version": ("v2026.49.4", None, None, None, DIAGNOSTIC),
}

ALL_SENSORS = CAR_SENSORS | PI_SENSORS


def entity_id(entity_registry: er.EntityRegistry, key: str) -> str | None:
    """Return the entity id of the sensor with the given key."""
    return entity_registry.async_get_entity_id(
        "sensor", "sentryusb", f"{DEVICE_ID}_{key}"
    )


async def test_sensors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Every sensor shows the device's value with the right metadata."""
    await setup_integration(hass, mock_config_entry, aioclient_mock)

    entries = er.async_entries_for_config_entry(
        entity_registry, mock_config_entry.entry_id
    )
    assert {
        entry.unique_id.removeprefix(f"{DEVICE_ID}_")
        for entry in entries
        if entry.domain == "sensor"
    } == set(ALL_SENSORS)

    for key, (value, device_class, unit, state_class, category) in ALL_SENSORS.items():
        entry = entity_registry.async_get(entity_id(entity_registry, key))
        assert entry is not None, key
        assert entry.translation_key == key
        assert entry.has_entity_name
        assert entry.entity_category is category, key

        state = hass.states.get(entry.entity_id)
        assert state is not None, key
        assert state.state == value, key
        assert state.attributes.get(ATTR_DEVICE_CLASS) == device_class, key
        assert state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) == unit, key
        assert state.attributes.get("state_class") == state_class, key

    assert hass.states.get("sensor.sentry_usb_battery_level").name == (
        "Sentry USB Battery level"
    )
    assert (
        hass.states.get("sensor.sentry_usb_charging_state").attributes["options"]
        == CHARGING_STATES
    )


async def test_sensors_with_nulls(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Values the device does not know are unknown, not unavailable."""
    nulls = status_response()
    nulls["version"] = None
    nulls["car"] = dict.fromkeys(nulls["car"]) | {"enabled": True}
    nulls["pi"] = dict.fromkeys(nulls["pi"])
    await setup_integration(hass, mock_config_entry, aioclient_mock, status=nulls)

    for key in ALL_SENSORS:
        state = hass.states.get(entity_id(entity_registry, key))
        assert state is not None, key
        assert state.state == STATE_UNKNOWN, key


async def test_sensors_with_missing_sections(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """A status without car and pi objects still sets up the device sensors."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status={"id": DEVICE_ID, "version": "v2026.49.4"},
    )
    assert entity_id(entity_registry, "battery_level") is None
    state = hass.states.get(entity_id(entity_registry, "storage_free"))
    assert state.state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("car", "pi", "charging_state", "archive_state"),
    [
        (
            {"charging_state": "no_power"},
            {"archive_state": "failed"},
            "no_power",
            "failed",
        ),
        (
            {"charging_state": "calibrating"},
            {"archive_state": "archiving"},
            "calibrating",
            "archiving",
        ),
        # The device's own "unknown" is Home Assistant's unknown state.
        (
            {"charging_state": "unknown"},
            {"archive_state": "idle"},
            STATE_UNKNOWN,
            "idle",
        ),
        # A value this version does not know must not break the sensor.
        (
            {"charging_state": "bidirectional"},
            {"archive_state": "paused"},
            STATE_UNKNOWN,
            STATE_UNKNOWN,
        ),
        ({"charging_state": 3}, {"archive_state": True}, STATE_UNKNOWN, STATE_UNKNOWN),
    ],
)
async def test_enum_sensors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    car: dict[str, Any],
    pi: dict[str, Any],
    charging_state: str,
    archive_state: str,
) -> None:
    """Unrecognised enum values are shown as unknown."""
    await setup_integration(
        hass, mock_config_entry, aioclient_mock, status=status_response(car=car, pi=pi)
    )
    assert hass.states.get("sensor.sentry_usb_charging_state").state == charging_state
    assert hass.states.get("sensor.sentry_usb_archive_state").state == archive_state


async def test_malformed_values_are_unknown(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Values of the wrong type are shown as unknown."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(
            car={
                "battery_level": "72",
                "range_km": True,
                "data_updated_at": "yesterday",
            },
            pi={"snapshot_count": 1.5, "last_archive_at": 1765000000},
        ),
    )
    for key in (
        "battery_level",
        "range",
        "car_data_last_updated",
        "snapshots",
        "last_archive",
    ):
        assert hass.states.get(f"sensor.sentry_usb_{key}").state == STATE_UNKNOWN, key


async def test_no_car_sensors_without_car_access(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Car sensors are not created when car access is off on the device."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        info=info_response(car_enabled=False),
        status=status_response(
            car=dict.fromkeys(status_response()["car"]) | {"enabled": False}
        ),
    )

    for key in CAR_SENSORS:
        assert entity_id(entity_registry, key) is None, key
    for key in PI_SENSORS:
        assert entity_id(entity_registry, key) is not None, key


async def test_units_follow_the_unit_system(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Home Assistant converts the metric values for a US unit system."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    await setup_integration(hass, mock_config_entry, aioclient_mock)

    odometer = hass.states.get("sensor.sentry_usb_odometer")
    assert odometer.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfLength.MILES
    assert float(odometer.state) == pytest.approx(29958.6, abs=0.1)

    pressure = hass.states.get("sensor.sentry_usb_tire_pressure_front_left")
    assert pressure.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfPressure.PSI
    assert float(pressure.state) == pytest.approx(42.06, abs=0.01)

    temperature = hass.states.get("sensor.sentry_usb_outside_temperature")
    assert temperature.attributes[ATTR_UNIT_OF_MEASUREMENT] == (
        UnitOfTemperature.FAHRENHEIT
    )
    assert float(temperature.state) == pytest.approx(39.2)
