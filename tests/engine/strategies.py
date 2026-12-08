"""Hypothesis strategies that build valid engine inputs."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from hypothesis import strategies as st

from tariff_adviser.engine.models import (
    HALF_HOURS,
    ConsumptionProfile,
    Customer,
    ElectricityRates,
    Eligibility,
    GasRates,
    MeterType,
    PaymentMethod,
    RateBand,
    Tariff,
    TariffKind,
    Usage,
)

pence = st.decimals(min_value=0, max_value=100, places=2, allow_nan=False, allow_infinity=False)
kwh = st.decimals(min_value=0, max_value=50_000, places=3, allow_nan=False, allow_infinity=False)
fee = st.decimals(min_value=0, max_value=150, places=2, allow_nan=False, allow_infinity=False)


@st.composite
def slot_partitions(draw, max_bands: int = 4) -> list[frozenset[int]]:
    """Split the 48 half-hours into 1..max_bands non-empty disjoint groups."""
    k = draw(st.integers(1, max_bands))
    labels = draw(st.lists(st.integers(0, k - 1), min_size=HALF_HOURS, max_size=HALF_HOURS))
    groups: dict[int, set[int]] = {}
    for slot, label in enumerate(labels):
        groups.setdefault(label, set()).add(slot)
    return [frozenset(g) for _, g in sorted(groups.items())]


@st.composite
def electricity_rates(draw, max_bands: int = 4) -> ElectricityRates:
    parts = draw(slot_partitions(max_bands))
    bands = tuple(
        RateBand(name=f"b{i}", unit_rate_p=draw(pence), slots=slots) for i, slots in enumerate(parts)
    )
    return ElectricityRates(standing_charge_p_day=draw(pence), bands=bands)


gas_rates = st.builds(GasRates, standing_charge_p_day=pence, unit_rate_p=pence)

profiles = st.builds(
    ConsumptionProfile,
    id=st.just("hyp"),
    weights=st.lists(st.integers(0, 1000), min_size=HALF_HOURS, max_size=HALF_HOURS)
    .filter(lambda w: sum(w) > 0)
    .map(tuple),
)


@st.composite
def usages(draw, with_gas: bool | None = None) -> Usage:
    has_gas = draw(st.booleans()) if with_gas is None else with_gas
    return Usage(
        electricity_kwh=draw(kwh),
        gas_kwh=draw(kwh) if has_gas else None,
        profile=draw(profiles),
    )


@st.composite
def tariffs(draw, tariff_id: str | None = None, with_gas: bool = True) -> Tariff:
    return Tariff(
        id=tariff_id or draw(st.text("ABCDEFGH", min_size=3, max_size=6)),
        name="Hypothesis tariff",
        kind=draw(st.sampled_from(TariffKind)),
        electricity=draw(electricity_rates()),
        gas=draw(gas_rates) if with_gas else None,
        exit_fee_per_fuel_gbp=draw(fee),
        eligibility=Eligibility(
            meter_types=frozenset(draw(st.sets(st.sampled_from(MeterType), min_size=1))),
            payment_methods=frozenset(draw(st.sets(st.sampled_from(PaymentMethod), min_size=1))),
            requires_half_hourly_consent=draw(st.booleans()),
        ),
    )


@st.composite
def tariff_books(draw, min_size: int = 1, max_size: int = 6) -> list[Tariff]:
    n = draw(st.integers(min_size, max_size))
    return [draw(tariffs(tariff_id=f"T{i:02d}", with_gas=draw(st.booleans()) or i == 0)) for i in range(n)]


dates = st.dates(min_value=date(2025, 1, 1), max_value=date(2030, 12, 31))


@st.composite
def customers(draw, book: list[Tariff]) -> Customer:
    current = draw(st.sampled_from(book))
    return Customer(
        id="C-HYP",
        name="Hypothesis Customer",
        meter_type=draw(st.sampled_from(MeterType)),
        half_hourly_consent=draw(st.booleans()),
        payment_method=draw(st.sampled_from(PaymentMethod)),
        current_tariff_id=current.id,
        current_tariff_end_date=draw(st.none() | dates),
        usage=draw(usages(with_gas=False if current.gas is None else None)),
    )


ZERO = Decimal("0")
