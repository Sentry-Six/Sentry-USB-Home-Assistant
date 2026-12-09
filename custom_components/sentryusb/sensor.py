"""Sensors for the Sentry USB integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    DOMAIN as SENSOR_DOMAIN,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
    UnitOfElectricPotential,
    UnitOfInformation,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .api import SentryUsbStatus
from .const import (
    ARCHIVE_STATES,
    CHARGING_STATES,
    CLEANUP_STATES,
    STORAGE_HEALTH_STATES,
    USB_STATES,
)
from .coordinator import SentryUsbConfigEntry, SentryUsbCoordinator
from .entity import SentryUsbEntity

# The coordinator fetches the data, so updates need no limit.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SentryUsbSensorEntityDescription(SensorEntityDescription):
    """Describes a Sentry USB sensor."""

    value_fn: Callable[[SentryUsbStatus], StateType | datetime]
    # True for a reading only some boards have (a fan, a supply voltage
    # sensor): the sensor is created only when the device reports a value.
    needs_value: bool = False
    # "temperature", "distance" or "pressure" for a value whose display unit
    # is chosen in the device's settings; see DEVICE_UNITS.
    unit_kind: str | None = None


def _known_state(value: str | None, options: list[str]) -> str | None:
    """Return value when it is one of the options, None (unknown) otherwise."""
    return value if value in options else None


# What the device calls its display units, as Home Assistant units.
DEVICE_UNITS: dict[str, dict[str, str]] = {
    "temperature": {
        "c": UnitOfTemperature.CELSIUS,
        "f": UnitOfTemperature.FAHRENHEIT,
    },
    "distance": {"km": UnitOfLength.KILOMETERS, "mi": UnitOfLength.MILES},
    "pressure": {"bar": UnitOfPressure.BAR, "psi": UnitOfPressure.PSI},
}

# Where Home Assistant keeps the unit an integration suggests for a sensor.
_PRIVATE_OPTIONS = f"{SENSOR_DOMAIN}.private"
_SUGGESTED_UNIT = "suggested_unit_of_measurement"

# The device reports metric values. They are published with their native
# units and Home Assistant converts them: to the display unit chosen in the
# device's settings when the device says which, to the user's unit system
# otherwise.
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
        unit_kind="distance",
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
        unit_kind="temperature",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.inside_temp_c,
    ),
    SentryUsbSensorEntityDescription(
        key="outside_temperature",
        translation_key="outside_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        unit_kind="temperature",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.outside_temp_c,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_front_left",
        translation_key="tire_pressure_front_left",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        unit_kind="pressure",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_fl_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_front_right",
        translation_key="tire_pressure_front_right",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        unit_kind="pressure",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_fr_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_rear_left",
        translation_key="tire_pressure_rear_left",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        unit_kind="pressure",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_rl_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="tire_pressure_rear_right",
        translation_key="tire_pressure_rear_right",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        unit_kind="pressure",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda status: status.car.tire_pressure_rr_bar,
    ),
    SentryUsbSensorEntityDescription(
        key="odometer",
        translation_key="odometer",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        unit_kind="distance",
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


# The device's own readings, as its Dashboard shows them. All diagnostic.
PI_DETAIL_SENSORS: tuple[SentryUsbSensorEntityDescription, ...] = (
    SentryUsbSensorEntityDescription(
        key="cpu_temperature",
        translation_key="cpu_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        value_fn=lambda status: status.pi.cpu_temp_c,
    ),
    SentryUsbSensorEntityDescription(
        key="fan_speed",
        translation_key="fan_speed",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        needs_value=True,
        value_fn=lambda status: status.pi.fan_rpm,
    ),
    SentryUsbSensorEntityDescription(
        key="supply_voltage",
        translation_key="supply_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        needs_value=True,
        value_fn=lambda status: status.pi.supply_voltage_v,
    ),
    SentryUsbSensorEntityDescription(
        key="uptime",
        translation_key="uptime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        value_fn=lambda status: status.pi.uptime_s,
    ),
    SentryUsbSensorEntityDescription(
        key="storage_total",
        translation_key="storage_total",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIGABYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda status: status.pi.storage_total_gb,
    ),
    SentryUsbSensorEntityDescription(
        key="storage_reserve",
        translation_key="storage_reserve",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIGABYTES,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        value_fn=lambda status: status.pi.storage_reserve_gb,
    ),
    SentryUsbSensorEntityDescription(
        key="storage_health",
        translation_key="storage_health",
        device_class=SensorDeviceClass.ENUM,
        options=STORAGE_HEALTH_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: _known_state(
            status.pi.storage_health, STORAGE_HEALTH_STATES
        ),
    ),
    SentryUsbSensorEntityDescription(
        key="cleanup_state",
        translation_key="cleanup_state",
        device_class=SensorDeviceClass.ENUM,
        options=CLEANUP_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: _known_state(status.pi.cleanup_state, CLEANUP_STATES),
    ),
    SentryUsbSensorEntityDescription(
        key="usb_state",
        translation_key="usb_state",
        device_class=SensorDeviceClass.ENUM,
        options=USB_STATES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: _known_state(
            status.pi.usb_state and status.pi.usb_state.replace(" ", "_"), USB_STATES
        ),
    ),
    SentryUsbSensorEntityDescription(
        key="last_camera_write",
        translation_key="last_camera_write",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda status: status.pi.last_camera_write_s,
    ),
    SentryUsbSensorEntityDescription(
        key="wifi_signal",
        translation_key="wifi_signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.pi.wifi_signal_dbm,
    ),
    SentryUsbSensorEntityDescription(
        key="wifi_rx_rate",
        translation_key="wifi_rx_rate",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        value_fn=lambda status: status.pi.wifi_rx_mbps,
    ),
    SentryUsbSensorEntityDescription(
        key="wifi_tx_rate",
        translation_key="wifi_tx_rate",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        value_fn=lambda status: status.pi.wifi_tx_mbps,
    ),
    SentryUsbSensorEntityDescription(
        key="wifi_ssid",
        translation_key="wifi_ssid",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.pi.wifi_ssid,
    ),
    SentryUsbSensorEntityDescription(
        key="wifi_ip",
        translation_key="wifi_ip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda status: status.pi.wifi_ip,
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
    if coordinator.data.pi.details:
        # Devices before Sentry USB v2026.50.5 do not report these.
        descriptions += tuple(
            description
            for description in PI_DETAIL_SENSORS
            if not description.needs_value
            or description.value_fn(coordinator.data) is not None
        )
    async_add_entities(
        SentryUsbSensor(coordinator, description) for description in descriptions
    )


class SentryUsbSensor(SentryUsbEntity, SensorEntity):
    """A Sentry USB sensor."""

    entity_description: SentryUsbSensorEntityDescription

    def __init__(
        self,
        coordinator: SentryUsbCoordinator,
        description: SentryUsbSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description)
        # Used by Home Assistant the first time it sees the sensor.
        if (unit := self._device_unit()) is not None:
            self._attr_suggested_unit_of_measurement = unit

    def _device_unit(self) -> str | None:
        """Return the display unit chosen on the device for this sensor."""
        if (kind := self.entity_description.unit_kind) is None:
            return None
        chosen = getattr(self.coordinator.data.units, kind)
        return DEVICE_UNITS[kind].get(chosen)

    @callback
    def _follow_device_unit(self) -> None:
        """Show the value in the unit chosen on the device.

        Home Assistant stores an integration's suggested unit once, when the
        sensor is first registered. This keeps that stored unit equal to the
        device's choice, so a sensor that already exists, or a later change
        on the device, is followed as well. A unit the user picked for the
        entity in Home Assistant is stored elsewhere and still wins.
        """
        if (unit := self._device_unit()) is None or self.registry_entry is None:
            return
        private = dict(self.registry_entry.options.get(_PRIVATE_OPTIONS, {}))
        if private.get(_SUGGESTED_UNIT) == unit:
            return
        self._attr_suggested_unit_of_measurement = unit
        private[_SUGGESTED_UNIT] = unit
        er.async_get(self.hass).async_update_entity_options(
            self.entity_id, _PRIVATE_OPTIONS, private
        )

    async def async_added_to_hass(self) -> None:
        """Follow the device's unit once the sensor is registered."""
        await super().async_added_to_hass()
        self._follow_device_unit()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Follow a unit change on the device, then publish the new value."""
        self._follow_device_unit()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> StateType | datetime:
        """Return the value, None when the device does not know it."""
        return self.entity_description.value_fn(self.coordinator.data)
