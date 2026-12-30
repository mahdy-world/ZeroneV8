from datetime import date

from django.test import TestCase
from django.urls import reverse

from Auth.models import User
from Auth.year import set_year
from Core.models import Color, SystemInformation
from Factories.models import Factory, FactoryInSide, ProductQuantityInside
from Invoices.models import Invoice, InvoiceItem
from Products import stock
from Products.models import Product, ProductColorEntry, ProductSellers


class ColorStockTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        SystemInformation.objects.create()
        self.today = date.today()
        self.seller = ProductSellers.objects.create(name='تاجر', initial_balance_debit=0, initial_balance_type=1)
        self.red = Color.objects.create(color_name='أحمر', color_hex_code='#ff0000')
        self.blue = Color.objects.create(color_name='أزرق', color_hex_code='#0000ff')
        # 100 opening (no colour) + 24 red from a factory + 12 blue made inside = 136
        self.prod = Product.objects.create(name='تيشيرت', quantity=100)
        factory = Factory.objects.create(name='مصنع')
        FactoryInSide.objects.create(factory=factory, product=self.prod, color=self.red, product_count=24, date=self.today)
        ProductQuantityInside.objects.create(product_item=self.prod, product_color=self.blue, product_count=12, date=self.today)
        self.inv = self.invoice(1)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(self.today.year)})

    def tearDown(self):
        set_year(None)

    def invoice(self, kind, **kw):
        return Invoice.objects.create(date=self.today, invoice_type=kind, seller=self.seller, customer='x', total=0, **kw)

    def add(self, inv, color, quantity, unit=1, item=None):
        return self.client.post(reverse('Invoices:AddProductInvoice', args=[inv.pk]), {
            'item': (item or self.prod).pk, 'color': color.pk if color else '', 'unit_price': '10',
            'quantity': str(quantity), 'sack_count': '1', 'unit': str(unit), 'total_price': '1',
        })

    def levels(self):
        total, colors, unassigned = stock.current_levels(self.prod)
        return total, colors.get(self.red.pk, 0), colors.get(self.blue.pk, 0), unassigned

    def error(self, response):
        self.assertEqual(response.status_code, 400)
        return ' '.join(sum(response.json()['errors'].values(), []))

    def test_colors_come_from_production(self):
        self.assertEqual(self.levels(), (136, 24, 12, 100))

    def test_selling_more_than_a_colour_holds_is_blocked(self):
        message = self.error(self.add(self.inv, self.red, 3, unit=12))     # 36 > 24
        self.assertIn('أحمر', message)
        self.assertIn('24', message)
        self.assertFalse(InvoiceItem.all_years.exists())
        r = self.add(self.inv, self.red, 2, unit=12)                        # exactly 24
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['color_name'], 'أحمر')

    def test_without_a_colour_only_uncoloured_stock_is_sold(self):
        self.assertIn('اختر اللون', self.error(self.add(self.inv, None, 101)))
        self.assertEqual(self.add(self.inv, None, 100).status_code, 200)

    def test_same_product_in_two_colours_but_not_the_same_twice(self):
        self.assertEqual(self.add(self.inv, self.red, 5).status_code, 200)
        self.assertEqual(self.add(self.inv, self.blue, 5).status_code, 200)
        self.assertIn('مضاف بالفعل', self.error(self.add(self.inv, self.red, 1)))

    def test_product_with_no_stock_cannot_be_sold(self):
        empty = Product.objects.create(name='فاضي', quantity=0)
        self.error(self.add(self.inv, None, 1, item=empty))
        self.error(self.add(self.inv, self.red, 1, item=empty))

    def test_retail_invoice_is_blocked_too(self):
        self.error(self.add(self.invoice(3), self.blue, 13))

    def test_saved_sales_reduce_and_returns_add_back(self):
        sale = self.invoice(1)
        self.assertEqual(self.add(sale, self.red, 20).status_code, 200)
        Invoice.all_years.filter(pk=sale.pk).update(saved=True)
        self.assertEqual(self.levels(), (116, 4, 12, 100))
        self.error(self.add(self.inv, self.red, 5))
        back = self.invoice(2)
        self.assertEqual(self.add(back, self.red, 500).status_code, 200)    # returns are never blocked
        Invoice.all_years.filter(pk=back.pk).update(saved=True)
        self.assertEqual(self.levels()[1], 504)

    def test_update_checks_stock_without_counting_the_line_twice(self):
        self.assertEqual(self.add(self.inv, self.red, 20).status_code, 200)
        line = InvoiceItem.all_years.get()
        url = reverse('Invoices:InvoiceProductsUpdate', args=[line.pk, self.inv.pk])
        page = self.client.get(url).content.decode()
        self.assertIn('أحمر (متاح 24 قطعة)', page)
        data = {'item': self.prod.pk, 'color': self.red.pk, 'unit_price': '10', 'quantity': '24',
                'sack_count': '1', 'unit': '1', 'total_price': '240'}
        ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        self.assertEqual(self.client.post(url, data, **ajax).status_code, 200)
        self.assertEqual(self.client.post(url, dict(data, quantity='25'), **ajax).status_code, 400)
        line.refresh_from_db()
        self.assertEqual(line.quantity, 24)
        # changing the colour is checked against the new colour
        self.assertEqual(self.client.post(url, dict(data, color=self.blue.pk), **ajax).status_code, 400)
        self.assertEqual(self.client.post(url, dict(data, color=self.blue.pk, quantity='12'), **ajax).status_code, 200)

    def test_saving_is_blocked_when_another_invoice_took_the_stock(self):
        other = self.invoice(1)
        self.assertEqual(self.add(self.inv, self.red, 20).status_code, 200)
        self.assertEqual(self.add(other, self.red, 20).status_code, 200)   # drafts do not reserve
        data = {'old_value': '0', 'total': '200', 'discount': '0', 'paid_value': '0', 'overall': '200'}
        self.client.post(reverse('Invoices:InvoiceSave', args=[other.pk]), data)
        self.assertTrue(Invoice.all_years.get(pk=other.pk).saved)
        r = self.client.post(reverse('Invoices:InvoiceSave', args=[self.inv.pk]), data, follow=True)
        self.assertIn('الكمية غير متاحة', r.content.decode())
        self.assertFalse(Invoice.all_years.get(pk=self.inv.pk).saved)

    def test_stock_list_for_the_invoice_page(self):
        url = reverse('Invoices:get_item_stock', args=[self.inv.pk])
        labels = [o['label'] for o in self.client.get(url, {'item': self.prod.pk}).json()['options']]
        self.assertEqual(labels, ['بدون لون (متاح 100 قطعة)', 'أحمر (متاح 24 قطعة)', 'أزرق (متاح 12 قطعة)'])
        self.client.logout()
        self.assertEqual(self.client.get(url, {'item': self.prod.pk}).status_code, 302)

    def test_stocktake_moves_stock_without_changing_the_total(self):
        url = reverse('Products:ProductColors', args=[self.prod.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {'count_%d' % self.red.pk: '100', 'count_%d' % self.blue.pk: '36'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.levels(), (136, 100, 36, 0))
        self.assertEqual(ProductColorEntry.all_years.count(), 2)
        r = self.client.post(url, {'count_%d' % self.red.pk: '101'})
        self.assertContains(r, 'أكبر من رصيد المنتج')
        for bad in ('-1', 'nan', 'inf', 'x'):
            self.assertContains(self.client.post(url, {'count_%d' % self.red.pk: bad}), 'كمية صحيحة')
        self.assertEqual(self.levels(), (136, 100, 36, 0))

    def test_stocktake_fixes_old_sales_that_had_no_colour(self):
        old = self.invoice(1, saved=True)
        InvoiceItem.objects.create(invoice=old, item=self.prod, quantity=130, unit=1, date=self.today)
        self.assertEqual(self.levels(), (6, 24, 12, -30))
        self.error(self.add(self.inv, self.red, 7))        # a colour never exceeds the total
        url = reverse('Products:ProductColors', args=[self.prod.pk])
        self.client.post(url, {'count_%d' % self.red.pk: '6', 'count_%d' % self.blue.pk: '0'})
        self.assertEqual(self.levels(), (6, 6, 0, 0))

    def test_only_admins_can_do_a_stocktake(self):
        User.objects.create_user('u', password='p')
        self.client.login(username='u', password='p')
        url = reverse('Products:ProductColors', args=[self.prod.pk])
        self.assertEqual(self.client.post(url, {'count_%d' % self.red.pk: '1'}).status_code, 403)

    def test_pages_show_the_colour(self):
        self.add(self.inv, self.red, 2)
        page = self.client.get(reverse('Invoices:InvoiceDetail', args=[self.inv.pk])).content.decode()
        self.assertIn('class="inv-color"', page)
        self.assertIn('name="color"', page)
        self.assertIn('value="%d"' % self.prod.pk, page)      # still offered for another colour
        products = self.client.get(reverse('Products:ProductList')).content.decode()
        self.assertIn('pp-colorstock', products)
        r = self.client.get(reverse('Invoices:PrintInvoice', args=[self.inv.pk]))
        self.assertEqual(r.status_code, 200)

    def test_line_follows_the_invoice_date(self):
        old = self.invoice(1)
        Invoice.all_years.filter(pk=old.pk).update(date=date(self.today.year - 1, 12, 31))
        session = self.client.session
        session['selected_year'] = self.today.year - 1
        session.save()
        Product.all_years.filter(pk=self.prod.pk).update(created='%d-01-01T00:00:00Z' % (self.today.year - 1))
        self.assertEqual(self.add(old, None, 1).status_code, 200)
        self.assertEqual(InvoiceItem.all_years.get().date.year, self.today.year - 1)
