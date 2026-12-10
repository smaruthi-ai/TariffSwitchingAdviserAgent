"""``uk-energy-usage-mcp`` — FastMCP server for UK domestic energy usage estimation.

Exposes three complementary data sources used during a tariff-switching journey:
1. Real DESNZ 2024 postcode-level electricity and gas consumption CSVs.
2. Official Ofgem Typical Domestic Consumption Values (TDCVs, 2026 & 2023).
3. Synthetic smart/register meter data for the actual-usage step.
"""

from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal
from typing import Literal

from fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field

from tariff_adviser.data.desnz import (
    DesnzPostcodeUsage,
    ElectricityMeterCategory,
    lookup_desnz_postcode,
)
from tariff_adviser.data.meters import (
    ActualMeterUsage,
    list_synthetic_meters,
)
from tariff_adviser.data.meters import (
    get_actual_meter_usage as load_actual_meter_usage,
)
from tariff_adviser.data.ofgem import (
    HouseholdSize,
    TdcvEstimate,
    TdcvVintage,
)
from tariff_adviser.data.ofgem import (
    get_ofgem_tdcv as load_ofgem_tdcv,
)
from tariff_adviser.engine.models import MeterType


class UsageEstimateResponse(BaseModel):
    """Resolved annual energy usage suitable for feeding into the costing engine."""

    model_config = ConfigDict(frozen=True)

    source_kind: Literal["actual_meter", "desnz_postcode", "ofgem_tdcv"]
    source_detail: str
    electricity_kwh: Decimal = Field(ge=0)
    gas_kwh: Decimal | None = Field(default=None, ge=0)
    profile_id: str
    meter_type: MeterType
    half_hourly_consent: bool
    note: str = ""


class MeterAccountSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    customer_id: str
    customer_name: str
    mpan: str
    mprn: str | None = None
    meter_type: MeterType
    half_hourly_consent: bool


def _default_profile_for_meter(meter_type: MeterType) -> str:
    if meter_type == MeterType.ECONOMY7:
        return "storage_heating"
    return "typical"


def create_server() -> FastMCP:
    """Create and configure the ``uk-energy-usage-mcp`` FastMCP instance."""
    server = FastMCP(
        name="uk-energy-usage-mcp",
        version="0.1.0",
        instructions=(
            "Provides UK domestic electricity and gas consumption estimates from DESNZ 2024 "
            "postcode statistics, Ofgem Typical Domestic Consumption Values (TDCVs), and "
            "synthetic smart/register meter records for the actual-usage step."
        ),
    )

    @server.tool()
    def lookup_postcode_usage(
        postcode: str,
        meter_category: ElectricityMeterCategory = ElectricityMeterCategory.ALL,
    ) -> DesnzPostcodeUsage:
        """Look up real DESNZ 2024 domestic electricity and gas consumption for a GB postcode.

        Matches the exact full postcode when available and falls back to the DESNZ
        ``All postcodes`` outcode summary otherwise.

        Args:
            postcode: Full UK postcode (e.g. 'SW1A 1AA') or outcode (e.g. 'M1').
            meter_category: Electricity meter table to query: 'all', 'standard', or 'economy7'.
        """
        return lookup_desnz_postcode(postcode, meter_category=meter_category)

    @server.tool()
    def get_ofgem_typical_usage(
        household_size: HouseholdSize = HouseholdSize.MEDIUM,
        meter_type: MeterType = MeterType.SINGLE_RATE,
        has_gas: bool = True,
        as_of: str | None = None,
    ) -> TdcvEstimate:
        """Return official Ofgem Typical Domestic Consumption Values (TDCVs) in kWh/year.

        Args:
            household_size: 'low' (1-2 bed flat), 'medium' (2-3 bed house), or 'high' (4+ bed house).
            meter_type: 'single_rate', 'smart' (Profile Class 1) or 'economy7' (Profile Class 2).
            has_gas: Whether the household has mains gas supply.
            as_of: Optional ISO date (YYYY-MM-DD); selects 2026 TDCVs from 2026-07-01 onwards.
        """
        ref_date = date.fromisoformat(as_of) if as_of else None
        return load_ofgem_tdcv(
            household_size=household_size,
            meter_type=meter_type,
            has_gas=has_gas,
            as_of=ref_date,
        )

    @server.tool()
    def get_actual_meter_usage(
        customer_id: str | None = None,
        mpan: str | None = None,
        include_half_hourly: bool = True,
    ) -> ActualMeterUsage:
        """Retrieve synthetic actual meter readings for the actual-usage step.

        Supply either ``customer_id`` (e.g. 'P07') or 13-digit ``mpan``. Half-hourly 48-slot
        data is returned only for smart meters with ``half_hourly_consent=True``.
        """
        return load_actual_meter_usage(
            customer_id=customer_id,
            mpan=mpan,
            include_half_hourly=include_half_hourly,
        )

    @server.tool()
    def list_meter_accounts() -> list[MeterAccountSummary]:
        """List synthetic customer meter accounts (customer_id, MPAN, MPRN, meter_type)."""
        return [MeterAccountSummary.model_validate(item) for item in list_synthetic_meters()]

    @server.tool()
    def estimate_customer_usage(
        customer_id: str | None = None,
        mpan: str | None = None,
        postcode: str | None = None,
        household_size: HouseholdSize = HouseholdSize.MEDIUM,
        meter_type: MeterType = MeterType.SINGLE_RATE,
        has_gas: bool = True,
        prefer_median: bool = True,
        as_of: str | None = None,
    ) -> UsageEstimateResponse:
        """Resolve annual kWh usage using the best available data source in priority order.

        Priority order:
        1. Actual synthetic meter data (if ``customer_id`` or ``mpan`` is supplied).
        2. Real DESNZ 2024 postcode/outcode statistics (if ``postcode`` is supplied and found).
        3. Official Ofgem TDCV benchmark for ``household_size`` and ``meter_type``.
        """
        if customer_id is not None or mpan is not None:
            actual = load_actual_meter_usage(customer_id=customer_id, mpan=mpan, include_half_hourly=True)
            return UsageEstimateResponse(
                source_kind="actual_meter",
                source_detail=f"{actual.source} ({actual.customer_id}, MPAN {actual.mpan})",
                electricity_kwh=actual.electricity_kwh,
                gas_kwh=actual.gas_kwh,
                profile_id=actual.profile_id or _default_profile_for_meter(actual.meter_type),
                meter_type=actual.meter_type,
                half_hourly_consent=actual.half_hourly_consent,
                note=actual.note,
            )

        if postcode is not None:
            cat = (
                ElectricityMeterCategory.ECONOMY7
                if meter_type == MeterType.ECONOMY7
                else ElectricityMeterCategory.STANDARD
                if meter_type == MeterType.SINGLE_RATE
                else ElectricityMeterCategory.ALL
            )
            desnz = lookup_desnz_postcode(postcode, meter_category=cat)
            if desnz.electricity is not None:
                elec_kwh = (
                    desnz.electricity.median_cons_kwh if prefer_median else desnz.electricity.mean_cons_kwh
                )
                gas_kwh: Decimal | None = None
                note = f"Matched DESNZ {desnz.electricity.match_level} {desnz.electricity.postcode}"
                if has_gas:
                    if desnz.gas is not None:
                        gas_kwh = desnz.gas.median_cons_kwh if prefer_median else desnz.gas.mean_cons_kwh
                    else:
                        tdcv_fallback = load_ofgem_tdcv(
                            household_size=household_size,
                            meter_type=meter_type,
                            has_gas=True,
                            as_of=date.fromisoformat(as_of) if as_of else None,
                        )
                        gas_kwh = tdcv_fallback.gas_kwh
                        note += "; gas missing in DESNZ for postcode so used Ofgem TDCV fallback"
                return UsageEstimateResponse(
                    source_kind="desnz_postcode",
                    source_detail=f"{desnz.source} ({desnz.normalized_postcode})",
                    electricity_kwh=elec_kwh,
                    gas_kwh=gas_kwh,
                    profile_id=_default_profile_for_meter(meter_type),
                    meter_type=meter_type,
                    half_hourly_consent=False,
                    note=note,
                )

        tdcv = load_ofgem_tdcv(
            household_size=household_size,
            meter_type=meter_type,
            has_gas=has_gas,
            as_of=date.fromisoformat(as_of) if as_of else None,
        )
        return UsageEstimateResponse(
            source_kind="ofgem_tdcv",
            source_detail=f"{tdcv.source} ({tdcv.household_size}, Profile Class {tdcv.profile_class})",
            electricity_kwh=tdcv.electricity_kwh,
            gas_kwh=tdcv.gas_kwh,
            profile_id=_default_profile_for_meter(meter_type),
            meter_type=meter_type,
            half_hourly_consent=False,
            note=tdcv.household_guide,
        )

    @server.resource("usage://ofgem/tdcv")
    def ofgem_tdcv_resource() -> dict[str, list[dict]]:
        """Reference table of all Ofgem 2026 and 2023 TDCVs."""
        rows: list[dict] = []
        for vintage in (TdcvVintage.Y2026, TdcvVintage.Y2023):
            for meter in (MeterType.SINGLE_RATE, MeterType.ECONOMY7):
                for size in HouseholdSize:
                    rows.append(
                        load_ofgem_tdcv(
                            household_size=size,
                            meter_type=meter,
                            has_gas=True,
                            vintage=vintage,
                        ).model_dump(mode="json")
                    )
        return {"tdcvs": rows}

    return server


mcp = create_server()


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the uk-energy-usage-mcp FastMCP server")
    ap.add_argument(
        "--transport",
        choices=["stdio", "http", "streamable-http", "sse"],
        default="stdio",
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8001)
    args = ap.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
