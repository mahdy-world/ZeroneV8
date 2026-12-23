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
        Modules.objects.create(invoice_active=True, seller_active=True, treasury_active=True, supplier_active=True,
                               factory_active=True, product_active=True, worker_active=True, wool_active=True)
        invoice(date.today(), 1, 250)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(date.today().year)})

    def tearDown(self):
        set_year(None)

    def home(self, client=None):
        r = (client or self.client).get(reverse('Core:index'))
        self.assertEqual(r.status_code, 200)
        return r.content.decode()

    def test_summary_cards_sections_and_tiles(self):
        body = self.home()
        for text in ('مبيعات اليوم', 'صافي المبيعات', 'رصيد الخزن', 'الشيكات المستحقة', 'مستحق للموردين الخارجيين'):
            self.assertIn(text, body)
        self.assertIn('250.00', body)                                           # today's sales
        for heading in ('المبيعات والفواتير', 'الإنتاج والمخزون', 'التوريد والمشتريات',
                        'المالية والشيكات', 'التقارير والنظام'):
            self.assertIn(heading, body)
        for tile in ('فواتير المبيعات', 'المصانع', 'المنتجات', 'الموردين', 'الخزائن', 'البحث'):
            self.assertIn(tile, body)
        # modal tiles keep opening the existing modals
        for modal in ('invoice1_modal', 'factory_modal', 'treasury_modal', 'search_modal', 'user_invoice_modal'):
            self.assertIn('data-target="#%s"' % modal, body)
        # the new modules are reachable straight from the home page
        self.assertIn('href="%s"' % reverse('ExternalPurchases:VendorList'), body)
        self.assertIn('href="%s"' % reverse('Cheques:ChequeForecast'), body)
        self.assertNotIn('row dash-tiles', body)                                # old dark-tile grid is gone

    def test_quick_actions(self):
        body = self.home()
        self.assertIn('إجراءات سريعة', body)
        self.assertIn(reverse('Invoices:InvoiceCreate', args=[1]), body)
        self.assertIn(reverse('Cheques:ChequeCreate'), body)
        self.assertIn(reverse('ExternalPurchases:PurchaseCreate'), body)

    def test_sections_follow_modules_and_permissions(self):
        Modules.objects.all().delete()
        Modules.objects.create(invoice_active=False, seller_active=False, treasury_active=False,
                               supplier_active=False, factory_active=False, product_active=False,
                               worker_active=False, wool_active=False)
        body = self.home()
        for text in ('مبيعات اليوم', 'رصيد الخزن', 'الشيكات المستحقة', 'مستحق للموردين الخارجيين', 'إجراءات سريعة',
                     'المبيعات والفواتير', 'الإنتاج والمخزون', 'التوريد والمشتريات', 'المالية والشيكات'):
            self.assertNotIn(text, body)
        self.assertIn('التقارير والنظام', body)                                 # search is always there

        # a user without the treasury permission never sees treasury figures or the finance section
        Modules.objects.all().delete()
        Modules.objects.create(invoice_active=True, seller_active=True, treasury_active=True, supplier_active=True)
        SystemSettings.objects.update_or_create(id=1, defaults={'treasury_user': False, 'seller_invoice_user': True,
                                                                'supplier_user': True})
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(date.today().year)})
        body = self.home(c2)
        for text in ('رصيد الخزن', 'الشيكات المستحقة', 'المالية والشيكات', 'شيك جديد', 'السيولة المتوقعة'):
            self.assertNotIn(text, body)
        self.assertIn('مبيعات اليوم', body)
        self.assertIn('المبيعات والفواتير', body)
        self.assertIn('التوريد والمشتريات', body)
        self.assertNotIn('user_invoice_modal', body.split('modal fade')[0])      # users tile is superuser-only

    def test_cheque_card_turns_red_when_overdue(self):
        from Cheques.models import INCOMING, PARTY_OTHER, Cheque
        self.assertNotIn('dash-kpi tone-rose', self.home())
        Cheque.objects.create(direction=INCOMING, cheque_no='L', bank_name='b', amount=10,
                              party_type=PARTY_OTHER, party_name='x', issue_date=date.today(),
                              due_date=date.today() - timedelta(days=3))
        self.assertIn('dash-kpi tone-rose', self.home())
