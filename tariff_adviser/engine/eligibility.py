"""Which tariffs a customer may move to, with the reason when they may not."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from .models import Customer, Tariff

# Ofgem licence conditions: no exit fee may be charged in the last 49 days of a fixed term.
EXIT_FEE_FREE_WINDOW = timedelta(days=49)


def ineligibility_reasons(customer: Customer, tariff: Tariff) -> list[str]:
    """Empty list means eligible."""
    rules = tariff.eligibility
    reasons: list[str] = []
    if customer.meter_type not in rules.meter_types:
        reasons.append(f"meter type {customer.meter_type} not supported")
    if customer.payment_method not in rules.payment_methods:
        reasons.append(f"payment method {customer.payment_method} not accepted")
    if rules.requires_half_hourly_consent and not customer.half_hourly_consent:
        reasons.append("needs consent to half-hourly smart meter data")
    if customer.usage.gas_kwh is not None and tariff.gas is None:
        reasons.append("customer has gas supply but tariff is electricity-only")
    return reasons


def is_eligible(customer: Customer, tariff: Tariff) -> bool:
    return not ineligibility_reasons(customer, tariff)


def exit_fee_gbp(customer: Customer, current: Tariff, on: date) -> Decimal:
    """Exit fee payable for leaving ``current`` on ``on``.

    Zero if the tariff has no fee, has no end date, has already ended, or ``on`` falls in
    the final 49 days of the term.
    """
    if current.exit_fee_per_fuel_gbp == 0 or customer.current_tariff_end_date is None:
        return Decimal("0.00")
    if on >= customer.current_tariff_end_date - EXIT_FEE_FREE_WINDOW:
        return Decimal("0.00")
    fuels = 1 + (customer.usage.gas_kwh is not None)
    return (current.exit_fee_per_fuel_gbp * fuels).quantize(Decimal("0.01"))
