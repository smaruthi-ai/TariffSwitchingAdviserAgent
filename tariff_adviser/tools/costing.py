"""ADK function tool wrapping ``engine.annual_cost`` with Pydantic schemas."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from google.adk.tools import ToolContext
from pydantic import BaseModel, ConfigDict, Field

from tariff_adviser.data.fixtures import load_profiles, load_tariff_book
from tariff_adviser.engine.costing import DAYS_PER_YEAR, DOMESTIC_VAT, annual_cost
from tariff_adviser.engine.models import Usage


class CalculateCostInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tariff_id: str
    electricity_kwh: Decimal = Field(ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)
    profile_id: str = "typical"
    vat: Decimal = Field(default=DOMESTIC_VAT, ge=0)
    days: int = Field(default=DAYS_PER_YEAR, ge=1)


class CalculateCostOutput(BaseModel):
    model_config = ConfigDict(frozen=True)

    tariff_id: str
    tariff_name: str
    profile_id: str
    electricity_kwh: Decimal
    gas_kwh: Decimal | None
    electricity_gbp: Decimal
    gas_gbp: Decimal
    total_gbp: Decimal
    band_kwh: dict[str, Decimal]


def run_calculate_cost(params: CalculateCostInput) -> CalculateCostOutput:
    book = {t.id: t for t in load_tariff_book()}
    if params.tariff_id not in book:
        raise KeyError(f"unknown tariff_id: {params.tariff_id!r}")
    profiles = load_profiles()
    if params.profile_id not in profiles:
        raise KeyError(f"unknown profile_id: {params.profile_id!r}")

    tariff = book[params.tariff_id]
    usage = Usage(
        electricity_kwh=params.electricity_kwh,
        gas_kwh=params.gas_kwh,
        profile=profiles[params.profile_id],
    )
    breakdown = annual_cost(usage, tariff, vat=params.vat, days=params.days)
    return CalculateCostOutput(
        tariff_id=breakdown.tariff_id,
        tariff_name=tariff.name,
        profile_id=params.profile_id,
        electricity_kwh=params.electricity_kwh,
        gas_kwh=params.gas_kwh,
        electricity_gbp=breakdown.electricity_gbp,
        gas_gbp=breakdown.gas_gbp,
        total_gbp=breakdown.total_gbp,
        band_kwh=breakdown.band_kwh,
    )


def calculate_tariff_cost(
    tariff_id: str,
    electricity_kwh: float | str,
    gas_kwh: float | str | None = None,
    profile_id: str = "typical",
    days: int = DAYS_PER_YEAR,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Calculate the deterministic annual VAT-inclusive GBP cost for a tariff and usage.

    Args:
        tariff_id: Tariff identifier (e.g. 'BW-DEFAULT', 'BW-FIX12', 'BW-E7', 'BW-TOU').
        electricity_kwh: Annual electricity consumption in kWh.
        gas_kwh: Optional annual gas consumption in kWh (omit or null for electricity-only).
        profile_id: Half-hourly load shape id ('flat', 'typical', 'home_worker', 'ev_overnight',
            'storage_heating').
        days: Number of days in the billing period (default 365).
    """
    params = CalculateCostInput(
        tariff_id=tariff_id,
        electricity_kwh=Decimal(str(electricity_kwh)),
        gas_kwh=Decimal(str(gas_kwh)) if gas_kwh is not None else None,
        profile_id=profile_id,
        days=days,
    )
    result = run_calculate_cost(params).model_dump(mode="json")
    if tool_context is not None:
        tool_context.state["last_cost_breakdown"] = result
    return result
