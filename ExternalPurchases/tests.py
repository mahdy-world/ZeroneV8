import io
import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone as tz

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from Auth.models import User
from Auth.year import set_year
from Treasury.models import Treasury, TreasuryOperation

from .models import (
    HE_OWES, OWE_HIM, ExternalItem, ExternalPayment, ExternalPurchase, ExternalPurchaseItem, ExternalVendor,
)
from .services import vendor_balance, vendor_statement


def make_treasury(balance=0):
    t = Treasury.objects.create(name='main', balance=0)
    Treasury.all_years.filter(pk=t.pk).update(balance=balance)
    t.refresh_from_db()
    return t


class BaseCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('u', 'u@u.com', 'p')
        self.vendor = ExternalVendor.objects.create(name='buttons co', initial_balance=100, initial_balance_type=OWE_HIM)
        self.item = ExternalItem.objects.create(name='button', unit='علبة', reference_price=12.5)
        self.treasury = make_treasury(1000)

    def tearDown(self):
        set_year(None)

    def purchase(self, day, qty=10, price=20, discount=0, vendor=None):
        p = ExternalPurchase.objects.create(vendor=vendor or self.vendor, date=day, discount=discount, admin=self.user)
        ExternalPurchaseItem.objects.create(purchase=p, item=self.item, quantity=qty, unit_price=price)
        p.recalc()
        return p

    def login(self, year=None):
        self.client.post(reverse('Auth:login'), {'username': 'u', 'password': 'p',
                                                 'year': str(year or date.today().year)})


class AccountTests(BaseCase):
    def test_purchase_total_and_discount(self):
        p = self.purchase(date.today(), qty=10, price=20, discount=15)
        self.assertEqual(p.subtotal, 200)
        self.assertEqual(p.total, 185)

    def test_balance_opening_purchases_payments(self):
        self.purchase(date.today(), qty=10, price=20)                          # +200
        ExternalPayment.objects.create(vendor=self.vendor, value=50, date=date.today(), admin=self.user)
        self.assertEqual(vendor_balance(self.vendor), 100 + 200 - 50)
        he = ExternalVendor.objects.create(name='he owes', initial_balance=70, initial_balance_type=HE_OWES)
        self.assertEqual(vendor_balance(he), -70)

    def test_deleted_purchase_leaves_the_account(self):
        p = self.purchase(date.today())
        ExternalPurchase.all_years.filter(pk=p.pk).update(deleted=True)
        self.assertEqual(vendor_balance(self.vendor), 100)

    def test_balance_carries_over_but_lists_follow_year(self):
        self.purchase(date(2025, 3, 1), qty=10, price=10)                      # 100 in 2025
        self.purchase(date(2026, 3, 1), qty=5, price=10)                       # 50 in 2026
        ExternalPayment.objects.create(vendor=self.vendor, value=30, date=date(2025, 6, 1), admin=self.user)
        set_year(2026)
        self.assertEqual(ExternalPurchase.objects.count(), 1)                  # list: this year only
        self.assertEqual(vendor_balance(self.vendor), 100 + 100 + 50 - 30)     # balance: everything up to 2026
        set_year(2025)
        self.assertEqual(vendor_balance(self.vendor), 100 + 100 - 30)

    def test_statement_opening_and_running_balance(self):
        self.purchase(date(2025, 3, 1), qty=10, price=10)                      # 100
        self.purchase(date(2026, 2, 1), qty=5, price=10)                       # 50
        ExternalPayment.objects.create(vendor=self.vendor, value=40, date=date(2026, 3, 1), admin=self.user)
        set_year(2026)
        st = vendor_statement(self.vendor)
        self.assertEqual(st['opening'], 200)                                   # 100 opening + 100 from 2025
        self.assertEqual([e['kind'] for e in st['entries']], ['purchase', 'payment'])
        self.assertEqual([e['balance'] for e in st['entries']], [250, 210])
        self.assertEqual(st['closing'], 210)
        self.assertEqual((st['total_purchases'], st['total_payments']), (50, 40))
        # explicit dates override the selected year
        st = vendor_statement(self.vendor, date(2025, 1, 1), date(2025, 12, 31))
        self.assertEqual(st['opening'], 100)
        self.assertEqual(st['closing'], 200)

    def test_vendor_visible_from_start_year(self):
        late = ExternalVendor.objects.create(name='late', start_date=date(2026, 5, 1))
        set_year(2025)
        self.assertNotIn(late, ExternalVendor.objects.all())
        set_year(2026)
        self.assertIn(late, ExternalVendor.objects.all())


class PaymentTreasuryTests(BaseCase):
    def test_payment_moves_treasury_and_delete_reverses(self):
        pay = ExternalPayment(vendor=self.vendor, value=300, date=date.today(), treasury=self.treasury, admin=self.user)
        pay.save()
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 700)
        self.assertEqual(TreasuryOperation.all_years.filter(treasury=self.treasury, operation_type=2).count(), 1)
        pay.delete()
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 1000)
        self.assertEqual(ExternalPayment.all_years.count(), 0)

    def test_insufficient_treasury_balance_rejected(self):
        pay = ExternalPayment(vendor=self.vendor, value=5000, date=date.today(), treasury=self.treasury, admin=self.user)
        with self.assertRaises(ValidationError):
            pay.save()
        self.assertEqual(ExternalPayment.all_years.count(), 0)

    def test_payment_without_treasury_only_hits_the_account(self):
        ExternalPayment(vendor=self.vendor, value=40, date=date.today(), admin=self.user).save()
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 1000)
        self.assertEqual(vendor_balance(self.vendor), 60)


class ViewTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.tmp)
        self.override.enable()
        self.login()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp, ignore_errors=True)
        super().tearDown()

    def formset(self, rows, **extra):
        data = {'vendor': self.vendor.pk, 'date': date.today().isoformat(), 'discount': '0', 'invoice_no': 'A-77',
                'items-TOTAL_FORMS': len(rows), 'items-INITIAL_FORMS': 0,
                'items-MIN_NUM_FORMS': 0, 'items-MAX_NUM_FORMS': 1000}
        for i, (item, qty, price) in enumerate(rows):
            data.update({f'items-{i}-item': item, f'items-{i}-quantity': qty, f'items-{i}-unit_price': price})
        data.update(extra)
        return data

    def test_pages_render(self):
        for name, args in (('VendorList', None), ('VendorCreate', None), ('VendorDetail', [self.vendor.pk]),
                           ('VendorUpdate', [self.vendor.pk]), ('ItemList', None), ('ItemCreate', None),
                           ('PurchaseList', None), ('PurchaseCreate', None), ('PaymentList', None),
                           ('PaymentCreate', None)):
            r = self.client.get(reverse('ExternalPurchases:' + name, args=args))
            self.assertEqual(r.status_code, 200, name)

    def test_create_purchase_with_items_updates_account(self):
        r = self.client.post(reverse('ExternalPurchases:PurchaseCreate'),
                             self.formset([(self.item.pk, '10', '20'), (self.item.pk, '5', '4')], discount='20'))
        self.assertEqual(r.status_code, 302, getattr(r, 'content', b'')[:0])
        p = ExternalPurchase.objects.get()
        self.assertEqual(p.items.count(), 2)
        self.assertEqual(p.total, 200 + 20 - 20)
        self.assertEqual(vendor_balance(self.vendor), 100 + 200)
        self.assertContains(self.client.get(reverse('ExternalPurchases:PurchaseDetail', args=[p.pk])), 'A-77')

    def test_purchase_validation(self):
        url = reverse('ExternalPurchases:PurchaseCreate')
        # no items
        r = self.client.post(url, self.formset([('', '', '')]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ExternalPurchase.objects.count(), 0)
        # discount bigger than the items
        r = self.client.post(url, self.formset([(self.item.pk, '1', '10')], discount='99'))
        self.assertContains(r, 'الخصم أكبر من إجمالي البنود')
        self.assertEqual(ExternalPurchase.objects.count(), 0)

    def test_edit_purchase_recalculates(self):
        p = self.purchase(date.today(), qty=10, price=20)
        line = p.items.get()
        data = {'vendor': self.vendor.pk, 'date': date.today().isoformat(), 'discount': '0',
                'items-TOTAL_FORMS': 1, 'items-INITIAL_FORMS': 1, 'items-MIN_NUM_FORMS': 0, 'items-MAX_NUM_FORMS': 1000,
                'items-0-id': line.pk, 'items-0-purchase': p.pk, 'items-0-item': self.item.pk,
                'items-0-quantity': '3', 'items-0-unit_price': '10'}
        r = self.client.post(reverse('ExternalPurchases:PurchaseUpdate', args=[p.pk]), data)
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.total, 30)
        self.assertEqual(vendor_balance(self.vendor), 130)

    def test_delete_purchase_and_vendor_rules(self):
        p = self.purchase(date.today())
        r = self.client.post(reverse('ExternalPurchases:VendorDelete', args=[self.vendor.pk]), follow=True)
        self.assertTrue(ExternalVendor.all_years.get(pk=self.vendor.pk).deleted is False)   # has transactions
        self.client.post(reverse('ExternalPurchases:PurchaseDelete', args=[p.pk]))
        self.assertEqual(vendor_balance(self.vendor), 100)
        empty = ExternalVendor.objects.create(name='empty')
        self.client.post(reverse('ExternalPurchases:VendorDelete', args=[empty.pk]))
        self.assertTrue(ExternalVendor.all_years.get(pk=empty.pk).deleted)

    def test_duplicate_vendor_name_rejected(self):
        r = self.client.post(reverse('ExternalPurchases:VendorCreate'),
                             {'name': 'BUTTONS CO', 'start_date': date.today().isoformat(),
                              'initial_balance': '0', 'initial_balance_type': 1})
        self.assertContains(r, 'يوجد مورد بنفس الاسم')

    def test_payment_flow_and_treasury_error(self):
        url = reverse('ExternalPurchases:PaymentCreate')
        r = self.client.post(url, {'vendor': self.vendor.pk, 'date': date.today().isoformat(),
                                   'value': '250', 'treasury': self.treasury.pk, 'reason': 'part'})
        self.assertEqual(r.status_code, 302)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 750)
        pay = ExternalPayment.objects.get()
        # too much for the treasury -> form error, nothing saved
        r = self.client.post(url, {'vendor': self.vendor.pk, 'date': date.today().isoformat(),
                                   'value': '99999', 'treasury': self.treasury.pk})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ExternalPayment.objects.count(), 1)
        # delete gives the money back
        self.client.post(reverse('ExternalPurchases:PaymentDelete', args=[pay.pk]))
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 1000)

    def test_statement_page_and_pdfs(self):
        p = self.purchase(date.today())
        ExternalPayment.objects.create(vendor=self.vendor, value=10, date=date.today(), admin=self.user)
        r = self.client.get(reverse('ExternalPurchases:VendorDetail', args=[self.vendor.pk]))
        self.assertContains(r, 'رصيد أول الفترة')
        self.assertContains(r, reverse('ExternalPurchases:PurchaseDetail', args=[p.pk]))
        for name, args in (('VendorPdf', [self.vendor.pk]), ('PurchasePdf', [p.pk])):
            r = self.client.get(reverse('ExternalPurchases:' + name, args=args))
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.content.startswith(b'%PDF'), name)

    def test_purchase_image_upload_and_year_filter(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), (1, 2, 3)).save(buf, 'PNG')
        data = self.formset([(self.item.pk, '1', '10')])
        data['image'] = SimpleUploadedFile('inv.png', buf.getvalue(), content_type='image/png')
        self.client.post(reverse('ExternalPurchases:PurchaseCreate'), data)
        p = ExternalPurchase.objects.get()
        self.assertTrue(p.image.name.startswith('external_purchases/'))
        self.assertContains(self.client.get(reverse('ExternalPurchases:PurchaseDetail', args=[p.pk])), p.image.url)
        old = self.purchase(date(2025, 1, 1))
        body = self.client.get(reverse('ExternalPurchases:PurchaseList')).content.decode()
        self.assertIn(f'/purchases/{p.pk}/', body)
        self.assertNotIn(f'/purchases/{old.pk}/', body)                 # the 2025 invoice is hidden

    def test_sidebar_and_permission(self):
        from Core.models import Modules, SystemSettings
        Modules.objects.create(supplier_active=True)
        r = self.client.get(reverse('Core:index'))
        self.assertContains(r, reverse('ExternalPurchases:VendorList'))
        SystemSettings.objects.update_or_create(id=1, defaults={'supplier_user': False})
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(date.today().year)})
        self.assertEqual(c2.get(reverse('ExternalPurchases:VendorList')).status_code, 404)
        self.assertNotContains(c2.get(reverse('Core:index')), reverse('ExternalPurchases:VendorList'))


class ChequeLinkTests(BaseCase):
    """Outgoing cheques to an external vendor hit his account when they clear."""

    def cheque(self, **kw):
        from Cheques.models import OUTGOING, PARTY_EXTERNAL, Cheque
        data = dict(direction=OUTGOING, cheque_no='C1', bank_name='NBE', amount=60,
                    party_type=PARTY_EXTERNAL, external_vendor=self.vendor, admin=self.user,
                    issue_date=date.today(), due_date=date.today() + timedelta(days=5))
        data.update(kw)
        return Cheque.objects.create(**data)

    def test_form_rules(self):
        from Cheques.forms import ChequeForm
        from Cheques.models import INCOMING, OUTGOING, PARTY_EXTERNAL
        base = dict(party_type=PARTY_EXTERNAL, external_vendor=self.vendor.pk, cheque_no='1', bank_name='b',
                    amount=10, issue_date=date.today(), due_date=date.today())
        bad = ChequeForm(dict(base, direction=INCOMING))
        self.assertFalse(bad.is_valid())
        self.assertIn('direction', bad.errors)
        ok = ChequeForm(dict(base, direction=OUTGOING))
        self.assertTrue(ok.is_valid(), ok.errors)
        missing = ChequeForm(dict(base, direction=OUTGOING, external_vendor=''))
        self.assertFalse(missing.is_valid())
        self.assertIn('external_vendor', missing.errors)

    def test_clearing_pays_the_vendor_and_return_reverses(self):
        from Cheques.models import CLEARED, RETURNED
        from Cheques.services import change_status
        c = self.cheque()
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        self.assertEqual(vendor_balance(self.vendor), 100 - 60)               # his account went down
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 940)
        pay = ExternalPayment.all_years.get()
        self.assertIn('شيك رقم C1', pay.reason)
        change_status(c, RETURNED, self.user)
        self.assertEqual(vendor_balance(self.vendor), 100)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 1000)
        self.assertEqual(ExternalPayment.all_years.count(), 0)

    def test_not_enough_treasury_balance(self):
        from Cheques.models import PENDING
        from Cheques.services import ChequeError, change_status
        from Cheques.models import CLEARED
        c = self.cheque(amount=5000)
        with self.assertRaises(ChequeError):
            change_status(c, CLEARED, self.user, treasury=self.treasury)
        self.assertEqual(vendor_balance(self.vendor), 100)
        self.assertEqual(ExternalPayment.all_years.count(), 0)

    def test_endorse_incoming_cheque_to_vendor(self):
        from Cheques.models import INCOMING, PARTY_EXTERNAL, PARTY_SELLER, RETURNED, Cheque
        from Cheques.services import change_status, endorse_cheque
        from Products.models import ProductSellers, SellerPayments
        seller = ProductSellers.objects.create(name='ahmed', initial_balance_debit=0, initial_balance_type=1)
        c = Cheque.objects.create(direction=INCOMING, cheque_no='IN1', bank_name='b', amount=70,
                                  party_type=PARTY_SELLER, seller=seller, issue_date=date.today(),
                                  due_date=date.today())
        endorse_cheque(c, PARTY_EXTERNAL, self.vendor.pk, self.user)
        self.assertEqual(vendor_balance(self.vendor), 30)
        self.assertEqual(SellerPayments.all_years.count(), 1)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 1000)                          # no treasury movement
        change_status(c, RETURNED, self.user)
        self.assertEqual(vendor_balance(self.vendor), 100)
        self.assertEqual(ExternalPayment.all_years.count(), 0)

    def test_return_survives_a_payment_deleted_by_hand(self):
        from Cheques.models import CLEARED, RETURNED
        from Cheques.services import change_status
        c = self.cheque()
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        ExternalPayment._base_manager.filter(pk=ExternalPayment.all_years.get().pk).delete()   # bypasses the model
        change_status(c, RETURNED, self.user)                                   # must not crash
        c.refresh_from_db()
        self.assertEqual(c.status, RETURNED)

    def test_cheque_payments_are_protected_on_the_vendor_page(self):
        from Cheques.models import CLEARED
        from Cheques.services import change_status
        c = self.cheque()
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        manual = ExternalPayment(vendor=self.vendor, value=5, date=date.today(), admin=self.user)
        manual.save()
        cheque_pay = ExternalPayment.all_years.exclude(pk=manual.pk).get()
        self.login()
        # the ledger links to the cheque instead of offering edit / delete
        r = self.client.get(reverse('ExternalPurchases:VendorDetail', args=[self.vendor.pk]))
        self.assertContains(r, reverse('Cheques:ChequeDetail', args=[c.pk]))
        self.assertContains(r, reverse('ExternalPurchases:PaymentDelete', args=[manual.pk]))
        self.assertNotContains(r, reverse('ExternalPurchases:PaymentDelete', args=[cheque_pay.pk]))
        # direct requests are refused too
        self.client.post(reverse('ExternalPurchases:PaymentDelete', args=[cheque_pay.pk]))
        self.assertTrue(ExternalPayment.all_years.filter(pk=cheque_pay.pk).exists())
        r = self.client.get(reverse('ExternalPurchases:PaymentUpdate', args=[cheque_pay.pk]))
        self.assertEqual(r.status_code, 302)
        # a manual payment can still be deleted
        self.client.post(reverse('ExternalPurchases:PaymentDelete', args=[manual.pk]))
        self.assertFalse(ExternalPayment.all_years.filter(pk=manual.pk).exists())

    def test_vendor_page_shows_open_cheques_and_prefilled_new_cheque(self):
        self.cheque(amount=60)
        self.cheque(cheque_no='C2', amount=40)
        self.login()
        r = self.client.get(reverse('ExternalPurchases:VendorDetail', args=[self.vendor.pk]))
        self.assertContains(r, 'شيكات صادرة لهذا المورد غير مصروفة')
        self.assertContains(r, 'party_type=external_vendor')
        # balance 100 - 100 open cheques = 0
        self.assertEqual(r.context['open_total'], 100)
        self.assertEqual(r.context['after_cheques'], 0)
        # the "new cheque" link pre-fills the form
        r = self.client.get(reverse('Cheques:ChequeCreate') + f'?party_type=external_vendor&external_vendor={self.vendor.pk}&direction=2')
        form = r.context['form']
        self.assertEqual(form.initial['external_vendor'], self.vendor.pk)
        self.assertEqual(form.initial['party_type'], 'external_vendor')
        # the cheque list can be filtered by the vendor
        body = self.client.get(reverse('Cheques:ChequeList') + f'?external_vendor={self.vendor.pk}').content.decode()
        self.assertIn('C1', body)
        self.assertIn('buttons co', body)

    def test_create_via_view_and_party_pdf(self):
        from Cheques.models import Cheque
        self.login()
        r = self.client.post(reverse('Cheques:ChequeCreate'), {
            'direction': 2, 'party_type': 'external_vendor', 'external_vendor': self.vendor.pk,
            'cheque_no': '900', 'bank_name': 'CIB', 'amount': '25',
            'issue_date': date.today().isoformat(), 'due_date': date.today().isoformat()})
        self.assertEqual(r.status_code, 302)
        c = Cheque.objects.get(cheque_no='900')
        self.assertEqual(c.party_display, 'buttons co')
        r = self.client.get(reverse('Cheques:ChequePartyPdf', args=['external_vendor', self.vendor.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertEqual(self.client.get(reverse('Cheques:ChequePdf', args=[c.pk])).status_code, 200)


class ReportTests(BaseCase):
    def setUp(self):
        super().setUp()
        from .models import ExternalItem
        self.b = ExternalVendor.objects.create(name='box co', initial_balance=0)
        self.button = self.item                                    # accessory, علبة
        self.zip = ExternalItem.objects.create(name='zip', category='accessory', unit='دستة')
        self.box = ExternalItem.objects.create(name='box', category='packaging', unit='قطعة')

        def buy(day, vendor, rows, discount=0):
            p = ExternalPurchase.objects.create(vendor=vendor, date=day, discount=discount, admin=self.user)
            for item, qty, price in rows:
                ExternalPurchaseItem.objects.create(purchase=p, item=item, quantity=qty, unit_price=price)
            p.recalc()
            return p

        self.p25 = buy(date(2025, 3, 1), self.vendor, [(self.button, 10, 10)])
        self.p26a = buy(date(2026, 1, 10), self.vendor, [(self.button, 20, 12), (self.zip, 5, 20)], discount=34)
        self.p26b = buy(date(2026, 2, 5), self.b, [(self.button, 10, 9), (self.box, 4, 25)])
        ExternalPayment.objects.create(vendor=self.vendor, value=150, date=date(2026, 2, 1), admin=self.user)
        ExternalPayment.objects.create(vendor=self.b, value=90, date=date(2026, 3, 1), admin=self.user)

    def rows(self, report):
        return {r['item'].name: r for r in report['rows']}

    def test_purchases_report_for_the_selected_year(self):
        from .reports import build_purchases_report
        set_year(2026)
        r = build_purchases_report()
        self.assertEqual(r['invoice_count'], 2)
        self.assertEqual((r['gross'], r['discount'], r['net'], r['paid']), (530, 34, 496, 240))
        self.assertEqual(r['net_change'], 256)
        a, b = r['vendor_rows']                                   # sorted by purchases
        self.assertEqual(a['vendor'], self.vendor)
        self.assertEqual((a['opening'], a['purchases'], a['payments'], a['closing'], a['invoices'], a['discount']),
                         (200, 306, 150, 356, 1, 34))
        self.assertEqual((b['opening'], b['purchases'], b['payments'], b['closing']), (0, 190, 90, 100))
        self.assertEqual(r['totals_vendor']['closing'], 456)
        months = {m['label']: m for m in r['month_rows']}
        self.assertEqual(sorted(months), ['2026-01', '2026-02', '2026-03'])
        self.assertEqual((months['2026-01']['purchases'], months['2026-01']['bar']), (306, 100))
        self.assertEqual((months['2026-02']['purchases'], months['2026-02']['payments']), (190, 150))
        self.assertEqual(months['2026-03']['payments'], 90)
        self.assertEqual(r['top_items'][0]['item'], self.button)

    def test_period_overrides_and_vendor_filter(self):
        from .reports import build_purchases_report
        set_year(2026)
        r = build_purchases_report(date(2025, 1, 1), date(2026, 12, 31))       # explicit dates cross years
        self.assertEqual(r['invoice_count'], 3)
        r = build_purchases_report(vendor=self.b)
        self.assertEqual((r['invoice_count'], r['net']), (1, 190))
        self.assertEqual(len(r['vendor_rows']), 1)
        set_year(None)
        self.assertEqual(build_purchases_report()['invoice_count'], 3)         # no year = all time

    def test_deleted_invoice_is_ignored(self):
        from .reports import build_items_report, build_purchases_report
        ExternalPurchase.all_years.filter(pk=self.p26a.pk).update(deleted=True)
        set_year(2026)
        self.assertEqual(build_purchases_report()['invoice_count'], 1)
        self.assertNotIn('zip', self.rows(build_items_report()))

    def test_items_report_numbers(self):
        from .reports import build_items_report
        set_year(2026)
        rep = build_items_report()
        by = self.rows(rep)
        btn = by['button']
        self.assertEqual((btn['quantity'], btn['gross'], btn['net']), (30, 330, 306))     # 216 + 90
        self.assertEqual((btn['avg_price'], btn['min_price'], btn['max_price']), (11, 9, 12))
        self.assertEqual((btn['last_price'], btn['last_date']), (9, date(2026, 2, 5)))
        self.assertEqual((btn['purchases'], btn['vendors']), (2, 2))
        self.assertEqual((by['zip']['gross'], by['zip']['net']), (100, 90))                # discount spread
        self.assertEqual((by['box']['gross'], by['box']['net']), (100, 100))
        self.assertEqual([r['item'].name for r in rep['rows']], ['button', 'box', 'zip'])  # by net value
        self.assertEqual((rep['totals']['gross'], rep['totals']['net'], rep['totals']['items']), (530, 496, 3))
        self.assertEqual(rep['totals']['purchases'], 2)

    def test_items_report_filters_and_sorting(self):
        from .reports import build_items_report
        set_year(2026)
        names = lambda rep: [r['item'].name for r in rep['rows']]
        self.assertEqual(names(build_items_report(category='packaging')), ['box'])
        self.assertEqual(names(build_items_report(q='ZI')), ['zip'])
        self.assertEqual(names(build_items_report(vendor=self.b)), ['box', 'button'])
        self.assertEqual(names(build_items_report(sort='quantity')), ['button', 'zip', 'box'])
        self.assertEqual(names(build_items_report(sort='name')), ['box', 'button', 'zip'])
        self.assertEqual(names(build_items_report(sort='count'))[0], 'button')
        wide = self.rows(build_items_report(date(2025, 1, 1), date(2026, 12, 31)))['button']
        self.assertEqual((wide['quantity'], wide['gross'], wide['purchases']), (40, 430, 3))
        self.assertEqual(wide['avg_price'], 10.75)

    def test_item_detail_vendor_comparison_and_chart(self):
        from .reports import build_item_detail
        set_year(None)
        d = build_item_detail(self.button)
        self.assertEqual([h['date'] for h in d['history']], [date(2025, 3, 1), date(2026, 1, 10), date(2026, 2, 5)])
        self.assertEqual([h['price'] for h in d['history']], [10, 12, 9])
        va, vb = d['vendor_rows'][1], d['vendor_rows'][0]                        # sorted cheapest first
        self.assertEqual(vb['vendor'], self.b)
        self.assertEqual(d['cheapest']['vendor'], self.b)
        self.assertEqual((vb['avg_price'], va['avg_price']), (9, 11.33))          # (100+240)/30
        self.assertEqual((d['chart']['lo'], d['chart']['hi']), (9, 12))
        self.assertEqual(len(d['chart']['dots']), 3)
        single = build_item_detail(self.zip)
        self.assertIsNone(single['chart'])                                       # one point: no chart
        self.assertIsNone(single['cheapest'])

    def test_report_pages_and_pdfs(self):
        self.login(2026)
        pages = (('ReportPurchases', None), ('ReportItems', None), ('ReportItem', [self.button.pk]))
        for name, args in pages:
            r = self.client.get(reverse('ExternalPurchases:' + name, args=args))
            self.assertEqual(r.status_code, 200, name)
        body = self.client.get(reverse('ExternalPurchases:ReportItems') + '?category=packaging').content.decode()
        self.assertIn('box', body)
        self.assertNotIn('>zip<', body)
        self.assertContains(self.client.get(reverse('ExternalPurchases:ReportItem', args=[self.button.pk])), '<svg')
        for name, args in (('ReportPurchasesPdf', None), ('ReportItemsPdf', None), ('ReportItemPdf', [self.button.pk])):
            r = self.client.get(reverse('ExternalPurchases:' + name, args=args) + '?vendor=%d' % self.vendor.pk)
            self.assertEqual(r.status_code, 200, name)
            self.assertTrue(r.content.startswith(b'%PDF'), name)

    def test_links_and_permission(self):
        from Core.models import Modules, SystemSettings
        Modules.objects.create(supplier_active=True)
        self.login(2026)
        self.assertContains(self.client.get(reverse('Core:index')), reverse('ExternalPurchases:ReportItems'))
        self.assertContains(self.client.get(reverse('ExternalPurchases:ItemList')),
                            reverse('ExternalPurchases:ReportItem', args=[self.button.pk]))
        SystemSettings.objects.update_or_create(id=1, defaults={'supplier_user': False})
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': '2026'})
        for name in ('ReportPurchases', 'ReportItems'):
            self.assertEqual(c2.get(reverse('ExternalPurchases:' + name)).status_code, 404)
