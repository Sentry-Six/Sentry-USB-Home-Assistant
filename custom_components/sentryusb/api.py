"""Async client for the Sentry USB local integration API (version 1).

This module deliberately has no Home Assistant imports. It only needs
``aiohttp`` and ``yarl`` so that it can be moved into a standalone PyPI
library later, as Home Assistant core requires.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
import json
from typing import Any, Self

import aiohttp
from yarl import URL

API_VERSION = 1
DEFAULT_PORT = 80
DEFAULT_REQUEST_TIMEOUT = 10
# The device asks GitHub before it answers an update check.
CHECK_UPDATE_TIMEOUT = 40
# A command goes to the car over Bluetooth, and a sleeping car is woken first.
COMMAND_TIMEOUT = 60

_API_BASE = "/api/integration/v1"
_PATH_INFO = f"{_API_BASE}/info"
_PATH_STATUS = f"{_API_BASE}/status"
_PATH_PAIR = f"{_API_BASE}/pair"
_PATH_CHECK_UPDATE = f"{_API_BASE}/check-update"
_PATH_COMMAND = f"{_API_BASE}/command"


class SentryUsbError(Exception):
    """Base class for all Sentry USB client errors."""


class SentryUsbConnectionError(SentryUsbError):
    """The device could not be reached."""


class SentryUsbAuthenticationError(SentryUsbError):
    """The device rejected the access key, or the username and password."""


class SentryUsbIntegrationDisabledError(SentryUsbError):
    """The Home Assistant integration is turned off on the device."""


class SentryUsbNoLoginError(SentryUsbError):
    """The device has no web login, so there is nothing to sign in to."""


class SentryUsbRateLimitedError(SentryUsbError):
    """Too many failed sign-ins from this address; the device is locked for a while."""


class SentryUsbNotAllowedError(SentryUsbError):
    """The owner has not allowed this control in the device's settings."""


class SentryUsbCommandError(SentryUsbError):
    """The device took the command but the car did not carry it out."""


class SentryUsbResponseError(SentryUsbError):
    """The device answered with something this client does not understand."""


def _as_str(value: Any) -> str | None:
    """Return value when it is a non-empty string."""
    return value if isinstance(value, str) and value else None


def _as_bool(value: Any) -> bool | None:
    """Return value when it is a boolean."""
    return value if isinstance(value, bool) else None


def _as_number(value: Any) -> float | None:
    """Return value when it is a number, whole numbers staying whole."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def _as_int(value: Any) -> int | None:
    """Return value as an integer when it is a whole number."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    return int(value)


def _as_datetime(value: Any) -> datetime | None:
    """Parse an RFC 3339 timestamp into an aware datetime."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _as_dict(value: Any) -> dict[str, Any]:
    """Return value when it is a JSON object, an empty one otherwise."""
    return value if isinstance(value, dict) else {}


@dataclass(frozen=True, slots=True, kw_only=True)
class SentryUsbInfo:
    """Answer of the ``info`` route, available without signing in."""

    id: str
    name: str
    version: str | None
    model: str | None
    api: int | None
    auth_required: bool
    car_enabled: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from the decoded JSON answer."""
        if (device_id := _as_str(data.get("id"))) is None:
            raise SentryUsbResponseError("The device did not report an id")
        return cls(
            id=device_id,
            name=_as_str(data.get("name")) or "Sentry USB",
            version=_as_str(data.get("version")),
            model=_as_str(data.get("model")),
            api=_as_int(data.get("api")),
            auth_required=_as_bool(data.get("auth_required")) or False,
            car_enabled=_as_bool(data.get("car_enabled")) or False,
        )


def _as_choice(value: Any, choices: tuple[str, ...]) -> str | None:
    """Return value when it is one of the choices."""
    return value if isinstance(value, str) and value in choices else None


@dataclass(frozen=True, slots=True, kw_only=True)
class SentryUsbUnits:
    """Display units chosen in the device's settings.

    The status values are always metric. These say how the owner likes to
    see them. None means the device did not say.
    """

    temperature: str | None
    distance: str | None
    pressure: str | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from the ``units`` object of the status answer."""
        return cls(
            temperature=_as_choice(data.get("temperature"), ("c", "f")),
            distance=_as_choice(data.get("distance"), ("km", "mi")),
            pressure=_as_choice(data.get("pressure"), ("bar", "psi")),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SentryUsbCarStatus:
    """Car values the device last read over Bluetooth."""

    enabled: bool
    battery_level: float | None
    charge_limit: float | None
    charging_state: str | None
    range_km: float | None
    charger_power_kw: float | None
    inside_temp_c: float | None
    outside_temp_c: float | None
    sentry_mode: bool | None
    charge_port_open: bool | None
    charging_amps: int | None
    max_charging_amps: int | None
    climate_on: bool | None
    climate_target_temp_c: float | None
    tire_pressure_fl_bar: float | None
    tire_pressure_fr_bar: float | None
    tire_pressure_rl_bar: float | None
    tire_pressure_rr_bar: float | None
    odometer_km: float | None
    bluetooth_connected: bool | None
    data_updated_at: datetime | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from the ``car`` object of the status answer."""
        return cls(
            enabled=_as_bool(data.get("enabled")) or False,
            battery_level=_as_number(data.get("battery_level")),
            charge_limit=_as_number(data.get("charge_limit")),
            charging_state=_as_str(data.get("charging_state")),
            range_km=_as_number(data.get("range_km")),
            charger_power_kw=_as_number(data.get("charger_power_kw")),
            inside_temp_c=_as_number(data.get("inside_temp_c")),
            outside_temp_c=_as_number(data.get("outside_temp_c")),
            sentry_mode=_as_bool(data.get("sentry_mode")),
            charge_port_open=_as_bool(data.get("charge_port_open")),
            charging_amps=_as_int(data.get("charging_amps")),
            max_charging_amps=_as_int(data.get("max_charging_amps")),
            climate_on=_as_bool(data.get("climate_on")),
            climate_target_temp_c=_as_number(data.get("climate_target_temp_c")),
            tire_pressure_fl_bar=_as_number(data.get("tire_pressure_fl_bar")),
            tire_pressure_fr_bar=_as_number(data.get("tire_pressure_fr_bar")),
            tire_pressure_rl_bar=_as_number(data.get("tire_pressure_rl_bar")),
            tire_pressure_rr_bar=_as_number(data.get("tire_pressure_rr_bar")),
            odometer_km=_as_number(data.get("odometer_km")),
            bluetooth_connected=_as_bool(data.get("bluetooth_connected")),
            data_updated_at=_as_datetime(data.get("data_updated_at")),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SentryUsbControls:
    """What the owner lets Home Assistant change on the car.

    Each is turned on in the device's settings and is off otherwise. A
    device too old to have controls reports neither.
    """

    charging: bool
    climate: bool
    sentry: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from the ``controls`` object of the status answer."""
        return cls(
            charging=_as_bool(data.get("charging")) or False,
            climate=_as_bool(data.get("climate")) or False,
            sentry=_as_bool(data.get("sentry")) or False,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SentryUsbPiStatus:
    """Health of the Sentry USB device itself."""

    archive_state: str | None
    last_archive_at: datetime | None
    storage_free_gb: float | None
    storage_used_percent: float | None
    snapshot_count: int | None
    update_available: bool | None
    latest_version: str | None
    # The device's own readings. A device too old to report them sets
    # ``details`` to False; one that reports them leaves out (None) what its
    # board does not have, such as a fan or a supply voltage sensor.
    details: bool
    cpu_temp_c: float | None
    fan_rpm: int | None
    supply_voltage_v: float | None
    uptime_s: int | None
    storage_total_gb: float | None
    storage_reserve_gb: float | None
    storage_health: str | None
    cleanup_state: str | None
    usb_state: str | None
    drives_active: bool | None
    last_camera_write_s: int | None
    wifi_signal_dbm: int | None
    wifi_rx_mbps: float | None
    wifi_tx_mbps: float | None
    wifi_ssid: str | None
    wifi_ip: str | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from the ``pi`` object of the status answer."""
        return cls(
            archive_state=_as_str(data.get("archive_state")),
            last_archive_at=_as_datetime(data.get("last_archive_at")),
            storage_free_gb=_as_number(data.get("storage_free_gb")),
            storage_used_percent=_as_number(data.get("storage_used_percent")),
            snapshot_count=_as_int(data.get("snapshot_count")),
            update_available=_as_bool(data.get("update_available")),
            latest_version=_as_str(data.get("latest_version")),
            details="uptime_s" in data,
            cpu_temp_c=_as_number(data.get("cpu_temp_c")),
            fan_rpm=_as_int(data.get("fan_rpm")),
            supply_voltage_v=_as_number(data.get("supply_voltage_v")),
            uptime_s=_as_int(data.get("uptime_s")),
            storage_total_gb=_as_number(data.get("storage_total_gb")),
            storage_reserve_gb=_as_number(data.get("storage_reserve_gb")),
            storage_health=_as_str(data.get("storage_health")),
            cleanup_state=_as_str(data.get("cleanup_state")),
            usb_state=_as_str(data.get("usb_state")),
            drives_active=_as_bool(data.get("drives_active")),
            last_camera_write_s=_as_int(data.get("last_camera_write_s")),
            wifi_signal_dbm=_as_int(data.get("wifi_signal_dbm")),
            wifi_rx_mbps=_as_number(data.get("wifi_rx_mbps")),
            wifi_tx_mbps=_as_number(data.get("wifi_tx_mbps")),
            wifi_ssid=_as_str(data.get("wifi_ssid")),
            wifi_ip=_as_str(data.get("wifi_ip")),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SentryUsbStatus:
    """Answer of the ``status`` route."""

    id: str
    version: str | None
    updated_at: datetime | None
    units: SentryUsbUnits
    controls: SentryUsbControls
    car: SentryUsbCarStatus
    pi: SentryUsbPiStatus

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build from the decoded JSON answer."""
        if (device_id := _as_str(data.get("id"))) is None:
            raise SentryUsbResponseError("The device did not report an id")
        return cls(
            id=device_id,
            version=_as_str(data.get("version")),
            updated_at=_as_datetime(data.get("updated_at")),
            units=SentryUsbUnits.from_dict(_as_dict(data.get("units"))),
            controls=SentryUsbControls.from_dict(_as_dict(data.get("controls"))),
            car=SentryUsbCarStatus.from_dict(_as_dict(data.get("car"))),
            pi=SentryUsbPiStatus.from_dict(_as_dict(data.get("pi"))),
        )


class SentryUsbClient:
    """Client for one Sentry USB device on the local network."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        *,
        session: aiohttp.ClientSession,
        access_key: str | None = None,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
    ) -> None:
        """Initialize the client.

        The session is passed in and never closed by the client.
        """
        self._host = host
        self._port = port
        self._session = session
        self._access_key = access_key
        self._request_timeout = request_timeout

    async def get_info(self) -> SentryUsbInfo:
        """Return what the device says about itself. Needs no sign-in."""
        return SentryUsbInfo.from_dict(await self._request("GET", _PATH_INFO))

    async def get_status(self) -> SentryUsbStatus:
        """Return the current car and device status."""
        return SentryUsbStatus.from_dict(
            await self._request("GET", _PATH_STATUS, headers=self._auth_headers())
        )

    async def pair(
        self,
        username: str,
        password: str,
        client_name: str,
        replaces: str | None = None,
    ) -> str:
        """Sign in with the device's web login and return an access key.

        The key is also kept on this client for later status requests. The
        username and password are sent once and are not kept. ``replaces`` is
        the key held before a repeated sign-in: the device then drops it, so
        it does not list this Home Assistant twice.
        """
        body = {
            "username": username,
            "password": password,
            "client_name": client_name,
        }
        if replaces:
            body["replaces"] = replaces
        data = await self._request("POST", _PATH_PAIR, json_body=body)
        if (access_key := _as_str(data.get("access_key"))) is None:
            raise SentryUsbResponseError("The device did not return an access key")
        self._access_key = access_key
        return access_key

    async def check_update(self) -> None:
        """Ask the device to check for a new Sentry USB release now.

        The device installs nothing. What it found is in the next status.
        """
        await self._request(
            "POST",
            _PATH_CHECK_UPDATE,
            headers=self._auth_headers(),
            request_timeout=CHECK_UPDATE_TIMEOUT,
        )

    async def send_command(self, command: str, value: float | None = None) -> None:
        """Send one car command, for example ``set_charge_limit`` with 80.

        The device sends it to the car over Bluetooth and answers when the
        car has taken it. Raises SentryUsbNotAllowedError when the owner has
        not turned that control on, and SentryUsbCommandError when the car
        did not carry it out.
        """
        body: dict[str, Any] = {"command": command}
        if value is not None:
            body["value"] = value
        try:
            await self._request(
                "POST",
                _PATH_COMMAND,
                headers=self._auth_headers(),
                json_body=body,
                request_timeout=COMMAND_TIMEOUT,
            )
        except SentryUsbNoLoginError as err:
            # On this route a conflict means the car is not ready.
            raise SentryUsbCommandError(str(err)) from err
        except SentryUsbResponseError as err:
            raise SentryUsbCommandError(str(err)) from err

    def _auth_headers(self) -> dict[str, str]:
        """Return the access key header, empty for a device without a login."""
        if self._access_key:
            return {"Authorization": f"Bearer {self._access_key}"}
        return {}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        request_timeout: float | None = None,
    ) -> dict[str, Any]:
        """Send one request and return the decoded JSON object."""
        try:
            url = URL.build(scheme="http", host=self._host, port=self._port, path=path)
        except (TypeError, ValueError) as err:
            raise SentryUsbConnectionError(f"Invalid address: {err}") from err

        try:
            async with asyncio.timeout(request_timeout or self._request_timeout):
                response = await self._session.request(
                    method,
                    url,
                    headers={"Accept": "application/json", **(headers or {})},
                    json=json_body,
                )
                status = response.status
                # Reading the whole body also hands the connection back.
                text = await response.text()
        except TimeoutError as err:
            raise SentryUsbConnectionError(
                f"Timeout while talking to {self._host}"
            ) from err
        except (aiohttp.ClientError, OSError) as err:
            raise SentryUsbConnectionError(
                f"Error while talking to {self._host}: {err}"
            ) from err

        try:
            data = json.loads(text)
        except ValueError:
            data = None

        if status == HTTPStatus.OK:
            if not isinstance(data, dict):
                raise SentryUsbResponseError("The device did not answer with JSON")
            return data

        message = _as_str(_as_dict(data).get("error"))
        if status == HTTPStatus.UNAUTHORIZED:
            raise SentryUsbAuthenticationError(message or "Unauthorized")
        # Every other error of the integration API is a JSON object with
        # "error". Anything else was not sent by a Sentry USB integration API,
        # for example a 404 page of some other web server.
        if message is None:
            raise SentryUsbResponseError(f"Unexpected answer (HTTP {status})")
        if status == HTTPStatus.NOT_FOUND:
            raise SentryUsbIntegrationDisabledError(message)
        if status == HTTPStatus.FORBIDDEN:
            raise SentryUsbNotAllowedError(message)
        if status == HTTPStatus.CONFLICT:
            raise SentryUsbNoLoginError(message)
        if status == HTTPStatus.TOO_MANY_REQUESTS:
            raise SentryUsbRateLimitedError(message)
        raise SentryUsbResponseError(message)
