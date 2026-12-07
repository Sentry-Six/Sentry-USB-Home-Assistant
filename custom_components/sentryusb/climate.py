"""Climate for the Sentry USB integration."""

from typing import Any, ClassVar

from homeassistant.components.climate import (
    DOMAIN as CLIMATE_DOMAIN,
    ClimateEntity,
    ClimateEntityDescription,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_HALVES, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SentryUsbConfigEntry
from .entity import SentryUsbControlEntity, async_remove_entity

# One change is one command to the car.
PARALLEL_UPDATES = 1

CLIMATE = ClimateEntityDescription(key="climate", translation_key="climate")

# What the car accepts as a temperature setting.
MIN_TEMP_C = 15.0
MAX_TEMP_C = 28.0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SentryUsbConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the car's climate, when the owner allows climate controls."""
    status = entry.runtime_data.data
    if status.car.enabled and status.controls.climate:
        async_add_entities([SentryUsbClimate(entry.runtime_data, CLIMATE)])
    else:
        async_remove_entity(hass, entry, CLIMATE_DOMAIN, CLIMATE.key)


class SentryUsbClimate(SentryUsbControlEntity, ClimateEntity):
    """The car's cabin climate: on, off and the temperature setting."""

    _attr_hvac_modes: ClassVar[list[HVACMode]] = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = PRECISION_HALVES
    _attr_min_temp = MIN_TEMP_C
    _attr_max_temp = MAX_TEMP_C

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return whether the climate is running."""
        if (running := self.coordinator.data.car.climate_on) is None:
            return None
        return HVACMode.HEAT_COOL if running else HVACMode.OFF

    @property
    def current_temperature(self) -> float | None:
        """Return the temperature inside the car."""
        return self.coordinator.data.car.inside_temp_c

    @property
    def target_temperature(self) -> float | None:
        """Return the temperature the car is set to."""
        return self.coordinator.data.car.climate_target_temp_c

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Turn the climate on or off."""
        if hvac_mode == HVACMode.OFF:
            await self._async_send("climate_off", climate_on=False)
        else:
            await self._async_send("climate_on", climate_on=True)

    async def async_turn_on(self) -> None:
        """Turn the climate on."""
        await self.async_set_hvac_mode(HVACMode.HEAT_COOL)

    async def async_turn_off(self) -> None:
        """Turn the climate off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the temperature. The car takes half degrees Celsius."""
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        target = min(MAX_TEMP_C, max(MIN_TEMP_C, round(temperature * 2) / 2))
        await self._async_send(
            "set_climate_temperature", target, climate_target_temp_c=target
        )
