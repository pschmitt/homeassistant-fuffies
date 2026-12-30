# Actions

If more than one Fuffies server is set up, add `config_entry_id` to say which
one is meant.

## `fuffies.search`

Returns the bookings that match, newest first. All fields are optional.

```yaml
- action: fuffies.search
  data:
    text: corner market          # words or an amount, all must occur
    month: "2026-12"
    category: Groceries          # name or ID
    account: Fernbank Checking   # name or ID
    limit: 20                    # 1 to 500, 50 if left out
  response_variable: found
```

`found.bookings` is a list with the fields of an [event](events.md#data).
`found.total` and `found.sum` count all matches, not only the returned ones.

## `fuffies.set_category`

Needs a token that may change things.

```yaml
- action: fuffies.set_category
  data:
    booking_id: demo-42
    category: Flowers and gifts  # name or ID, leave it out to undo your choice
    always: false                # true: for all bookings of this payee
```

## `fuffies.transfer_code`

Checks a bank transfer and returns the GiroCode for it. Your banking app scans
the code and asks you to confirm. Fuffies and Home Assistant move no money. Needs
a token that may change things.

```yaml
- action: fuffies.transfer_code
  data:
    name: Robin Example
    iban: DE89 3704 0044 0532 0130 00
    amount: 12.34
    text: Invoice 1001
  response_variable: transfer
```

The answer has `name`, `iban`, `amount`, `text` and `code`. `code` is a list of
rows, in which `1` is a dark dot and `0` a light one.
