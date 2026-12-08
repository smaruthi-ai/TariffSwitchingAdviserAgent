"""Calculation engine: eligibility, costing, ranking. Pure, deterministic, no I/O, no AI."""

from .costing import CostBreakdown, annual_cost
from .eligibility import exit_fee_gbp, ineligibility_reasons, is_eligible
from .models import (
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
from .ranking import RankedOption, Ranking, rank_tariffs

__all__ = [
    "ConsumptionProfile",
    "CostBreakdown",
    "Customer",
    "ElectricityRates",
    "Eligibility",
    "GasRates",
    "MeterType",
    "PaymentMethod",
    "RankedOption",
    "Ranking",
    "RateBand",
    "Tariff",
    "TariffKind",
    "Usage",
    "annual_cost",
    "exit_fee_gbp",
    "ineligibility_reasons",
    "is_eligible",
    "rank_tariffs",
]
