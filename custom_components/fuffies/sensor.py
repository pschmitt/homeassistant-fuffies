"""Sensors for the month, the plan, the wealth and every bank account."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .const import CURRENCY
from .coordinator import FuffiesConfigEntry, FuffiesCoordinator, FuffiesData
from .entity import FuffiesAccountEntity, FuffiesEntity
from .news import web_logo

PARALLEL_UPDATES = 0


def day(text: str | None) -> date | None:
    """An ISO day as a date."""
    return date.fromisoformat(text) if text else None


def next_cost(data: FuffiesData) -> dict[str, Any] | None:
    """The fixed cost that is due next."""
    today = data.summary["today"]
    due = [i for i in data.fixed["items"] if i["kind"] != "income" and i["next"] >= today]
    return min(due, key=lambda i: i["next"], default=None)


def next_cost_details(data: FuffiesData) -> dict[str, Any]:
    """Who gets the next fixed cost, and how much."""
    item = next_cost(data)
    if item is None:
        return {}
    return {
        "payee": item["payee"],
        "amount": item["amount"],
        "every": item["every"],
        "category": item["categoryName"],
    }


def total_wealth(data: FuffiesData) -> float | None:
    """Everything that is the user's alone."""
    if not data.wealth:
        return None
    return round(data.wealth["cash"] + data.wealth["invested"], 2)


@dataclass(frozen=True, kw_only=True)
class FuffiesSensorDescription(SensorEntityDescription):
    """A sensor of the whole."""

    value: Callable[[FuffiesData], StateType | date]
    details: Callable[[FuffiesData], dict[str, Any]] | None = None
    monthly: bool = False


def money(
    key: str,
    value: Callable[[FuffiesData], StateType],
    details: Callable[[FuffiesData], dict[str, Any]] | None = None,
    monthly: bool = False,
) -> FuffiesSensorDescription:
    """An amount in euros. `monthly` ones start at zero on the first of the month."""
    return FuffiesSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=2,
        value=value,
        details=details,
        monthly=monthly,
    )


SENSORS: tuple[FuffiesSensorDescription, ...] = (
    money(
        "left",
        lambda d: d.summary["left"],
        lambda d: {"allowance": d.summary["allowance"], "allowance_source": d.summary["allowanceSource"]},
    ),
    money(
        "spent",
        lambda d: d.summary["spent"],
        lambda d: {"usual_by_now": d.summary["usualByNow"]},
        monthly=True,
    ),
    money("income", lambda d: d.summary["income"], monthly=True),
    money("invested", lambda d: d.summary["invested"], monthly=True),
    money("expected", lambda d: d.summary["expected"]),
    money("to_come", lambda d: d.summary["toCome"], lambda d: {"count": d.summary["toComeCount"]}),
    money("wealth", total_wealth, lambda d: {"shared_accounts": d.wealth.get("shared")}),
    money("cash", lambda d: d.wealth.get("cash")),
    money("investments", lambda d: d.wealth.get("invested")),
    money("fixed_costs", lambda d: d.fixed["perMonth"], lambda d: {"income": d.fixed["incomePerMonth"]}),
    FuffiesSensorDescription(
        key="uncategorised",
        translation_key="uncategorised",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.summary["uncategorised"],
    ),
    FuffiesSensorDescription(
        key="next_fixed_cost",
        translation_key="next_fixed_cost",
        device_class=SensorDeviceClass.DATE,
        value=lambda d: day((next_cost(d) or {}).get("next")),
        details=next_cost_details,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: FuffiesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the sensors, and later those of new accounts, limits, goals and holdings."""
    coordinator = entry.runtime_data
    async_add_entities(FuffiesSensor(coordinator, d) for d in SENSORS)
    known: set[tuple[str, ...]] = set()

    @callback
    def add_missing() -> None:
        data = coordinator.data
        if data is None:
            return
        new: list[SensorEntity] = []

        def add(key: tuple[str, ...], *make: Callable[[], SensorEntity]) -> None:
            if key not in known:
                known.add(key)
                new.extend(m() for m in make)

        for account_id, account in data.accounts.items():
            if account["closed"]:
                continue
            add(
                ("account", account_id),
                lambda a=account_id: FuffiesBalance(coordinator, a),
                lambda a=account_id: FuffiesLastBooking(coordinator, a),
            )
            for held in account["holdings"]:
                currency = held["currency"]
                add(
                    ("holding", account_id, currency),
                    lambda a=account_id, c=currency: FuffiesUnits(coordinator, a, c),
                    lambda a=account_id, c=currency: FuffiesPrice(coordinator, a, c),
                )
        for category in data.limits:
            add(("limit", category), lambda c=category: FuffiesLimit(coordinator, c))
        for goal in data.goals:
            add(("goal", str(goal)), lambda g=goal: FuffiesGoal(coordinator, g))
        for loan in data.loans:
            add(("loan", str(loan)), lambda i=loan: FuffiesLoan(coordinator, i))
        if new:
            async_add_entities(new)

    add_missing()
    entry.async_on_unload(coordinator.async_add_listener(add_missing))


def month_start(data: FuffiesData) -> datetime:
    """When the running month began."""
    return dt_util.start_of_local_day(date.fromisoformat(f"{data.summary['month']}-01"))


class FuffiesSensor(FuffiesEntity, SensorEntity):
    """A number or date about everything."""

    entity_description: FuffiesSensorDescription

    def __init__(self, coordinator: FuffiesCoordinator, description: FuffiesSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | date:
        data = self.coordinator.data
        return self.entity_description.value(data) if data else None

    @property
    def last_reset(self) -> datetime | None:
        data = self.coordinator.data
        return month_start(data) if data and self.entity_description.monthly else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data, details = self.coordinator.data, self.entity_description.details
        return details(data) if data and details else None


class MoneySensor(SensorEntity):
    """An amount in euros."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = CURRENCY
    _attr_suggested_display_precision = 2


class FuffiesLimit(FuffiesEntity, MoneySensor):
    """What was spent this month in a category that has a limit."""

    _attr_translation_key = "limit"

    def __init__(self, coordinator: FuffiesCoordinator, category: str) -> None:
        super().__init__(coordinator, f"limit:{category}")
        self._category = category
        self._attr_translation_placeholders = {"name": coordinator.data.limits[category]["name"]}

    @property
    def _limit(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.limits.get(self._category) if data else None

    @property
    def available(self) -> bool:
        return super().available and self._limit is not None

    @property
    def native_value(self) -> float | None:
        return self._limit["spent"] if self._limit else None

    @property
    def last_reset(self) -> datetime | None:
        data = self.coordinator.data
        return month_start(data) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (row := self._limit) is None:
            return None
        return {
            "limit": row["limit"],
            "left": round(row["limit"] - row["spent"], 2),
            "usual": row["usual"],
        }


class FuffiesGoal(FuffiesEntity, MoneySensor):
    """What is saved for a goal."""

    _attr_translation_key = "goal"

    def __init__(self, coordinator: FuffiesCoordinator, goal: int) -> None:
        super().__init__(coordinator, f"goal:{goal}")
        self._id = goal
        self._attr_translation_placeholders = {"name": coordinator.data.goals[goal]["name"]}

    @property
    def _goal(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.goals.get(self._id) if data else None

    @property
    def available(self) -> bool:
        return super().available and self._goal is not None

    @property
    def native_value(self) -> float | None:
        return self._goal["saved"] if self._goal else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (goal := self._goal) is None:
            return None
        return {"target": goal["target"], "due": goal["due"], "per_month": goal["perMonth"]}


class FuffiesLoan(FuffiesEntity, MoneySensor):
    """What is left to pay back of a loan."""

    _attr_translation_key = "loan"

    def __init__(self, coordinator: FuffiesCoordinator, loan: int) -> None:
        super().__init__(coordinator, f"loan:{loan}")
        self._id = loan
        self._attr_translation_placeholders = {"name": coordinator.data.loans[loan]["terms"]["name"]}

    @property
    def _loan(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.loans.get(self._id) if data else None

    @property
    def available(self) -> bool:
        return super().available and self._loan is not None

    @property
    def native_value(self) -> float | None:
        return self._loan["debt"] if self._loan else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (loan := self._loan) is None:
            return None
        due = loan["next"] or {}
        return {
            "paid_back": loan["paid"],
            "paid_back_percent": round(loan["share"] * 100, 1),
            "next_instalment": due.get("payment"),
            "next_instalment_date": due.get("date"),
            "interest_to_come": loan["interestLeft"],
            "end": loan["end"],
            "rate_fixed_until": loan["fixedUntil"],
        }


class FuffiesBalance(FuffiesAccountEntity, MoneySensor):
    """What is in an account, in euros."""

    _attr_translation_key = "balance"

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str) -> None:
        super().__init__(coordinator, account_id, "balance")

    @property
    def native_value(self) -> float | None:
        return self.account["balance"] if self.account else None

    @property
    def entity_picture(self) -> str | None:
        """The logo of the bank."""
        return web_logo(self.account) if self.account else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (account := self.account) is None:
            return None
        return {
            "account_id": self.account_id,
            "shared": account["shared"],
            "pending": account["pending"],
            "at_cost": account["atCost"],
        }


class FuffiesLastBooking(FuffiesAccountEntity, SensorEntity):
    """The day of the last booking."""

    _attr_translation_key = "last_booking"
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str) -> None:
        super().__init__(coordinator, account_id, "last_booking")

    @property
    def native_value(self) -> date | None:
        return day(self.account["last"]) if self.account else None


class FuffiesHolding(FuffiesAccountEntity, SensorEntity):
    """Something about one coin or share in an account."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str, currency: str, key: str) -> None:
        super().__init__(coordinator, account_id, f"{key}:{currency}")
        self._currency = currency
        self._attr_translation_key = key
        held = self.holding or {}  # an older server gives no names
        self._attr_translation_placeholders = {"currency": held.get("name") or currency}

    @property
    def holding(self) -> dict[str, Any] | None:
        """The holding, None when everything was sold."""
        rows = self.account["holdings"] if self.account else ()
        return next((h for h in rows if h["currency"] == self._currency), None)

    @property
    def available(self) -> bool:
        return super().available and self.holding is not None


class FuffiesUnits(FuffiesHolding):
    """How many coins or shares."""

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str, currency: str) -> None:
        super().__init__(coordinator, account_id, currency, "units")
        self._attr_native_unit_of_measurement = currency

    @property
    def native_value(self) -> float | None:
        return self.holding["units"] if self.holding else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (held := self.holding) is None:
            return None
        return {"value": held["value"], "cost": held["cost"]}


class FuffiesPrice(FuffiesHolding):
    """What one coin or share costs."""

    _attr_native_unit_of_measurement = CURRENCY

    def __init__(self, coordinator: FuffiesCoordinator, account_id: str, currency: str) -> None:
        super().__init__(coordinator, account_id, currency, "price")

    @property
    def native_value(self) -> float | None:
        return self.holding["price"] if self.holding else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return {"price_day": self.holding["priceDay"]} if self.holding else None
