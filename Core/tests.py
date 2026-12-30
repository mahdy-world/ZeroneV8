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


class TradersInvoicesTreasuriesListsTests(TestCase):
    """Wool suppliers, the three invoice lists and the treasuries: new cards, same actions and rules."""

    def setUp(self):
        from Products.models import Product, ProductSellers
        from Invoices.models import InvoiceItem
        from Treasury.models import Treasury
        from Wool.models import WoolSupplier
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.ws = WoolSupplier.objects.create(name='تاجر خامات النور', phone='01011112222')
        self.seller = ProductSellers.objects.create(name='تاجر الجملة', phone='0100', initial_balance_debit=0, initial_balance_type=1)
        self.prod = Product.objects.create(name='منتج', quantity=0)
        day = date.today()
        self.open = Invoice.objects.create(date=day, invoice_type=1, seller=self.seller, customer='x', total=100,
                                           comment='ملاحظة مهمة')
        self.temp = Invoice.objects.create(date=day, invoice_type=1, seller=self.seller, customer='x', total=0, saved=True)
        self.closed = Invoice.objects.create(date=day, invoice_type=1, seller=self.seller, customer='x', total=0,
                                             saved=True, close=True)
        item = InvoiceItem.objects.create(invoice=self.temp, item=self.prod, quantity=2, unit=1, date=day)
        InvoiceItem.objects.filter(pk=item.pk).update(total_price=340)
        self.ret = Invoice.objects.create(date=day, invoice_type=2, seller=self.seller, customer='x', total=0)
        self.retail = Invoice.objects.create(date=day, invoice_type=3, customer='عميل قطاعي', total=0)
        self.t_empty = Treasury.objects.create(name='خزنة فارغة', balance=0)
        self.t_full = Treasury.objects.create(name='خزنة الرئيسية', balance=0)
        Treasury.all_years.filter(pk=self.t_full.pk).update(balance=12500.5)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(date.today().year)})

    def tearDown(self):
        set_year(None)

    def get(self, name, *args, **q):
        r = self.client.get(reverse(name, args=args), q)
        self.assertEqual(r.status_code, 200, name)
        return r.content.decode()

    # ---------------------------------------------------------------- wool suppliers
    def test_wool_suppliers_list(self):
        body = self.get('Wool:WoolSupplierList')
        self.assertIn('pp-card', body)
        for text in ('تاجر خامات النور', '01011112222', 'الكميات', 'الدفعات', 'كشف حساب'):
            self.assertIn(text, body)
        for url in (reverse('Wool:WoolSupplierQuantity', args=[self.ws.pk]),
                    reverse('Wool:WoolSupplierPayment', args=[self.ws.pk]),
                    reverse('Wool:PrintWoolSupplierAll', args=[self.ws.pk]),
                    reverse('Wool:PrintWoolSupplierAll', args=[0]),
                    reverse('Wool:WoolSupplierUpdate', args=[self.ws.pk]),
                    reverse('Wool:WoolSupplierDelete', args=[self.ws.pk]),
                    reverse('Wool:WoolSupplierCreate'), reverse('Wool:WoolSupplierTrashList'),
                    reverse('Core:WoolSupplierSearch')):
            self.assertIn(url, body)
        # the per-supplier report modal, the general one and the script that opens the PDF
        self.assertIn('id="RepoModal%d"' % self.ws.pk, body)
        self.assertIn('id="RepoModal0"', body)
        self.assertIn('function submitRepoForm', body)
        self.assertIn('id="sp_wool_report%d"' % self.ws.pk, body)

    def test_wool_suppliers_search_trash_empty(self):
        from Wool.models import WoolSupplier
        r = self.client.get(reverse('Core:WoolSupplierSearch'), {'wool_supplier': 'النور'})
        self.assertEqual(card_names(r.content.decode()), ['تاجر خامات النور'])
        WoolSupplier.all_years.filter(pk=self.ws.pk).update(deleted=True)
        body = self.get('Wool:WoolSupplierTrashList')
        self.assertIn('سلة مهملات تجار الخامات', body)
        self.assertIn(reverse('Wool:WoolSupplierRestore', args=[self.ws.pk]), body)
        self.assertIn(reverse('Wool:WoolSupplierSuperDelete', args=[self.ws.pk]), body)
        WoolSupplier.all_years.all().delete()
        self.assertIn('لم تتم إضافة أي بيانات بعد', self.get('Wool:WoolSupplierList'))

    # ---------------------------------------------------------------- invoices
    def test_sales_invoices_states_and_actions(self):
        body = self.get('Invoices:InvoiceList', 1)
        for text in ('فواتير المبيعات', 'تاجر الجملة', 'ملاحظة مهمة', '$340.00', '$0.00',
                     'pp-chip open', 'pp-chip temp', 'pp-chip closed', 'مفتوحة', 'حفظ مؤقت', 'مغلقة'):
            self.assertIn(text, body)
        self.assertIn(reverse('Invoices:InvoiceDetail', args=[self.open.pk]), body)
        # an open invoice can be edited; a saved one cannot, and the print / whatsapp buttons wait for the save
        self.assertIn(reverse('Invoices:InvoiceUpdate', args=[self.open.pk]), body)
        self.assertNotIn(reverse('Invoices:InvoiceUpdate', args=[self.temp.pk]), body)
        self.assertIn('data-url="%s"' % reverse('Invoices:PrintInvoice', args=[self.temp.pk]), body)
        self.assertNotIn('data-url="%s"' % reverse('Invoices:PrintInvoice', args=[self.open.pk]), body)
        self.assertEqual(body.count('class="pp-btn disabled'), 2)           # print + whatsapp of the open invoice
        self.assertEqual(body.count('send-invoice-whatsapp"'), 2)           # temp + closed invoices
        self.assertIn('data-phone="0100"', body)
        self.assertIn('data-type="1"', body)
        # an invoice with products cannot be deleted
        self.assertIn(reverse('Invoices:InvoiceDelete', args=[self.open.pk]), body)
        self.assertNotIn(reverse('Invoices:InvoiceDelete', args=[self.temp.pk]), body)
        # modals and scripts that were there before
        self.assertIn('id="whatsappMethodModal"', body)
        self.assertIn('function getWhatsappData', body)
        self.assertNotIn('DeleteAllInv3"', body.split('</style>')[1].split('modal fade')[0])
        # the three searches of a sales list: trader name and invoice number
        self.assertIn(reverse('Core:SellerInvoiceSearch', args=[1]), body)
        self.assertIn(reverse('Core:SpInvoiceSearch', args=[1]), body)
        self.assertNotIn(reverse('Core:ClientInvoiceSearch', args=[1]), body)
        self.assertIn(reverse('Invoices:InvoiceCreate', args=[1]), body)
        self.assertIn(reverse('Invoices:InvoiceTrashList', args=[1]), body)

    def test_returns_and_retail_lists(self):
        body = self.get('Invoices:InvoiceList', 2)
        self.assertIn('فواتير مرتجع المبيعات', body)
        self.assertIn('pp-tone-rose', body)
        self.assertEqual(card_names(body), ['فاتورة #%d' % self.ret.pk])
        body = self.get('Invoices:InvoiceList', 3)
        self.assertIn('فواتير القطاعي', body)
        self.assertIn('عميل قطاعي', body)
        self.assertIn(reverse('Core:ClientInvoiceSearch', args=[3]), body)
        self.assertNotIn(reverse('Core:SellerInvoiceSearch', args=[3]), body)
        self.assertIn('pp-btn dangerous', body)                                # delete-all button: superuser + retail only
        self.assertIn('id="DeleteAllInv3"', body)
        self.assertIn(reverse('Invoices:AllInvoiceDelete'), body)
        self.assertNotIn('class="pp-btn wa send-invoice-whatsapp"', body)       # no whatsapp button on retail

    def test_invoice_search_trash_and_permissions(self):
        r = self.client.get(reverse('Core:SpInvoiceSearch', args=[1]), {'invoice': self.open.pk})
        self.assertEqual(card_names(r.content.decode()), ['فاتورة #%d' % self.open.pk])
        Invoice.all_years.filter(pk=self.open.pk).update(deleted=True)
        body = self.get('Invoices:InvoiceTrashList', 1)
        self.assertIn('سلة مهملات', body)
        self.assertIn(reverse('Invoices:InvoiceRestore', args=[self.open.pk]), body)
        self.assertIn(reverse('Invoices:InvoiceSuperDelete', args=[self.open.pk]), body)
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(date.today().year)})
        r = c2.get(reverse('Invoices:InvoiceList', args=[3]))
        if r.status_code == 200:
            self.assertNotIn('pp-btn dangerous', r.content.decode())            # the delete-all button is superuser-only
            self.assertNotIn(reverse('Invoices:InvoiceUpdate', args=[self.retail.pk]), r.content.decode())

    # ---------------------------------------------------------------- treasuries
    def test_treasuries(self):
        body = self.get('Treasury:TreasuryList')
        for text in ('خزنة الرئيسية', '12,500.50', 'خزنة فارغة', 'pp-bal vio', 'الرصيد'):
            self.assertIn(text, body)
        for url in (reverse('Treasury:TreasuryDetails', args=[self.t_full.pk]),
                    reverse('Treasury:TreasuryReport', args=[self.t_full.pk]),
                    reverse('Treasury:TreasuryUpdate', args=[self.t_full.pk]),
                    reverse('Treasury:TreasuryCreate'), reverse('Treasury:TreasuryTrachList'),
                    reverse('Core:TreasurySearch')):
            self.assertIn(url, body)
        # only an empty treasury can be deleted
        self.assertIn(reverse('Treasury:TreasuryDelete', args=[self.t_empty.pk]), body)
        self.assertNotIn(reverse('Treasury:TreasuryDelete', args=[self.t_full.pk]), body)
        self.assertEqual(body.count('pp-mini locked'), 1)
        self.assertIn('id="RepoModal"', body)
        self.assertIn('function submitRepoForm', body)
        self.assertIn('name="from_date"', body)
        self.assertIn('name="in_op"', body)

    def test_treasuries_search_trash_empty(self):
        from Treasury.models import Treasury
        r = self.client.get(reverse('Core:TreasurySearch'), {'treasury': 'الرئيسية'})
        self.assertEqual(card_names(r.content.decode()), ['خزنة الرئيسية'])
        Treasury.all_years.filter(pk=self.t_empty.pk).update(deleted=True)
        body = self.get('Treasury:TreasuryTrachList')
        self.assertIn('سلة مهملات الخزائن', body)
        self.assertIn(reverse('Treasury:TreasuryRestore', args=[self.t_empty.pk]), body)
        self.assertIn(reverse('Treasury:TreasurySuperDelete', args=[self.t_empty.pk]), body)
        Treasury.all_years.all().update(deleted=True)
        self.assertIn('لم تتم إضافة أي بيانات بعد', self.get('Treasury:TreasuryList'))


class InvoiceDesignTests(TestCase):
    """The redesigned invoice page and printed invoice keep their data, ids and rules."""

    def setUp(self):
        from Core.models import SystemInformation, SystemSettings
        from Invoices.models import InvoiceItem
        from Products.models import Product, ProductSellers
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.info = SystemInformation.objects.create()
        for field, value in (('name', 'مصنع زيرو'), ('type', 'ملابس جاهزة'), ('manage', 'م. أحمد'),
                             ('phone', '01012345678'), ('address', 'المنصورة'), ('geo_site', 'https://example.com/m')):
            if hasattr(self.info, field):
                setattr(self.info, field, value)
        self.info.save()
        self.seller = ProductSellers.objects.create(name='تاجر الجملة', phone='0100', initial_balance_debit=0,
                                                    initial_balance_type=1)
        self.prod = Product.objects.create(name='تيشيرت قطن', quantity=1000)
        self.today = date.today()

        def make(kind, **kw):
            inv = Invoice.objects.create(date=self.today, invoice_type=kind, seller=self.seller, customer='x', total=0, **kw)
            it = InvoiceItem.objects.create(invoice=inv, item=self.prod, quantity=10, unit=1, unit_price=45, date=self.today)
            InvoiceItem.objects.filter(pk=it.pk).update(total_price=450)
            Invoice.all_years.filter(pk=inv.pk).update(total=450)
            return inv
        self.open = make(1)
        self.temp = make(1, saved=True)
        self.closed = make(1, saved=True, close=True, discount=50, old_value=-200, overall=0, paid_value=100)
        self.ret = make(2, saved=True)
        self.retail = make(3, saved=True)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(self.today.year)})

    def tearDown(self):
        set_year(None)

    def detail(self, inv):
        r = self.client.get(reverse('Invoices:InvoiceDetail', args=[inv.pk]))
        self.assertEqual(r.status_code, 200)
        return r.content.decode()

    # ------------------------------------------------------------ the page (add state)
    def test_open_invoice_page_has_the_add_form_and_all_js_ids(self):
        body = self.detail(self.open)
        for marker in ('inv-info', 'inv-addform', 'id="addProductForm"', 'id="add_prod"', 'inv-table',
                       'id="invoice_items_table"', 'id="count_product_display"', 'id="total_quantity_display"',
                       'id="total_amount_display"', 'inv-chip open', 'الفاتورة مفتوحة', 'تيشيرت قطن',
                       'id="unsaveTempBtn"', 'id="saveTempBtn"'):
            self.assertIn(marker, body)
        # the form posts to the same AJAX endpoint and carries the 5 crispy fields
        self.assertIn('action="%s"' % reverse('Invoices:AddProductInvoice', args=[self.open.pk]), body)
        for field in ('item', 'unit_price', 'quantity', 'unit', 'total_price'):
            self.assertIn('id="%s"' % field, body)                           # the ids the page script relies on
        self.assertIn('id="invoice_items_tbody"', body)
        self.assertIn(reverse('Invoices:InvoiceSave', args=[self.open.pk]), body)   # "save temporarily"
        self.assertIn('inv-tone-blue', body)

    def test_status_chips_and_buttons_per_state(self):
        body = self.detail(self.temp)
        self.assertIn('inv-chip temp', body)
        self.assertNotIn('id="addProductForm"', body)                       # saved: no add form
        self.assertIn(reverse('Invoices:InvoiceClose', args=[self.temp.pk]), body)
        self.assertIn(reverse('Invoices:InvoiceBack', args=[self.temp.pk]), body)
        self.assertIn('data-url="%s"' % reverse('Invoices:PrintInvoice', args=[self.temp.pk]), body)
        self.assertIn('send-invoice-whatsapp', body)
        body = self.detail(self.closed)
        self.assertIn('inv-chip closed', body)
        self.assertNotIn(reverse('Invoices:InvoiceClose', args=[self.closed.pk]), body)
        # closed invoice: discount, to-pay, old account, paid and current account cards
        for text in ('قيمة الخصم', 'المطلوب للدفع', 'حساب قديم', 'قيمة مدفوعة', 'الحساب الحالي'):
            self.assertIn(text, body)

    def test_return_invoice_uses_the_rose_tone(self):
        body = self.detail(self.ret)
        self.assertIn('inv-tone-rose', body)
        self.assertIn('فاتورة مرتجع مبيعات', body)
        self.assertNotIn('قيمة مدفوعة', body)                                # paid-value card is sales-only
        self.assertIn('inv-tone-blue', self.detail(self.retail))

    def test_adding_an_item_by_ajax_still_works(self):
        from Invoices.models import InvoiceItem
        from Products.models import Product
        other = Product.objects.create(name='شورت', quantity=1000)
        r = self.client.post(reverse('Invoices:AddProductInvoice', args=[self.open.pk]),
                             {'item': other.pk, 'unit_price': '12.5', 'quantity': '4', 'sack_count': '2.5',
                              'unit': '12', 'total_price': '600'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['total_price'], 600.0)                         # 4 dozen * 12 * 12.5
        self.assertEqual(data['count_product'], 2)
        self.assertEqual(data['sack_count'], 2.5)
        self.assertEqual(data['total_sacks'], 3.5)                           # the existing line (default 1) + 2.5
        self.assertEqual(InvoiceItem.objects.filter(invoice=self.open).count(), 2)

    # ------------------------------------------------------------ printing
    def pdf(self, inv):
        r = self.client.get(reverse('Invoices:PrintInvoice', args=[inv.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
        return r.content

    def test_all_three_invoice_types_print(self):
        for inv in (self.open, self.temp, self.closed, self.ret, self.retail):
            self.pdf(inv)

    def test_print_html_conditions(self):
        from django.template.loader import render_to_string
        base = {'date': __import__('datetime').datetime.now(), 'user': 'a', 'shop_setting': self.info,
                'count_product': 1, 'quantity': 10, 'inv_desc': 10, 'invoice_items': self.closed.invoiceitem_set.all(),
                'settings_info': None}
        sales = render_to_string('Invoices/print_main_invoice.html', dict(base, invoice=self.closed))
        for text in ('فاتورة مبيعات', 'المطلوب من التاجر', 'تاجر الجملة', 'اجمالي الفاتورة', 'قيمة الخصم', '(%10.00)',
                     'صافي الفاتورة', 'حساب قديم للتاجر', 'اجمالي الحساب', 'قيمة مدفوعة', 'الحساب الحالي',
                     'بعد الخصم', 'توقيع المستلم', 'مصنع زيرو'):
            self.assertIn(text, sales)
        returns = render_to_string('Invoices/print_main_invoice.html', dict(base, invoice=self.ret))
        self.assertIn('فاتورة مرتجع مبيعات', returns)
        self.assertNotIn('اجمالي الحساب', returns)                           # sales only
        self.assertNotIn('قيمة مدفوعة', returns)
        retail = render_to_string('Invoices/print_main_invoice.html', dict(base, invoice=self.retail))
        self.assertIn('المطلوب من التاجر', retail)                            # this retail test invoice has a seller
        self.assertNotIn('حساب قديم', retail)                                 # no account lines on retail
        self.assertNotIn('بعد الخصم', retail)

    def test_print_works_without_shop_info_and_over_many_pages(self):
        from Core.models import SystemInformation
        from Invoices.models import InvoiceItem
        import re
        for i in range(70):
            InvoiceItem.objects.create(invoice=self.open, item=self.prod, quantity=1, unit=1, unit_price=10,
                                       total_price=10, date=self.today)
        self.pdf(self.open)
        import weasyprint
        from django.template.loader import render_to_string
        html = render_to_string('Invoices/print_main_invoice.html', {
            'date': __import__('datetime').datetime.now(), 'user': 'a', 'shop_setting': self.info, 'count_product': 71,
            'quantity': 80, 'inv_desc': 0, 'settings_info': None, 'invoice': self.open,
            'invoice_items': self.open.invoiceitem_set.all()})
        pages = weasyprint.HTML(string=html).render().pages
        self.assertGreater(len(pages), 1)                                    # long invoices flow onto more pages
        SystemInformation.objects.all().delete()                              # no shop settings at all
        self.pdf(self.temp)


class SackCountTests(TestCase):
    """InvoiceItem.sack_count (عدد الشكاير): entered, edited, summed, shown and printed."""

    def setUp(self):
        from Core.models import SystemInformation
        from Invoices.models import InvoiceItem
        from Products.models import Product, ProductSellers
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.info = SystemInformation.objects.create()
        self.seller = ProductSellers.objects.create(name='تاجر', phone='0100', initial_balance_debit=0, initial_balance_type=1)
        self.prod = Product.objects.create(name='تيشيرت', quantity=1000)
        self.prod2 = Product.objects.create(name='بنطلون', quantity=1000)
        self.today = date.today()
        self.inv = Invoice.objects.create(date=self.today, invoice_type=1, seller=self.seller, customer='x', total=0)
        self.line = InvoiceItem.objects.create(invoice=self.inv, item=self.prod, quantity=10, unit=1, unit_price=45,
                                               sack_count=4, date=self.today)
        InvoiceItem.objects.filter(pk=self.line.pk).update(total_price=450)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(self.today.year)})

    def tearDown(self):
        set_year(None)

    def post_item(self, sacks, **kw):
        data = {'item': self.prod2.pk, 'unit_price': '10', 'quantity': '2', 'unit': '1', 'total_price': '20'}
        if sacks is not None:
            data['sack_count'] = sacks
        data.update(kw)
        return self.client.post(reverse('Invoices:AddProductInvoice', args=[self.inv.pk]), data,
                                HTTP_X_REQUESTED_WITH='XMLHttpRequest')

    def test_model_default_is_one_sack(self):
        from Invoices.models import InvoiceItem
        item = InvoiceItem.objects.create(invoice=self.inv, item=self.prod, quantity=1, unit=1, date=self.today)
        self.assertEqual(item.sack_count, 1.0)

    def test_add_sums_the_sacks_and_accepts_fractions(self):
        r = self.post_item('1.5')
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual((data['sack_count'], data['total_sacks']), (1.5, 5.5))    # 4 + 1.5
        # the field is required by the form (the page always sends it) and cannot be negative
        self.assertEqual(self.post_item(None).status_code, 400)
        self.assertEqual(self.post_item('-1').status_code, 400)

    def test_edit_form_and_update_recalculate_the_sacks(self):
        from Invoices.models import InvoiceItem
        url = reverse('Invoices:InvoiceProductsUpdate', args=[self.line.pk, self.inv.pk])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertIn('name="sack_count"', page.content.decode())
        r = self.client.post(url, {'item': self.prod.pk, 'unit_price': '45', 'quantity': '10', 'sack_count': '7',
                                   'unit': '1', 'total_price': '450'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual((data['sack_count'], data['total_sacks']), (7.0, 7.0))
        self.assertEqual(InvoiceItem.objects.get(pk=self.line.pk).sack_count, 7.0)

    def test_delete_returns_the_remaining_sacks(self):
        from Invoices.models import InvoiceItem
        self.post_item('2')
        second = InvoiceItem.objects.exclude(pk=self.line.pk).get()
        r = self.client.post(reverse('Invoices:InvoiceProductsDelete', args=[second.pk, self.inv.pk]),
                             HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get('total_sacks'), 4.0)

    def test_invoice_page_shows_the_column_field_and_card(self):
        body = self.client.get(reverse('Invoices:InvoiceDetail', args=[self.inv.pk])).content.decode()
        for marker in ('id="sack_count"', 'عدد الشكاير', 'اجمالي الشكاير', 'id="total_sacks_display"',
                       '4 شكارة', 'fmtSack(response.sack_count)'):
            self.assertIn(marker, body)
        # saved invoices still show the numbers (no add form)
        Invoice.all_years.filter(pk=self.inv.pk).update(saved=True)
        body = self.client.get(reverse('Invoices:InvoiceDetail', args=[self.inv.pk])).content.decode()
        self.assertNotIn('id="addProductForm"', body)
        self.assertIn('4 شكارة', body)

    def test_printed_invoice_has_the_sacks_column_and_total(self):
        from django.template.loader import render_to_string
        html = render_to_string('Invoices/print_main_invoice.html', {
            'date': __import__('datetime').datetime.now(), 'user': 'a', 'shop_setting': self.info, 'count_product': 1,
            'quantity': 10, 'total_sacks': 4.0, 'inv_desc': 0, 'settings_info': None, 'invoice': self.inv,
            'invoice_items': self.inv.invoiceitem_set.all()})
        self.assertIn('الشكاير', html)
        self.assertIn('4 شكارة', html)
        r = self.client.get(reverse('Invoices:PrintInvoice', args=[self.inv.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))
