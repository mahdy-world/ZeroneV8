"""
Liquidity forecast: today's cash + incoming cheques falling due - outgoing cheques
falling due, week by week. Only OPEN cheques (pending / deposited) count, from ALL years.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db.models import Sum

from Treasury.models import Treasury

from .models import INCOMING, OPEN_STATUSES, OUTGOING, Cheque

WEEKS = 8


def _sum(qs, direction):
    return float(qs.filter(direction=direction).aggregate(s=Sum('amount'))['s'] or 0)


@dataclass
class Forecast:
    today: date
    cash: float = 0.0                 # total balance of all (live) treasuries now
    overdue_in: float = 0.0           # open incoming cheques already past their due date
    overdue_out: float = 0.0          # open outgoing cheques already past their due date
    include_overdue_in: bool = False
    starting: float = 0.0             # cash - overdue_out (+ overdue_in if included)
    rows: list = field(default_factory=list)
    later_in: float = 0.0             # due after the last week shown
    later_out: float = 0.0
    final_balance: float = 0.0        # everything open, however far in the future
    has_open: bool = False
    first_shortfall: dict = None      # first week where the balance goes below zero

    def projected(self, weeks):
        """Projected balance at the end of `weeks` weeks (None if beyond the table)."""
        if 1 <= weeks <= len(self.rows):
            return self.rows[weeks - 1]['balance']
        return None

    @property
    def projected_1w(self):
        return self.projected(1)

    @property
    def projected_2w(self):
        return self.projected(2)

    @property
    def projected_4w(self):
        return self.projected(4)

    @property
    def projected_8w(self):
        return self.projected(8)

    @property
    def worst_balance(self):
        balances = [r['balance'] for r in self.rows] + [self.starting]
        return min(balances)


def build_forecast(include_overdue_in=False, weeks=WEEKS, today=None):
    today = today or date.today()
    cash = float(Treasury.all_years.filter(deleted=False).aggregate(s=Sum('balance'))['s'] or 0)

    open_qs = Cheque.all_years.filter(deleted=False, status__in=OPEN_STATUSES)
    overdue = open_qs.filter(due_date__lt=today)
    od_in, od_out = _sum(overdue, INCOMING), _sum(overdue, OUTGOING)

    starting = cash - od_out + (od_in if include_overdue_in else 0)
    balance = starting
    rows = []
    first_shortfall = None
    for i in range(weeks):
        start = today + timedelta(days=7 * i)
        end = start + timedelta(days=7)                      # [start, end)
        qs = open_qs.filter(due_date__gte=start, due_date__lt=end)
        inc, out = _sum(qs, INCOMING), _sum(qs, OUTGOING)
        balance += inc - out
        row = {
            'index': i + 1, 'start': start, 'end': end - timedelta(days=1),
            'incoming': inc, 'outgoing': out, 'net': inc - out,
            'balance': balance, 'negative': balance < 0, 'count': qs.count(),
        }
        rows.append(row)
        if first_shortfall is None and balance < 0:
            first_shortfall = row

    later = open_qs.filter(due_date__gte=today + timedelta(days=7 * weeks))
    later_in, later_out = _sum(later, INCOMING), _sum(later, OUTGOING)

    return Forecast(
        today=today, cash=cash, overdue_in=od_in, overdue_out=od_out,
        include_overdue_in=include_overdue_in, starting=starting, rows=rows,
        later_in=later_in, later_out=later_out,
        final_balance=balance + later_in - later_out,
        has_open=open_qs.exists(), first_shortfall=first_shortfall,
    )
