"""Property tests: invariants the cost calculation must hold for ANY valid input."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from tariff_adviser.engine.costing import (
    DAYS_PER_YEAR,
    DOMESTIC_VAT,
    annual_cost,
    electricity_pence_ex_vat,
    split_kwh_by_band,
    to_gbp,
)
from tariff_adviser.engine.models import ALL_SLOTS, ElectricityRates, RateBand, Tariff, TariffKind, Usage

from .strategies import electricity_rates, gas_rates, kwh, pence, profiles, tariffs, usages

VAT = 1 + Fraction(DOMESTIC_VAT)


def _tariff(elec: ElectricityRates, gas=None) -> Tariff:
    return Tariff(id="X", name="X", kind=TariffKind.DEFAULT, electricity=elec, gas=gas)


@given(kwh, profiles, electricity_rates())
def test_band_split_conserves_energy_exactly(k, profile, rates):
    split = split_kwh_by_band(k, profile, rates)
    assert sum(split.values()) == Fraction(k)
    assert all(v >= 0 for v in split.values())


@given(usages(), tariffs())
def test_costs_are_non_negative_whole_pennies_and_add_up(usage, tariff):
    c = annual_cost(usage, tariff)
    for v in (c.electricity_gbp, c.gas_gbp, c.total_gbp):
        assert v >= 0
        assert v == v.quantize(Decimal("0.01"))
    assert c.total_gbp == c.electricity_gbp + c.gas_gbp


@given(usages(), tariffs())
def test_never_cheaper_than_the_standing_charge(usage, tariff):
    c = annual_cost(usage, tariff)
    floor = to_gbp(Fraction(tariff.electricity.standing_charge_p_day) * DAYS_PER_YEAR * VAT)
    assert c.electricity_gbp >= floor


@given(usages(), tariffs())
def test_rounding_is_within_half_a_penny_of_exact(usage, tariff):
    exact_pence = electricity_pence_ex_vat(usage, tariff.electricity) * VAT
    shown_pence = Fraction(annual_cost(usage, tariff).electricity_gbp) * 100
    assert abs(shown_pence - exact_pence) <= Fraction(1, 2)


@given(kwh, kwh, profiles, tariffs())
def test_more_electricity_never_costs_less(a, b, profile, tariff):
    lo, hi = sorted((a, b))
    c_lo = annual_cost(Usage(electricity_kwh=lo, profile=profile), tariff)
    c_hi = annual_cost(Usage(electricity_kwh=hi, profile=profile), tariff)
    assert c_lo.total_gbp <= c_hi.total_gbp


@given(kwh, kwh, profiles, tariffs())
def test_more_gas_never_costs_less(a, b, profile, tariff):
    lo, hi = sorted((a, b))
    c_lo = annual_cost(Usage(electricity_kwh=0, gas_kwh=lo, profile=profile), tariff)
    c_hi = annual_cost(Usage(electricity_kwh=0, gas_kwh=hi, profile=profile), tariff)
    assert c_lo.gas_gbp <= c_hi.gas_gbp


@given(usages(with_gas=False), electricity_rates(), st.data())
def test_raising_any_unit_rate_never_lowers_cost(usage, rates, data):
    i = data.draw(st.integers(0, len(rates.bands) - 1))
    bump = data.draw(pence)
    bands = list(rates.bands)
    bands[i] = bands[i].model_copy(update={"unit_rate_p": bands[i].unit_rate_p + bump})
    dearer = rates.model_copy(update={"bands": tuple(bands)})
    assert annual_cost(usage, _tariff(rates)).total_gbp <= annual_cost(usage, _tariff(dearer)).total_gbp


@given(kwh, profiles, profiles, pence, pence)
def test_single_rate_cost_ignores_when_you_use_it(k, p1, p2, sc, rate):
    flat = _tariff(
        ElectricityRates(
            standing_charge_p_day=sc, bands=(RateBand(name="all", unit_rate_p=rate, slots=ALL_SLOTS),)
        )
    )
    assert (
        annual_cost(Usage(electricity_kwh=k, profile=p1), flat).total_gbp
        == annual_cost(Usage(electricity_kwh=k, profile=p2), flat).total_gbp
    )


@given(usages(with_gas=False), electricity_rates(), pence)
def test_same_rate_in_every_band_equals_a_single_rate_tariff(usage, rates, rate):
    same = rates.model_copy(
        update={"bands": tuple(b.model_copy(update={"unit_rate_p": rate}) for b in rates.bands)}
    )
    flat = ElectricityRates(
        standing_charge_p_day=rates.standing_charge_p_day,
        bands=(RateBand(name="all", unit_rate_p=rate, slots=ALL_SLOTS),),
    )
    assert annual_cost(usage, _tariff(same)).total_gbp == annual_cost(usage, _tariff(flat)).total_gbp


@given(usages(with_gas=False), electricity_rates(), st.randoms(use_true_random=False))
def test_band_order_does_not_matter(usage, rates, rnd):
    shuffled = list(rates.bands)
    rnd.shuffle(shuffled)
    reordered = rates.model_copy(update={"bands": tuple(shuffled)})
    assert annual_cost(usage, _tariff(rates)) == annual_cost(usage, _tariff(reordered))


@given(usages(), tariffs())
def test_vat_is_applied_once_at_five_percent(usage, tariff):
    ex = annual_cost(usage, tariff, vat=Decimal("0"))
    inc = annual_cost(usage, tariff)
    # Per fuel: half a penny from rounding the ex-VAT figure (x1.05) plus half a penny from
    # rounding the inc-VAT figure = 1.025p; two fuels = 2.05p at most.
    assert abs(inc.total_gbp - ex.total_gbp * Decimal("1.05")) <= Decimal("0.0205")


@given(usages(with_gas=False), tariffs(), st.integers(1, 366), st.integers(1, 366))
def test_standing_charge_scales_with_days(usage, tariff, d1, d2):
    assume(d1 != d2)
    lo, hi = sorted((d1, d2))
    assert annual_cost(usage, tariff, days=lo).total_gbp <= annual_cost(usage, tariff, days=hi).total_gbp


@given(usages(with_gas=True), tariffs(with_gas=False))
def test_gas_customer_on_electricity_only_tariff_is_rejected(usage, tariff):
    with pytest.raises(ValueError, match="no gas rates"):
        annual_cost(usage, tariff)


@given(usages(with_gas=False), tariffs(), gas_rates)
def test_gas_rates_do_not_affect_electricity_only_customers(usage, tariff, other_gas):
    swapped = tariff.model_copy(update={"gas": other_gas})
    assert annual_cost(usage, tariff) == annual_cost(usage, swapped)


def test_to_gbp_rounds_half_up():
    assert to_gbp(Fraction(1, 2)) == Decimal("0.01")
    assert to_gbp(Fraction(49, 100)) == Decimal("0.00")
    assert to_gbp(Fraction(12345)) == Decimal("123.45")
    with pytest.raises(ValueError):
        to_gbp(Fraction(-1))
