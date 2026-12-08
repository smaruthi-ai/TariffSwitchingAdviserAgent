"""Tiny CLI to see the engine work on the synthetic personas.

uv run tariff-switching-adviser P07
uv run tariff-switching-adviser --all --as-of 2026-12-08
"""

from __future__ import annotations

import argparse
from datetime import date

from tariff_adviser.data.fixtures import load_personas, load_tariff_book
from tariff_adviser.engine import rank_tariffs


def show(persona_id: str, as_of: date) -> None:
    customer = load_personas()[persona_id]
    r = rank_tariffs(customer, load_tariff_book(), as_of)
    print(
        f"\n{customer.id} {customer.name}  ({customer.meter_type}, {customer.payment_method}, "
        f"profile={customer.usage.profile.id})  calc_id={r.calc_id}"
    )
    print(f"  now on {r.current_tariff_id}: £{r.current_annual_cost_gbp}/yr")
    for o in r.options:
        tag = " (current)" if o.is_current else ""
        print(
            f"  {o.rank}. {o.tariff_id:<11} £{o.annual_cost_gbp:>8}  saving £{o.saving_vs_current_gbp:>8}"
            f"  exit fee £{o.exit_fee_gbp:>6}  net £{o.net_first_year_saving_gbp:>8}{tag}"
        )
    for e in r.excluded:
        print(f"     x {e.tariff_id:<11} {'; '.join(e.reasons)}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Rank tariffs for a synthetic persona")
    ap.add_argument("persona", nargs="?", help="persona id, e.g. P07")
    ap.add_argument("--all", action="store_true", help="run every persona")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = ap.parse_args()
    ids = sorted(load_personas()) if args.all or not args.persona else [args.persona]
    for pid in ids:
        show(pid, args.as_of)


if __name__ == "__main__":
    main()
