"""Property tests for eligibility, exit fees and ranking."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tariff_adviser.engine import annual_cost, exit_fee_gbp, is_eligible, rank_tariffs
from tariff_adviser.engine.eligibility import EXIT_FEE_FREE_WINDOW

from .strategies import customers, dates, tariff_books


@st.composite
def scenarios(draw):
    book = draw(tariff_books())
    return book, draw(customers(book)), draw(dates)


@given(scenarios())
def test_every_tariff_is_either_ranked_or_excluded_exactly_once(s):
    book, customer, as_of = s
    r = rank_tariffs(customer, book, as_of)
    ranked = [o.tariff_id for o in r.options]
    excluded = [e.tariff_id for e in r.excluded]
    assert sorted(ranked + excluded) == sorted(t.id for t in book)
    assert all(e.reasons for e in r.excluded)


@given(scenarios())
def test_current_tariff_is_always_an_option(s):
    book, customer, as_of = s
    r = rank_tariffs(customer, book, as_of)
    current = [o for o in r.options if o.is_current]
    assert len(current) == 1
    assert current[0].tariff_id == customer.current_tariff_id
    assert current[0].saving_vs_current_gbp == 0 and current[0].exit_fee_gbp == 0


@given(scenarios())
def test_only_eligible_tariffs_are_offered(s):
    book, customer, as_of = s
    by_id = {t.id: t for t in book}
    for o in rank_tariffs(customer, book, as_of).options:
        assert o.is_current or is_eligible(customer, by_id[o.tariff_id])


@given(scenarios())
def test_options_are_sorted_cheapest_first_with_ranks_1_to_n(s):
    book, customer, as_of = s
    opts = rank_tariffs(customer, book, as_of).options
    assert [o.rank for o in opts] == list(range(1, len(opts) + 1))
    keys = [(o.annual_cost_gbp, o.tariff_id) for o in opts]
    assert keys == sorted(keys)


@given(scenarios())
def test_figures_are_consistent(s):
    book, customer, as_of = s
    r = rank_tariffs(customer, book, as_of)
    by_id = {t.id: t for t in book}
    for o in r.options:
        assert o.annual_cost_gbp == annual_cost(customer.usage, by_id[o.tariff_id]).total_gbp
        assert o.saving_vs_current_gbp == r.current_annual_cost_gbp - o.annual_cost_gbp
        assert o.net_first_year_saving_gbp == o.saving_vs_current_gbp - o.exit_fee_gbp
        assert o.exit_fee_gbp >= 0


@given(scenarios(), st.randoms(use_true_random=False))
def test_tariff_book_order_does_not_change_the_answer(s, rnd):
    book, customer, as_of = s
    shuffled = list(book)
    rnd.shuffle(shuffled)
    assert rank_tariffs(customer, book, as_of) == rank_tariffs(customer, shuffled, as_of)


@given(scenarios())
def test_calc_id_is_deterministic_and_sensitive_to_inputs(s):
    book, customer, as_of = s
    a = rank_tariffs(customer, book, as_of)
    assert a.calc_id == rank_tariffs(customer, book, as_of).calc_id
    assert a.calc_id != rank_tariffs(customer, book, as_of + timedelta(days=1)).calc_id


@given(scenarios())
def test_exit_fee_is_zero_in_the_last_49_days_and_after(s):
    book, customer, _ = s
    current = next(t for t in book if t.id == customer.current_tariff_id)
    end = customer.current_tariff_end_date
    if end is None:
        assert exit_fee_gbp(customer, current, _any_date()) == 0
        return
    for d in (end - EXIT_FEE_FREE_WINDOW, end - timedelta(days=1), end, end + timedelta(days=30)):
        assert exit_fee_gbp(customer, current, d) == 0
    before = exit_fee_gbp(customer, current, end - EXIT_FEE_FREE_WINDOW - timedelta(days=1))
    fuels = 1 + (customer.usage.gas_kwh is not None)
    assert before == (current.exit_fee_per_fuel_gbp * fuels).quantize(Decimal("0.01"))


def _any_date() -> date:
    return date(2026, 12, 8)


def test_unknown_current_tariff_is_an_error():
    from tariff_adviser.data.fixtures import load_personas, load_tariff_book

    customer = load_personas()["P01"]
    book = [t for t in load_tariff_book() if t.id != customer.current_tariff_id]
    with pytest.raises(KeyError):
        rank_tariffs(customer, book, _any_date())
