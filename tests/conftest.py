from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from aiohttp.test_utils import TestServer
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fuffies.const import DOMAIN

from .fake import TOKEN, FakeFuffies


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load this integration."""


@pytest.fixture
def fake() -> FakeFuffies:
    return FakeFuffies()


@pytest.fixture
async def address(fake: FakeFuffies, socket_enabled: None) -> AsyncGenerator[str]:
    server = TestServer(fake.app())
    await server.start_server()
    yield str(server.make_url("")).rstrip("/")
    await server.close()


@pytest.fixture
def entry(hass: HomeAssistant, address: str) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Fuffies",
        unique_id=address,
        data={CONF_URL: address, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True},
    )
    entry.add_to_hass(hass)
    return entry


async def settle(hass: HomeAssistant) -> None:
    """Wait for the background refresh and what follows from it."""
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def loaded(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    return entry
