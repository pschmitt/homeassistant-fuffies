<p align="center">
  <img src="logo.png" width="160" alt="A crow with a 50 euro note in its beak">
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=pschmitt&amp;repository=homeassistant-fuffies&amp;category=integration"><img src="https://my.home-assistant.io/badges/marketplace_repository.svg" alt="Open this integration in Home Assistant Marketplace"></a>
</p>

<h1 align="center">Fuffies for Home Assistant</h1>

<p align="center">Bank accounts, transactions, limits and savings goals from your Fuffies server, as sensors, events and actions.</p>

[Fuffies](https://github.com/pschmitt/fuffies) is a personal finance app that
you host yourself. This integration reads its HTTP API, so Home Assistant needs
one connection for all your banks. All amounts are exact to the cent.

## Features

- **A device per bank account**: balance and last transaction, and for shares and
  coins the units and the price. New accounts show up without a restart.
- **The month**: what is left, spent, earned and invested, what is still to
  come and how the month will probably end.
- **Plan and wealth**: a sensor per limit, savings goal and loan, the next
  fixed cost with payee and amount, cash, investments and net worth.
- **An event per transaction**: an event entity per account, and `fuffies_booking`
  on the event bus. Each transaction is announced once, also after a restart. See
  [Events](docs/events.md).
- **Actions**: search transactions, set a category and create a GiroCode for a bank
  transfer. See [Actions](docs/actions.md).
- **Light on the server**: answers that did not change are not sent again.
- **Private diagnostics**: they show the form of the data, but no token,
  amounts, names or address.

## Install

Use the badge above on Home Assistant 2026.11 or later to add this repository,
or add it to HACS as a custom repository of type **Integration**. Install it and
restart Home Assistant. The badge does not mean that the integration is in the
public catalog. For NixOS, see [Nix](docs/nix.md).

## Quick start

1. In Fuffies, open **Settings**, **API access** and create a
   token. A read-only token is enough for all sensors and events.
2. In Home Assistant, open **Settings**, **Devices & services**, **Add
   integration** and choose **Fuffies**.
3. Enter the address, for example `https://fuffies.example.com`, and the token.

This automation notifies you about every transaction above 100 euros:

```yaml
triggers:
  - trigger: event
    event_type: fuffies_booking
conditions: "{{ trigger.event.data.amount | abs > 100 }}"
actions:
  - action: notify.notify
    data:
      title: "{{ trigger.event.data.payee }}"
      message: "{{ '%.2f' | format(trigger.event.data.amount) }} €"
```

## Documentation

| Topic | Description |
|-------|-------------|
| [Sensors](docs/sensors.md) | Every device and sensor with its attributes, and the options |
| [Events](docs/events.md) | What counts as a new transaction, and the data of an event |
| [Actions](docs/actions.md) | Search, set a category, create a GiroCode |
| [Nix](docs/nix.md) | The flake for NixOS, and how to run the tests |

## License

[GPL-3.0-or-later](LICENSE).
