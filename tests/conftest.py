"""Fixtures for the Sentry USB tests."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.sentryusb.const import DOMAIN
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_PORT
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import ACCESS_KEY, DEVICE_ID, HOST, PORT


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Skip setting up the entry a config flow creates."""
    with patch(
        "custom_components.sentryusb.async_setup_entry", return_value=True
    ) as mock:
        yield mock


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry of a device with a login."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Sentry USB",
        unique_id=DEVICE_ID,
        data={CONF_HOST: HOST, CONF_PORT: PORT, CONF_ACCESS_TOKEN: ACCESS_KEY},
    )
