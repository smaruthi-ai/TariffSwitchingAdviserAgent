"""ADK function tool wrapping ``engine.rank_tariffs`` with Pydantic schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from google.adk.tools import ToolContext
from pydantic import BaseModel, ConfigDict, Field, model_validator

from tariff_adviser.data.fixtures import load_personas, load_profiles, load_tariff_book
from tariff_adviser.engine.models import Customer, MeterType, PaymentMethod, Usage
from tariff_adviser.engine.ranking import Excluded, RankedOption, rank_tariffs


class RankTariffsInput(BaseModel):
    """Input schema supporting either a known ``customer_id`` or explicit customer details."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    customer_id: str | None = None
    meter_type: MeterType | None = None
    payment_method: PaymentMethod | None = None
    current_tariff_id: str | None = None
    electricity_kwh: Decimal | None = Field(default=None, ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)
    has_gas: bool | None = None
    profile_id: str | None = None
    half_hourly_consent: bool | None = None
    current_tariff_end_date: date | None = None
    as_of: date | None = None

    @model_validator(mode="after")
    def _validate_customer_or_fields(self) -> RankTariffsInput:
        if self.customer_id is None:
            missing = [
                name
                for name, val in (
                    ("meter_type", self.meter_type),
                    ("payment_method", self.payment_method),
                    ("current_tariff_id", self.current_tariff_id),
                    ("electricity_kwh", self.electricity_kwh),
                )
                if val is None
            ]
            if missing:
                raise ValueError(
                    "when customer_id is omitted, must provide: " + ", ".join(missing)
                )
        return self


class RankTariffsOutput(BaseModel):
    model_config = ConfigDict(frozen=True)

    calc_id: str
    customer_id: str
    as_of: date
    current_tariff_id: str
    current_annual_cost_gbp: Decimal
    recommended_tariff_id: str
    recommended_annual_cost_gbp: Decimal
    recommended_saving_vs_current_gbp: Decimal
    recommended_exit_fee_gbp: Decimal
    recommended_net_first_year_saving_gbp: Decimal
    options: tuple[RankedOption, ...]
    excluded: tuple[Excluded, ...]


def _resolve_customer(params: RankTariffsInput) -> Customer:
    profiles = load_profiles()

    if params.customer_id is not None:
        personas = load_personas()
        if params.customer_id not in personas:
            raise KeyError(f"unknown customer_id: {params.customer_id!r}")
        base = personas[params.customer_id]
        profile = profiles[params.profile_id] if params.profile_id is not None else base.usage.profile
        if params.has_gas is False:
            gas_kwh = None
        elif params.gas_kwh is not None:
            gas_kwh = params.gas_kwh
        else:
            gas_kwh = base.usage.gas_kwh
        usage = Usage(
            electricity_kwh=params.electricity_kwh
            if params.electricity_kwh is not None
            else base.usage.electricity_kwh,
            gas_kwh=gas_kwh,
            profile=profile,
        )
        return base.model_copy(
            update={
                "meter_type": params.meter_type or base.meter_type,
                "payment_method": params.payment_method or base.payment_method,
                "current_tariff_id": params.current_tariff_id or base.current_tariff_id,
                "half_hourly_consent": (
                    params.half_hourly_consent
                    if params.half_hourly_consent is not None
                    else base.half_hourly_consent
                ),
                "current_tariff_end_date": (
                    params.current_tariff_end_date
                    if params.current_tariff_end_date is not None
                    else base.current_tariff_end_date
                ),
                "usage": usage,
            }
        )

    assert params.meter_type is not None
    assert params.payment_method is not None
    assert params.current_tariff_id is not None
    assert params.electricity_kwh is not None
    profile_id = params.profile_id or "typical"
    if profile_id not in profiles:
        raise KeyError(f"unknown profile_id: {profile_id!r}")
    gas_kwh = None if params.has_gas is False else params.gas_kwh
    return Customer(
        id="AD-HOC",
        name="Ad-hoc Customer",
        meter_type=params.meter_type,
        half_hourly_consent=bool(params.half_hourly_consent),
        payment_method=params.payment_method,
        current_tariff_id=params.current_tariff_id,
        current_tariff_end_date=params.current_tariff_end_date,
        usage=Usage(
            electricity_kwh=params.electricity_kwh,
            gas_kwh=gas_kwh,
            profile=profiles[profile_id],
        ),
    )


def run_rank_tariffs(params: RankTariffsInput) -> RankTariffsOutput:
    customer = _resolve_customer(params)
    ref_date = params.as_of or date.today()
    ranking = rank_tariffs(customer, load_tariff_book(), ref_date)
    best = ranking.options[0]
    return RankTariffsOutput(
        calc_id=ranking.calc_id,
        customer_id=ranking.customer_id,
        as_of=ranking.as_of,
        current_tariff_id=ranking.current_tariff_id,
        current_annual_cost_gbp=ranking.current_annual_cost_gbp,
        recommended_tariff_id=best.tariff_id,
        recommended_annual_cost_gbp=best.annual_cost_gbp,
        recommended_saving_vs_current_gbp=best.saving_vs_current_gbp,
        recommended_exit_fee_gbp=best.exit_fee_gbp,
        recommended_net_first_year_saving_gbp=best.net_first_year_saving_gbp,
        options=ranking.options,
        excluded=ranking.excluded,
    )


def rank_customer_tariffs(
    customer_id: str | None = None,
    meter_type: str | None = None,
    payment_method: str | None = None,
    current_tariff_id: str | None = None,
    electricity_kwh: float | str | None = None,
    gas_kwh: float | str | None = None,
    has_gas: bool | None = None,
    profile_id: str | None = None,
    half_hourly_consent: bool | None = None,
    current_tariff_end_date: str | None = None,
    as_of: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Rank all eligible tariffs for a customer, cheapest first, with exit fees and reasons.

    Provide either ``customer_id`` (e.g. 'P07') or explicit ``meter_type``, ``payment_method``,
    ``current_tariff_id``, and ``electricity_kwh``.

    Args:
        customer_id: Optional synthetic customer id (e.g. 'P01'..'P20').
        meter_type: Optional meter type ('single_rate', 'economy7', 'smart').
        payment_method: Optional payment method ('direct_debit', 'on_receipt').
        current_tariff_id: Optional current tariff id (e.g. 'BW-DEFAULT', 'BW-FIX12').
        electricity_kwh: Optional annual electricity consumption in kWh.
        gas_kwh: Optional annual gas consumption in kWh.
        has_gas: Optional flag; set False to force electricity-only calculation.
        profile_id: Optional load profile id ('flat', 'typical', 'home_worker', 'ev_overnight',
            'storage_heating').
        half_hourly_consent: Optional override for smart meter half-hourly consent.
        current_tariff_end_date: Optional fix end date (YYYY-MM-DD).
        as_of: Optional evaluation date (YYYY-MM-DD); defaults to today.
    """
    params = RankTariffsInput(
        customer_id=customer_id,
        meter_type=MeterType(meter_type) if meter_type is not None else None,
        payment_method=PaymentMethod(payment_method) if payment_method is not None else None,
        current_tariff_id=current_tariff_id,
        electricity_kwh=Decimal(str(electricity_kwh)) if electricity_kwh is not None else None,
        gas_kwh=Decimal(str(gas_kwh)) if gas_kwh is not None else None,
        has_gas=has_gas,
        profile_id=profile_id,
        half_hourly_consent=half_hourly_consent,
        current_tariff_end_date=(
            date.fromisoformat(current_tariff_end_date) if current_tariff_end_date else None
        ),
        as_of=date.fromisoformat(as_of) if as_of else None,
    )
    result = run_rank_tariffs(params).model_dump(mode="json")
    if tool_context is not None:
        tool_context.state["last_calc_id"] = result["calc_id"]
        tool_context.state["last_ranking"] = result
    return result
