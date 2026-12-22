from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from Auth.models import User
from Auth.year import set_year
from Core.dashboard import DashboardStats
from Core.models import Modules, SystemSettings
from Invoices.models import Invoice
from Treasury.models import Treasury


def invoice(day, kind=1, total=100, discount=0, close=True, deleted=False):
    return Invoice.objects.create(date=day, invoice_type=kind, customer='c', total=total, discount=discount,
                                  close=close, deleted=deleted)


class DashboardStatsTests(TestCase):
    def setUp(self):
        self.today = date.today()

    def tearDown(self):
        set_year(None)

    def test_sales_today_and_year(self):
        invoice(self.today, 1, 500, 50)                     # 450
        invoice(self.today, 3, 100)                         # retail +100
        invoice(self.today, 2, 40)                          # return -40
        invoice(self.today, 1, 999, close=False)            # draft: ignored
        invoice(self.today, 1, 999, deleted=True)           # deleted: ignored
        invoice(self.today - timedelta(days=400), 1, 1000)  # an old year
        s = DashboardStats()
        self.assertEqual(s.sales_today, 510)
        self.assertEqual(s.sales_today_count, 2)            # sales + retail, returns not counted
        set_year(self.today.year)
        s = DashboardStats()
        self.assertEqual(s.sales_year, 510)
        # "today" ignores the selected year, the year figure follows it
        set_year(self.today.year - 1)
        s = DashboardStats()
        self.assertEqual(s.sales_today, 510)
        self.assertEqual(s.sales_year, 1000)
        self.assertEqual(s.year_label, self.today.year - 1)

    def test_treasury_total_ignores_deleted(self):
        a = Treasury.objects.create(name='a', balance=0)
        b = Treasury.objects.create(name='b', balance=0, deleted=True)
        Treasury.all_years.filter(pk=a.pk).update(balance=300)
        Treasury.all_years.filter(pk=b.pk).update(balance=9999)
        self.assertEqual(DashboardStats().treasury_total, 300)

    def test_external_payable_counts_only_what_we_owe(self):
        from ExternalPurchases.models import ExternalVendor, HE_OWES, OWE_HIM
        ExternalVendor.objects.create(name='we owe', initial_balance=120, initial_balance_type=OWE_HIM)
        ExternalVendor.objects.create(name='he owes', initial_balance=50, initial_balance_type=HE_OWES)
        self.assertEqual(DashboardStats().external_payable, 120)


class HomePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('a', 'a@a.com', 'p')
        Modules.objects.create(invoice_active=True, treasury_active=True, supplier_active=True, factory_active=True)
        invoice(date.today(), 1, 250)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(date.today().year)})

    def tearDown(self):
        set_year(None)

    def test_summary_cards_and_new_tile_grid(self):
        r = self.client.get(reverse('Core:index'))
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        for text in ('مبيعات اليوم', 'صافي المبيعات', 'رصيد الخزن', 'الشيكات المستحقة', 'مستحق للموردين الخارجيين'):
            self.assertIn(text, body)
        self.assertIn('250.00', body)                                   # today's sales
        self.assertIn('row dash-tiles', body)
        tiles = body[body.index('row dash-tiles'):body.index('modal fade')]     # only the home tiles
        self.assertIn('col-xl-3 col-lg-4 col-md-4 col-6', tiles)                  # 4 per row on big screens
        self.assertNotIn('col-xl-4 col-lg-4 col-md-4', tiles)
        self.assertNotIn('alert alert-warning text-center', body)       # the old cheques strip is gone

    def test_cards_follow_modules_and_permissions(self):
        Modules.objects.all().delete()
        Modules.objects.create(invoice_active=False, treasury_active=False, supplier_active=False)
        body = self.client.get(reverse('Core:index')).content.decode()
        for text in ('مبيعات اليوم', 'رصيد الخزن', 'الشيكات المستحقة', 'مستحق للموردين الخارجيين'):
            self.assertNotIn(text, body)
        # a user without the treasury permission never sees treasury figures
        Modules.objects.all().delete()
        Modules.objects.create(invoice_active=True, treasury_active=True, supplier_active=True)
        SystemSettings.objects.update_or_create(id=1, defaults={'treasury_user': False, 'seller_invoice_user': True,
                                                                'supplier_user': True})
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(date.today().year)})
        body = c2.get(reverse('Core:index')).content.decode()
        self.assertNotIn('رصيد الخزن', body)
        self.assertNotIn('الشيكات المستحقة', body)
        self.assertIn('مبيعات اليوم', body)

    def test_cheque_card_turns_red_when_overdue(self):
        from Cheques.models import INCOMING, PARTY_OTHER, Cheque
        Cheque.objects.create(direction=INCOMING, cheque_no='L', bank_name='b', amount=10,
                              party_type=PARTY_OTHER, party_name='x', issue_date=date.today(),
                              due_date=date.today() - timedelta(days=3))
        body = self.client.get(reverse('Core:index')).content.decode()
        self.assertIn('kpi-card kpi-bad', body)
