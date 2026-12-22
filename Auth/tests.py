from datetime import date

from django.test import TestCase
from django.urls import reverse

from Auth.models import User
from Auth.year import set_year, available_years
from Invoices.models import Invoice
from Treasury.models import TreasuryOperation


class SelectedYearTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='u', password='p')
        Invoice.objects.create(date=date(2025, 3, 1), customer='old', invoice_type=1)
        Invoice.objects.create(date=date(2026, 3, 1), customer='new', invoice_type=1)
        Invoice.objects.create(date=date(2026, 7, 1), customer='new2', invoice_type=1)

    def tearDown(self):
        set_year(None)

    def test_manager_filters_by_year(self):
        self.assertEqual(Invoice.objects.count(), 3)  # no year selected
        set_year(2025)
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertEqual(Invoice.objects.get().customer, 'old')
        set_year(2026)
        self.assertEqual(Invoice.objects.count(), 2)
        self.assertEqual(Invoice.all_years.count(), 3)

    def test_available_years(self):
        self.assertIn(2025, available_years())
        self.assertIn(2026, available_years())

    def test_login_page_lists_years(self):
        r = self.client.get(reverse('Auth:login'))
        self.assertContains(r, 'name="year"')
        self.assertContains(r, '<option value="2025"')

    def test_login_stores_year_and_middleware_applies_it(self):
        r = self.client.post(reverse('Auth:login'),
                             {'username': 'u', 'password': 'p', 'year': '2025'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.session['selected_year'], 2025)
        # a request after login runs with the year active
        from Core.middleware import SelectedYearMiddleware
        seen = {}
        def view(request):
            seen['count'] = Invoice.objects.count()
            from django.http import HttpResponse
            return HttpResponse('ok')
        from django.test import RequestFactory
        req = RequestFactory().get('/')
        req.session = self.client.session
        SelectedYearMiddleware(view)(req)
        self.assertEqual(seen['count'], 1)
        # and it is cleared afterwards
        self.assertEqual(Invoice.objects.count(), 3)

    def test_invalid_year_falls_back_to_current(self):
        self.client.post(reverse('Auth:login'),
                         {'username': 'u', 'password': 'p', 'year': '1999'})
        self.assertEqual(self.client.session['selected_year'], date.today().year)

    def test_wrong_password_keeps_year_list(self):
        r = self.client.post(reverse('Auth:login'),
                             {'username': 'u', 'password': 'x', 'year': '2025'})
        self.assertContains(r, '<option value="2025" selected')

    def test_switch_year(self):
        self.client.post(reverse('Auth:login'),
                         {'username': 'u', 'password': 'p', 'year': '2026'})
        self.client.post(reverse('Auth:set_year'), {'year': '2025', 'next': '/'})
        self.assertEqual(self.client.session['selected_year'], 2025)
        self.client.post(reverse('Auth:set_year'), {'year': '2010'})
        self.assertEqual(self.client.session['selected_year'], 2025)


class MasterDataYearTests(TestCase):
    """Products/factories/etc. show from the year they were created onward."""

    def tearDown(self):
        set_year(None)

    def test_product_hidden_before_its_creation_year(self):
        from datetime import datetime, timezone as tz
        from Products.models import Product
        old = Product.objects.create(name='old')
        new = Product.objects.create(name='new')
        Product.all_years.filter(pk=old.pk).update(created=datetime(2024, 5, 1, tzinfo=tz.utc))
        Product.all_years.filter(pk=new.pk).update(created=datetime(2026, 5, 1, tzinfo=tz.utc))
        set_year(2025)
        self.assertEqual(list(Product.objects.values_list('name', flat=True)), ['old'])
        set_year(2026)
        self.assertEqual(Product.objects.count(), 2)
        set_year(2023)
        self.assertEqual(Product.objects.count(), 0)

    def test_editing_product_does_not_change_creation_date(self):
        from Products.models import Product
        p = Product.objects.create(name='p')
        created = p.created
        p.name = 'p2'
        p.save()
        p.refresh_from_db()
        self.assertEqual(p.created, created)


class CarryOverTests(TestCase):
    """Balances / stock must include everything up to the end of the selected year."""

    def tearDown(self):
        set_year(None)

    def test_seller_debit_and_stock_carry_over(self):
        from datetime import datetime, timezone as tz
        from Products.models import Product, ProductSellers
        from Products.templatetags.products_tags import sellers_debit, product_quantity
        from Invoices.models import InvoiceItem
        seller = ProductSellers.objects.create(name='s', initial_balance_debit=0, initial_balance_type=1)
        ProductSellers.all_years.filter(pk=seller.pk).update(created=datetime(2024, 1, 1, tzinfo=tz.utc))
        prod = Product.objects.create(name='p', quantity=0)
        for d, total in ((date(2025, 2, 1), 100), (date(2026, 2, 1), 50)):
            inv = Invoice.objects.create(date=d, customer='c', invoice_type=1, seller=seller,
                                         total=total, saved=True)
            InvoiceItem.objects.create(invoice=inv, item=prod, quantity=1, unit=1, date=d)
        set_year(2026)
        # lists show only 2026 ...
        self.assertEqual(Invoice.objects.count(), 1)
        # ... but the debit and the stock include 2025 as well
        self.assertEqual(sellers_debit(seller.id), -150.0)
        self.assertEqual(float(product_quantity(prod.id)), -2.0)
        set_year(2025)
        self.assertEqual(sellers_debit(seller.id), -100.0)

    def test_treasury_balance_for_past_year(self):
        from datetime import datetime, timezone as tz
        from Treasury.models import Treasury
        from Treasury.utils import get_treasury_balance
        t = Treasury.objects.create(name='t', balance=0)
        Treasury.all_years.filter(pk=t.pk).update(balance=130)
        t.refresh_from_db()
        for when, kind, val in ((datetime(2025, 1, 5, tzinfo=tz.utc), 1, 100),
                                (datetime(2026, 1, 5, tzinfo=tz.utc), 1, 30)):
            TreasuryOperation.objects.create(treasury=t, operation_type=kind, operation_value=val,
                                             operation_date=when)
        set_year(2025)
        self.assertEqual(get_treasury_balance(t)[2], 100)   # balance at end of 2025
        set_year(2026)
        self.assertEqual(get_treasury_balance(t)[2], 130)

    def test_sellers_and_workers_follow_creation_year(self):
        from datetime import datetime, timezone as tz
        from Products.models import ProductSellers
        from Workers.models import Worker
        s_old = ProductSellers.objects.create(name='old')
        s_new = ProductSellers.objects.create(name='new')
        ProductSellers.all_years.filter(pk=s_new.pk).update(created=datetime(2026, 3, 1, tzinfo=tz.utc))
        ProductSellers.all_years.filter(pk=s_old.pk).update(created=None)   # legacy row
        w = Worker.objects.create(name='w')
        Worker.all_years.filter(pk=w.pk).update(created=datetime(2026, 3, 1, tzinfo=tz.utc))
        set_year(2025)
        self.assertEqual(list(ProductSellers.objects.values_list('name', flat=True)), ['old'])
        self.assertEqual(Worker.objects.count(), 0)
        set_year(2026)
        self.assertEqual(ProductSellers.objects.count(), 2)
        self.assertEqual(Worker.objects.count(), 1)
