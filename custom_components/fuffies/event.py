"""One event entity per bank account: it fires for every new booking."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FuffiesConfigEntry, FuffiesCoordinator
from .entity import FuffiesAccountEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: FuffiesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up an event entity for every account, also for those that come later."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_missing() -> None:
        if coordinator.data is None:
            return
        # A wallet has a balance but no bookings.
        new = [
            i
            for i, a in coordinator.data.accounts.items()
            if i not in known and not a["closed"] and not i.startswith("wallet:")
        ]
        known.update(new)
        async_add_entities(FuffiesBookingEvent(coordinator, i) for i in new)

    add_missing()
    entry.async_on_unload(coordinator.async_add_listener(add_missing))


class FuffiesBookingEvent(FuffiesAccountEntity, EventEntity):
    """The newest booking of one account."""

    _attr_translation_key = "booking"
    _attr_event_types = ["booking"]

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str) -> None:
        super().__init__(coordinator, account_id, "booking")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_listen_for_bookings(self.account_id, self._booking))

    @callback
    def _booking(self, booking: dict[str, Any]) -> None:
        self._trigger_event("booking", booking)
        self.async_write_ha_state()
