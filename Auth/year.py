"""
Selected-year support.

The year picked on the login page is stored in the session and exposed to the
ORM through a thread-local value (set per request by SelectedYearMiddleware).
Transaction models use YearManager as their default manager, so every
`Model.objects...` query is automatically limited to the selected year.
`Model.all_years` always returns data for every year.
"""
import threading
from contextlib import contextmanager
from functools import wraps
from datetime import date

from django.db import models
from django.db.models import Q

_state = threading.local()

# (model, date_field) pairs registered by YearManager - used to list the years
# that actually contain data.
YEAR_MODELS = []


def get_year():
    return getattr(_state, 'year', None)


def set_year(year):
    _state.year = int(year) if year else None


def is_cumulative():
    return getattr(_state, 'cumulative', False)


@contextmanager
def cumulative():
    """
    Inside this block (or for querysets created inside it) YearManager returns
    every record up to the END of the selected year instead of only that year.
    Use it for balances / stock / account totals that must carry over.
    """
    previous = is_cumulative()
    _state.cumulative = True
    try:
        yield
    finally:
        _state.cumulative = previous


def carries_over(func):
    """Decorator: run `func` in cumulative mode."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        with cumulative():
            return func(*args, **kwargs)
    return wrapper


class YearManager(models.Manager):
    def __init__(self, date_field='date'):
        super().__init__()
        self.date_field = date_field

    def contribute_to_class(self, model, name):
        super().contribute_to_class(model, name)
        if not model._meta.abstract:
            YEAR_MODELS.append((model, self.date_field))

    def get_queryset(self):
        qs = super().get_queryset()
        year = get_year()
        if not year:
            return qs
        lookup = 'year__lte' if is_cumulative() else 'year'
        cond = Q(**{f'{self.date_field}__{lookup}': year})
        if self.model._meta.get_field(self.date_field).null:
            cond |= Q(**{f'{self.date_field}__isnull': True})
        return qs.filter(cond)


class UpToYearManager(models.Manager):
    """
    For master data (products, factories, suppliers, treasuries...).
    A record is visible in the selected year and every later year, i.e. only
    records created in or before the selected year are returned.
    """
    def __init__(self, date_field='created'):
        super().__init__()
        self.date_field = date_field

    def get_queryset(self):
        qs = super().get_queryset()
        year = get_year()
        if not year:
            return qs
        cond = Q(**{f'{self.date_field}__year__lte': year})
        if self.model._meta.get_field(self.date_field).null:
            cond |= Q(**{f'{self.date_field}__isnull': True})
        return qs.filter(cond)


def available_years():
    """All years that contain data (newest first), always including this year."""
    years = {date.today().year}
    for model, field in YEAR_MODELS:
        values = (model._base_manager
                  .exclude(**{f'{field}__isnull': True})
                  .values_list(f'{field}__year', flat=True)
                  .distinct())
        years.update(v for v in values if v)
    return sorted(years, reverse=True)
