# Sensors

All amounts are in euros.

## The device "Fuffies"

| Sensor | Attributes |
|--------|------------|
| Left this month | `allowance`, `allowance_source` (`set`, `income` or `usual`) |
| Spent this month | `usual_by_now` |
| Income this month | |
| Invested this month | |
| Expected spending this month | |
| Upcoming fixed costs | `count` of the fixed costs that are due |
| Net worth | `shared_accounts`, which are not part of the total |
| Cash, Investments | |
| Fixed costs per month | `income`, the regular income per month |
| Next fixed cost (a date) | `payee`, `amount`, `every`, `category` |
| Uncategorized transactions (this month) | |
| Limit, one per category with a limit: spent this month | `limit`, `left`, `usual` |
| Goal, one per savings goal: saved so far | `target`, `due`, `per_month` |
| Loan, one per loan: what is left to pay back | `paid_back`, `paid_back_percent`, `next_instalment`, `next_instalment_date`, `interest_to_come`, `end`, `rate_fixed_until` |
| Ledger problem (binary sensor) | On when Fuffies finds errors in its ledger or has none loaded |

## One device per account

| Sensor | Attributes |
|--------|------------|
| Balance | `account_id`, `shared`, `pending` (the part that is provisional), `at_cost` |
| Last transaction (a date) | |
| Units, one per share or coin | `value`, `cost` |
| Price, one per share or coin | `price_day` |

The balance shows the logo of the bank if Fuffies knows one.

`at_cost` is true when nobody knows a price for a holding, so that it counts
with what it cost.

Accounts that are closed when they are first seen get no device. When an account
is closed or disappears later, its entities become unavailable and stay. You can
delete the device by hand. The same holds for limits, goals and holdings.

## Options

Fuffies is asked every 5 minutes. Change this under **Configure**, from 1 to
1440 minutes. To change the address, use **Reconfigure**. When Fuffies refuses
the token, Home Assistant asks for another one.

Plain `http` is accepted only for addresses in the local network, because the
token could be read on the way.
