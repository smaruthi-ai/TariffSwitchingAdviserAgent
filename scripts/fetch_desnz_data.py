"""Fetch and extract real DESNZ 2024 postcode-level energy consumption CSVs.

Downloads the official Department for Energy Security and Net Zero (DESNZ) 2024
postcode-level electricity and gas CSVs from GOV.UK and writes compact CSVs into
``tariff_adviser/data/desnz/`` containing:

1. Every ``All postcodes`` outcode summary row across Great Britain (~2,900 outcodes).
2. All individual postcode rows for a representative set of GB outcodes across
   England, Scotland, and Wales.

Pass ``--full`` to retain every row from the full GOV.UK CSVs (~160 MB+ total)
into a target directory without filtering.

Re-run with:
    uv run python scripts/fetch_desnz_data.py
"""

from __future__ import annotations

import argparse
import csv
import io
import urllib.request
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "tariff_adviser" / "data" / "desnz"

DESNZ_2024_URLS: dict[str, str] = {
    "Postcode_level_all_meters_electricity_2024.csv": (
        "https://assets.publishing.service.gov.uk/media/"
        "694282a1fdbd8404f9e1f1da/Postcode_level_all_meters_electricity_2024.csv"
    ),
    "Postcode_level_standard_electricity_2024.csv": (
        "https://assets.publishing.service.gov.uk/media/"
        "6942838c143d960161547d53/Postcode_level_standard_electricity_2024.csv"
    ),
    "Postcode_level_economy_7_electricity_2024.csv": (
        "https://assets.publishing.service.gov.uk/media/"
        "694283c0143d960161547d54/Postcode_level_economy_7_electricity_2024.csv"
    ),
    "Postcode_level_gas_2024.csv": (
        "https://assets.publishing.service.gov.uk/media/"
        "6942a4e2501cdd438f4cf502/Postcode_level_gas_2024.csv"
    ),
}

# Representative GB outcodes whose full postcode rows are included in the compact bundle.
SAMPLE_OUTCODES: frozenset[str] = frozenset(
    {
        "AB10",
        "B1",
        "BN1",
        "BS1",
        "CB1",
        "CF10",
        "DD1",
        "E1",
        "EH1",
        "G1",
        "IV1",
        "L1",
        "LL11",
        "LS1",
        "M1",
        "N1",
        "NE1",
        "OX1",
        "S1",
        "SA1",
        "SE1",
        "SW1A",
    }
)


def fetch_and_write(out_dir: Path, *, full: bool = False) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for filename, url in DESNZ_2024_URLS.items():
        print(f"Downloading {filename}...")
        req = urllib.request.Request(url, headers={"User-Agent": "TariffSwitchingAdviserAgent/0.1"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            if full:
                (out_dir / filename).write_bytes(resp.read())
                print(f"  wrote full {filename}")
                continue
            text_stream = io.TextIOWrapper(resp, encoding="utf-8-sig", newline="")
            reader = csv.reader(text_stream)
            header = next(reader)
            out_path = out_dir / filename
            kept = 0
            with out_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                for row in reader:
                    if len(row) < 2:
                        continue
                    outcode = row[0].strip().upper()
                    postcode = row[1].strip()
                    if postcode == "All postcodes" or outcode in SAMPLE_OUTCODES:
                        writer.writerow(row)
                        kept += 1
            print(f"  wrote {kept} rows to {out_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Fetch real DESNZ 2024 postcode CSVs")
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--full", action="store_true", help="Keep all rows instead of compact extract")
    args = ap.parse_args()
    fetch_and_write(args.out_dir, full=args.full)


if __name__ == "__main__":
    main()
