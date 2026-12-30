"""Client for the HTTP API of Fuffies. It knows nothing about Home Assistant."""

from __future__ import annotations

from ipaddress import ip_address
from typing import Any
from urllib.parse import quote

import aiohttp
from yarl import URL

TIMEOUT = aiohttp.ClientTimeout(total=20)


class FuffiesError(Exception):
    """Fuffies could not be asked, or answered something else than expected."""


class FuffiesAuthError(FuffiesError):
    """The token is refused."""


class FuffiesReadOnlyError(FuffiesError):
    """The token may only read."""


class FuffiesRefusedError(FuffiesError):
    """Fuffies understood the request and said no. The message is made for people."""


class InsecureAddressError(ValueError):
    """The token would travel over the network in the clear."""


def _is_local(host: str) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return "." not in host or host.endswith((".local", ".internal", ".localhost"))
    return address.is_private or address.is_loopback


def clean_address(text: str) -> str:
    """Bring an address into one form. Plain http is for the local network only."""
    text = text.strip()
    if "://" not in text:
        text = f"https://{text}"
    url = URL(text)
    if url.scheme not in ("http", "https") or not url.host or url.user or url.password:
        raise ValueError("not a web address")
    if url.scheme == "http" and not _is_local(url.host):
        raise InsecureAddressError("https is needed")
    return str(url.origin()) + url.path.rstrip("/")


class FuffiesClient:
    """Asks one Fuffies server. Answers that did not change are not sent again."""

    def __init__(self, session: aiohttp.ClientSession, address: str, token: str) -> None:
        self._session = session
        self._address = address
        self._token = token
        self._known: dict[str, tuple[str, Any]] = {}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        etag: str | None = None,
    ) -> tuple[int, str | None, Any]:
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        if etag:
            headers["If-None-Match"] = etag
        url = URL(f"{self._address}{path}", encoded=True)
        if params:
            url = url.with_query(params)
        try:
            # A redirect means a login page or a wrong address, never an answer.
            async with self._session.request(
                method, url, json=body, headers=headers, timeout=TIMEOUT, allow_redirects=False
            ) as response:
                if response.status == 304:
                    return 304, etag, None
                try:
                    data = await response.json()
                except (ValueError, aiohttp.ContentTypeError):
                    data = None
                return response.status, response.headers.get("ETag"), data
        except TimeoutError:
            raise FuffiesError("Fuffies did not answer in time") from None
        except aiohttp.ClientError as error:
            raise FuffiesError(f"Fuffies cannot be reached: {type(error).__name__}") from error

    @staticmethod
    def _check(status: int, data: Any) -> None:
        if 200 <= status < 300 and data is not None:
            return
        message = data.get("error") if isinstance(data, dict) else None
        if status == 401:
            raise FuffiesAuthError(message or "the token is refused")
        if status == 403:
            raise FuffiesReadOnlyError(message or "not allowed")
        if status in (400, 404, 409) and message:
            raise FuffiesRefusedError(message)
        raise FuffiesError(f"unexpected answer from Fuffies (HTTP {status})")

    async def get(self, path: str, missing: Any = None) -> Any:
        """Read something that is asked again and again. `missing` is for servers that do not have it yet."""
        etag, before = self._known.get(path, (None, None))
        status, tag, data = await self._request("GET", f"/api/v1{path}", etag=etag)
        if status == 304:
            return before
        if status == 404 and missing is not None:
            return missing
        self._check(status, data)
        if tag:
            self._known[path] = (tag, data)
        return data

    async def healthy(self) -> bool:
        """Whether Fuffies could read its ledger without errors."""
        status, _, data = await self._request("GET", "/healthz")
        if status not in (200, 503) or not isinstance(data, dict) or "ok" not in data:
            raise FuffiesError(f"this is not Fuffies (HTTP {status})")
        return bool(data["ok"])

    async def me(self) -> dict[str, Any]:
        """Who the token belongs to, and the version of the server."""
        status, _, data = await self._request("GET", "/api/v1/me")
        self._check(status, data)
        if not isinstance(data, dict) or "version" not in data:
            raise FuffiesError("this is not Fuffies")
        return data

    async def search(self, **filters: str) -> dict[str, Any]:
        """Bookings that match, newest first."""
        status, _, data = await self._request("GET", "/api/v1/bookings", params=filters)
        self._check(status, data)
        return data

    async def booking(self, booking_id: str) -> dict[str, Any]:
        """One booking with its details."""
        status, _, data = await self._request("GET", f"/api/v1/bookings/{quote(booking_id, safe='')}")
        self._check(status, data)
        return data

    async def set_category(self, booking_id: str, category: str | None, always: bool) -> dict[str, Any]:
        """Choose the category of a booking, or of everything from its payee."""
        status, _, data = await self._request(
            "PATCH",
            f"/api/v1/bookings/{quote(booking_id, safe='')}",
            body={"category": category, "always": always},
        )
        self._check(status, data)
        return data

    async def transfer_code(self, name: str, iban: str, amount: float, text: str) -> dict[str, Any]:
        """The GiroCode for a bank transfer. No money moves."""
        status, _, data = await self._request(
            "POST",
            "/api/v1/transfers",
            body={"name": name, "iban": iban, "amount": amount, "text": text, "remember": False},
        )
        self._check(status, data)
        return data
