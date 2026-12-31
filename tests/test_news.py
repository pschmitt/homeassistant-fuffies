"""Which bookings are new, without Home Assistant."""

from __future__ import annotations

import json

from custom_components.fuffies.news import News, amount_for

from .fake import CHECKING, SAVINGS, booking


def ids(result: tuple[list[dict], bool]) -> list[str]:
    return [b["id"] for b in result[0]]


def started(*bookings: dict, accounts: tuple[str, ...] = (CHECKING,), complete: bool = True) -> News:
    news = News()
    assert ids(news.look(list(bookings), accounts, complete=complete)) == []
    return news


def test_first_start_tells_nothing_and_later_ones_come_in_order() -> None:
    old = booking("a", days_ago=3)
    news = started(old)
    new = [booking("d"), booking("c"), booking("b", days_ago=1), old]
    assert ids(news.look(new, [CHECKING], complete=True)) == ["b", "c", "d"]
    assert news.look(new, [CHECKING], complete=True) == ([], False)


def test_first_booking_ever_after_an_empty_start() -> None:
    news = started()
    assert ids(news.look([booking("a")], [CHECKING], complete=True)) == ["a"]


def test_survives_being_saved() -> None:
    news = started(booking("a"))
    again = News(json.loads(json.dumps(news.as_dict())))
    assert ids(again.look([booking("b"), booking("a")], [CHECKING], complete=True)) == ["b"]


def test_history_of_a_new_account_is_no_news() -> None:
    news = started(booking("a"))
    theirs = [booking(f"s{n}", days_ago=n, accounts=[SAVINGS]) for n in range(5)]
    assert ids(news.look([*theirs, booking("a")], [CHECKING, SAVINGS], complete=True)) == []
    later = booking("s9", accounts=[SAVINGS])
    assert ids(news.look([later, *theirs, booking("a")], [CHECKING, SAVINGS], complete=True)) == ["s9"]


def test_old_bookings_that_enter_the_window_are_no_news() -> None:
    window = [booking("c"), booking("b", days_ago=5)]
    news = started(*window, complete=False)
    # c was deleted, so an older one moves up
    assert ids(news.look([window[1], booking("a", days_ago=9)], [CHECKING], complete=False)) == []
    # and one between the known ones is new
    assert ids(news.look([booking("x", days_ago=2), window[1]], [CHECKING], complete=False)) == ["x"]


def test_what_left_the_window_is_forgotten() -> None:
    news = started(booking("b"), booking("a", days_ago=5), complete=False)
    news.look([booking("c"), booking("b")], [CHECKING], complete=False)
    assert set(news.seen) == {"b", "c"}


def test_the_final_version_of_a_provisional_booking_is_no_news() -> None:
    news = started()
    pending = booking("p", days_ago=2, pending=True)
    assert ids(news.look([pending], [CHECKING], complete=True)) == ["p"]
    final = booking("f", days_ago=1)
    assert ids(news.look([final], [CHECKING], complete=True)) == []
    # the same amount again is another purchase
    assert ids(news.look([booking("g"), final], [CHECKING], complete=True)) == ["g"]


def test_a_second_purchase_while_the_first_is_provisional() -> None:
    pending = booking("p", pending=True)
    news = started(pending)
    assert ids(news.look([booking("q"), pending], [CHECKING], complete=True)) == ["q"]


def test_was_is_used_when_fuffies_gives_it() -> None:
    news = started(booking("p", pending=True, amount=-10.0))
    final = booking("f", amount=-10.5, was=["p"])
    assert ids(news.look([final], [CHECKING], complete=True)) == []


def test_amount_for_each_side() -> None:
    move = booking("t", amount=250.0, kind="transfer", accounts=[CHECKING, SAVINGS])
    assert amount_for(move, CHECKING) == -250.0
    assert amount_for(move, SAVINGS) == 250.0
    assert amount_for(booking("e"), CHECKING) == -12.34
    split = {**booking("s"), "accounts": [CHECKING, SAVINGS], "amounts": {CHECKING: -10.0, SAVINGS: -2.34}}
    assert [amount_for(split, a) for a in (CHECKING, SAVINGS)] == [-10.0, -2.34]
