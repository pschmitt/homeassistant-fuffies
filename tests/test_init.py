"""The integration inside Home Assistant, against a small Fuffies."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.fuffies.const import DOMAIN, EVENT_BOOKING
from custom_components.fuffies.diagnostics import async_get_config_entry_diagnostics

from .conftest import settle
from .fake import CHECKING, READ_ONLY, SAVINGS, TODAY, TOKEN, FakeFuffies, account, booking


async def poll(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await settle(hass)


def value(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} not in {sorted(hass.states.async_entity_ids())}"
    return state.state


async def test_sensors(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    assert loaded.state is ConfigEntryState.LOADED
    for name, expected in {
        "left_this_month": "1449.75",
        "spent_this_month": "1500.25",
        "income_this_month": "2950.0",
        "invested_this_month": "150.0",
        "expected_spending_this_month": "1700.0",
        "upcoming_fixed_costs": "19.9",
        "net_worth": "7564.56",
        "cash": "7234.56",
        "investments": "330.0",
        "fixed_costs_per_month": "909.9",
        "uncategorized_transactions": "2",
        "next_fixed_cost": (TODAY + timedelta(2)).isoformat(),
        "limit_groceries": "210.5",
        "goal_new_bicycle": "600.0",
    }.items():
        assert value(hass, f"sensor.fuffies_{name}") == expected
    assert value(hass, "binary_sensor.fuffies_ledger_problem") == STATE_OFF

    cost = hass.states.get("sensor.fuffies_next_fixed_cost").attributes
    assert (cost["payee"], cost["amount"]) == ("QX-4471", 19.9)
    limit = hass.states.get("sensor.fuffies_limit_groceries").attributes
    assert (limit["limit"], limit["left"]) == (300.0, 89.5)
    assert hass.states.get("sensor.fuffies_goal_new_bicycle").attributes["target"] == 900.0

    balance = hass.states.get("sensor.fernbank_checking_balance")
    assert balance.state == "1234.56"
    assert balance.attributes["device_class"] == "monetary"
    assert balance.attributes["state_class"] == "total"
    assert balance.attributes["unit_of_measurement"] == "EUR"
    assert (balance.attributes["shared"], balance.attributes["pending"]) == (False, -9.99)
    assert value(hass, "sensor.fernbank_checking_last_transaction") == TODAY.isoformat()
    assert value(hass, "sensor.broker_shares_fund_units") == "3.0"
    assert value(hass, "sensor.broker_shares_fund_price") == "110.0"


async def test_loan(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    loan = hass.states.get("sensor.fuffies_loan_harbour_flat")
    assert loan.state == "75694.12"
    assert loan.attributes["paid_back_percent"] == 21.1
    assert loan.attributes["next_instalment"] == 516.12

    fake.loans = None  # an older server
    await poll(hass, loaded)
    assert value(hass, "sensor.fuffies_loan_harbour_flat") == STATE_UNAVAILABLE
    assert value(hass, "sensor.fuffies_cash") == "7234.56"


async def test_logo(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    fake.accounts[0]["icon"] = "https://logos.example.com/fernbank.png"
    fake.accounts[1]["icon"] = "/api/v1/pictures/abc"  # needs a sign-in
    await poll(hass, loaded)
    checking = hass.states.get("sensor.fernbank_checking_balance")
    assert checking.attributes["entity_picture"] == "https://logos.example.com/fernbank.png"
    assert "entity_picture" not in hass.states.get("sensor.fernbank_savings_balance").attributes


async def test_nothing_deprecated(
    hass: HomeAssistant, loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    assert "deprecated" not in "".join(r.getMessage() for r in caplog.get_records("setup"))


async def test_devices(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), loaded.entry_id)
    assert {d.name for d in devices} == {
        "Fuffies",
        "Fernbank Checking",
        "Fernbank Savings",
        "Broker Shares",
    }
    assert all(d.entry_type is dr.DeviceEntryType.SERVICE for d in devices)
    main = next(d for d in devices if d.name == "Fuffies")
    assert main.sw_version == "0.1.0"
    assert all(d.via_device_id == main.id for d in devices if d is not main)
    entities = er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id)
    assert f"{loaded.entry_id}:{CHECKING}:balance" in {e.unique_id for e in entities}


async def test_accounts_come_and_go(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    fake.accounts.append(account("Assets:Newbank:Card", "Newbank", "Card", -20.0))
    fake.accounts[1]["closed"] = True
    del fake.accounts[2]
    await poll(hass, loaded)
    assert value(hass, "sensor.newbank_card_balance") == "-20.0"
    assert value(hass, "event.newbank_card_transaction") == STATE_UNKNOWN
    assert value(hass, "sensor.fernbank_savings_balance") == STATE_UNAVAILABLE
    assert value(hass, "sensor.broker_shares_fund_units") == STATE_UNAVAILABLE
    fake.accounts[1]["closed"] = False
    await poll(hass, loaded)
    assert value(hass, "sensor.fernbank_savings_balance") == "6000.0"


async def test_limits_and_goals_come_and_go(
    hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies
) -> None:
    fake.budgets[0]["limit"], fake.budgets[1]["limit"] = None, 900.0
    fake.goals = []
    await poll(hass, loaded)
    assert value(hass, "sensor.fuffies_limit_groceries") == STATE_UNAVAILABLE
    assert value(hass, "sensor.fuffies_limit_housing") == "890.0"
    assert value(hass, "sensor.fuffies_goal_new_bicycle") == STATE_UNAVAILABLE


async def test_new_bookings(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    bus = async_capture_events(hass, EVENT_BOOKING)
    states = async_capture_events(hass, "state_changed")
    assert value(hass, "event.fernbank_checking_transaction") == STATE_UNKNOWN

    fake.bookings[:0] = [
        booking("b5", -3.0),
        booking("b4", 250.0, kind="transfer", accounts=[CHECKING, SAVINGS], category=None, categoryName=None),
        booking("b3", -1.0),
    ]
    await poll(hass, loaded)

    assert [e.data["booking_id"] for e in bus] == ["b3", "b4", "b5"]
    assert bus[0].data["accounts"] == ["Fernbank Checking"]
    assert bus[1].data["amount"] == 250.0
    seen = [e.data["new_state"] for e in states if e.data["entity_id"] == "event.fernbank_checking_transaction"]
    assert [s.attributes["booking_id"] for s in seen] == ["b3", "b4", "b5"]
    assert [s.attributes["amount"] for s in seen] == [-1.0, -250.0, -3.0]
    assert len({s.state for s in seen}) == 3
    last = seen[-1].attributes
    assert (last["event_type"], last["payee"], last["note"]) == ("booking", "Corner Market", "Card payment")
    assert (last["category"], last["date"], last["pending"]) == ("Groceries", TODAY.isoformat(), False)
    assert hass.states.get("event.fernbank_savings_transaction").attributes["amount"] == 250.0

    await poll(hass, loaded)
    assert len(bus) == 3


async def test_restart_tells_nothing_twice(
    hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies
) -> None:
    bus = async_capture_events(hass, EVENT_BOOKING)
    fake.bookings.insert(0, booking("b3"))
    await poll(hass, loaded)
    assert len(bus) == 1
    assert await hass.config_entries.async_unload(loaded.entry_id)
    fake.bookings.insert(0, booking("b4"))
    assert await hass.config_entries.async_setup(loaded.entry_id)
    await settle(hass)
    # b4 came while Home Assistant was away. Its event entity is made after it was found.
    assert [e.data["booking_id"] for e in bus] == ["b3", "b4"]
    assert hass.states.get("event.fernbank_checking_transaction").attributes["booking_id"] == "b4"


async def test_nothing_new_is_not_sent_again(
    hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies
) -> None:
    fake.requests.clear()
    await poll(hass, loaded)
    asked = {path: status for _, path, status in fake.requests}
    assert asked["/api/v1/accounts"] == asked["/api/v1/bookings"] == asked["/api/v1/plan"] == 304


async def test_ledger_problem(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    fake.healthy = False
    await poll(hass, loaded)
    assert value(hass, "binary_sensor.fuffies_ledger_problem") == STATE_ON
    assert value(hass, "sensor.fernbank_checking_balance") == "1234.56"
    fake.healthy = None  # no ledger at all: the API fails, the problem is still known
    await poll(hass, loaded)
    assert value(hass, "binary_sensor.fuffies_ledger_problem") == STATE_ON
    assert value(hass, "sensor.fernbank_checking_balance") == STATE_UNAVAILABLE
    fake.healthy = True
    await poll(hass, loaded)
    assert value(hass, "binary_sensor.fuffies_ledger_problem") == STATE_OFF
    assert value(hass, "sensor.fernbank_checking_balance") == "1234.56"


async def test_refused_token_asks_for_another(
    hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies
) -> None:
    fake.tokens = {}
    await poll(hass, loaded)
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_starts_while_fuffies_is_away(
    hass: HomeAssistant, entry: MockConfigEntry, fake: FakeFuffies
) -> None:
    fake.healthy = None
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert value(hass, "sensor.fuffies_left_this_month") == STATE_UNAVAILABLE
    assert value(hass, "binary_sensor.fuffies_ledger_problem") == STATE_ON
    fake.healthy = True
    await poll(hass, entry)
    assert value(hass, "sensor.fernbank_checking_balance") == "1234.56"


async def act(hass: HomeAssistant, action: str, /, **data: object) -> dict:
    return await hass.services.async_call(DOMAIN, action, data, blocking=True, return_response=True)


async def test_search(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    found = await act(hass, "search", text="corner", account="fernbank checking", category="groceries")
    assert (found["total"], found["sum"]) == (2, -24.68)
    assert [b["booking_id"] for b in found["bookings"]] == ["b2", "b1"]
    assert (await act(hass, "search", account=SAVINGS))["total"] == 0
    for wrong in ({"account": "Nobody"}, {"category": "Nothing"}):
        with pytest.raises(ServiceValidationError):
            await act(hass, "search", **wrong)


async def test_set_category(hass: HomeAssistant, loaded: MockConfigEntry, fake: FakeFuffies) -> None:
    done = await act(hass, "set_category", booking_id="b1", category="Flowers and gifts", always=True)
    assert fake.patched == [("b1", {"category": "FlowersAndGifts", "always": True})]
    assert done["booking"]["category_id"] == "FlowersAndGifts"
    await act(hass, "set_category", booking_id="b1")
    assert fake.patched[-1] == ("b1", {"category": None, "always": False})
    # Salary is a category, but not one for spending
    for wrong in (
        {"booking_id": "b1", "category": "Salary"},
        {"booking_id": "nope", "category": "Groceries"},
    ):
        with pytest.raises(ServiceValidationError):
            await act(hass, "set_category", **wrong)


async def test_transfer_code(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    order = {
        "name": "Robin Example",
        "iban": "DE89370400440532013000",
        "amount": 12.34,
        "text": "Invoice 1001",
    }
    assert await act(hass, "transfer_code", **order) == {**order, "code": ["10", "01"]}
    with pytest.raises(ServiceValidationError, match="not an IBAN"):
        await act(hass, "transfer_code", **{**order, "iban": "XX"})


async def test_read_only_token(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(entry, data={**entry.data, "token": READ_ONLY})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    assert value(hass, "sensor.fernbank_checking_balance") == "1234.56"
    with pytest.raises(HomeAssistantError, match="read-only"):
        await act(hass, "set_category", booking_id="b1", category="Groceries")


async def test_diagnostics_hide_everything_private(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    text = json.dumps(await async_get_config_entry_diagnostics(hass, loaded))
    for private in (TOKEN, "127.0.0.1", "Fernbank", "1234.56", "6000", "Harbour", "bicycle", "Groceries"):
        assert private not in text
    assert '"length": 4' in text


async def test_remove_forgets(hass: HomeAssistant, loaded: MockConfigEntry, hass_storage: dict) -> None:
    assert f"{DOMAIN}.{loaded.entry_id}" in hass_storage
    assert await hass.config_entries.async_remove(loaded.entry_id)
    await settle(hass)
    assert f"{DOMAIN}.{loaded.entry_id}" not in hass_storage
