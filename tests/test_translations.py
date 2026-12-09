"""Tests for the Sentry USB translation files."""

import json
from pathlib import Path

from custom_components.sentryusb.binary_sensor import (
    CAR_BINARY_SENSORS,
    PI_BINARY_SENSORS,
    PI_DETAIL_BINARY_SENSORS,
)
from custom_components.sentryusb.const import (
    ARCHIVE_STATES,
    CHARGING_STATES,
    STORAGE_HEALTH_STATES,
)
from custom_components.sentryusb.sensor import (
    CAR_SENSORS,
    PI_DETAIL_SENSORS,
    PI_SENSORS,
)

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "sentryusb"


def test_english_translation_matches_strings() -> None:
    """Home Assistant reads translations/en.json; keep it equal to strings.json."""
    strings = json.loads((INTEGRATION / "strings.json").read_text())
    english = json.loads((INTEGRATION / "translations" / "en.json").read_text())
    assert english == strings


def test_every_entity_and_state_is_named() -> None:
    """Every entity and every enum state has a name."""
    entity = json.loads((INTEGRATION / "strings.json").read_text())["entity"]

    assert set(entity["sensor"]) == {
        description.translation_key
        for description in CAR_SENSORS + PI_SENSORS + PI_DETAIL_SENSORS
    }
    assert set(entity["binary_sensor"]) == {
        description.translation_key
        for description in CAR_BINARY_SENSORS
        + PI_BINARY_SENSORS
        + PI_DETAIL_BINARY_SENSORS
    }
    assert set(entity["sensor"]["charging_state"]["state"]) == set(CHARGING_STATES)
    assert set(entity["sensor"]["archive_state"]["state"]) == set(ARCHIVE_STATES)
    assert set(entity["sensor"]["storage_health"]["state"]) == set(
        STORAGE_HEALTH_STATES
    )


def test_enum_state_icons_exist() -> None:
    """Icons are only given for states that exist."""
    sensor = json.loads((INTEGRATION / "icons.json").read_text())["entity"]["sensor"]
    assert set(sensor["charging_state"]["state"]) <= set(CHARGING_STATES)
    assert set(sensor["archive_state"]["state"]) <= set(ARCHIVE_STATES)
