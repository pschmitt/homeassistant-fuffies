"""Finds out which bookings are new. Pure logic, no Home Assistant and no network."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

# How far the bank's own date may be from the one of the provisional booking.
REPLACED_WITHIN_DAYS = 5


def display_name(account: dict[str, Any]) -> str:
    """Fernbank + Checking -> Fernbank Checking."""
    bank, name = account["bank"], account["name"]
    return bank if bank == name else f"{bank} {name}"


def web_logo(item: dict[str, Any]) -> str | None:
    """The address of the logo of a shop or bank, if everybody can load it."""
    icon = item.get("icon") or ""
    return icon if icon.startswith("https://") else None


def booking_data(booking: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    """A booking as automations and scripts see it."""
    return {
        "booking_id": booking["id"],
        "date": booking["date"],
        "payee": booking["payee"],
        # A picture kept by Fuffies itself needs a sign-in, so only logos of the web are of use.
        "logo": web_logo(booking),
        "note": booking["note"],
        "kind": booking["kind"],
        "amount": booking["amount"],
        "category": booking["categoryName"],
        "category_id": booking["category"],
        "pending": booking["pending"],
        "shared": booking["shared"],
        "accounts": [names.get(a, a) for a in booking["accounts"]],
    }


def amount_for(booking: dict[str, Any], account: str) -> float:
    """The amount as this account sees it.

    Older servers give one amount per booking only. Between two accounts they list the
    paying one first, so the sign is known for both.
    """
    if (exact := booking.get("amounts", {}).get(account)) is not None:
        return exact
    accounts, amount = booking["accounts"], booking["amount"]
    if booking["kind"] in ("transfer", "shared") and len(accounts) == 2 and account in accounts:
        return -abs(amount) if accounts[0] == account else abs(amount)
    return amount


class News:
    """Remembers the bookings it has seen.

    Only the newest bookings are looked at. `since` is the day where that window began: what
    turns up before it is old, not new.
    """

    def __init__(self, saved: dict[str, Any] | None = None) -> None:
        saved = saved or {}
        self.started: bool = bool(saved)
        self.seen: dict[str, dict[str, Any]] = dict(saved.get("seen", {}))
        self.accounts: set[str] = set(saved.get("accounts", ()))
        self.since: str = saved.get("since", "")

    def as_dict(self) -> dict[str, Any]:
        """What has to survive a restart."""
        return {"seen": self.seen, "accounts": sorted(self.accounts), "since": self.since}

    def _was_provisional(self, booking: dict[str, Any], listed: set[str]) -> bool:
        """Whether this is the bank's final version of a booking that was already told."""
        if booking.get("was"):
            return any(old_id in self.seen for old_id in booking["was"])
        day = date.fromisoformat(booking["date"])
        for old_id, old in self.seen.items():
            if (
                old.get("pending")
                and old_id not in listed
                and old["amount"] == booking["amount"]
                and set(old["accounts"]) & set(booking["accounts"])
                and abs((date.fromisoformat(old["date"]) - day).days) <= REPLACED_WITHIN_DAYS
            ):
                del self.seen[old_id]
                return True
        return False

    @staticmethod
    def _note(booking: dict[str, Any]) -> dict[str, Any]:
        if not booking["pending"]:
            return {"date": booking["date"]}
        return {k: booking[k] for k in ("date", "pending", "amount", "accounts")}

    def look(
        self, bookings: list[dict[str, Any]], accounts: Iterable[str], *, complete: bool
    ) -> tuple[list[dict[str, Any]], bool]:
        """Takes the newest bookings, newest first.

        Returns the new ones, oldest first, and whether there is something to save.
        `complete` says that the list holds every booking there is.
        """
        before = (dict(self.seen), set(self.accounts), self.since, self.started)
        listed = {b["id"] for b in bookings}
        new = []
        for booking in reversed(bookings):
            if booking["id"] not in self.seen:
                # The history of an account that was just connected is no news.
                known = not self.accounts.isdisjoint(booking["accounts"])
                if (
                    self.started
                    and known
                    and booking["date"] > self.since
                    and not self._was_provisional(booking, listed)
                ):
                    new.append(booking)
            self.seen[booking["id"]] = self._note(booking)
        self.accounts |= set(accounts)
        if bookings and not complete:
            self.since = max(self.since, bookings[-1]["date"])
            self.seen = {i: b for i, b in self.seen.items() if b["date"] >= self.since}
        self.started = True
        return new, before != (self.seen, self.accounts, self.since, True)
