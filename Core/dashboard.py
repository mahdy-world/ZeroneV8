"""Numbers for the summary cards at the top of the home page (evaluated lazily, per card)."""
from datetime import date
from functools import cached_property

from django.db.models import F, Sum

from Auth.year import get_year


class DashboardStats:
    def __init__(self, today=None):
        self.today = today or date.today()

    # ---- sales (closed invoices only; sales + retail - returns, after discount)
    @staticmethod
    def _net_sales(qs):
        closed = qs.filter(deleted=False, close=True)

        def total(kind):
            return float(closed.filter(invoice_type=kind).aggregate(s=Sum(F('total') - F('discount')))['s'] or 0)

        return round(total(1) + total(3) - total(2), 2), closed.exclude(invoice_type=2).count()

    @cached_property
    def _sales_today(self):
        from Invoices.models import Invoice
        return self._net_sales(Invoice.all_years.filter(date=self.today))     # "today" ignores the year picker

    @cached_property
    def _sales_year(self):
        from Invoices.models import Invoice
        return self._net_sales(Invoice.objects.all())                          # follows the selected year

    @property
    def sales_today(self):
        return self._sales_today[0]

    @property
    def sales_today_count(self):
        return self._sales_today[1]

    @property
    def sales_year(self):
        return self._sales_year[0]

    @property
    def sales_year_count(self):
        return self._sales_year[1]

    @property
    def year_label(self):
        return get_year() or 'كل السنوات'

    # ---- treasuries
    @cached_property
    def treasury_total(self):
        from Treasury.models import Treasury
        return round(float(Treasury.all_years.filter(deleted=False).aggregate(s=Sum('balance'))['s'] or 0), 2)

    # ---- external purchases: what we owe the vendors (up to the end of the selected year)
    @cached_property
    def external_payable(self):
        from ExternalPurchases.models import ExternalVendor
        from ExternalPurchases.services import vendor_balance
        owed = 0.0
        for vendor in ExternalVendor.all_years.filter(deleted=False):
            balance = vendor_balance(vendor)
            if balance > 0:
                owed += balance
        return round(owed, 2)
