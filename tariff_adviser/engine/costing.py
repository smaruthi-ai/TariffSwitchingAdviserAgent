"""Annual cost calculation.

Arithmetic is exact (``fractions.Fraction``) until the very last step, where each
fuel is rounded half-up to the penny. The total is the sum of the rounded fuels,
so every figure shown to a customer adds up.

    cost_fuel = (standing_p_day * days + sum(band_kwh * unit_rate_p)) * (1 + VAT) / 100
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from pydantic import BaseModel, ConfigDict

from .models import ConsumptionProfile, ElectricityRates, GasRates, Tariff, Usage

DOMESTIC_VAT = Decimal("0.05")
DAYS_PER_YEAR = 365
PENNY = Decimal("0.01")


class CostBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    tariff_id: str
    electricity_gbp: Decimal
    gas_gbp: Decimal
    total_gbp: Decimal
    band_kwh: dict[str, Decimal]


def to_gbp(pence: Fraction) -> Decimal:
    """Exact (non-negative) pence -> pounds, rounded half-up to the whole penny.

    Done in integer arithmetic so no Decimal context precision can leak in.
    """
    if pence < 0:
        raise ValueError("costs are never negative")
    whole_pence = int(pence + Fraction(1, 2))  # floor(x + 0.5) == round half-up for x >= 0
    return Decimal(whole_pence).scaleb(-2).quantize(PENNY, rounding=ROUND_HALF_UP)


def split_kwh_by_band(
    kwh: Decimal, profile: ConsumptionProfile, rates: ElectricityRates
) -> dict[str, Fraction]:
    """Allocate annual kWh to each rate band in proportion to the profile weights. Exact."""
    total_weight = sum(profile.weights)
    return {
        band.name: Fraction(kwh) * sum(profile.weights[s] for s in band.slots) / total_weight
        for band in rates.bands
    }


def electricity_pence_ex_vat(usage: Usage, rates: ElectricityRates, days: int = DAYS_PER_YEAR) -> Fraction:
    by_band = split_kwh_by_band(usage.electricity_kwh, usage.profile, rates)
    unit_pence = sum((by_band[b.name] * Fraction(b.unit_rate_p) for b in rates.bands), Fraction(0))
    return Fraction(rates.standing_charge_p_day) * days + unit_pence


def gas_pence_ex_vat(kwh: Decimal, rates: GasRates, days: int = DAYS_PER_YEAR) -> Fraction:
    return Fraction(rates.standing_charge_p_day) * days + Fraction(kwh) * Fraction(rates.unit_rate_p)


def annual_cost(
    usage: Usage,
    tariff: Tariff,
    *,
    vat: Decimal = DOMESTIC_VAT,
    days: int = DAYS_PER_YEAR,
) -> CostBreakdown:
    """Annual cost of ``usage`` on ``tariff``, inclusive of VAT.

    Raises ``ValueError`` if the customer uses gas but the tariff has no gas rates;
    callers should run eligibility first.
    """
    vat_factor = 1 + Fraction(vat)
    elec = to_gbp(electricity_pence_ex_vat(usage, tariff.electricity, days) * vat_factor)

    gas = Decimal("0.00")
    if usage.gas_kwh is not None:
        if tariff.gas is None:
            raise ValueError(f"tariff {tariff.id} has no gas rates but the customer uses gas")
        gas = to_gbp(gas_pence_ex_vat(usage.gas_kwh, tariff.gas, days) * vat_factor)

    by_band = split_kwh_by_band(usage.electricity_kwh, usage.profile, tariff.electricity)
    return CostBreakdown(
        tariff_id=tariff.id,
        electricity_gbp=elec,
        gas_gbp=gas,
        total_gbp=elec + gas,
        band_kwh={k: _fraction_to_decimal(v) for k, v in by_band.items()},
    )


def _fraction_to_decimal(f: Fraction, places: int = 3) -> Decimal:
    """For display only (kWh per band); never used in money arithmetic."""
    n = int(f * 10**places + Fraction(1, 2))
    return Decimal(n).scaleb(-places)
