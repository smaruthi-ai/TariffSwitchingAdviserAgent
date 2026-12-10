from datetime import date
from decimal import Decimal

import pytest

from tariff_adviser.data import (
    ElectricityMeterCategory,
    HouseholdSize,
    TdcvVintage,
    get_actual_meter_usage,
    get_ofgem_tdcv,
    load_personas,
    load_profiles,
    load_tariff_book,
    lookup_desnz_postcode,
    normalize_postcode,
)
from tariff_adviser.data.meters import list_synthetic_meters
from tariff_adviser.engine.models import MeterType


def test_fixtures_shape():
    assert len(load_personas()) == 20
    assert len(load_tariff_book()) == 4
    assert {"flat", "typical"} <= set(load_profiles())


def test_normalize_postcode():
    assert normalize_postcode("ab10 1au") == ("AB10 1AU", "AB10")
    assert normalize_postcode("m1") == ("M1", "M1")
    with pytest.raises(ValueError):
        normalize_postcode("not a postcode")


def test_desnz_exact_postcode_match():
    r = lookup_desnz_postcode("AB10 1AU")
    assert r.electricity is not None
    assert r.electricity.median_cons_kwh > 0


def test_desnz_outcode_fallback():
    r = lookup_desnz_postcode("AB10")
    assert r.electricity is not None
    assert r.electricity.median_cons_kwh > 0


@pytest.mark.parametrize("cat", list(ElectricityMeterCategory))
def test_desnz_meter_categories(cat):
    assert lookup_desnz_postcode("AB10 1AU", meter_category=cat) is not None


def test_ofgem_tdcv_all_combinations_positive():
    for size in HouseholdSize:
        for meter in (MeterType.SINGLE_RATE, MeterType.ECONOMY7, MeterType.SMART):
            e = get_ofgem_tdcv(household_size=size, meter_type=meter, has_gas=True)
            assert e.electricity_kwh > 0
            assert e.gas_kwh is not None and e.gas_kwh > 0


def test_ofgem_no_gas_and_vintage():
    e = get_ofgem_tdcv(household_size=HouseholdSize.LOW, meter_type=MeterType.SINGLE_RATE, has_gas=False)
    assert e.gas_kwh is None
    new = get_ofgem_tdcv(household_size=HouseholdSize.LOW, meter_type=MeterType.SINGLE_RATE,
                         has_gas=True, as_of=date(2026, 8, 1))
    old = get_ofgem_tdcv(household_size=HouseholdSize.LOW, meter_type=MeterType.SINGLE_RATE,
                         has_gas=True, as_of=date(2025, 1, 1))
    assert new.electricity_kwh != old.electricity_kwh
    assert TdcvVintage.Y2026 != TdcvVintage.Y2023


def test_every_persona_has_meter_data_summing_to_annual():
    personas = load_personas()
    for cid, c in personas.items():
        m = get_actual_meter_usage(customer_id=cid)
        assert m.electricity_kwh == c.usage.electricity_kwh
        assert sum((r.electricity_kwh for r in m.monthly_readings), Decimal(0)) == m.electricity_kwh


def test_meter_lookup_by_mpan_and_errors():
    first = list_synthetic_meters()[0]
    assert len(list_synthetic_meters()) == 20
    by_mpan = get_actual_meter_usage(mpan=str(first["mpan"]))
    assert by_mpan.customer_id == first["customer_id"]
    with pytest.raises((KeyError, ValueError, Exception), match="."):
        get_actual_meter_usage(customer_id="NOPE")
    with pytest.raises((KeyError, ValueError, Exception), match="."):
        get_actual_meter_usage()


def test_half_hourly_only_with_consent():
    for cid, c in load_personas().items():
        m = get_actual_meter_usage(customer_id=cid)
        if c.meter_type == MeterType.SMART and c.half_hourly_consent:
            assert len(m.half_hourly_slots) == 48
        else:
            assert not m.half_hourly_slots
