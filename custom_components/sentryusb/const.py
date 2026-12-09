"""Constants for the Sentry USB integration."""

from datetime import timedelta
import logging
from typing import Final

DOMAIN: Final = "sentryusb"
LOGGER = logging.getLogger(__package__)

MANUFACTURER: Final = "Sentry Six"
SCAN_INTERVAL: Final = timedelta(seconds=30)

# Name the device files the access key under when Home Assistant signs in.
CLIENT_NAME: Final = "Home Assistant"

# Values of ``car.charging_state`` shown as states of the charging sensor.
# Adjust this one list when the device contract changes, together with the
# matching state names in strings.json, translations/en.json and icons.json.
# The device's own "unknown", and any value not listed here, is shown as
# Home Assistant's unknown state.
CHARGING_STATES: Final = [
    "disconnected",
    "stopped",
    "starting",
    "charging",
    "complete",
    "no_power",
    "calibrating",
]

# Values of ``pi.archive_state``; anything else is shown as unknown.
ARCHIVE_STATES: Final = ["idle", "archiving", "failed"]

# Values of ``pi.storage_health``; anything else is shown as unknown.
STORAGE_HEALTH_STATES: Final = ["healthy", "warn", "fail"]
