"""Data access: DESNZ postcode CSVs, Ofgem TDCVs, synthetic meters, and fixtures."""

from .desnz import (
    DesnzPostcodeUsage,
    ElectricityMeterCategory,
    FuelPostcodeStats,
    lookup_desnz_postcode,
    normalize_postcode,
)
from .fixtures import load_personas, load_profiles, load_tariff_book
from .meters import ActualMeterUsage, HalfHourlySlotUsage, MonthlyReading, get_actual_meter_usage
from .ofgem import HouseholdSize, TdcvEstimate, TdcvVintage, get_ofgem_tdcv

__all__ = [
    "ActualMeterUsage",
    "DesnzPostcodeUsage",
    "ElectricityMeterCategory",
    "FuelPostcodeStats",
    "HalfHourlySlotUsage",
    "HouseholdSize",
    "MonthlyReading",
    "TdcvEstimate",
    "TdcvVintage",
    "get_actual_meter_usage",
    "get_ofgem_tdcv",
    "load_personas",
    "load_profiles",
    "load_tariff_book",
    "lookup_desnz_postcode",
    "normalize_postcode",
]
