# TariffSwitchingAdviserAgent

A Tariff & Switching Adviser Agent for UK domestic energy. It recommends the cheapest tariff a
customer is eligible for, explains why, and (later) prepares the switch for the customer to confirm.

**All data in this repo is synthetic.** The supplier ("Brightwater Energy"), the 20 customers and the
rates are invented. Rates are realistic for GB in 2026 but are not the real Ofgem price cap.

## Design principle: the model never does the maths

Every £ figure the agent will say comes from a deterministic calculation engine, built and proven
correct before any LLM is involved. The agent's job is to understand the customer, call the engine, and
explain the result. A later guardrail checks that every figure in the reply matches an engine output.

## Status

| Week | Scope | State |
| --- | --- | --- |
| 1 | Repo, synthetic data, calculation engine with property tests | ✅ done |
| 2 | `uk-energy-usage-mcp` (FastMCP) and ADK function tools | next |
| 3 | ADK `LlmAgent` on Gemini, guardrail callbacks, `adk web` | |
| 4 | `adk eval` suite as a CI gate, deploy to Cloud Run | |

## Quick start

```bash
uv sync
uv run pytest --cov                       # 40 tests, engine coverage must be 100%
uv run tariff-switching-adviser P07 --as-of 2026-12-08
uv run tariff-switching-adviser --all               # every persona
docker build -t tariff-switching-adviser-agent . && docker run --rm tariff-switching-adviser-agent P02
```

Example output:

```text
P07 Greta Lindqvist  (smart, direct_debit, profile=ev_overnight)
  now on BW-DEFAULT: £2047.66/yr
  1. BW-TOU      £ 1737.40  saving £  310.26  exit fee £  0.00  net £  310.26
  2. BW-E7       £ 1845.06  saving £  202.60  exit fee £  0.00  net £  202.60
  3. BW-FIX12    £ 1926.70  saving £  120.96  exit fee £  0.00  net £  120.96
  4. BW-DEFAULT  £ 2047.66  saving £    0.00  exit fee £  0.00  net £    0.00 (current)
```

## Layout

```text
tariff_adviser/   # Python package (import name)
  engine/         # calculation engine: models, eligibility, costing, ranking  (Week 1)
  data/           # fixture loaders now; SQLAlchemy models and repositories later
  api/ agent/ tools/ integrations/ guardrails/ workers/ evals/   # placeholders for Weeks 2-4
synthetic_data/   # tariffs.json, profiles.json, personas.json (generated, checked in)
scripts/          # generate_synthetic_data.py
tests/engine/     # golden examples + Hypothesis property tests
```

## The calculation engine

For each fuel, inclusive of 5% domestic VAT:

```text
cost = (standing_charge_p_per_day × 365 + Σ band_kWh × band_unit_rate_p) × 1.05 / 100
```

- **Time bands.** A day is 48 half-hour slots. Each electricity tariff splits those slots into bands
  (one band for single-rate tariffs, night and day for Economy 7, off-peak, peak and standard for
  time-of-use). The model rejects bands that overlap or leave gaps.
- **Usage shape.** A consumption profile gives 48 integer weights. Annual kWh goes to each band in
  proportion to its weights.
- **Exact arithmetic.** All calculations use `Fraction`. Rounding happens once per fuel, half-up to the
  penny, and the total is the sum of the rounded fuels, so the figures shown always add up.
- **Eligibility.** Each tariff can restrict meter type, payment method and half-hourly data consent, and
  a gas customer needs a tariff with gas rates. Every excluded tariff carries its reasons.
- **Exit fees.** These are charged per fuel, but not in the final 49 days of a fixed term, in line with
  Ofgem's licence rule.
- **Ranking.** Options are sorted cheapest first, with ties broken by tariff id. The current tariff is
  always included. `calc_id` is a hash of the inputs; later it becomes the idempotency key for consent
  and the billing call.

### Properties checked by Hypothesis (on randomly generated tariffs, profiles and customers)

- Splitting kWh across bands conserves energy exactly.
- Costs are non-negative whole pennies, and electricity plus gas equals the total.
- A bill is never below the standing charge, and rounding stays within half a penny of the exact value.
- Using more electricity or gas never costs less, and raising any unit rate never lowers the bill.
- On a single-rate tariff, the time of use doesn't change the cost. A multi-band tariff with the same
  rate in every band costs the same as a single-rate tariff.
- Band order and tariff-book order don't change the answer.
- Every tariff is either ranked or excluded with reasons. Only eligible tariffs are offered, and saving
  and net-saving figures are consistent.
- The exit fee is zero in the last 49 days of a term and the full fee before that.

Golden tests in `test_golden.py` show worked calculations a reviewer can check by hand.

## Synthetic data

| Tariff | Type | Notes |
| --- | --- | --- |
| `BW-DEFAULT` | Price-cap default | Open to everyone |
| `BW-FIX12` | 12-month fix | Direct debit only, £50 exit fee per fuel |
| `BW-E7` | Economy 7 | Night 23:30-06:30; Economy 7 or smart meter |
| `BW-TOU` | Time of use | Off-peak 00:00-07:00, peak 16:00-19:00; smart meter, half-hourly consent, direct debit |

There are 20 personas covering EV drivers, storage heating, home workers, low users, pay-on-receipt
customers, Priority Services Register flags and fixes ending inside and outside the 49-day window.
To change them, edit `scripts/generate_synthetic_data.py` and run it again. CI fails if the JSON is out
of date.
