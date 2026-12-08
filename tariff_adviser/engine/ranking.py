"""Rank the tariffs a customer could move to.

``rank_tariffs`` is a pure function of (customer, tariff book, date). Its ``calc_id`` is a
hash of exactly those inputs, so the same question always gives the same id. Later the
consent record and the billing call use it as the idempotency key.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from .costing import annual_cost
from .eligibility import exit_fee_gbp, ineligibility_reasons
from .models import Customer, Tariff


class RankedOption(BaseModel):
    model_config = ConfigDict(frozen=True)

    rank: int
    tariff_id: str
    tariff_name: str
    annual_cost_gbp: Decimal
    saving_vs_current_gbp: Decimal  # positive means cheaper than staying put
    exit_fee_gbp: Decimal
    net_first_year_saving_gbp: Decimal
    is_current: bool


class Excluded(BaseModel):
    model_config = ConfigDict(frozen=True)

    tariff_id: str
    reasons: tuple[str, ...]


class Ranking(BaseModel):
    model_config = ConfigDict(frozen=True)

    calc_id: str
    customer_id: str
    as_of: date
    current_tariff_id: str
    current_annual_cost_gbp: Decimal
    options: tuple[RankedOption, ...]
    excluded: tuple[Excluded, ...]


def calc_id_for(customer: Customer, book: Iterable[Tariff], as_of: date) -> str:
    payload = {
        "customer": customer.model_dump(mode="json"),
        "book": sorted((t.model_dump(mode="json") for t in book), key=lambda t: t["id"]),
        "as_of": as_of.isoformat(),
    }
    blob = json.dumps(payload, sort_keys=True).encode()
    return "calc_" + hashlib.sha256(blob).hexdigest()[:16]


def rank_tariffs(customer: Customer, book: Iterable[Tariff], as_of: date) -> Ranking:
    tariffs = {t.id: t for t in book}
    if customer.current_tariff_id not in tariffs:
        raise KeyError(f"current tariff {customer.current_tariff_id!r} not in tariff book")
    current = tariffs[customer.current_tariff_id]
    current_cost = annual_cost(customer.usage, current).total_gbp
    fee_to_leave = exit_fee_gbp(customer, current, as_of)

    options: list[tuple[Decimal, str, RankedOption]] = []
    excluded: list[Excluded] = []
    for tariff in tariffs.values():
        is_current = tariff.id == current.id
        reasons = [] if is_current else ineligibility_reasons(customer, tariff)
        if reasons:
            excluded.append(Excluded(tariff_id=tariff.id, reasons=tuple(reasons)))
            continue
        cost = annual_cost(customer.usage, tariff).total_gbp
        saving = current_cost - cost
        fee = Decimal("0.00") if is_current else fee_to_leave
        options.append(
            (
                cost,
                tariff.id,
                RankedOption(
                    rank=0,
                    tariff_id=tariff.id,
                    tariff_name=tariff.name,
                    annual_cost_gbp=cost,
                    saving_vs_current_gbp=saving,
                    exit_fee_gbp=fee,
                    net_first_year_saving_gbp=saving - fee,
                    is_current=is_current,
                ),
            )
        )

    # Cheapest first; ties broken by tariff id so the order is deterministic.
    options.sort(key=lambda o: (o[0], o[1]))
    ranked = tuple(opt.model_copy(update={"rank": i}) for i, (_, _, opt) in enumerate(options, 1))
    return Ranking(
        calc_id=calc_id_for(customer, tariffs.values(), as_of),
        customer_id=customer.id,
        as_of=as_of,
        current_tariff_id=current.id,
        current_annual_cost_gbp=current_cost,
        options=ranked,
        excluded=tuple(sorted(excluded, key=lambda e: e.tariff_id)),
    )
