import pytest
from pydantic import ValidationError

from tariff_adviser.tools import (
    TOOL_FUNCTIONS,
    ActualMeterUsageInput,
    RankTariffsInput,
    build_adk_tools,
    calculate_tariff_cost,
    check_tariff_eligibility,
    get_customer_meter_usage,
    get_customer_profile,
    get_ofgem_typical_usage,
    list_tariffs,
    list_usage_profiles,
    lookup_postcode_usage,
    rank_customer_tariffs,
)


def test_all_tools_wrapped_for_adk():
    tools = build_adk_tools()
    assert len(tools) == len(TOOL_FUNCTIONS) == 9
    assert len({t.name for t in tools}) == 9


def test_list_tariffs():
    assert list_tariffs()["count"] == 4
    only = list_tariffs(kind="fixed")
    assert only["count"] == 1
    assert only["tariffs"][0]["kind"] == "fixed"


def test_calculate_cost():
    r = calculate_tariff_cost("BW-DEFAULT", 2700, 11500)
    assert float(r["total_gbp"]) > 0
    with pytest.raises(KeyError):
        calculate_tariff_cost("NOPE", 100)
    with pytest.raises(KeyError):
        calculate_tariff_cost("BW-DEFAULT", 100, profile_id="nope")


def test_rank_by_customer_and_explicit():
    r = rank_customer_tariffs(customer_id="P01")
    assert r["customer_id"] == "P01"
    assert r["options"]
    explicit = rank_customer_tariffs(
        meter_type="single_rate", payment_method="direct_debit",
        current_tariff_id="BW-DEFAULT", electricity_kwh=2700, has_gas=False,
    )
    assert explicit["recommended_tariff_id"]
    with pytest.raises(ValidationError):
        RankTariffsInput(meter_type="single_rate")


def test_eligibility():
    r = check_tariff_eligibility("BW-FIX12", "single_rate", "direct_debit")
    assert "eligible" in r
    r2 = check_tariff_eligibility("BW-TOU", "single_rate", "direct_debit")
    assert r2["eligible"] is False


def test_usage_tools_and_state_capture():
    class Ctx:
        state: dict = {}

    ctx = Ctx()
    assert get_customer_profile("P01", tool_context=ctx)["customer_id"] == "P01"
    assert "customer_profile" in ctx.state
    assert get_customer_meter_usage(customer_id="P01", tool_context=ctx)["customer_id"] == "P01"
    assert lookup_postcode_usage("AB10 1AU", tool_context=ctx)["electricity"]
    assert get_ofgem_typical_usage(tool_context=ctx)["electricity_kwh"]
    assert {"last_meter_usage", "last_postcode_usage", "last_ofgem_tdcv"} <= set(ctx.state)
    with pytest.raises(KeyError):
        get_customer_profile("ZZ")
    with pytest.raises(ValidationError):
        ActualMeterUsageInput()
    assert len(list_usage_profiles()["profiles"]) == 5
