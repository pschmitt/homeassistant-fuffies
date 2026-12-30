"""Tells when Fuffies cannot read its ledger."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FuffiesConfigEntry, FuffiesCoordinator
from .entity import FuffiesEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: FuffiesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the problem sensor."""
    async_add_entities([FuffiesProblem(entry.runtime_data)])


class FuffiesProblem(FuffiesEntity, BinarySensorEntity):
    """On when the ledger has errors or is not loaded."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "problem"

    def __init__(self, coordinator: FuffiesCoordinator) -> None:
        super().__init__(coordinator, "problem")

    @property
    def available(self) -> bool:
        """Known as long as the server answers, even if it has nothing else to say."""
        return self.coordinator.healthy is not None

    @property
    def is_on(self) -> bool | None:
        healthy = self.coordinator.healthy
        return None if healthy is None else not healthy
