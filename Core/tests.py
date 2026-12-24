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


def card_names(body):
    import re
    return re.findall(r'class="pp-name"[^>]*title="([^"]+)"', body)


class PeopleListsTests(TestCase):
    """The redesigned workers and traders lists keep every action and balance rule."""

    def setUp(self):
        from Products.models import ProductSellers
        from Workers.models import Worker
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.worker = Worker.objects.create(name='احمد العامل', worker_type=5, day_cost=150, phone=1012345678)
        self.piece = Worker.objects.create(name='منى الإنتاج', worker_type=6, day_cost=4.5)
        self.even = ProductSellers.objects.create(name='تاجر متزن', phone='0100', initial_balance_debit=0, initial_balance_type=1)
        self.owes = ProductSellers.objects.create(name='تاجر مدين', phone='0111', initial_balance_debit=200, initial_balance_type=2)
        self.has = ProductSellers.objects.create(name='تاجر دائن', phone='0122', initial_balance_debit=300, initial_balance_type=1)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(date.today().year)})

    def tearDown(self):
        set_year(None)

    def test_workers_list(self):
        r = self.client.get(reverse('Workers:WorkerList'))
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn('pp-card', body)
        for text in ('احمد العامل', 'منى الإنتاج', 'تكلفة اليومية', 'سعر القطعة', '150.00', '4.50', '1012345678'):
            self.assertIn(text, body)
        # every action still points at the same urls / modals
        self.assertIn(reverse('Workers:WorkerDetails', args=[self.worker.pk]), body)
        self.assertIn('data-url="%s"' % reverse('Workers:PrintWorkerAll', args=[self.worker.pk]), body)
        self.assertIn(reverse('Workers:WorkerUpdate', args=[self.worker.pk]), body)
        self.assertIn(reverse('Workers:WorkerDelete', args=[self.worker.pk]), body)
        self.assertIn(reverse('Workers:WorkerCreate'), body)
        self.assertIn(reverse('Workers:WorkerTrachList'), body)
        self.assertIn(reverse('Core:WorkerSearch'), body)
        self.assertIn('الإجمالي', body)

    def test_workers_trash_and_empty_states(self):
        from Workers.models import Worker
        Worker.all_years.filter(pk=self.worker.pk).update(deleted=True)
        body = self.client.get(reverse('Workers:WorkerTrachList')).content.decode()
        self.assertIn('سلة مهملات العمال', body)
        self.assertIn(reverse('Workers:WorkerRestore', args=[self.worker.pk]), body)
        self.assertIn(reverse('Workers:WorkerSuperDelete', args=[self.worker.pk]), body)
        self.assertNotIn('pp-search', body.split('</style>')[1])                # no search in the trash
        Worker.all_years.update(deleted=True)
        Worker.all_years.filter(pk=self.worker.pk).update(deleted=False)
        Worker.all_years.filter(pk=self.worker.pk).delete()
        Worker.all_years.all().delete()
        self.assertIn('لم تتم إضافة أي عامل بعد', self.client.get(reverse('Workers:WorkerList')).content.decode())

    def test_worker_search_still_works(self):
        r = self.client.get(reverse('Core:WorkerSearch'), {'worker': 'منى'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(card_names(r.content.decode()), ['منى الإنتاج'])
        r = self.client.get(reverse('Core:WorkerSearch'), {'worker': 'لا يوجد'})
        self.assertIn('البحث غير مطابق لأي بيانات', r.content.decode())

    def test_sellers_list_balances_and_actions(self):
        r = self.client.get(reverse('Products:SellerList'))
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        for text in ('تاجر متزن', 'تاجر مدين', 'تاجر دائن', 'عليه', '$200.00', 'له', '$300.00', '$0.00'):
            self.assertIn(text, body)
        self.assertIn('pp-bal owes', body)
        self.assertIn('pp-bal has', body)
        self.assertIn('pp-bal even', body)
        # the account-statement modal and its script are intact
        self.assertIn('id="RepoModal"', body)
        self.assertIn('function submitRepoForm', body)
        self.assertIn("document.getElementById('RepoForm').action='%s'" % reverse(
            'Products:PrintSellerInvoicesDetails', args=[self.even.pk]), body)
        self.assertIn(reverse('Products:SellerDetails', args=[self.even.pk]), body)
        # only a trader with a zero balance can be deleted
        self.assertIn(reverse('Products:SellerDelete', args=[self.even.pk]), body)
        self.assertNotIn(reverse('Products:SellerDelete', args=[self.owes.pk]), body)
        self.assertNotIn(reverse('Products:SellerDelete', args=[self.has.pk]), body)
        self.assertEqual(body.count('pp-mini locked'), 2)
        self.assertIn(reverse('Products:SellerTrashList'), body)

    def test_sellers_trash_search_and_permissions(self):
        from Products.models import ProductSellers
        ProductSellers.all_years.filter(pk=self.even.pk).update(deleted=True)
        body = self.client.get(reverse('Products:SellerTrashList')).content.decode()
        self.assertIn('سلة مهملات التجار', body)
        self.assertIn(reverse('Products:SellerRestore', args=[self.even.pk]), body)
        self.assertIn(reverse('Products:SellerSuperDelete', args=[self.even.pk]), body)
        r = self.client.get(reverse('Core:SellerSearch'), {'seller': 'مدين'})
        self.assertEqual(card_names(r.content.decode()), ['تاجر مدين'])
        # admin-only actions are hidden for a normal user
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(date.today().year)})
        body = c2.get(reverse('Products:SellerList')).content.decode()
        self.assertNotIn(reverse('Products:SellerUpdate', args=[self.owes.pk]), body)
        self.assertNotIn('pp-admin"', body.split('</style>')[1])
        self.assertIn(reverse('Products:SellerDetails', args=[self.owes.pk]), body)


class ProductionListsTests(TestCase):
    """Factories, products and wool lists: new card design, same actions and rules."""

    def setUp(self):
        from Core.models import Color
        from Factories.models import Factory
        from Products.models import Product
        from Wool.models import Wool, WoolColor
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.f1 = Factory.objects.create(name='مصنع النور', machine_type='سيلاي', machine_count=12, active=True,
                                         start_date=date(2025, 3, 1), hour_price=35)
        self.f2 = Factory.objects.create(name='مصنع متوقف', active=False)
        self.p1 = Product.objects.create(name='تيشيرت قطن', weight=300, price=150.5, size=1, category=1, quantity=0)
        self.p2 = Product.objects.create(name='بنطلون', quantity=0)
        self.w1 = Wool.objects.create(wool_name='قطن مصري', wool_type=1, wool_company='ش', wool_number=1)
        color = Color.objects.create(color_name='أحمر')
        WoolColor.objects.create(wool=self.w1, color=color, count=3, weight=75.5)
        self.w2 = Wool.objects.create(wool_name='خامة فاضية', wool_type=1, wool_company='ش', wool_number=2)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(date.today().year)})

    def tearDown(self):
        set_year(None)

    def get(self, name, **q):
        r = self.client.get(reverse(name), q)
        self.assertEqual(r.status_code, 200, name)
        return r.content.decode()

    # ---------------------------------------------------------------- factories
    def test_factories(self):
        body = self.get('Factories:FactoryList')
        self.assertIn('pp-card', body)
        for text in ('مصنع النور', 'سيلاي', '12', '2025-03-01', '35.00', 'يعمل', 'متوقف', '🥇', '🥈'):
            self.assertIn(text, body)
        for url in (reverse('Factories:FactoryDetails', args=[self.f1.pk]),
                    reverse('Factories:PrintAll', args=[self.f1.pk]),
                    reverse('Factories:FactoryUpdate', args=[self.f1.pk]),
                    reverse('Factories:FactoryDelete', args=[self.f1.pk]),
                    reverse('Factories:FactoryCreate'), reverse('Factories:FactoryTrachList'),
                    reverse('Core:FactorySearch')):
            self.assertIn(url, body)
        r = self.client.get(reverse('Core:FactorySearch'), {'factory': 'النور'})
        self.assertEqual(card_names(r.content.decode()), ['مصنع النور'])

    def test_factories_trash_and_empty(self):
        from Factories.models import Factory
        Factory.all_years.filter(pk=self.f1.pk).update(deleted=True)
        body = self.get('Factories:FactoryTrachList')
        self.assertIn('سلة مهملات المصانع', body)
        self.assertIn(reverse('Factories:FactoryRestore', args=[self.f1.pk]), body)
        self.assertIn(reverse('Factories:FactorySuperDelete', args=[self.f1.pk]), body)
        Factory.all_years.all().delete()
        self.assertIn('لم تتم إضافة أي بيانات بعد', self.get('Factories:FactoryList'))

    # ---------------------------------------------------------------- products
    def test_products(self):
        body = self.get('Products:ProductList')
        for text in ('تيشيرت قطن', '300.0 جرام', '$150.50', 'غير محدد', 'pp-qty'):
            self.assertIn(text, body)
        self.assertIn('0 ق', body)
        self.assertIn('0 د', body)
        for url in (reverse('Products:ProductDetails', args=[self.p1.pk]),
                    reverse('Products:ProductUpdate', args=[self.p1.pk]),
                    reverse('Products:ProductDelete', args=[self.p1.pk]),
                    reverse('Products:ProductCreate'), reverse('Products:ProductTrachList'),
                    reverse('Core:ProductSearch'), reverse('Core:ProductSearch_size'),
                    reverse('Core:ProductSearch_category')):
            self.assertIn(url, body)
        self.assertIn('id="imageModal"', body)                       # the zoom modal + its script stay
        self.assertIn("$('#imageModal').on('show.bs.modal'", body)
        self.assertEqual(body.count('class="pp-search sm"'), 3)       # name / size / category searches

    def test_product_quantity_chips_show_real_numbers(self):
        from Invoices.models import Invoice, InvoiceItem
        inv = Invoice.objects.create(date=date.today(), invoice_type=1, customer='c', total=1, close=True)
        InvoiceItem.objects.create(invoice=inv, item=self.p1, quantity=24, unit=1, date=date.today())
        body = self.get('Products:ProductList')
        self.assertTrue('-24' in body or '24' in body)               # value comes from the existing stock tags

    def test_product_search_and_trash(self):
        r = self.client.get(reverse('Core:ProductSearch'), {'product': 'بنطلون'})
        self.assertEqual(card_names(r.content.decode()), ['بنطلون'])
        from Products.models import Product
        Product.all_years.filter(pk=self.p2.pk).update(deleted=True)
        body = self.get('Products:ProductTrachList')
        self.assertIn(reverse('Products:ProductRestore', args=[self.p2.pk]), body)
        self.assertIn(reverse('Products:ProductSuperDelete', args=[self.p2.pk]), body)
        self.assertNotIn('class="pp-search sm"', body)               # no searches in the trash
        Product.all_years.all().delete()
        self.assertIn('لم تتم إضافة أي بيانات بعد', self.get('Products:ProductList'))

    # ---------------------------------------------------------------- wool
    def test_wool(self):
        body = self.get('Wool:WoolList')
        for text in ('قطن مصري', 'أحمر', 'لا يوجد الوان متاحة', '3.0', '75.500', 'شكارة', 'كجم'):
            self.assertIn(text, body)
        for url in (reverse('Wool:WoolDetails', args=[self.w1.pk]),
                    reverse('Wool:PrintWoolAllDetails', args=[self.w1.pk]),
                    reverse('Wool:PrintWoolAllDetails', args=[0]),           # the general report button
                    reverse('Wool:WoolUpdate', args=[self.w1.pk]),
                    reverse('Wool:WoolDelete', args=[self.w1.pk]),
                    reverse('Wool:WoolCreate'), reverse('Wool:WoolTrashList'), reverse('Core:WoolSearch')):
            self.assertIn(url, body)

    def test_wool_search_trash_and_empty(self):
        r = self.client.get(reverse('Core:WoolSearch'), {'wool': 'قطن'})
        self.assertEqual(card_names(r.content.decode()), ['قطن مصري'])
        from Wool.models import Wool
        Wool.all_years.filter(pk=self.w2.pk).update(deleted=True) if hasattr(Wool, 'all_years') else Wool.objects.filter(pk=self.w2.pk).update(deleted=True)
        body = self.get('Wool:WoolTrashList')
        self.assertIn('سلة مهملات الخامات', body)
        self.assertIn(reverse('Wool:WoolRestore', args=[self.w2.pk]), body)
        self.assertIn(reverse('Wool:WoolSuperDelete', args=[self.w2.pk]), body)

    def test_admin_actions_hidden_for_normal_users(self):
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(date.today().year)})
        for name, url in (('Factories:FactoryList', reverse('Factories:FactoryUpdate', args=[self.f1.pk])),
                          ('Products:ProductList', reverse('Products:ProductUpdate', args=[self.p1.pk])),
                          ('Wool:WoolList', reverse('Wool:WoolUpdate', args=[self.w1.pk]))):
            r = c2.get(reverse(name))
            if r.status_code == 200:
                self.assertNotIn(url, r.content.decode(), name)
