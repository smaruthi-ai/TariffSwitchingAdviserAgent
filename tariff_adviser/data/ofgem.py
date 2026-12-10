"""Ofgem Typical Domestic Consumption Values (TDCVs).

Provides official Ofgem benchmark annual kWh figures by household size
(low / medium / high), electricity profile class (Profile Class 1 standard /
single-rate vs Profile Class 2 Economy 7 / multi-rate), and gas supply.

Includes both the 2026 TDCVs (effective 1 July 2026) and the 2023 TDCVs
(effective 1 October 2023 to 30 June 2026).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from tariff_adviser.engine.models import MeterType

TDCV_2026_EFFECTIVE_DATE = date(2026, 7, 1)


class HouseholdSize(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TdcvVintage(StrEnum):
    Y2023 = "2023"
    Y2026 = "2026"


_HOUSEHOLD_DESCRIPTIONS: dict[HouseholdSize, str] = {
    HouseholdSize.LOW: "1-2 bedroom flat / 1-2 people",
    HouseholdSize.MEDIUM: "2-3 bedroom house / 2-3 people",
    HouseholdSize.HIGH: "4+ bedroom house / 4+ people",
}

# (vintage, profile_class, household_size) -> kWh/year
_ELECTRICITY_TDCV: dict[tuple[TdcvVintage, int, HouseholdSize], Decimal] = {
    # 2026 TDCVs (effective 1 July 2026)
    (TdcvVintage.Y2026, 1, HouseholdSize.LOW): Decimal("1600"),
    (TdcvVintage.Y2026, 1, HouseholdSize.MEDIUM): Decimal("2500"),
    (TdcvVintage.Y2026, 1, HouseholdSize.HIGH): Decimal("3800"),
    (TdcvVintage.Y2026, 2, HouseholdSize.LOW): Decimal("1900"),
    (TdcvVintage.Y2026, 2, HouseholdSize.MEDIUM): Decimal("3400"),
    (TdcvVintage.Y2026, 2, HouseholdSize.HIGH): Decimal("6100"),
    # 2023 TDCVs (effective 1 Oct 2023 - 30 Jun 2026)
    (TdcvVintage.Y2023, 1, HouseholdSize.LOW): Decimal("1800"),
    (TdcvVintage.Y2023, 1, HouseholdSize.MEDIUM): Decimal("2700"),
    (TdcvVintage.Y2023, 1, HouseholdSize.HIGH): Decimal("4100"),
    (TdcvVintage.Y2023, 2, HouseholdSize.LOW): Decimal("2200"),
    (TdcvVintage.Y2023, 2, HouseholdSize.MEDIUM): Decimal("3900"),
    (TdcvVintage.Y2023, 2, HouseholdSize.HIGH): Decimal("7100"),
}

_GAS_TDCV: dict[tuple[TdcvVintage, HouseholdSize], Decimal] = {
    (TdcvVintage.Y2026, HouseholdSize.LOW): Decimal("6000"),
    (TdcvVintage.Y2026, HouseholdSize.MEDIUM): Decimal("9500"),
    (TdcvVintage.Y2026, HouseholdSize.HIGH): Decimal("14000"),
    (TdcvVintage.Y2023, HouseholdSize.LOW): Decimal("7500"),
    (TdcvVintage.Y2023, HouseholdSize.MEDIUM): Decimal("11500"),
    (TdcvVintage.Y2023, HouseholdSize.HIGH): Decimal("17000"),
}


class TdcvEstimate(BaseModel):
    """Ofgem Typical Domestic Consumption Value benchmark."""

    model_config = ConfigDict(frozen=True)

    vintage: TdcvVintage
    household_size: HouseholdSize
    household_guide: str
    meter_type: MeterType
    profile_class: int = Field(ge=1, le=2)
    electricity_kwh: Decimal = Field(ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)
    source: str


def profile_class_for_meter(meter_type: MeterType) -> int:
    """Profile Class 2 for Economy 7 multi-rate meters, Profile Class 1 otherwise."""
    return 2 if meter_type == MeterType.ECONOMY7 else 1


def tdcv_vintage_for_date(as_of: date | None = None) -> TdcvVintage:
    ref = as_of or date.today()
    return TdcvVintage.Y2026 if ref >= TDCV_2026_EFFECTIVE_DATE else TdcvVintage.Y2023


def get_ofgem_tdcv(
    *,
    household_size: HouseholdSize | str = HouseholdSize.MEDIUM,
    meter_type: MeterType | str = MeterType.SINGLE_RATE,
    has_gas: bool = True,
    vintage: TdcvVintage | str | None = None,
    as_of: date | None = None,
) -> TdcvEstimate:
    """Return official Ofgem TDCV kWh values for the given household and meter."""
    size = HouseholdSize(household_size)
    meter = MeterType(meter_type)
    resolved_vintage = TdcvVintage(vintage) if vintage is not None else tdcv_vintage_for_date(as_of)
    pclass = profile_class_for_meter(meter)

    elec_kwh = _ELECTRICITY_TDCV[(resolved_vintage, pclass, size)]
    gas_kwh = _GAS_TDCV[(resolved_vintage, size)] if has_gas else None

    return TdcvEstimate(
        vintage=resolved_vintage,
        household_size=size,
        household_guide=_HOUSEHOLD_DESCRIPTIONS[size],
        meter_type=meter,
        profile_class=pclass,
        electricity_kwh=elec_kwh,
        gas_kwh=gas_kwh,
        source=f"Ofgem Typical Domestic Consumption Values ({resolved_vintage.value})",
    )
