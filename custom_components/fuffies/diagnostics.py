"""Diagnostics that show the form of the answers, not what is in them."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant

from .coordinator import FuffiesConfigEntry


def shape(value: Any) -> Any:
    """Keep names of fields, lengths and yes/no. Replace every amount, name and date by its type."""
    if isinstance(value, dict):
        return {key: shape(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return {"length": len(value), "first": shape(value[0]) if value else None}
    if value is None or isinstance(value, bool):
        return value
    return f"<{type(value).__name__}>"


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FuffiesConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without the token, amounts, names or the address."""
    coordinator = entry.runtime_data
    data = coordinator.data
    # Account ids and categories are names of banks and habits, so only the values are kept.
    known = None
    if data is not None:
        known = {
            name: [shape(v) for v in part.values()]
            if name in ("accounts", "limits", "goals", "loans")
            else shape(part)
            for name, part in asdict(data).items()
            if name != "version"
        }
    return {
        "entry": {
            "url": REDACTED,
            "token": REDACTED,
            "verify_ssl": entry.data[CONF_VERIFY_SSL],
            "options": dict(entry.options),
        },
        "version": data.version if data else None,
        "ledger_ok": coordinator.healthy,
        "last_update_success": coordinator.last_update_success,
        "last_error": type(coordinator.last_exception).__name__ if coordinator.last_exception else None,
        "data": known,
    }
