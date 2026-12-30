"""Asks Fuffies at intervals and tells about new bookings."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FuffiesAuthError, FuffiesClient, FuffiesError
from .const import DEFAULT_MINUTES, DOMAIN, EVENT_BOOKING
from .news import News, amount_for, booking_data, display_name

_LOGGER = logging.getLogger(__name__)

# The most Fuffies gives in one answer.
WINDOW = 500

type FuffiesConfigEntry = ConfigEntry[FuffiesCoordinator]
type BookingListener = Callable[[dict[str, Any]], None]


@dataclass(slots=True)
class FuffiesData:
    """One look at Fuffies."""

    version: str
    accounts: dict[str, dict[str, Any]]
    summary: dict[str, Any]
    limits: dict[str, dict[str, Any]]
    goals: dict[int, dict[str, Any]]
    fixed: dict[str, Any]
    wealth: dict[str, Any]
    loans: dict[int, dict[str, Any]]

    @property
    def names(self) -> dict[str, str]:
        """Account id -> name for people."""
        return {i: display_name(a) for i, a in self.accounts.items()}


def news_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Where the bookings that were already told are kept."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}", private=True)


class FuffiesCoordinator(DataUpdateCoordinator[FuffiesData]):
    """Keeps the state of one Fuffies server."""

    config_entry: FuffiesConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FuffiesConfigEntry, client: FuffiesClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_MINUTES)),
            always_update=False,
        )
        self.client = client
        self.healthy: bool | None = None
        # The device that stands for everything. The accounts hang on it.
        self.device_id: str | None = None
        self._store = news_store(hass, entry.entry_id)
        self._news: News | None = None
        self._listeners_for: dict[str, BookingListener] = {}
        # Bookings of accounts whose event entity is not there yet.
        self._waiting: defaultdict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=50))
        self._telling = asyncio.Lock()

    async def _async_update_data(self) -> FuffiesData:
        try:
            await self._ask_health()
            me = await self.client.me()
            # The accounts come first: a booking of an account that is not listed yet
            # belongs to one that was just connected.
            accounts = await self.client.get("/accounts")
            summary, plan, wealth, loans, newest = await asyncio.gather(
                self.client.get("/summary"),
                self.client.get("/plan"),
                self.client.get("/wealth"),
                self.client.get("/loans", missing={"loans": []}),
                self.client.get(f"/bookings?limit={WINDOW}"),
            )
            data = FuffiesData(
                version=me["version"],
                accounts={a["id"]: a for a in accounts},
                summary=summary,
                limits={b["id"]: b for b in plan["budgets"] if b["limit"] is not None},
                goals={g["id"]: g for g in plan["goals"]},
                fixed=plan["fixed"],
                wealth=wealth[-1] if wealth else {},
                loans={i["id"]: i for i in loans["loans"]},
            )
            new = await self._look_for_news(data, newest)
        except FuffiesAuthError as error:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="token_refused") from error
        except FuffiesError as error:
            raise UpdateFailed(str(error)) from error
        except (KeyError, TypeError, ValueError) as error:
            raise UpdateFailed(f"Fuffies answered in an unknown form: {error!r}") from error
        if new:
            # Not started at once, so that the entities have the new data when it runs.
            self.config_entry.async_create_task(
                self.hass, self._tell(new, data.names), f"{DOMAIN} new bookings", eager_start=False
            )
        return data

    async def _ask_health(self) -> None:
        before = self.healthy
        try:
            self.healthy = await self.client.healthy()
        except FuffiesError:
            self.healthy = None
            raise
        finally:
            if self.healthy != before:
                # The rest may fail while this one is known, and the data may be the same.
                self.hass.loop.call_soon(self.async_update_listeners)

    async def _look_for_news(self, data: FuffiesData, newest: dict[str, Any]) -> list[dict[str, Any]]:
        if self._news is None:
            self._news = News(await self._store.async_load())
        new, changed = self._news.look(newest["bookings"], data.accounts, complete=newest["next"] is None)
        if changed:
            # Saved before they are told: rather one missed than one told twice.
            await self._store.async_save(self._news.as_dict())
        return new

    async def _tell(self, bookings: list[dict[str, Any]], names: dict[str, str]) -> None:
        async with self._telling:
            for booking in bookings:
                event = booking_data(booking, names)
                self.hass.bus.async_fire(
                    EVENT_BOOKING, {**event, "config_entry_id": self.config_entry.entry_id}
                )
                for account in booking["accounts"]:
                    mine = {**event, "amount": amount_for(booking, account)}
                    if listener := self._listeners_for.get(account):
                        listener(mine)
                    else:
                        self._waiting[account].append(mine)
                # The state of an event entity is a time in milliseconds. Every booking gets its own.
                await asyncio.sleep(0.002)

    @callback
    def async_listen_for_bookings(self, account: str, listener: BookingListener) -> CALLBACK_TYPE:
        """Call `listener` for each new booking of an account."""
        self._listeners_for[account] = listener
        for event in self._waiting.pop(account, ()):
            listener(event)

        @callback
        def stop() -> None:
            self._listeners_for.pop(account, None)

        return stop
