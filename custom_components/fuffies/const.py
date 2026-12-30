"""Constants of the Fuffies integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "fuffies"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR]

DEFAULT_MINUTES = 5
EVENT_BOOKING = "fuffies_booking"
CURRENCY = "EUR"
