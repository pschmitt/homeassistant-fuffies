"""Actions: search bookings, choose a category, make a GiroCode."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import FuffiesAuthError, FuffiesError, FuffiesReadOnlyError, FuffiesRefusedError
from .const import DOMAIN
from .coordinator import FuffiesConfigEntry, FuffiesCoordinator
from .news import booking_data

ENTRY = {vol.Optional("config_entry_id"): cv.string}
SEARCH_SCHEMA = vol.Schema(
    {
        **ENTRY,
        vol.Optional("text"): cv.string,
        vol.Optional("month"): cv.matches_regex(r"^\d{4}-(0[1-9]|1[0-2])$"),
        vol.Optional("category"): cv.string,
        vol.Optional("account"): cv.string,
        vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=500)),
    }
)
SET_CATEGORY_SCHEMA = vol.Schema(
    {
        **ENTRY,
        vol.Required("booking_id"): cv.string,
        vol.Optional("category"): vol.Any(None, cv.string),
        vol.Optional("always", default=False): cv.boolean,
    }
)
TRANSFER_CODE_SCHEMA = vol.Schema(
    {
        **ENTRY,
        vol.Required("name"): cv.string,
        vol.Required("iban"): cv.string,
        vol.Required("amount"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=999999.99)),
        vol.Optional("text", default=""): cv.string,
    }
)


def _invalid(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders
    )


def _coordinator(call: ServiceCall) -> FuffiesCoordinator:
    """The server that is meant. It has to be named only when there are several."""
    entries: list[FuffiesConfigEntry] = [
        e for e in call.hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]
    wanted = call.data.get("config_entry_id")
    if wanted:
        entries = [e for e in entries if e.entry_id == wanted]
    if not entries:
        raise _invalid("not_loaded")
    if len(entries) > 1:
        raise _invalid("several_servers")
    return entries[0].runtime_data


def _problem(error: FuffiesError) -> HomeAssistantError:
    """An error of the client in the words of Home Assistant."""
    if isinstance(error, FuffiesRefusedError):
        return _invalid("refused", message=str(error))
    if isinstance(error, FuffiesReadOnlyError):
        return _invalid("read_only")
    key = "token_refused" if isinstance(error, FuffiesAuthError) else "failed"
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={"message": str(error)},
    )


async def _category(coordinator: FuffiesCoordinator, given: str, kind: str | None = None) -> str:
    """The id of a category that is given by id or by name."""
    known = await coordinator.client.get("/categories")
    rows = [c for k, group in known.items() if kind is None or k == kind for c in group]
    if kind is None:
        # Not in the list, because nobody can choose it.
        rows.append({"id": "SharedAccount", "name": "To the shared account"})
    text = given.strip().casefold()
    for field in ("id", "name"):
        for row in rows:
            if row[field].casefold() == text:
                return row["id"]
    raise _invalid("unknown_category", category=given)


def _account(coordinator: FuffiesCoordinator, given: str) -> str:
    """The id of an account that is given by id or by name."""
    names = coordinator.data.names if coordinator.data else {}
    if given in names:
        return given
    found = [i for i, name in names.items() if name.casefold() == given.strip().casefold()]
    if len(found) != 1:
        raise _invalid("unknown_account", account=given)
    return found[0]


async def _search(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call)
    filters = {"limit": str(call.data["limit"])}
    if text := call.data.get("text"):
        filters["q"] = text
    if month := call.data.get("month"):
        filters["month"] = month
    if account := call.data.get("account"):
        filters["account"] = _account(coordinator, account)
    try:
        if category := call.data.get("category"):
            filters["category"] = await _category(coordinator, category)
        found = await coordinator.client.search(**filters)
    except FuffiesError as error:
        raise _problem(error) from error
    names = coordinator.data.names if coordinator.data else {}
    return {
        "bookings": [booking_data(b, names) for b in found["bookings"]],
        "total": found["total"],
        "sum": found["sum"],
    }


async def _set_category(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call)
    client, booking_id = coordinator.client, call.data["booking_id"]
    category: str | None = call.data.get("category")
    try:
        if category:
            booking = await client.booking(booking_id)
            category = await _category(coordinator, category, booking["kind"])
        changed = await client.set_category(booking_id, category or None, call.data["always"])
    except FuffiesError as error:
        raise _problem(error) from error
    await coordinator.async_request_refresh()
    names = coordinator.data.names if coordinator.data else {}
    return {"booking": booking_data(changed, names)}


async def _transfer_code(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call)
    values: dict[str, Any] = {k: call.data[k] for k in ("name", "iban", "amount", "text")}
    try:
        return await coordinator.client.transfer_code(**values)
    except FuffiesError as error:
        raise _problem(error) from error


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions once, for all servers."""
    for name, handler, schema, response in (
        ("search", _search, SEARCH_SCHEMA, SupportsResponse.ONLY),
        ("set_category", _set_category, SET_CATEGORY_SCHEMA, SupportsResponse.OPTIONAL),
        ("transfer_code", _transfer_code, TRANSFER_CODE_SCHEMA, SupportsResponse.ONLY),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema, supports_response=response)
