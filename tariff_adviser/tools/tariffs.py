"""ADK function tool for inspecting the tariff book."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tariff_adviser.data.fixtures import load_tariff_book
from tariff_adviser.engine.models import MeterType, PaymentMethod, Tariff, TariffKind


class ListTariffsInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: TariffKind | None = None


class RateBandSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    unit_rate_p: Decimal
    slot_count: int = Field(ge=1)


class TariffSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    kind: TariffKind
    electricity_standing_charge_p_day: Decimal
    electricity_bands: tuple[RateBandSummary, ...]
    gas_standing_charge_p_day: Decimal | None = None
    gas_unit_rate_p: Decimal | None = None
    exit_fee_per_fuel_gbp: Decimal
    term_months: int | None = None
    supported_meter_types: tuple[MeterType, ...]
    supported_payment_methods: tuple[PaymentMethod, ...]
    requires_half_hourly_consent: bool


class ListTariffsOutput(BaseModel):
    model_config = ConfigDict(frozen=True)

    tariffs: tuple[TariffSummary, ...]
    count: int = Field(ge=0)


def _summarize_tariff(tariff: Tariff) -> TariffSummary:
    return TariffSummary(
        id=tariff.id,
        name=tariff.name,
        kind=tariff.kind,
        electricity_standing_charge_p_day=tariff.electricity.standing_charge_p_day,
        electricity_bands=tuple(
            RateBandSummary(name=b.name, unit_rate_p=b.unit_rate_p, slot_count=len(b.slots))
            for b in tariff.electricity.bands
        ),
        gas_standing_charge_p_day=tariff.gas.standing_charge_p_day if tariff.gas else None,
        gas_unit_rate_p=tariff.gas.unit_rate_p if tariff.gas else None,
        exit_fee_per_fuel_gbp=tariff.exit_fee_per_fuel_gbp,
        term_months=tariff.term_months,
        supported_meter_types=tuple(sorted(tariff.eligibility.meter_types)),
        supported_payment_methods=tuple(sorted(tariff.eligibility.payment_methods)),
        requires_half_hourly_consent=tariff.eligibility.requires_half_hourly_consent,
    )


def run_list_tariffs(params: ListTariffsInput) -> ListTariffsOutput:
    book = load_tariff_book()
    filtered = [t for t in book if params.kind is None or t.kind == params.kind]
    summaries = tuple(_summarize_tariff(t) for t in filtered)
    return ListTariffsOutput(tariffs=summaries, count=len(summaries))


def list_tariffs(kind: str | None = None) -> dict[str, Any]:
    """List Brightwater Energy tariffs, optionally filtered by tariff kind.

    Args:
        kind: Optional tariff kind filter ('fixed', 'default', 'economy7', 'time_of_use').
    """
    params = ListTariffsInput(kind=TariffKind(kind) if kind is not None else None)
    return run_list_tariffs(params).model_dump(mode="json")
