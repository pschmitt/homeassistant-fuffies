"""What all entities of Fuffies share."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FuffiesCoordinator
from .news import display_name


class FuffiesEntity(CoordinatorEntity[FuffiesCoordinator]):
    """An entity of the device that stands for everything."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FuffiesCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}:{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)})


class FuffiesAccountEntity(CoordinatorEntity[FuffiesCoordinator]):
    """An entity of one bank account."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str, key: str) -> None:
        super().__init__(coordinator)
        self.account_id = account_id
        account = coordinator.data.accounts[account_id]
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}:{account_id}:{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}:{account_id}")},
            name=display_name(account),
            manufacturer=account["bank"],
            entry_type=DeviceEntryType.SERVICE,
            via_device_id=coordinator.device_id,
        )

    @property
    def account(self) -> dict[str, Any] | None:
        """The account, unless it is gone or closed."""
        data = self.coordinator.data
        account = data.accounts.get(self.account_id) if data else None
        return None if account is None or account["closed"] else account

    @property
    def available(self) -> bool:
        return super().available and self.account is not None
