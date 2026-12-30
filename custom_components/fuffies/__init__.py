"""Fuffies: bank accounts, bookings and plans from a Fuffies server."""

from __future__ import annotations

from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import FuffiesClient
from .const import DOMAIN, PLATFORMS
from .coordinator import FuffiesConfigEntry, FuffiesCoordinator, news_store
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FuffiesConfigEntry) -> bool:
    """Set up one Fuffies server."""
    session = async_get_clientsession(hass, verify_ssl=entry.data[CONF_VERIFY_SSL])
    client = FuffiesClient(session, entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = FuffiesCoordinator(hass, entry, client)
    # Nothing is known before the first answer. It is not waited for: Home Assistant
    # starts at once, also when Fuffies is away.
    coordinator.last_update_success = False
    entry.runtime_data = coordinator

    registry = dr.async_get(hass)

    @callback
    def update_device() -> None:
        device = registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, entry.entry_id)},
            name="Fuffies",
            manufacturer="Fuffies",
            entry_type=dr.DeviceEntryType.SERVICE,
            configuration_url=entry.data[CONF_URL],
            sw_version=coordinator.data.version if coordinator.data else None,
        )
        coordinator.device_id = device.id

    update_device()
    entry.async_on_unload(coordinator.async_add_listener(update_device))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(hass, coordinator.async_refresh(), f"{DOMAIN} first refresh")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FuffiesConfigEntry) -> bool:
    """Unload one Fuffies server."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FuffiesConfigEntry) -> None:
    """Forget which bookings were told."""
    await news_store(hass, entry.entry_id).async_remove()


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: FuffiesConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Let people delete the device of an account that is gone or closed."""
    data = entry.runtime_data.data
    if data is None:
        return False
    alive = {f"{entry.entry_id}:{i}" for i, a in data.accounts.items() if not a["closed"]}
    return not any(i in alive or i == entry.entry_id for d, i in device.identifiers if d == DOMAIN)
