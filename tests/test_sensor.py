"""Tests for the Sentry USB sensors."""

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.sentryusb.const import CHARGING_STATES, SCAN_INTERVAL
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
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import DEVICE_ID, STATUS_URL, info_response, setup_integration, status_response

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
    "cpu_temperature": (
        "49.0",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "fan_speed": ("2831", None, "rpm", MEASUREMENT, DIAGNOSTIC),
    "supply_voltage": (
        "4.935",
        SensorDeviceClass.VOLTAGE,
        "V",
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "uptime": ("78.0", SensorDeviceClass.DURATION, "h", MEASUREMENT, DIAGNOSTIC),
    "storage_total": (
        "317.5",
        SensorDeviceClass.DATA_SIZE,
        UnitOfInformation.GIGABYTES,
        None,
        DIAGNOSTIC,
    ),
    "storage_reserve": (
        "66.4",
        SensorDeviceClass.DATA_SIZE,
        UnitOfInformation.GIGABYTES,
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "storage_health": ("healthy", SensorDeviceClass.ENUM, None, None, DIAGNOSTIC),
    "cleanup_state": ("healthy", SensorDeviceClass.ENUM, None, None, DIAGNOSTIC),
    "usb_state": ("configured", SensorDeviceClass.ENUM, None, None, DIAGNOSTIC),
    "last_camera_write": (
        "17",
        SensorDeviceClass.DURATION,
        "s",
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "wifi_signal": (
        "-38",
        SensorDeviceClass.SIGNAL_STRENGTH,
        "dBm",
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "wifi_rx_rate": (
        "0.02",
        SensorDeviceClass.DATA_RATE,
        "Mbit/s",
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "wifi_tx_rate": (
        "0.01",
        SensorDeviceClass.DATA_RATE,
        "Mbit/s",
        MEASUREMENT,
        DIAGNOSTIC,
    ),
    "wifi_ssid": ("Example", None, None, None, DIAGNOSTIC),
    "wifi_ip": ("192.0.2.10", None, None, None, DIAGNOSTIC),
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

    # A reading only some boards have gets no sensor while it has no value.
    board_only = {"fan_speed", "supply_voltage"}
    for key in board_only:
        assert entity_id(entity_registry, key) is None, key
    for key in ALL_SENSORS.keys() - board_only:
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
    # A device from before these readings existed gets none of their sensors.
    for key in ("cpu_temperature", "uptime", "wifi_signal", "wifi_ssid"):
        assert entity_id(entity_registry, key) is None, key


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


ODOMETER = "sensor.sentry_usb_odometer"
RANGE = "sensor.sentry_usb_range"
PRESSURE = "sensor.sentry_usb_tire_pressure_front_left"
TEMPERATURE = "sensor.sentry_usb_outside_temperature"


def unit_of(hass: HomeAssistant, entity: str) -> str:
    """Return the unit the sensor is shown in."""
    return hass.states.get(entity).attributes[ATTR_UNIT_OF_MEASUREMENT]


async def poll(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    aioclient_mock: AiohttpClientMocker,
    status: dict[str, Any],
) -> None:
    """Let the next poll get the given status."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(STATUS_URL, json=status)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_units_follow_the_device(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The units chosen on the device win over the unit system."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(
            units={"temperature": "f", "distance": "mi", "pressure": "psi"}
        ),
    )

    assert unit_of(hass, ODOMETER) == UnitOfLength.MILES
    assert float(hass.states.get(ODOMETER).state) == pytest.approx(29958.6, abs=0.1)
    assert unit_of(hass, RANGE) == UnitOfLength.MILES
    assert unit_of(hass, PRESSURE) == UnitOfPressure.PSI
    assert float(hass.states.get(PRESSURE).state) == pytest.approx(42.06, abs=0.01)
    assert unit_of(hass, TEMPERATURE) == UnitOfTemperature.FAHRENHEIT
    assert float(hass.states.get(TEMPERATURE).state) == pytest.approx(39.2)
    # Values without a choice on the device are untouched.
    assert unit_of(hass, "sensor.sentry_usb_charger_power") == UnitOfPower.KILO_WATT


async def test_device_units_can_be_mixed(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Each unit is followed on its own, also against a US unit system."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(
            units={"temperature": "c", "distance": "km", "pressure": "psi"}
        ),
    )

    assert unit_of(hass, ODOMETER) == UnitOfLength.KILOMETERS
    assert unit_of(hass, PRESSURE) == UnitOfPressure.PSI
    assert unit_of(hass, TEMPERATURE) == UnitOfTemperature.CELSIUS
    assert float(hass.states.get(TEMPERATURE).state) == pytest.approx(4.0)


async def test_a_unit_change_on_the_device_is_followed(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Sensors that already exist switch when the device's choice changes."""
    # A device that does not say its units: the unit system decides.
    await setup_integration(hass, mock_config_entry, aioclient_mock)
    assert unit_of(hass, PRESSURE) == UnitOfPressure.BAR
    assert unit_of(hass, ODOMETER) == UnitOfLength.KILOMETERS

    await poll(
        hass,
        freezer,
        aioclient_mock,
        status_response(
            units={"temperature": "c", "distance": "km", "pressure": "psi"}
        ),
    )
    assert unit_of(hass, PRESSURE) == UnitOfPressure.PSI
    assert float(hass.states.get(PRESSURE).state) == pytest.approx(42.06, abs=0.01)
    assert unit_of(hass, ODOMETER) == UnitOfLength.KILOMETERS
    assert unit_of(hass, TEMPERATURE) == UnitOfTemperature.CELSIUS
    private = entity_registry.async_get(PRESSURE).options["sensor.private"]
    assert private["suggested_unit_of_measurement"] == UnitOfPressure.PSI

    await poll(
        hass,
        freezer,
        aioclient_mock,
        status_response(
            units={"temperature": "f", "distance": "mi", "pressure": "bar"}
        ),
    )
    assert unit_of(hass, PRESSURE) == UnitOfPressure.BAR
    assert unit_of(hass, ODOMETER) == UnitOfLength.MILES
    assert unit_of(hass, TEMPERATURE) == UnitOfTemperature.FAHRENHEIT


async def test_a_unit_picked_in_home_assistant_wins(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The user's own unit for an entity is kept over the device's choice."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(
            units={"temperature": "c", "distance": "km", "pressure": "psi"}
        ),
    )
    entity_registry.async_update_entity_options(
        PRESSURE, "sensor", {"unit_of_measurement": UnitOfPressure.KPA}
    )
    await hass.async_block_till_done()
    assert unit_of(hass, PRESSURE) == UnitOfPressure.KPA

    await poll(
        hass,
        freezer,
        aioclient_mock,
        status_response(
            units={"temperature": "c", "distance": "km", "pressure": "bar"}
        ),
    )
    assert unit_of(hass, PRESSURE) == UnitOfPressure.KPA
    # A sensor the user left alone still follows the device.
    assert unit_of(hass, "sensor.sentry_usb_tire_pressure_rear_left") == (
        UnitOfPressure.BAR
    )


async def test_unknown_device_units_are_ignored(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A unit this version does not know leaves the unit system in charge."""
    await setup_integration(
        hass,
        mock_config_entry,
        aioclient_mock,
        status=status_response(
            units={"temperature": "k", "distance": 5, "pressure": "kpa"}
        ),
    )
    assert unit_of(hass, ODOMETER) == UnitOfLength.KILOMETERS
    assert unit_of(hass, PRESSURE) == UnitOfPressure.BAR
    assert unit_of(hass, TEMPERATURE) == UnitOfTemperature.CELSIUS
