"""Load the synthetic fixtures from ``synthetic_data/`` into engine models."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from tariff_adviser.engine.models import ConsumptionProfile, Customer, Tariff, Usage

DATA_DIR = Path(__file__).resolve().parents[2] / "synthetic_data"


def _read(name: str, data_dir: Path) -> list[dict]:
    return json.loads((data_dir / f"{name}.json").read_text())


@cache
def load_profiles(data_dir: Path = DATA_DIR) -> dict[str, ConsumptionProfile]:
    return {p["id"]: ConsumptionProfile.model_validate(p) for p in _read("profiles", data_dir)}


@cache
def load_tariff_book(data_dir: Path = DATA_DIR) -> tuple[Tariff, ...]:
    return tuple(Tariff.model_validate(t) for t in _read("tariffs", data_dir))


@cache
def load_personas(data_dir: Path = DATA_DIR) -> dict[str, Customer]:
    profiles = load_profiles(data_dir)
    customers: dict[str, Customer] = {}
    for raw in _read("personas", data_dir):
        u = raw["usage"]
        usage = Usage(
            electricity_kwh=u["electricity_kwh"],
            gas_kwh=u["gas_kwh"],
            profile=profiles[u["profile_id"]],
        )
        customers[raw["id"]] = Customer.model_validate({**raw, "usage": usage})
    return customers
