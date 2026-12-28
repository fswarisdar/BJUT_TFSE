"""Loan dates and late fees for the pilot circulation workflow."""

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class LoanPolicy:
    loan_days: int = 14
    pickup_days: int = 7
    late_fee_per_day_cents: int = 50

    def due_on(self, loaned_on: date) -> date:
        return loaned_on + timedelta(days=self.loan_days)

    def pickup_due_on(self, received_on: date) -> date:
        return received_on + timedelta(days=self.pickup_days)

    def late_fee_cents(self, due_on: date, returned_on: date) -> int:
        late_days = max(0, (returned_on - due_on).days)
        return late_days * self.late_fee_per_day_cents
