"""Constants for the Sentry USB integration."""

from datetime import timedelta
import logging
from typing import Final

DOMAIN: Final = "sentryusb"
LOGGER = logging.getLogger(__package__)

MANUFACTURER: Final = "Sentry Six"
SCAN_INTERVAL: Final = timedelta(seconds=30)
# The polling interval the owner can set in the integration's options, in
# seconds. Car values on the device change no faster than its Bluetooth
# reads, so polling more often than every few seconds gains nothing.
MIN_SCAN_INTERVAL: Final = 5
MAX_SCAN_INTERVAL: Final = 3600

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

# Values of ``pi.cleanup_state``; anything else is shown as unknown.
CLEANUP_STATES: Final = ["healthy", "recovering", "recovered", "failed"]

# Values of ``pi.usb_state``, the kernel's name for the USB link with its
# space as an underscore; anything else is shown as unknown.
USB_STATES: Final = [
    "not_attached",
    "attached",
    "powered",
    "default",
    "addressed",
    "configured",
    "suspended",
]
