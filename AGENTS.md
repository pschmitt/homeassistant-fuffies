# Agent instructions

## Project

This Home Assistant integration reads the HTTP API of
[Fuffies](https://github.com/pschmitt/fuffies), a personal finance app on top of
a Beancount ledger. It is meant to replace integrations for single banks.

## Layout

- `api.py`: HTTP client with ETags. Knows nothing about Home Assistant.
- `news.py`: decides which bookings are new. Pure logic.
- `coordinator.py`: polls, keeps the seen bookings in a `Store`, fires events.
- `tests/fake.py`: a small Fuffies with invented data.

## Rules

- This repository is public. Use invented data only: no real names, banks,
  IBANs, amounts or hostnames, also not in tests and commit messages.
- No lists of bookings in state attributes: they would fill the recorder.
- A booking must never be announced twice. Change `news.py` only with a test.
- Diagnostics must not contain the token, amounts, names or the address.
- Keep `translations/en.json`, `de.json` and `fr.json` in step.

## Validation

- `nix develop --command python -m pytest`
- `nix develop --command ruff check .` and `ruff format --check .`
- CI runs Hassfest, Ruff and the tests.
