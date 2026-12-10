"""ADK function tool for checking tariff eligibility and exit fees."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict

from tariff_adviser.data.fixtures import load_profiles, load_tariff_book
from tariff_adviser.engine.eligibility import exit_fee_gbp, ineligibility_reasons
from tariff_adviser.engine.models import Customer, MeterType, PaymentMethod, Usage


class CheckEligibilityInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tariff_id: str
    meter_type: MeterType
    payment_method: PaymentMethod
    half_hourly_consent: bool = False
    has_gas: bool = True
    current_tariff_id: str | None = None
    current_tariff_end_date: date | None = None
    as_of: date | None = None


class CheckEligibilityOutput(BaseModel):
    model_config = ConfigDict(frozen=True)

    tariff_id: str
    tariff_name: str
    eligible: bool
    ineligibility_reasons: tuple[str, ...]
    exit_fee_gbp: Decimal


def run_check_eligibility(params: CheckEligibilityInput) -> CheckEligibilityOutput:
    book = {t.id: t for t in load_tariff_book()}
    if params.tariff_id not in book:
        raise KeyError(f"unknown tariff_id: {params.tariff_id!r}")
    target = book[params.tariff_id]

    current_id = params.current_tariff_id or "BW-DEFAULT"
    if current_id not in book:
        raise KeyError(f"unknown current_tariff_id: {current_id!r}")
    current = book[current_id]

    profile = load_profiles()["typical"]
    customer = Customer(
        id="AD-HOC",
        name="Ad-hoc Customer",
        meter_type=params.meter_type,
        half_hourly_consent=params.half_hourly_consent,
        payment_method=params.payment_method,
        current_tariff_id=current_id,
        current_tariff_end_date=params.current_tariff_end_date,
        usage=Usage(
            electricity_kwh=Decimal("0"),
            gas_kwh=Decimal("0") if params.has_gas else None,
            profile=profile,
        ),
    )

    reasons = () if target.id == current.id else tuple(ineligibility_reasons(customer, target))
    ref_date = params.as_of or date.today()
    fee = Decimal("0.00") if target.id == current.id else exit_fee_gbp(customer, current, ref_date)

    return CheckEligibilityOutput(
        tariff_id=target.id,
        tariff_name=target.name,
        eligible=not reasons,
        ineligibility_reasons=reasons,
        exit_fee_gbp=fee,
    )


def check_tariff_eligibility(
    tariff_id: str,
    meter_type: str,
    payment_method: str,
    half_hourly_consent: bool = False,
    has_gas: bool = True,
    current_tariff_id: str | None = None,
    current_tariff_end_date: str | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Check whether a customer can switch to ``tariff_id`` and compute any exit fee.

    Args:
        tariff_id: Target tariff identifier (e.g. 'BW-TOU', 'BW-FIX12').
        meter_type: Customer's meter type ('single_rate', 'economy7', or 'smart').
        payment_method: Payment method ('direct_debit' or 'on_receipt').
        half_hourly_consent: Whether the customer granted half-hourly smart meter consent.
        has_gas: Whether the customer has a mains gas supply.
        current_tariff_id: Optional current tariff id for exit fee calculation.
        current_tariff_end_date: Optional current fix end date (YYYY-MM-DD).
        as_of: Optional evaluation date (YYYY-MM-DD); defaults to today.
    """
    params = CheckEligibilityInput(
        tariff_id=tariff_id,
        meter_type=MeterType(meter_type),
        payment_method=PaymentMethod(payment_method),
        half_hourly_consent=half_hourly_consent,
        has_gas=has_gas,
        current_tariff_id=current_tariff_id,
        current_tariff_end_date=(
            date.fromisoformat(current_tariff_end_date) if current_tariff_end_date else None
        ),
        as_of=date.fromisoformat(as_of) if as_of else None,
    )
    return run_check_eligibility(params).model_dump(mode="json")
