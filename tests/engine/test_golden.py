"""Hand-calculated examples. If one of these fails, the engine is wrong, not the test.

Working is shown in the comments so a reviewer can check it with a calculator.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tariff_adviser.data.fixtures import load_personas, load_profiles, load_tariff_book
from tariff_adviser.engine import annual_cost, ineligibility_reasons, rank_tariffs
from tariff_adviser.engine.models import ConsumptionProfile, ElectricityRates, RateBand, Usage

BOOK = {t.id: t for t in load_tariff_book()}
PERSONAS = load_personas()
AS_OF = date(2026, 12, 8)


def test_fixtures_load():
    assert len(PERSONAS) == 20
    assert set(BOOK) == {"BW-DEFAULT", "BW-FIX12", "BW-E7", "BW-TOU"}
    assert all(p.current_tariff_id in BOOK for p in PERSONAS.values())


def test_p01_on_default_tariff():
    # Electricity: 51.00p x 365 = 18,615p; 2,700 kWh x 24.50p = 66,150p
    #   (18,615 + 66,150) x 1.05 = 89,003.25p -> £890.03
    # Gas: 31.00p x 365 = 11,315p; 11,500 kWh x 5.90p = 67,850p
    #   (11,315 + 67,850) x 1.05 = 83,123.25p -> £831.23
    c = annual_cost(PERSONAS["P01"].usage, BOOK["BW-DEFAULT"])
    assert (c.electricity_gbp, c.gas_gbp, c.total_gbp) == (
        Decimal("890.03"),
        Decimal("831.23"),
        Decimal("1721.26"),
    )


def test_economy7_all_night_usage():
    # 3,650 kWh used only in the E7 night window (23:30-06:30, 14 slots).
    # 52.00p x 365 = 18,980p; 3,650 x 14.20p = 51,830p; 70,810p x 1.05 = 74,350.5p -> £743.51 (half-up)
    night = BOOK["BW-E7"].electricity.bands[0]
    weights = tuple(1 if s in night.slots else 0 for s in range(48))
    usage = Usage(electricity_kwh=Decimal("3650"), profile=ConsumptionProfile(id="n", weights=weights))
    c = annual_cost(usage, BOOK["BW-E7"])
    assert c.electricity_gbp == Decimal("743.51")
    assert c.band_kwh == {"night": Decimal("3650.000"), "day": Decimal("0.000")}


def test_time_of_use_flat_profile_split():
    # Flat profile: off-peak 14/48, peak 6/48, standard 28/48 of 4,800 kWh = 1,400 / 600 / 2,800 kWh
    # 51p x 365 = 18,615; 1,400 x 12.5 = 17,500; 600 x 38 = 22,800; 2,800 x 25.2 = 70,560
    # total 129,475p x 1.05 = 135,948.75p -> £1,359.49
    usage = Usage(electricity_kwh=Decimal("4800"), profile=load_profiles()["flat"])
    c = annual_cost(usage, BOOK["BW-TOU"])
    assert c.band_kwh == {
        "off_peak": Decimal("1400.000"),
        "peak": Decimal("600.000"),
        "standard": Decimal("2800.000"),
    }
    assert c.electricity_gbp == Decimal("1359.49")


def test_ev_driver_is_told_time_of_use_is_cheapest():
    r = rank_tariffs(PERSONAS["P07"], BOOK.values(), AS_OF)
    assert r.options[0].tariff_id == "BW-TOU"
    assert r.options[0].saving_vs_current_gbp > 0


def test_pay_on_receipt_single_rate_customer_only_keeps_default():
    r = rank_tariffs(PERSONAS["P03"], BOOK.values(), AS_OF)
    assert [o.tariff_id for o in r.options] == ["BW-DEFAULT"]
    assert {e.tariff_id for e in r.excluded} == {"BW-FIX12", "BW-E7", "BW-TOU"}


def test_exit_fee_applies_mid_term_but_not_near_the_end():
    # P06 fix ends 2027-09-30 -> fee £50 x 2 fuels. P04 ends 2027-01-15 (within 49 days) -> no fee.
    p06 = rank_tariffs(PERSONAS["P06"], BOOK.values(), AS_OF)
    p04 = rank_tariffs(PERSONAS["P04"], BOOK.values(), AS_OF)
    assert {o.exit_fee_gbp for o in p06.options if not o.is_current} == {Decimal("100.00")}
    assert {o.exit_fee_gbp for o in p04.options if not o.is_current} == {Decimal("0.00")}


def test_time_of_use_needs_half_hourly_consent():
    assert "needs consent to half-hourly smart meter data" in ineligibility_reasons(
        PERSONAS["P13"], BOOK["BW-TOU"]
    )


@pytest.mark.parametrize(
    "bands, message",
    [
        ((RateBand(name="a", unit_rate_p=1, slots=frozenset(range(40))),), "uncovered"),
        (
            (
                RateBand(name="a", unit_rate_p=1, slots=frozenset(range(30))),
                RateBand(name="b", unit_rate_p=1, slots=frozenset(range(20, 48))),
            ),
            "overlaps",
        ),
        (
            (
                RateBand(name="a", unit_rate_p=1, slots=frozenset(range(24))),
                RateBand(name="a", unit_rate_p=1, slots=frozenset(range(24, 48))),
            ),
            "unique",
        ),
    ],
)
def test_bands_must_partition_the_day(bands, message):
    with pytest.raises(ValidationError, match=message):
        ElectricityRates(standing_charge_p_day=Decimal("50"), bands=bands)


@pytest.mark.parametrize("slots, message", [(frozenset(), "at least one"), (frozenset({48}), "within")])
def test_band_slots_validated(slots, message):
    with pytest.raises(ValidationError, match=message):
        RateBand(name="x", unit_rate_p=Decimal("1"), slots=slots)


@pytest.mark.parametrize(
    "weights, message",
    [((1,) * 47, "exactly 48"), ((-1,) + (1,) * 47, "non-negative"), ((0,) * 48, "all be zero")],
)
def test_profile_weights_validated(weights, message):
    with pytest.raises(ValidationError, match=message):
        ConsumptionProfile(id="bad", weights=weights)
