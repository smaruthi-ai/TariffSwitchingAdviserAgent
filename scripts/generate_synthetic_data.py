"""Generate the synthetic fixtures in ``synthetic_data/``.

Everything here is invented: the supplier ("Brightwater Energy"), the people and the
rates. Rates are illustrative and in the right ballpark for GB in 2026, but they are
NOT the real Ofgem price cap. Re-run with:  uv run python scripts/generate_synthetic_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "synthetic_data"


def slots(start_hh: int, end_hh: int) -> list[int]:
    """Half-hour slots from start (inclusive) to end (exclusive), wrapping midnight."""
    if start_hh <= end_hh:
        return list(range(start_hh, end_hh))
    return list(range(start_hh, 48)) + list(range(0, end_hh))


# ---------------------------------------------------------------------------
# Consumption profiles: 48 integer weights per day (only the ratios matter)
# ---------------------------------------------------------------------------
def _typical() -> list[int]:
    w = [4] * 14 + [6] * 2 + [10] * 4 + [8] * 12 + [14] * 2 + [20] * 8 + [12] * 4 + [6] * 2
    assert len(w) == 48
    return w


def _home_worker() -> list[int]:
    w = _typical()
    for s in range(18, 34):  # 09:00-17:00
        w[s] += 6
    return w


def _ev_overnight() -> list[int]:
    w = _typical()
    for s in range(0, 8):  # 00:00-04:00 charging
        w[s] += 45
    return w


def _storage_heating() -> list[int]:
    w = _typical()
    for s in slots(47, 13):  # 23:30-06:30, the E7 night window
        w[s] += 40
    return w


PROFILES = [
    {"id": "flat", "description": "Even use all day (test baseline)", "weights": [10] * 48},
    {"id": "typical", "description": "Typical home, evening peak", "weights": _typical()},
    {"id": "home_worker", "description": "Someone at home in the daytime", "weights": _home_worker()},
    {"id": "ev_overnight", "description": "EV charged 00:00-04:00", "weights": _ev_overnight()},
    {"id": "storage_heating", "description": "Night storage heaters", "weights": _storage_heating()},
]

# ---------------------------------------------------------------------------
# Tariff book (unit rates and standing charges in pence, excluding VAT)
# ---------------------------------------------------------------------------
GAS_STANDARD = {"standing_charge_p_day": "31.00", "unit_rate_p": "5.90"}
ALL_DAY = slots(0, 48)

TARIFFS = [
    {
        "id": "BW-DEFAULT",
        "name": "Brightwater Standard Variable (price-cap default)",
        "kind": "default",
        "electricity": {
            "standing_charge_p_day": "51.00",
            "bands": [{"name": "all_day", "unit_rate_p": "24.50", "slots": ALL_DAY}],
        },
        "gas": GAS_STANDARD,
    },
    {
        "id": "BW-FIX12",
        "name": "Brightwater Fixed 12 Months",
        "kind": "fixed",
        "term_months": 12,
        "exit_fee_per_fuel_gbp": "50.00",
        "electricity": {
            "standing_charge_p_day": "51.00",
            "bands": [{"name": "all_day", "unit_rate_p": "22.90", "slots": ALL_DAY}],
        },
        "gas": {"standing_charge_p_day": "31.00", "unit_rate_p": "5.40"},
        "eligibility": {"payment_methods": ["direct_debit"]},
    },
    {
        "id": "BW-E7",
        "name": "Brightwater Economy 7",
        "kind": "economy7",
        "electricity": {
            "standing_charge_p_day": "52.00",
            "bands": [
                {"name": "night", "unit_rate_p": "14.20", "slots": slots(47, 13)},  # 23:30-06:30
                {"name": "day", "unit_rate_p": "29.80", "slots": slots(13, 47)},
            ],
        },
        "gas": GAS_STANDARD,
        "eligibility": {"meter_types": ["economy7", "smart"]},
    },
    {
        "id": "BW-TOU",
        "name": "Brightwater Smart Time-of-Use",
        "kind": "time_of_use",
        "electricity": {
            "standing_charge_p_day": "51.00",
            "bands": [
                {"name": "off_peak", "unit_rate_p": "12.50", "slots": slots(0, 14)},  # 00:00-07:00
                {"name": "peak", "unit_rate_p": "38.00", "slots": slots(32, 38)},  # 16:00-19:00
                {"name": "standard", "unit_rate_p": "25.20", "slots": slots(14, 32) + slots(38, 48)},
            ],
        },
        "gas": GAS_STANDARD,
        "eligibility": {
            "meter_types": ["smart"],
            "payment_methods": ["direct_debit"],
            "requires_half_hourly_consent": True,
        },
    },
]

# ---------------------------------------------------------------------------
# 20 personas. Columns:
# id, name, meter, hh_consent, payment, current tariff, fix end date, PSR, elec kWh, gas kWh, profile
# ---------------------------------------------------------------------------
_P = [
    ("P01", "Ada Fernsby", "smart", True, "direct_debit", "BW-DEFAULT", None, False, "2700", "11500", "typical"),
    ("P02", "Bram Holloway", "smart", True, "direct_debit", "BW-DEFAULT", None, False, "4800", "12000", "ev_overnight"),
    ("P03", "Cerys Pennant", "single_rate", False, "on_receipt", "BW-DEFAULT", None, True, "1800", "8000", "typical"),
    ("P04", "Dev Achari", "smart", False, "direct_debit", "BW-FIX12", "2027-01-15", False, "3100", "13500", "home_worker"),
    ("P05", "Elin Marrow", "economy7", False, "direct_debit", "BW-E7", None, False, "6500", None, "storage_heating"),
    ("P06", "Femi Okonta", "smart", True, "direct_debit", "BW-FIX12", "2027-09-30", False, "2900", "11000", "typical"),
    ("P07", "Greta Lindqvist", "smart", True, "direct_debit", "BW-DEFAULT", None, False, "7200", None, "ev_overnight"),
    ("P08", "Hamish Doyle", "single_rate", False, "direct_debit", "BW-DEFAULT", None, False, "2200", "9000", "flat"),
    ("P09", "Ines Varga", "economy7", False, "on_receipt", "BW-E7", None, True, "4200", None, "typical"),
    ("P10", "Jonah Pike", "smart", True, "on_receipt", "BW-DEFAULT", None, False, "3400", "14000", "home_worker"),
    ("P11", "Kaveri Nair", "smart", True, "direct_debit", "BW-DEFAULT", None, False, "1500", "6000", "typical"),
    ("P12", "Leo Brannigan", "smart", True, "direct_debit", "BW-FIX12", "2026-12-20", False, "3800", "16000", "typical"),
    ("P13", "Mira Szabo", "smart", False, "direct_debit", "BW-DEFAULT", None, True, "2600", "12500", "home_worker"),
    ("P14", "Noel Ashcroft", "economy7", False, "direct_debit", "BW-E7", None, False, "3000", "10000", "typical"),
    ("P15", "Orla Quinlan", "smart", True, "direct_debit", "BW-E7", None, False, "8000", None, "storage_heating"),
    ("P16", "Priya Ramsden", "single_rate", False, "on_receipt", "BW-DEFAULT", None, False, "4100", "18000", "home_worker"),
    ("P17", "Quentin Hale", "smart", True, "direct_debit", "BW-DEFAULT", None, False, "5500", None, "ev_overnight"),
    ("P18", "Rosa Tamberlane", "smart", True, "direct_debit", "BW-FIX12", "2027-05-31", True, "2000", "9500", "flat"),
    ("P19", "Sami Kettering", "single_rate", False, "direct_debit", "BW-FIX12", "2027-03-01", False, "3300", "12000", "typical"),
    ("P20", "Tilly Okafor", "smart", True, "direct_debit", "BW-DEFAULT", None, False, "900", None, "flat"),
]

PERSONAS = [
    {
        "id": pid,
        "name": name,
        "meter_type": meter,
        "half_hourly_consent": hh,
        "payment_method": pay,
        "current_tariff_id": tariff,
        "current_tariff_end_date": end,
        "priority_services_register": psr,
        "usage": {"electricity_kwh": elec, "gas_kwh": gas, "profile_id": profile},
    }
    for (pid, name, meter, hh, pay, tariff, end, psr, elec, gas, profile) in _P
]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, data in [("profiles", PROFILES), ("tariffs", TARIFFS), ("personas", PERSONAS)]:
        (OUT / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
        print(f"wrote {len(data)} {name}")


if __name__ == "__main__":
    main()
