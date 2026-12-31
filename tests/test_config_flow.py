"""Setup, reauthentication, change of address and options."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_SCAN_INTERVAL, CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fuffies.api import InsecureAddressError, clean_address
from custom_components.fuffies.const import DOMAIN

from .conftest import settle
from .fake import READ_ONLY, TOKEN, FakeFuffies


async def start(hass: HomeAssistant, **given: object) -> dict:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert flow["type"] is FlowResultType.FORM and not flow["errors"]
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_VERIFY_SSL: True, **given})
    await settle(hass)
    return result


async def test_setup(hass: HomeAssistant, address: str) -> None:
    result = await start(hass, url=f"{address}/", token=f" {TOKEN} ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_URL: address, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True}
    assert result["result"].unique_id == "5e7e7e57"
    assert (await start(hass, url=address, token=TOKEN))["reason"] == "already_configured"
    # The same server under another address is still the same.
    moved = {**result["data"], CONF_URL: "https://old.example.com"}
    hass.config_entries.async_update_entry(result["result"], data=moved)
    await settle(hass)
    assert (await start(hass, url=address, token=TOKEN))["reason"] == "already_configured"


async def test_setup_knows_an_older_entry(hass: HomeAssistant, entry: MockConfigEntry, address: str) -> None:
    assert (await start(hass, url=address, token=TOKEN))["reason"] == "already_configured"


async def test_setup_errors(hass: HomeAssistant, address: str) -> None:
    for given, errors in (
        ({"url": address, "token": "wrong"}, {"token": "invalid_auth"}),
        ({"url": f"{address}/elsewhere", "token": TOKEN}, {"base": "cannot_connect"}),
        ({"url": "http://127.0.0.1:1", "token": TOKEN}, {"base": "cannot_connect"}),
        ({"url": "http://fuffies.example.com", "token": TOKEN}, {"url": "https_needed"}),
        ({"url": "ftp://fuffies.example.com", "token": TOKEN}, {"url": "invalid_url"}),
    ):
        assert (await start(hass, **given))["errors"] == errors


async def test_reauth(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    fake.tokens = {"fuffies_other": "read"}
    flow = await loaded.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["errors"] == {CONF_TOKEN: "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_TOKEN: "fuffies_other"})
    assert result["reason"] == "reauth_successful"
    await settle(hass)
    assert loaded.data[CONF_TOKEN] == "fuffies_other"


async def test_reconfigure(hass: HomeAssistant, loaded: MockConfigEntry, address: str) -> None:
    flow = await loaded.start_reconfigure_flow(hass)
    given = {CONF_URL: address, CONF_VERIFY_SSL: False}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], given)
    assert result["reason"] == "reconfigure_successful"
    assert loaded.data == {**given, CONF_TOKEN: TOKEN}
    flow = await loaded.start_reconfigure_flow(hass)
    given[CONF_TOKEN] = READ_ONLY
    await hass.config_entries.flow.async_configure(flow["flow_id"], given)
    await settle(hass)
    assert loaded.data[CONF_TOKEN] == READ_ONLY


async def test_options(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    assert loaded.runtime_data.update_interval.total_seconds() == 300
    flow = await hass.config_entries.options.async_init(loaded.entry_id)
    await hass.config_entries.options.async_configure(flow["flow_id"], {CONF_SCAN_INTERVAL: 15})
    await settle(hass)
    assert loaded.options == {CONF_SCAN_INTERVAL: 15}
    assert loaded.runtime_data.update_interval.total_seconds() == 900


@pytest.mark.parametrize(
    ("given", "clean"),
    [
        ("fuffies.example.com", "https://fuffies.example.com"),
        (" https://fuffies.example.com/ ", "https://fuffies.example.com"),
        ("https://example.com/money/", "https://example.com/money"),
        ("http://192.168.1.5:5050", "http://192.168.1.5:5050"),
        ("http://fuffies:5050", "http://fuffies:5050"),
    ],
)
def test_addresses(given: str, clean: str) -> None:
    assert clean_address(given) == clean


def test_addresses_that_are_refused() -> None:
    with pytest.raises(InsecureAddressError):
        clean_address("http://fuffies.example.com")
    for wrong in ("", "ftp://example.com", "https://me:secret@example.com"):
        with pytest.raises(ValueError):
            clean_address(wrong)
