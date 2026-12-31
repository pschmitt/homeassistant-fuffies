# Events

Every new transaction is announced in two ways:

- The event entity **Transaction** of each account that takes part, for example
  `event.fernbank_checking_transaction`.
- The event `fuffies_booking` on the event bus, once per transaction.

Several new transactions at once are announced one by one, the oldest first.

## Data

| Field | Example |
|-------|---------|
| `booking_id` | `demo-42` |
| `date` | `2026-12-24` |
| `payee` | `Corner Market` |
| `logo` | Address of the logo of the shop, or `null` |
| `note` | `Card payment` |
| `kind` | `expense`, `income`, `transfer`, `shared`, `invest`, `opening` or `unmatched` |
| `amount` | `-12.34` |
| `category`, `category_id` | `Flowers and gifts`, `FlowersAndGifts` |
| `pending` | `true` while the bank may still change it |
| `shared` | `true` if it happened on a shared account only |
| `accounts` | `["Fernbank Checking"]` |
| `config_entry_id` | Only on the event bus: which Fuffies server |

For a transfer between two of your accounts, the event entity of the paying
account has a negative amount and the other one a positive amount. On the event
bus it is the amount as Fuffies gives it, which is positive for transfers.

## What counts as new

- The first start announces nothing. It only remembers what is there.
- What was announced is kept in Home Assistant's storage. A restart announces
  nothing twice, and catches up on transactions that came in the meantime.
- When the bank's final transaction replaces a provisional one, it is not announced
  again. It is recognised by the same account and amount within 5 days.
- The history of an account that was just connected is not announced.
- Only the newest 500 transactions are looked at. Older ones that are added later
  are not announced.
