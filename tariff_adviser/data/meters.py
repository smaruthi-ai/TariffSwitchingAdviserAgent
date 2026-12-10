"""Synthetic meter data for the actual-usage step.

Builds deterministic, UK-style meter records (MPAN, MPRN, serial numbers,
monthly kWh series, and 48-slot daily half-hourly consumption) on top of the
synthetic personas and profiles in ``synthetic_data/``.

Respects ``half_hourly_consent``: smart meters without consent return total
register readings and withhold the 48-slot half-hourly breakdown.
"""

from __future__ import annotations

import hashlib
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from tariff_adviser.data.fixtures import DATA_DIR, load_personas
from tariff_adviser.engine.models import HALF_HOURS, Customer, MeterType

# Standard UK domestic seasonal weights across Jan..Dec (integers, exact sum = 1200).
_MONTHLY_ELEC_WEIGHTS = (120, 108, 102, 92, 85, 78, 76, 78, 88, 101, 122, 150)
_MONTHLY_GAS_WEIGHTS = (185, 165, 145, 95, 55, 28, 20, 22, 48, 105, 152, 180)
_MONTH_LABELS = (
    "2026-01",
    "2026-02",
    "2026-03",
    "2026-04",
    "2026-05",
    "2026-06",
    "2026-07",
    "2026-08",
    "2026-09",
    "2026-10",
    "2026-11",
    "2026-12",
)


class MonthlyReading(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: str
    electricity_kwh: Decimal = Field(ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)


class HalfHourlySlotUsage(BaseModel):
    model_config = ConfigDict(frozen=True)

    slot: int = Field(ge=0, le=HALF_HOURS - 1)
    start_time: str
    weight: int = Field(ge=0)
    avg_daily_kwh: Decimal = Field(ge=0)
    annual_kwh: Decimal = Field(ge=0)


class ActualMeterUsage(BaseModel):
    """Synthetic actual meter reading summary for a Brightwater Energy customer."""

    model_config = ConfigDict(frozen=True)

    customer_id: str
    customer_name: str
    mpan: str
    mprn: str | None = None
    meter_serial: str
    meter_type: MeterType
    half_hourly_consent: bool
    half_hourly_available: bool
    profile_id: str | None = None
    electricity_kwh: Decimal = Field(ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)
    monthly_readings: tuple[MonthlyReading, ...]
    half_hourly_slots: tuple[HalfHourlySlotUsage, ...] = ()
    note: str = ""
    source: str = "Synthetic Brightwater smart/register meter store"


def _synthetic_mpan(customer_id: str) -> str:
    """Generate a deterministic 13-digit synthetic MPAN (starts with 10..23)."""
    digest = hashlib.sha256(f"mpan:{customer_id}".encode()).hexdigest()
    num = int(digest[:12], 16) % 10**11
    return f"19{num:011d}"


def _synthetic_mprn(customer_id: str) -> str:
    """Generate a deterministic 10-digit synthetic MPRN."""
    digest = hashlib.sha256(f"mprn:{customer_id}".encode()).hexdigest()
    num = int(digest[:10], 16) % 10**9
    return f"8{num:09d}"


def _synthetic_serial(customer_id: str, meter_type: MeterType) -> str:
    prefix = "SMETS2" if meter_type == MeterType.SMART else "REG"
    digest = hashlib.sha256(f"serial:{customer_id}".encode()).hexdigest()[:8].upper()
    return f"{prefix}-{digest}"


def _allocate_exact(total_kwh: Decimal, weights: tuple[int, ...], places: str = "0.01") -> list[Decimal]:
    """Allocate ``total_kwh`` across ``weights`` so the parts sum exactly to ``total_kwh``."""
    total_w = sum(weights)
    allocated = [
        (total_kwh * Decimal(w) / Decimal(total_w)).quantize(Decimal(places), rounding=ROUND_HALF_UP)
        for w in weights
    ]
    remainder = total_kwh.quantize(Decimal(places), rounding=ROUND_HALF_UP) - sum(allocated)
    if remainder != 0:
        peak_idx = max(range(len(weights)), key=lambda i: weights[i])
        allocated[peak_idx] += remainder
    return allocated


def _slot_time(slot: int) -> str:
    hour, half = divmod(slot, 2)
    return f"{hour:02d}:{30 if half else 0:02d}"


def _build_meter_record(customer: Customer, include_half_hourly: bool = True) -> ActualMeterUsage:
    elec_kwh = customer.usage.electricity_kwh
    gas_kwh = customer.usage.gas_kwh

    monthly_elec = _allocate_exact(elec_kwh, _MONTHLY_ELEC_WEIGHTS)
    monthly_gas = _allocate_exact(gas_kwh, _MONTHLY_GAS_WEIGHTS) if gas_kwh is not None else None
    monthly = tuple(
        MonthlyReading(
            month=label,
            electricity_kwh=monthly_elec[i],
            gas_kwh=monthly_gas[i] if monthly_gas is not None else None,
        )
        for i, label in enumerate(_MONTH_LABELS)
    )

    hh_eligible = customer.meter_type == MeterType.SMART and customer.half_hourly_consent
    hh_slots: tuple[HalfHourlySlotUsage, ...] = ()
    note = ""
    if include_half_hourly and hh_eligible:
        weights = customer.usage.profile.weights
        annual_by_slot = _allocate_exact(elec_kwh, weights, places="0.001")
        hh_slots = tuple(
            HalfHourlySlotUsage(
                slot=s,
                start_time=_slot_time(s),
                weight=weights[s],
                avg_daily_kwh=(annual_by_slot[s] / Decimal("365")).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                ),
                annual_kwh=annual_by_slot[s],
            )
            for s in range(HALF_HOURS)
        )
    elif include_half_hourly and customer.meter_type == MeterType.SMART and not customer.half_hourly_consent:
        note = (
            "Smart meter present, but half-hourly data is withheld because half_hourly_consent is False. "
            "Customer can grant consent to unlock time-of-use tariff comparison."
        )
    elif include_half_hourly and customer.meter_type != MeterType.SMART:
        note = f"Half-hourly profile unavailable for {customer.meter_type} meter."

    return ActualMeterUsage(
        customer_id=customer.id,
        customer_name=customer.name,
        mpan=_synthetic_mpan(customer.id),
        mprn=_synthetic_mprn(customer.id) if gas_kwh is not None else None,
        meter_serial=_synthetic_serial(customer.id, customer.meter_type),
        meter_type=customer.meter_type,
        half_hourly_consent=customer.half_hourly_consent,
        half_hourly_available=hh_eligible,
        profile_id=customer.usage.profile.id if hh_eligible else None,
        electricity_kwh=elec_kwh,
        gas_kwh=gas_kwh,
        monthly_readings=monthly,
        half_hourly_slots=hh_slots,
        note=note,
    )


@cache
def _mpan_index(data_dir: Path = DATA_DIR) -> dict[str, str]:
    return {_synthetic_mpan(cid): cid for cid in load_personas(data_dir)}


def get_actual_meter_usage(
    *,
    customer_id: str | None = None,
    mpan: str | None = None,
    include_half_hourly: bool = True,
    data_dir: Path = DATA_DIR,
) -> ActualMeterUsage:
    """Retrieve synthetic actual meter usage by ``customer_id`` or ``mpan``."""
    personas = load_personas(data_dir)
    if customer_id is None and mpan is None:
        raise ValueError("must supply either customer_id or mpan")

    resolved_id = customer_id
    if resolved_id is None and mpan is not None:
        mpan_clean = mpan.strip()
        resolved_id = _mpan_index(data_dir).get(mpan_clean)
        if resolved_id is None:
            raise KeyError(f"unknown MPAN: {mpan!r}")
    assert resolved_id is not None

    if resolved_id not in personas:
        raise KeyError(f"unknown customer_id: {resolved_id!r}")
    customer = personas[resolved_id]
    if mpan is not None and _synthetic_mpan(customer.id) != mpan.strip():
        raise ValueError(f"MPAN {mpan!r} does not match customer {customer.id!r}")

    return _build_meter_record(customer, include_half_hourly=include_half_hourly)


def list_synthetic_meters(data_dir: Path = DATA_DIR) -> list[dict[str, str | bool | None]]:
    """Return summary identifiers (customer_id, name, mpan, mprn, meter_type) for all personas."""
    personas = load_personas(data_dir)
    return [
        {
            "customer_id": c.id,
            "customer_name": c.name,
            "mpan": _synthetic_mpan(c.id),
            "mprn": _synthetic_mprn(c.id) if c.usage.gas_kwh is not None else None,
            "meter_type": str(c.meter_type),
            "half_hourly_consent": c.half_hourly_consent,
        }
        for c in personas.values()
    ]
