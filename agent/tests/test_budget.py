"""The Neuron guard: cost from tokens, caps per environment, a new day at midnight UTC."""

from datetime import UTC, datetime

import pytest

from masuk_waktu.budget import Budget, BudgetExceeded, neurons
from masuk_waktu.settings import config

NOON = datetime(2026, 12, 16, 12, tzinfo=UTC).timestamp()


class Clock:
    now = NOON

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_cost_is_tokens_times_the_configured_rates():
    model = config("models")["models"]["8b"]
    assert neurons("8b", 1_000_000, 0) == model["neurons_per_m_input"]
    assert neurons("8b", 0, 500_000) == model["neurons_per_m_output"] / 2


def fill(budget, share):
    """Spend `share` of the cap in one call."""
    tokens = round(budget.cap * share * 1_000_000 / config("models")["models"]["70b"]["neurons_per_m_input"])
    budget.record("70b", tokens, 0)


def test_the_next_call_is_refused_at_the_cap(tmp_path, clock):
    budget = Budget("eval", tmp_path / "ledger.sqlite", clock)
    fill(budget, 0.9)
    budget.check()
    with pytest.raises(BudgetExceeded):
        budget.check(expected=budget.cap * 0.2)
    fill(budget, 0.2)
    with pytest.raises(BudgetExceeded):
        budget.check()


def test_processes_share_the_ledger_but_environments_do_not(tmp_path, clock):
    path = tmp_path / "ledger.sqlite"
    fill(Budget("eval", path, clock), 1.1)
    with pytest.raises(BudgetExceeded):
        Budget("eval", path, clock).check()
    Budget("demo", path, clock).check()


def test_a_new_utc_day_starts_from_zero(tmp_path, clock):
    budget = Budget("eval", tmp_path / "ledger.sqlite", clock)
    fill(budget, 1.1)
    clock.now += 12 * 3600 - 1
    with pytest.raises(BudgetExceeded):
        budget.check()
    clock.now += 1
    budget.check()
    assert budget.spent() == 0


def test_the_demo_counts_the_last_24_hours_across_midnight_utc(tmp_path, clock):
    assert config("limits")["rolling_hours"] == {"demo": 24}  # the canary starts at the same minute every day: a UTC day
    budget = Budget("demo", tmp_path / "ledger.sqlite", clock)
    fill(budget, 1.1)
    clock.now += 12 * 3600  # a new UTC day
    with pytest.raises(BudgetExceeded):
        budget.check()
    clock.now += 12 * 3600 - 1
    with pytest.raises(BudgetExceeded):
        budget.check()
    clock.now += 1
    budget.check()
    assert budget.spent() == 0


def test_the_canary_starts_from_zero_on_a_new_utc_day(tmp_path, clock):
    budget = Budget("canary", tmp_path / "ledger.sqlite", clock)
    fill(budget, 1.1)
    clock.now += 12 * 3600
    assert budget.spent() == 0
