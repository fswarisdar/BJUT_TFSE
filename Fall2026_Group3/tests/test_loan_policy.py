from datetime import date, timedelta

import pytest

from ill_hub.loan_policy import LoanPolicy


@pytest.mark.parametrize("days_after_due,expected_cents", [(-1, 0), (0, 0), (1, 50), (3, 150)])
def test_late_fee_boundaries(days_after_due, expected_cents):
    due = date(2026, 12, 1)
    assert LoanPolicy().late_fee_cents(due, due + timedelta(days=days_after_due)) == expected_cents


def test_policy_can_change_without_changing_circulation_code():
    today = date(2026, 12, 1)
    policy = LoanPolicy(loan_days=7, pickup_days=3, late_fee_per_day_cents=100)
    assert policy.due_on(today) == date(2026, 12, 8)
    assert policy.pickup_due_on(today) == date(2026, 12, 4)
    assert policy.late_fee_cents(today, today + timedelta(days=1)) == 100
