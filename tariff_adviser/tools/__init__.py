"""Agent tools: one module per tool, Pydantic input and output models. (Week 2)"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from google.adk.tools import FunctionTool

from .costing import CalculateCostInput, CalculateCostOutput, calculate_tariff_cost, run_calculate_cost
from .eligibility import (
    CheckEligibilityInput,
    CheckEligibilityOutput,
    check_tariff_eligibility,
    run_check_eligibility,
)
from .ranking import RankTariffsInput, RankTariffsOutput, rank_customer_tariffs, run_rank_tariffs
from .tariffs import ListTariffsInput, ListTariffsOutput, TariffSummary, list_tariffs, run_list_tariffs
from .usage import (
    ActualMeterUsageInput,
    CustomerProfileInput,
    CustomerProfileOutput,
    ListUsageProfilesOutput,
    OfgemUsageInput,
    PostcodeUsageInput,
    UsageProfileInfo,
    get_customer_meter_usage,
    get_customer_profile,
    get_ofgem_typical_usage,
    list_usage_profiles,
    lookup_postcode_usage,
    run_get_customer_meter_usage,
    run_get_customer_profile,
    run_get_ofgem_typical_usage,
    run_lookup_postcode_usage,
)

TOOL_FUNCTIONS: tuple[Callable[..., dict[str, Any]], ...] = (
    list_tariffs,
    check_tariff_eligibility,
    calculate_tariff_cost,
    rank_customer_tariffs,
    lookup_postcode_usage,
    get_ofgem_typical_usage,
    get_customer_meter_usage,
    get_customer_profile,
    list_usage_profiles,
)


def build_adk_tools() -> list[FunctionTool]:
    """Wrap all engine and energy-usage functions as Google ADK ``FunctionTool`` instances."""
    return [FunctionTool(fn) for fn in TOOL_FUNCTIONS]


__all__ = [
    "ActualMeterUsageInput",
    "CalculateCostInput",
    "CalculateCostOutput",
    "CheckEligibilityInput",
    "CheckEligibilityOutput",
    "CustomerProfileInput",
    "CustomerProfileOutput",
    "ListTariffsInput",
    "ListTariffsOutput",
    "ListUsageProfilesOutput",
    "OfgemUsageInput",
    "PostcodeUsageInput",
    "RankTariffsInput",
    "RankTariffsOutput",
    "TOOL_FUNCTIONS",
    "TariffSummary",
    "UsageProfileInfo",
    "build_adk_tools",
    "calculate_tariff_cost",
    "check_tariff_eligibility",
    "get_customer_meter_usage",
    "get_customer_profile",
    "get_ofgem_typical_usage",
    "list_tariffs",
    "list_usage_profiles",
    "lookup_postcode_usage",
    "rank_customer_tariffs",
    "run_calculate_cost",
    "run_check_eligibility",
    "run_get_customer_meter_usage",
    "run_get_customer_profile",
    "run_get_ofgem_typical_usage",
    "run_list_tariffs",
    "run_lookup_postcode_usage",
    "run_rank_tariffs",
]
