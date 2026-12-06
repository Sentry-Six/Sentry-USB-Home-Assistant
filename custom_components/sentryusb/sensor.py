"""Sensors for the Sentry USB integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfInformation,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .api import SentryUsbStatus
from .const import ARCHIVE_STATES, CHARGING_STATES
from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbEntity

# The coordinator fetches the data, so updates need no limit.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SentryUsbSensorEntityDescription(SensorEntityDescription):
    """Describes a Sentry USB sensor."""

    value_fn: Callable[[SentryUsbStatus], StateType | datetime]


def _known_state(value: str | None, options: list[str]) -> str | None:
    """Return value when it is one of the options, None (unknown) otherwise."""
    return value if value in options else None


# The device reports metric values. They are published with their native
# units so Home Assistant converts them to the user's unit system.
CAR_SENSORS: tuple[SentryUsbSensorEntityDescription, ...] = (
    SentryUsbSensorEntityDescription(
        key="battery_level",
        translation_key="battery_level",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda status: status.car.battery_level,
    ),
    SentryUsbSensorEntityDescription(
        key="charge_limit",
        translation_key="charge_limit",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda status: status.car.charge_limit,
    ),
    SentryUsbSensorEntityDescription(
        key="charging_state",
        translation_key="charging_state",
        device_class=SensorDeviceClass.ENUM,
        options=CHARGING_STATES,
        value_fn=lambda status: _known_state(
            status.car.charging_state, CHARGING_STATES
        ),
    ),
    SentryUsbSensorEntityDescription(
        key="range",
        translation_key="range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda status: status.car.range_km,
    ),
    SentryUsbSensorEntityDescription(
        key="charger_power",
        translation_key="charger_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.charger_power_kw,
    ),
    SentryUsbSensorEntityDescription(
        key="inside_temperature",
        translation_key="inside_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.inside_temp_c,
    ),
    SentryUsbSensorEntityDescription(
        key="outside_temperature",
        translation_key="outside_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.outside_temp_c,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_front_left",
        translation_key="tire_pressure_front_left",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_fl_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_front_right",
        translation_key="tire_pressure_front_right",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_fr_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_rear_left",
        translation_key="tire_pressure_rear_left",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_rl_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_rear_right",
        translation_key="tire_pressure_rear_right",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_rr_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="odometer",
        translation_key="odometer",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        value_fn=lambda status: status.car.odometer_km,
    ),
    SentryUsbSensorEntityDescription(
        key="car_data_updated",
        translation_key="car_data_updated",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.car.data_updated_at,
    ),
)

PI_SENSORS: tuple[SentryUsbSensorEntityDescription, ...] = (
    SentryUsbSensorEntityDescription(
        key="archive_state",
        translation_key="archive_state",
        device_class=SensorDeviceClass.ENUM,
        options=ARCHIVE_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: _known_state(status.pi.archive_state, ARCHIVE_STATES),
    ),
    SentryUsbSensorEntityDescription(
        key="last_archive",
        translation_key="last_archive",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.pi.last_archive_at,
    ),
    SentryUsbSensorEntityDescription(
        key="storage_free",
        translation_key="storage_free",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIGABYTES,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        value_fn=lambda status: status.pi.storage_free_gb,
    ),
    SentryUsbSensorEntityDescription(
        key="storage_used",
        translation_key="storage_used",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda status: status.pi.storage_used_percent,
    ),
    SentryUsbSensorEntityDescription(
        key="snapshot_count",
        translation_key="snapshot_count",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.pi.snapshot_count,
    ),
    SentryUsbSensorEntityDescription(
        key="installed_version",
        translation_key="installed_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.version,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    descriptions = PI_SENSORS
    if coordinator.data.car.enabled:
        descriptions = CAR_SENSORS + PI_SENSORS
    async_add_entities(
        SentryUsbSensor(coordinator, description) for description in descriptions
    )


class SentryUsbSensor(SentryUsbEntity, SensorEntity):
    """A Sentry USB sensor."""

    entity_description: SentryUsbSensorEntityDescription

    @property
    def native_value(self) -> StateType | datetime:
        """Return the value, None when the device does not know it."""
        return self.entity_description.value_fn(self.coordinator.data)
