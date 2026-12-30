from datetime import date

from django.test import TestCase
from django.urls import reverse

from Auth.models import User
from Auth.year import set_year
from Cheques.models import CLEARED, Cheque
from Cheques.services import change_status
from Core.models import Color, SystemInformation
from Factories.models import Factory, FactoryInSide, FactoryReturned, Supplier, SupplierPayment, SupplierQuantity
from Factories.services import supplier_account
from Products import stock
from Products.models import Product
from Treasury.models import Treasury


class SupplierTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        SystemInformation.objects.create()
        self.today = date.today()
        self.red = Color.objects.create(color_name='أحمر', color_hex_code='#ff0000')
        self.prod = Product.objects.create(name='تيشيرت', quantity=10)
        FactoryInSide.objects.create(factory=Factory.objects.create(name='م'), product=self.prod,
                                     color=self.red, product_count=20, date=self.today)
        self.vendor = Supplier.objects.create(name='مورد القاهرة', type=1)
        self.buyer = Supplier.objects.create(name='مستورد دبي', type=2)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(self.today.year)})

    def tearDown(self):
        set_year(None)

    def add(self, supplier, count, color=None, price=5):
        return self.client.post(reverse('Factories:AddSupplierQuantity', args=[supplier.pk]), {
            'date': self.today, 'product': self.prod.pk, 'color': color.pk if color else '',
            'product_count': count, 'product_price': price, 'total_account': '999999'}, follow=True)

    def levels(self):
        total, colors, unassigned = stock.current_levels(self.prod)
        return total, colors.get(self.red.pk, 0), unassigned

    def test_supplier_adds_to_the_colour_and_the_total_is_computed_here(self):
        self.add(self.vendor, 6, self.red)
        self.assertEqual(self.levels(), (36, 26, 10))
        self.assertEqual(SupplierQuantity.all_years.get().total_account, 30)

    def test_importer_cannot_take_more_than_the_colour_holds(self):
        r = self.add(self.buyer, 21, self.red)
        self.assertContains(r, 'الكمية غير متاحة')
        self.assertContains(self.add(self.buyer, 11), 'اختر اللون')
        self.assertFalse(SupplierQuantity.all_years.exists())
        self.add(self.buyer, 20, self.red)
        self.assertEqual(self.levels(), (10, 0, 10))

    def test_editing_an_importer_line_gives_its_pieces_back_first(self):
        self.add(self.buyer, 15, self.red)
        line = SupplierQuantity.all_years.get()
        url = reverse('Factories:SupplierQuantityUpdate', args=[line.pk])
        self.assertContains(self.client.get(url), 'أحمر (متاح 20 قطعة)')
        data = {'date': self.today, 'product': self.prod.pk, 'color': self.red.pk, 'product_count': 21,
                'product_price': 5, 'total_account': 0}
        self.assertContains(self.client.post(url, data, follow=True), 'الكمية غير متاحة')
        line.refresh_from_db()
        self.assertEqual(line.product_count, 15)
        self.client.post(url, dict(data, product_count=20))
        line.refresh_from_db()
        self.assertEqual((line.product_count, line.total_account), (20, 100))

    def test_colour_list(self):
        def labels(supplier):
            url = reverse('Factories:SupplierStock', args=[supplier.pk])
            return [o['label'] for o in self.client.get(url, {'item': self.prod.pk}).json()['options']]
        self.assertEqual(labels(self.buyer), ['بدون لون (متاح 10 قطعة)', 'أحمر (متاح 20 قطعة)'])
        self.assertEqual(labels(self.vendor), ['بدون لون', 'أحمر'])

    def test_balance_on_list_pages_and_no_trash_while_open(self):
        self.add(self.vendor, 10)
        self.add(self.buyer, 4)
        for kind, label in ((1, 'له عندنا'), (2, 'عليه لنا')):
            page = self.client.get(reverse('Factories:SupplierList', args=[kind]))
            self.assertContains(page, label)
            self.assertContains(page, 'pp-mini locked')
        self.assertContains(self.client.get(reverse('Core:SpSupplierSearch', args=[1]), {'supplier': 'القاهرة'}), 'مورد القاهرة')
        self.client.post(reverse('Factories:SupplierDelete', args=[self.vendor.pk]), {'deleted': ''})
        self.assertFalse(Supplier.all_years.get(pk=self.vendor.pk).deleted)

    def test_quantity_and_payment_pages(self):
        self.add(self.vendor, 2, self.red)
        page = self.client.get(reverse('Factories:SupplierQuantity', args=[self.vendor.pk]))
        for text in ('Quantable', 'ModelFltr', 'تيشيرت - أحمر', 'sup-kpis'):
            self.assertContains(page, text)
        page = self.client.get(reverse('Factories:SupplierPayment', args=[self.vendor.pk]))
        for text in ('Paytable', 'DelModal', 'party_type=supplier'):
            self.assertContains(page, text)

    def test_a_payment_made_by_cheque_is_changed_from_the_cheque_only(self):
        Treasury.objects.bulk_create([Treasury(name='خزنة', balance=1000)])
        treasury = Treasury.all_years.get()
        cheque = Cheque.objects.create(direction=2, cheque_no='77', bank_name='b', amount=100, issue_date=self.today,
                                       due_date=self.today, party_type='supplier', supplier=self.vendor)
        change_status(cheque, CLEARED, self.admin, treasury=treasury)
        payment = SupplierPayment.all_years.get()
        page = self.client.get(reverse('Factories:SupplierPayment', args=[self.vendor.pk]))
        self.assertContains(page, 'من شيك 77')
        self.client.get(reverse('Factories:DelSupplierPayment', args=[payment.pk]))
        self.assertTrue(SupplierPayment.all_years.filter(pk=payment.pk).exists())
        r = self.client.get(reverse('Factories:SupplierPaymentUpdate', args=[payment.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(supplier_account(self.vendor)[1], 100)

    def test_actions_need_login_and_delete_needs_an_admin(self):
        self.add(self.vendor, 1)
        line = SupplierQuantity.all_years.get()
        url = reverse('Factories:DelSupplierQuantity', args=[line.pk])
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        User.objects.create_user('u', password='p')
        self.client.login(username='u', password='p')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertTrue(SupplierQuantity.all_years.exists())


class FactoryReturnTests(TestCase):

    def setUp(self):
        SupplierTests.setUp(self)
        self.factory = Factory.objects.get()
        self.blue = Color.objects.create(color_name='أزرق', color_hex_code='#0000ff')

    def tearDown(self):
        set_year(None)

    levels = SupplierTests.levels

    def give_back(self, count, color=None, factory=None):
        return self.client.post(reverse('Factories:FactoryReturnedCreate'), {
            'id': (factory or self.factory).pk, 'date': self.today, 'returned_product': self.prod.pk,
            'returned_color': color.pk if color else '', 'item_count': count, 'item_price': 5,
            'total_price': 999999}, HTTP_X_REQUESTED_WITH='XMLHttpRequest').json()

    def test_a_return_takes_from_its_colour(self):
        self.assertEqual(self.give_back(8, self.red), {'msg': 1})
        self.assertEqual(self.levels(), (22, 12, 10))
        self.assertEqual(FactoryReturned.all_years.get().total_price, 40)

    def test_blocked_beyond_stock_or_what_the_factory_delivered(self):
        self.assertIn('20 قطعة فقط', self.give_back(21, self.red)['error'])
        self.assertIn('اختر اللون', self.give_back(1)['error'])
        self.assertIn('0 قطعة فقط', self.give_back(1, self.blue)['error'])
        other = Factory.objects.create(name='تاني')
        self.assertIn('0 قطعة فقط', self.give_back(1, self.red, other)['error'])
        # taken by an importer: the factory delivered 20 but only 5 are left here
        self.client.post(reverse('Factories:AddSupplierQuantity', args=[self.buyer.pk]), {
            'date': self.today, 'product': self.prod.pk, 'color': self.red.pk, 'product_count': 15, 'product_price': 1})
        self.assertIn('المتاح', self.give_back(6, self.red)['error'])
        self.assertFalse(FactoryReturned.all_years.exists())
        self.assertEqual(self.give_back(5, self.red), {'msg': 1})

    def test_colour_list_and_editing(self):
        url = reverse('Factories:ReturnColors', args=[self.factory.pk])
        options = self.client.get(url, {'item': self.prod.pk}).json()['options']
        self.assertEqual([o['label'] for o in options], ['أحمر (متاح 20 قطعة)'])
        self.give_back(15, self.red)
        line = FactoryReturned.all_years.get()
        edit = reverse('Factories:FactoryReturnedUpdate', args=[line.pk])
        self.assertContains(self.client.get(edit), 'أحمر (متاح 20 قطعة)')
        data = {'date': self.today, 'color': self.red.pk, 'item_count': 21, 'item_price': 5, 'total_price': 0}
        self.client.post(edit, data)
        line.refresh_from_db()
        self.assertEqual(line.item_count, 15)
        self.client.post(edit, dict(data, item_count=20))
        line.refresh_from_db()
        self.assertEqual((line.item_count, line.total_price, line.color), (20, 100, self.red))

    def test_login_and_admin(self):
        self.give_back(1, self.red)
        line = FactoryReturned.all_years.get()
        post = lambda: self.client.post(reverse('Factories:ReturnedDelete'), {'returned_id': line.pk},
                                        HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        User.objects.create_user('u', password='p')
        self.client.logout()
        self.assertEqual(post().status_code, 302)
        self.client.login(username='u', password='p')
        self.assertEqual(post().status_code, 403)
        self.client.login(username='a', password='p')
        self.assertEqual(post().status_code, 200)
        self.assertFalse(FactoryReturned.all_years.exists())
