"""A small Fuffies with invented data, for the tests."""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from typing import Any

from aiohttp import web

TOKEN = "fuffies_test"
READ_ONLY = "fuffies_test_read"
CHECKING = "Assets:Fernbank:Checking"
SAVINGS = "Assets:Fernbank:Savings"
SHARES = "Assets:Broker:Shares"
CLOSED = "Assets:Oldbank:Checking"
TODAY = date.today()


def account(account_id: str, bank: str, name: str, balance: float, **more: Any) -> dict[str, Any]:
    return {
        "id": account_id, "bank": bank, "name": name, "shared": False, "atCost": False, "invested": False,
        "holdings": [], "balance": balance, "closed": False, "pending": 0.0,
        "first": "2024-01-01", "last": TODAY.isoformat(), **more,
    }  # fmt: skip


def booking(booking_id: str, amount: float = -12.34, days_ago: int = 0, **more: Any) -> dict[str, Any]:
    return {
        "id": booking_id, "date": (TODAY - timedelta(days_ago)).isoformat(), "payee": "Corner Market",
        "note": "Card payment", "kind": "expense", "amount": amount, "shared": False, "accounts": [CHECKING],
        "category": "Groceries", "categoryName": "Groceries", "changed": None, "pending": False, "units": {},
        **more,
    }  # fmt: skip


class FakeFuffies:
    """Answers like Fuffies, with state that a test can change."""

    def __init__(self) -> None:
        self.healthy: bool | None = True
        self.tokens = {TOKEN: "write", READ_ONLY: "read"}
        self.accounts = [
            account(CHECKING, "Fernbank", "Checking", 1234.56, pending=-9.99),
            account(SAVINGS, "Fernbank", "Savings", 6000.0),
            account(
                SHARES, "Broker", "Shares", 330.0, invested=True,
                holdings=[{
                    "currency": "FUND", "units": 3.0, "cost": 300.0, "price": 110.0,
                    "priceDay": TODAY.isoformat(), "value": 330.0,
                }],
            ),
            account(CLOSED, "Oldbank", "Checking", 0.0, closed=True),
        ]  # fmt: skip
        self.bookings = [booking("b2", days_ago=1), booking("b1", days_ago=2)]
        self.summary = {
            "month": TODAY.strftime("%Y-%m"), "today": TODAY.isoformat(), "current": True, "day": TODAY.day,
            "days": 31, "allowance": 2950.0, "allowanceSource": "usual", "note": 50, "spent": 1500.25,
            "left": 1449.75, "income": 2950.0, "invested": 150.0, "usualByNow": 1400.0, "toCome": 19.9,
            "toComeCount": 1, "expected": 1700.0, "categories": [], "incomes": [], "shared": None,
            "uncategorised": 2,
        }  # fmt: skip
        self.budgets = [
            {"id": "Groceries", "name": "Groceries", "spent": 210.5, "usual": 260.0, "limit": 300.0},
            {"id": "Housing", "name": "Housing", "spent": 890.0, "usual": 890.0, "limit": None},
        ]
        self.goals = [
            {"id": 1, "name": "New bicycle", "target": 900.0, "account": SAVINGS, "due": None,
             "saved": 600.0, "perMonth": None},
        ]  # fmt: skip
        # None: a server from before loans.
        self.loans: list[dict[str, Any]] | None = [
            {"id": 1, "terms": {"name": "Harbour flat"}, "debt": 75694.12, "paid": 20305.88, "share": 0.2115,
             "next": {"date": TODAY.isoformat(), "payment": 516.12}, "end": "2041-11-05",
             "interestLeft": 18658.0, "fixedUntil": "2031-12-05"},
        ]  # fmt: skip
        self.fixed = [
            self.fixed_item("Harbour Homes", 890.0, 5),
            self.fixed_item("QX-4471", 19.9, 2),
            self.fixed_item("Example Works", 2950.0, 1, kind="income"),
            self.fixed_item("Late Club", 5.0, -3),
        ]
        self.requests: list[tuple[str, str, int]] = []
        self.patched: list[tuple[str, Any]] = []

    @staticmethod
    def fixed_item(payee: str, amount: float, in_days: int, kind: str = "expense") -> dict[str, Any]:
        return {
            "key": payee.lower(), "payee": payee, "kind": kind, "every": "month", "count": 12,
            "last": "2024-01-01", "next": (TODAY + timedelta(in_days)).isoformat(), "since": "2024-01-01",
            "amount": amount, "perYear": amount * 12, "before": None, "categoryName": "Housing",
        }  # fmt: skip

    def app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard])
        read = {
            "accounts": lambda r: self.accounts,
            "summary": lambda r: self.summary,
            "plan": lambda r: {
                "fixed": {"items": self.fixed, "perMonth": 909.9, "incomePerMonth": 2950.0},
                "budgets": self.budgets,
                "goals": self.goals,
            },
            "wealth": lambda r: [
                {"month": "2024-01", "cash": 1.0, "invested": 1.0, "shared": 0.0},
                {"month": self.summary["month"], "cash": 7234.56, "invested": 330.0, "shared": 40.0},
            ],
            "categories": lambda r: {
                "expense": [
                    {"id": "Groceries", "name": "Groceries"},
                    {"id": "FlowersAndGifts", "name": "Flowers and gifts"},
                    {"id": "Uncategorized", "name": "Uncategorized"},
                ],
                "income": [{"id": "Salary", "name": "Salary"}],
            },
            "bookings": self._bookings,
        }
        for name, answer in read.items():
            app.router.add_get(f"/api/v1/{name}", self._cached(answer))
        app.router.add_get("/api/v1/me", self._me)
        app.router.add_get("/api/v1/bookings/{id}", self._booking)
        app.router.add_patch("/api/v1/bookings/{id}", self._patch)
        app.router.add_post("/api/v1/transfers", self._transfer)
        app.router.add_get("/api/v1/loans", self._loans)
        app.router.add_get("/healthz", self._health)
        return app

    @web.middleware
    async def _guard(self, request: web.Request, handler: Any) -> web.StreamResponse:
        right = self.tokens.get(request.headers.get("Authorization", "").removeprefix("Bearer "))
        if request.path.startswith("/api/") and right is None:
            answer = web.json_response({"error": "sign in first"}, status=401)
        elif request.method != "GET" and right == "read":
            answer = web.json_response({"error": "this token may only read"}, status=403)
        elif self.healthy is None and request.path.startswith("/api/") and not request.path.endswith("/me"):
            answer = web.Response(status=500, text="Internal Server Error")
        else:
            answer = await handler(request)
        self.requests.append((request.method, request.path, answer.status))
        return answer

    @staticmethod
    async def _json(data: Any, status: int = 200) -> web.Response:
        return web.json_response(data, status=status)

    @staticmethod
    def _cached(answer: Any) -> Any:
        async def handler(request: web.Request) -> web.Response:
            body = json.dumps(answer(request))
            tag = f'"{hashlib.sha256(body.encode()).hexdigest()[:20]}"'
            if request.headers.get("If-None-Match") == tag:
                return web.Response(status=304, headers={"ETag": tag})
            return web.Response(text=body, content_type="application/json", headers={"ETag": tag})

        return handler

    def _bookings(self, request: web.Request) -> dict[str, Any]:
        q = request.query
        found = [
            b
            for b in sorted(self.bookings, key=lambda b: b["date"], reverse=True)
            if q.get("q", "").lower() in b["payee"].lower()
            and q.get("account", b["accounts"][0]) in b["accounts"]
            and q.get("category", b["category"]) == b["category"]
        ]
        limit = int(q.get("limit", 60))
        return {
            "bookings": found[:limit],
            "total": len(found),
            "sum": round(sum(b["amount"] for b in found), 2),
            "next": limit if len(found) > limit else None,
        }

    async def _me(self, request: web.Request) -> web.Response:
        return await self._json({"name": "api", "version": "0.1.0", "server": "5e7e7e57"})

    def _find(self, request: web.Request) -> dict[str, Any] | None:
        return next((b for b in self.bookings if b["id"] == request.match_info["id"]), None)

    async def _booking(self, request: web.Request) -> web.Response:
        found = self._find(request)
        return await (self._json(found) if found else self._json({"error": "no such booking"}, 404))

    async def _patch(self, request: web.Request) -> web.Response:
        body, found = await request.json(), self._find(request)
        if found is None:
            return await self._json({"error": "no such booking"}, 404)
        self.patched.append((found["id"], body))
        found.update(category=body["category"], categoryName=body["category"])
        return await self._json(found)

    async def _transfer(self, request: web.Request) -> web.Response:
        body = await request.json()
        if not body["iban"].startswith("DE89"):
            return await self._json({"error": "this is not an IBAN"}, 400)
        return await self._json(
            {k: body[k] for k in ("name", "iban", "amount", "text")} | {"code": ["10", "01"]}
        )

    async def _loans(self, request: web.Request) -> web.Response:
        if self.loans is None:
            return await self._json({"error": "no such address"}, 404)
        return await self._json({"loans": self.loans, "suggestions": []})

    async def _health(self, request: web.Request) -> web.Response:
        return await self._json({"ok": bool(self.healthy)}, 503 if self.healthy is None else 200)
