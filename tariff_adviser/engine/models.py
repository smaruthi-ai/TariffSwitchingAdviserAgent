"""Domain models for the calculation engine.

All money is held as ``Decimal`` pence or pounds. Nothing here touches floats.
A day is split into 48 half-hour slots: slot 0 is 00:00-00:30, slot 47 is 23:30-24:00.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

HALF_HOURS = 48
ALL_SLOTS = frozenset(range(HALF_HOURS))


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _sorted(values: frozenset) -> list:
    """Serialise sets in a stable order so hashes (calc_id) never depend on set iteration."""
    return sorted(values)


class TariffKind(StrEnum):
    FIXED = "fixed"
    DEFAULT = "default"  # price-cap default (standard variable)
    ECONOMY7 = "economy7"
    TIME_OF_USE = "time_of_use"


class MeterType(StrEnum):
    SINGLE_RATE = "single_rate"
    ECONOMY7 = "economy7"  # two-register meter
    SMART = "smart"


class PaymentMethod(StrEnum):
    DIRECT_DEBIT = "direct_debit"
    ON_RECEIPT = "on_receipt"


class RateBand(_Frozen):
    """A unit rate that applies during a set of half-hour slots."""

    name: str
    unit_rate_p: Decimal = Field(ge=0, description="pence per kWh, excluding VAT")
    slots: frozenset[int]

    @field_validator("slots")
    @classmethod
    def _slots_in_range(cls, v: frozenset[int]) -> frozenset[int]:
        if not v:
            raise ValueError("a band must cover at least one half-hour slot")
        if not v <= ALL_SLOTS:
            raise ValueError(f"slots must be within 0..{HALF_HOURS - 1}")
        return v

    _ser_slots = field_serializer("slots")(lambda self, v: _sorted(v))


class ElectricityRates(_Frozen):
    standing_charge_p_day: Decimal = Field(ge=0)
    bands: tuple[RateBand, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _bands_partition_the_day(self) -> ElectricityRates:
        seen: set[int] = set()
        for band in self.bands:
            overlap = seen & band.slots
            if overlap:
                raise ValueError(f"band {band.name!r} overlaps slots {sorted(overlap)}")
            seen |= band.slots
        if seen != ALL_SLOTS:
            raise ValueError(f"bands leave slots uncovered: {sorted(ALL_SLOTS - seen)}")
        names = [b.name for b in self.bands]
        if len(set(names)) != len(names):
            raise ValueError("band names must be unique")
        return self


class GasRates(_Frozen):
    standing_charge_p_day: Decimal = Field(ge=0)
    unit_rate_p: Decimal = Field(ge=0)


class Eligibility(_Frozen):
    meter_types: frozenset[MeterType] = frozenset(MeterType)
    payment_methods: frozenset[PaymentMethod] = frozenset(PaymentMethod)
    requires_half_hourly_consent: bool = False

    _ser_sets = field_serializer("meter_types", "payment_methods")(lambda self, v: _sorted(v))


class Tariff(_Frozen):
    id: str
    name: str
    kind: TariffKind
    electricity: ElectricityRates
    gas: GasRates | None = None
    exit_fee_per_fuel_gbp: Decimal = Field(default=Decimal("0"), ge=0)
    term_months: int | None = Field(default=None, ge=1)
    eligibility: Eligibility = Eligibility()


class ConsumptionProfile(_Frozen):
    """Relative electricity use across the 48 half-hours of an average day.

    Weights are non-negative integers so the shape is exact; only their ratios matter.
    """

    id: str
    description: str = ""
    weights: tuple[int, ...]

    @field_validator("weights")
    @classmethod
    def _valid_weights(cls, v: tuple[int, ...]) -> tuple[int, ...]:
        if len(v) != HALF_HOURS:
            raise ValueError(f"need exactly {HALF_HOURS} weights, got {len(v)}")
        if any(w < 0 for w in v):
            raise ValueError("weights must be non-negative")
        if sum(v) == 0:
            raise ValueError("weights must not all be zero")
        return v


class Usage(_Frozen):
    electricity_kwh: Decimal = Field(ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)
    profile: ConsumptionProfile


class Customer(_Frozen):
    id: str
    name: str
    meter_type: MeterType
    half_hourly_consent: bool = False
    payment_method: PaymentMethod
    current_tariff_id: str
    current_tariff_end_date: date | None = None
    priority_services_register: bool = False
    usage: Usage
