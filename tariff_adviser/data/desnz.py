"""Real DESNZ postcode-level domestic electricity and gas consumption CSV loader.

Reads CSV files matching the official Department for Energy Security and Net Zero
(DESNZ) schema:
``Outcode,Postcode,Num_meters,Total_cons_kwh,Mean_cons_kwh,Median_cons_kwh``.

Defaults to the bundled 2024 extract in ``tariff_adviser/data/desnz/`` and also
honours ``DESNZ_DATA_DIR`` so full GOV.UK CSVs can be dropped in without code
changes.
"""

from __future__ import annotations

import csv
import os
import re
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_DESNZ_DIR = Path(__file__).resolve().parent / "desnz"

_UK_POSTCODE_RE = re.compile(r"^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})$")
_UK_OUTCODE_RE = re.compile(r"^([A-Z]{1,2}\d[A-Z\d]?)$")


class ElectricityMeterCategory(StrEnum):
    ALL = "all"
    STANDARD = "standard"
    ECONOMY7 = "economy7"


_ELEC_FILENAMES: dict[ElectricityMeterCategory, str] = {
    ElectricityMeterCategory.ALL: "Postcode_level_all_meters_electricity_2024.csv",
    ElectricityMeterCategory.STANDARD: "Postcode_level_standard_electricity_2024.csv",
    ElectricityMeterCategory.ECONOMY7: "Postcode_level_economy_7_electricity_2024.csv",
}
_GAS_FILENAME = "Postcode_level_gas_2024.csv"


class FuelPostcodeStats(BaseModel):
    """Consumption statistics from one DESNZ CSV row."""

    model_config = ConfigDict(frozen=True)

    outcode: str
    postcode: str
    match_level: Literal["postcode", "outcode"]
    num_meters: int = Field(ge=0)
    total_cons_kwh: Decimal = Field(ge=0)
    mean_cons_kwh: Decimal = Field(ge=0)
    median_cons_kwh: Decimal = Field(ge=0)


class DesnzPostcodeUsage(BaseModel):
    """Combined DESNZ electricity and gas consumption benchmarks for a postcode."""

    model_config = ConfigDict(frozen=True)

    query_postcode: str
    normalized_postcode: str
    outcode: str
    meter_category: ElectricityMeterCategory
    electricity: FuelPostcodeStats | None = None
    gas: FuelPostcodeStats | None = None
    dataset_year: int = 2024
    source: str = "DESNZ Subnational Postcode Consumption Statistics (2024)"


def normalize_postcode(raw: str) -> tuple[str, str]:
    """Return ``(normalized_postcode_or_outcode, outcode)`` for a UK postcode or outcode.

    Raises ``ValueError`` if ``raw`` does not resemble a UK postcode or outcode.
    """
    cleaned = re.sub(r"\s+", "", raw.strip().upper())
    m = _UK_POSTCODE_RE.match(cleaned)
    if m:
        outcode, incode = m.group(1), m.group(2)
        return f"{outcode} {incode}", outcode
    m_out = _UK_OUTCODE_RE.match(cleaned)
    if m_out:
        outcode = m_out.group(1)
        return outcode, outcode
    raise ValueError(f"invalid UK postcode or outcode: {raw!r}")


def _round_kwh(value: str) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@cache
def _load_csv_index(csv_path: Path) -> tuple[dict[str, FuelPostcodeStats], dict[str, FuelPostcodeStats]]:
    """Load a DESNZ CSV into ``(by_full_postcode, by_outcode)`` lookup dicts."""
    if not csv_path.exists():
        raise FileNotFoundError(f"DESNZ CSV not found: {csv_path}")

    by_postcode: dict[str, FuelPostcodeStats] = {}
    by_outcode: dict[str, FuelPostcodeStats] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            outcode = row["Outcode"].strip().upper()
            postcode = row["Postcode"].strip().upper()
            is_outcode = postcode == "ALL POSTCODES"
            stats = FuelPostcodeStats(
                outcode=outcode,
                postcode="All postcodes" if is_outcode else postcode,
                match_level="outcode" if is_outcode else "postcode",
                num_meters=int(row["Num_meters"]),
                total_cons_kwh=_round_kwh(row["Total_cons_kwh"]),
                mean_cons_kwh=_round_kwh(row["Mean_cons_kwh"]),
                median_cons_kwh=_round_kwh(row["Median_cons_kwh"]),
            )
            if is_outcode:
                by_outcode[outcode] = stats
            else:
                by_postcode[postcode] = stats
    return by_postcode, by_outcode


def _resolve_fuel(
    csv_path: Path, normalized: str, outcode: str
) -> FuelPostcodeStats | None:
    by_postcode, by_outcode = _load_csv_index(csv_path)
    if normalized in by_postcode:
        return by_postcode[normalized]
    return by_outcode.get(outcode)


def resolve_desnz_dir(data_dir: Path | None = None) -> Path:
    if data_dir is not None:
        return data_dir
    env_dir = os.environ.get("DESNZ_DATA_DIR")
    return Path(env_dir) if env_dir else DEFAULT_DESNZ_DIR


def lookup_desnz_postcode(
    postcode: str,
    *,
    meter_category: ElectricityMeterCategory | str = ElectricityMeterCategory.ALL,
    data_dir: Path | None = None,
) -> DesnzPostcodeUsage:
    """Look up real DESNZ 2024 electricity and gas statistics for a GB postcode.

    Matches the exact full postcode when present in the CSV, otherwise falls back
    to the DESNZ ``All postcodes`` row for that outcode.
    """
    category = ElectricityMeterCategory(meter_category)
    normalized, outcode = normalize_postcode(postcode)
    base_dir = resolve_desnz_dir(data_dir)

    elec = _resolve_fuel(base_dir / _ELEC_FILENAMES[category], normalized, outcode)
    gas = _resolve_fuel(base_dir / _GAS_FILENAME, normalized, outcode)

    return DesnzPostcodeUsage(
        query_postcode=postcode,
        normalized_postcode=normalized,
        outcode=outcode,
        meter_category=category,
        electricity=elec,
        gas=gas,
    )
