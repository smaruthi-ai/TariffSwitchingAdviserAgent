"""ADK function tools for UK energy usage benchmarks, meter reads, and customer lookup."""

from __future__ import annotations

from datetime import date
from typing import Any

from google.adk.tools import ToolContext
from pydantic import BaseModel, ConfigDict, model_validator

from tariff_adviser.data.desnz import (
    DesnzPostcodeUsage,
    ElectricityMeterCategory,
    lookup_desnz_postcode,
)
from tariff_adviser.data.fixtures import load_personas, load_profiles
from tariff_adviser.data.meters import (
    ActualMeterUsage,
    _synthetic_mpan,
    _synthetic_mprn,
    get_actual_meter_usage,
)
from tariff_adviser.data.ofgem import HouseholdSize, TdcvEstimate, get_ofgem_tdcv
from tariff_adviser.engine.models import MeterType, PaymentMethod


class PostcodeUsageInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    postcode: str
    meter_category: ElectricityMeterCategory = ElectricityMeterCategory.ALL


class OfgemUsageInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    household_size: HouseholdSize = HouseholdSize.MEDIUM
    meter_type: MeterType = MeterType.SINGLE_RATE
    has_gas: bool = True
    as_of: date | None = None


class ActualMeterUsageInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    customer_id: str | None = None
    mpan: str | None = None
    include_half_hourly: bool = True

    @model_validator(mode="after")
    def _require_identifier(self) -> ActualMeterUsageInput:
        if self.customer_id is None and self.mpan is None:
            raise ValueError("must provide either customer_id or mpan")
        return self


class CustomerProfileInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    customer_id: str


class CustomerProfileOutput(BaseModel):
    model_config = ConfigDict(frozen=True)

    customer_id: str
    name: str
    meter_type: MeterType
    half_hourly_consent: bool
    payment_method: PaymentMethod
    current_tariff_id: str
    current_tariff_end_date: date | None = None
    priority_services_register: bool
    has_gas: bool
    mpan: str
    mprn: str | None = None


class UsageProfileInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    description: str


class ListUsageProfilesOutput(BaseModel):
    model_config = ConfigDict(frozen=True)

    profiles: tuple[UsageProfileInfo, ...]


def run_lookup_postcode_usage(params: PostcodeUsageInput) -> DesnzPostcodeUsage:
    return lookup_desnz_postcode(params.postcode, meter_category=params.meter_category)


def run_get_ofgem_typical_usage(params: OfgemUsageInput) -> TdcvEstimate:
    return get_ofgem_tdcv(
        household_size=params.household_size,
        meter_type=params.meter_type,
        has_gas=params.has_gas,
        as_of=params.as_of,
    )


def run_get_customer_meter_usage(params: ActualMeterUsageInput) -> ActualMeterUsage:
    return get_actual_meter_usage(
        customer_id=params.customer_id,
        mpan=params.mpan,
        include_half_hourly=params.include_half_hourly,
    )


def run_get_customer_profile(params: CustomerProfileInput) -> CustomerProfileOutput:
    personas = load_personas()
    if params.customer_id not in personas:
        raise KeyError(f"unknown customer_id: {params.customer_id!r}")
    c = personas[params.customer_id]
    has_gas = c.usage.gas_kwh is not None
    return CustomerProfileOutput(
        customer_id=c.id,
        name=c.name,
        meter_type=c.meter_type,
        half_hourly_consent=c.half_hourly_consent,
        payment_method=c.payment_method,
        current_tariff_id=c.current_tariff_id,
        current_tariff_end_date=c.current_tariff_end_date,
        priority_services_register=c.priority_services_register,
        has_gas=has_gas,
        mpan=_synthetic_mpan(c.id),
        mprn=_synthetic_mprn(c.id) if has_gas else None,
    )


def lookup_postcode_usage(
    postcode: str,
    meter_category: str = "all",
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Look up real DESNZ 2024 electricity and gas consumption stats for a UK postcode.

    Args:
        postcode: Full GB postcode (e.g. 'SW1A 1AA') or outcode (e.g. 'M1').
        meter_category: Electricity meter category: 'all', 'standard', or 'economy7'.
    """
    params = PostcodeUsageInput(
        postcode=postcode,
        meter_category=ElectricityMeterCategory(meter_category),
    )
    result = run_lookup_postcode_usage(params).model_dump(mode="json")
    if tool_context is not None:
        tool_context.state["last_postcode_usage"] = result
    return result


def get_ofgem_typical_usage(
    household_size: str = "medium",
    meter_type: str = "single_rate",
    has_gas: bool = True,
    as_of: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Get official Ofgem Typical Domestic Consumption Values (TDCVs) in kWh/year.

    Args:
        household_size: 'low' (1-2 bed flat), 'medium' (2-3 bed house), or 'high' (4+ bed house).
        meter_type: 'single_rate', 'smart' (Profile Class 1) or 'economy7' (Profile Class 2).
        has_gas: Whether the home has mains gas supply.
        as_of: Optional evaluation date (YYYY-MM-DD) for selecting 2026 vs 2023 TDCVs.
    """
    params = OfgemUsageInput(
        household_size=HouseholdSize(household_size),
        meter_type=MeterType(meter_type),
        has_gas=has_gas,
        as_of=date.fromisoformat(as_of) if as_of else None,
    )
    result = run_get_ofgem_typical_usage(params).model_dump(mode="json")
    if tool_context is not None:
        tool_context.state["last_ofgem_tdcv"] = result
    return result


def get_customer_meter_usage(
    customer_id: str | None = None,
    mpan: str | None = None,
    include_half_hourly: bool = True,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Retrieve synthetic actual meter usage (annual, monthly, and optional 48-slot HH data).

    Args:
        customer_id: Customer identifier (e.g. 'P07').
        mpan: 13-digit electricity MPAN identifier.
        include_half_hourly: Whether to include the 48 half-hour slot breakdown when consented.
    """
    params = ActualMeterUsageInput(
        customer_id=customer_id,
        mpan=mpan,
        include_half_hourly=include_half_hourly,
    )
    result = run_get_customer_meter_usage(params).model_dump(mode="json")
    if tool_context is not None:
        tool_context.state["last_meter_usage"] = result
    return result


def get_customer_profile(
    customer_id: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Fetch a Brightwater customer's account metadata (meter type, consent, current tariff).

    Args:
        customer_id: Synthetic customer identifier (e.g. 'P01'..'P20').
    """
    result = run_get_customer_profile(CustomerProfileInput(customer_id=customer_id)).model_dump(
        mode="json"
    )
    if tool_context is not None:
        tool_context.state["customer_profile"] = result
    return result


def list_usage_profiles() -> dict[str, Any]:
    """List available half-hourly electricity consumption profile templates."""
    profiles = tuple(
        UsageProfileInfo(id=p.id, description=p.description) for p in load_profiles().values()
    )
    return ListUsageProfilesOutput(profiles=profiles).model_dump(mode="json")
