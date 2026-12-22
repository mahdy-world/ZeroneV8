from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from Auth.models import User
from Auth.year import set_year
from Factories.models import Factory, Payment, Supplier
from Products.models import ProductSellers, SellerPayments
from Products.templatetags.products_tags import sellers_debit
from Treasury.models import Treasury, TreasuryOperation

from .forms import ChequeForm
from .models import (CANCELLED, CLEARED, DEPOSITED, ENDORSED, INCOMING, OUTGOING, PARTY_FACTORY, PARTY_OTHER,
                     PARTY_SELLER, PARTY_SUPPLIER, PARTY_WOOL, PENDING, RETURNED, Cheque, cheque_alerts)
from .services import ChequeError, change_status, delete_cheque


def make_treasury(balance=0):
    t = Treasury.objects.create(name='main', balance=0)
    Treasury.all_years.filter(pk=t.pk).update(balance=balance)
    t.refresh_from_db()
    return t


class ChequeServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('u', 'u@u.com', 'p')
        self.seller = ProductSellers.objects.create(name='trader', initial_balance_debit=0, initial_balance_type=1)
        self.factory = Factory.objects.create(name='fac')
        self.treasury = make_treasury(0)

    def tearDown(self):
        set_year(None)

    def cheque(self, **kw):
        data = dict(direction=INCOMING, cheque_no='100', bank_name='NBE', amount=500,
                    party_type=PARTY_SELLER, seller=self.seller, admin=self.user,
                    due_date=date.today() + timedelta(days=3))
        data.update(kw)
        return Cheque.objects.create(**data)

    def test_incoming_seller_clear_and_return(self):
        c = self.cheque()
        change_status(c, DEPOSITED, self.user)
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 500)
        self.assertEqual(SellerPayments.all_years.filter(seller=self.seller, paid_type=1).count(), 1)
        self.assertEqual(sellers_debit(self.seller.id), 500.0)   # trader now has credit

        change_status(c, RETURNED, self.user)                     # bounced -> everything reversed
        self.treasury.refresh_from_db()
        c.refresh_from_db()
        self.assertEqual(self.treasury.balance, 0)
        self.assertEqual(SellerPayments.all_years.count(), 0)
        self.assertEqual(c.status, RETURNED)
        self.assertIsNone(c.cleared_date)
        self.assertEqual(c.logs.count(), 3)

    def test_outgoing_factory_needs_balance(self):
        c = self.cheque(direction=OUTGOING, party_type=PARTY_FACTORY, seller=None, factory=self.factory)
        with self.assertRaises(ChequeError):
            change_status(c, CLEARED, self.user, treasury=self.treasury)
        c.refresh_from_db()
        self.assertEqual(c.status, PENDING)
        self.assertEqual(Payment.all_years.count(), 0)

        Treasury.all_years.filter(pk=self.treasury.pk).update(balance=800)
        self.treasury.refresh_from_db()
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 300)
        self.assertEqual(Payment.all_years.filter(factory=self.factory, price=500).count(), 1)

    def test_other_party_plain_treasury_operation(self):
        c = self.cheque(party_type=PARTY_OTHER, seller=None, party_name='someone')
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 500)
        self.assertEqual(TreasuryOperation.all_years.filter(treasury=self.treasury, operation_type=1).count(), 1)
        change_status(c, CANCELLED, self.user)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 0)
        self.assertEqual(TreasuryOperation.all_years.filter(treasury=self.treasury).count(), 0)

    def test_clear_requires_treasury_and_same_status_rejected(self):
        c = self.cheque()
        with self.assertRaises(ChequeError):
            change_status(c, CLEARED, self.user)
        with self.assertRaises(ChequeError):
            change_status(c, PENDING, self.user)

    def test_cannot_delete_cleared(self):
        c = self.cheque()
        change_status(c, CLEARED, self.user, treasury=self.treasury)
        with self.assertRaises(ChequeError):
            delete_cheque(c, self.user)
        change_status(c, RETURNED, self.user)
        delete_cheque(c, self.user)
        self.assertTrue(Cheque.all_years.get(pk=c.pk).deleted)

    def test_supplier_direction_rules(self):
        supplier = Supplier.objects.create(name='sup', type=1)        # supplier: we pay him
        base = dict(party_type=PARTY_SUPPLIER, supplier=supplier, cheque_no='1', bank_name='b',
                    amount=10, issue_date=date.today(), due_date=date.today())
        bad = ChequeForm(dict(base, direction=INCOMING))
        self.assertFalse(bad.is_valid())
        self.assertIn('direction', bad.errors)
        ok = ChequeForm(dict(base, direction=OUTGOING))
        self.assertTrue(ok.is_valid(), ok.errors)

    def test_factory_incoming_rejected_and_due_before_issue(self):
        f = ChequeForm(dict(direction=INCOMING, party_type=PARTY_FACTORY, factory=self.factory.pk,
                            cheque_no='1', bank_name='b', amount=10,
                            issue_date=date.today(), due_date=date.today() - timedelta(days=1)))
        self.assertFalse(f.is_valid())
        self.assertIn('direction', f.errors)
        self.assertIn('due_date', f.errors)


class ChequeViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.seller = ProductSellers.objects.create(name='trader', initial_balance_debit=0, initial_balance_type=1)
        self.treasury = make_treasury(0)
        today = date.today()
        self.old = Cheque.objects.create(direction=INCOMING, cheque_no='OLD', bank_name='b', amount=100,
                                         party_type=PARTY_SELLER, seller=self.seller,
                                         issue_date=date(2025, 1, 10), due_date=date(2025, 2, 1))
        self.new = Cheque.objects.create(direction=OUTGOING, cheque_no='NEW', bank_name='b', amount=200,
                                         party_type=PARTY_OTHER, party_name='x',
                                         issue_date=today, due_date=today + timedelta(days=2))

    def tearDown(self):
        set_year(None)

    def login(self, year=None):
        year = year or date.today().year
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(year)})

    def test_list_follows_selected_year(self):
        self.login(2025)
        body = self.client.get(reverse('Cheques:ChequeList')).content.decode()
        self.assertIn('OLD', body)
        self.assertNotIn('NEW', body)
        self.login(date.today().year)
        body = self.client.get(reverse('Cheques:ChequeList')).content.decode()
        self.assertIn('NEW', body)
        self.assertNotIn('OLD', body)

    def test_alerts_ignore_selected_year(self):
        self.login(date.today().year)
        overdue, soon = cheque_alerts()
        self.assertEqual(overdue.count(), 1)      # the 2025 cheque is overdue
        self.assertEqual(soon.count(), 1)
        # detail of another year's cheque still opens
        r = self.client.get(reverse('Cheques:ChequeDetail', args=[self.old.pk]))
        self.assertEqual(r.status_code, 200)

    def test_create_and_status_via_views(self):
        self.login()
        r = self.client.get(reverse('Cheques:ChequeCreate'))
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse('Cheques:ChequeCreate'), {
            'direction': INCOMING, 'party_type': PARTY_SELLER, 'seller': self.seller.pk,
            'cheque_no': '777', 'bank_name': 'CIB', 'amount': '250',
            'issue_date': date.today().isoformat(), 'due_date': date.today().isoformat()})
        self.assertEqual(r.status_code, 302)
        c = Cheque.objects.get(cheque_no='777')
        r = self.client.post(reverse('Cheques:ChequeStatus', args=[c.pk]),
                             {'status': CLEARED, 'treasury': self.treasury.pk, 'date': date.today().isoformat()})
        self.assertEqual(r.status_code, 302)
        c.refresh_from_db()
        self.treasury.refresh_from_db()
        self.assertEqual(c.status, CLEARED)
        self.assertEqual(self.treasury.balance, 250)
        # a cleared cheque cannot be edited
        r = self.client.get(reverse('Cheques:ChequeUpdate', args=[c.pk]))
        self.assertEqual(r.status_code, 302)

    def test_pages_render_with_sidebar_and_dashboard(self):
        from Core.models import Modules
        Modules.objects.create(treasury_active=True)   # the sidebar/dashboard need the module switched on
        self.login()
        r = self.client.get(reverse('Core:index'))
        self.assertContains(r, 'خلال 7 أيام')      # dashboard summary card
        self.assertContains(r, reverse('Cheques:ChequeList'))  # sidebar link
        r = self.client.get(reverse('Cheques:ChequeDetail', args=[self.new.pk]))
        self.assertContains(r, 'NEW')


class ChequeBellTests(TestCase):
    def setUp(self):
        from Core.models import Modules
        Modules.objects.create(treasury_active=True, invoice_active=True, product_active=True)
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        today = date.today()
        Cheque.objects.create(direction=INCOMING, cheque_no='LATE1', bank_name='b', amount=100,
                              party_type=PARTY_OTHER, party_name='Ali',
                              issue_date=date(2025, 1, 1), due_date=today - timedelta(days=4))
        Cheque.objects.create(direction=OUTGOING, cheque_no='SOON1', bank_name='b', amount=200,
                              party_type=PARTY_OTHER, party_name='Omar',
                              issue_date=today, due_date=today + timedelta(days=2))
        Cheque.objects.create(direction=OUTGOING, cheque_no='FAR1', bank_name='b', amount=300,
                              party_type=PARTY_OTHER, party_name='Far',
                              issue_date=today, due_date=today + timedelta(days=60))
        Cheque.objects.create(direction=OUTGOING, cheque_no='DONE1', bank_name='b', amount=50,
                              party_type=PARTY_OTHER, party_name='Done', status=CLEARED,
                              issue_date=today, due_date=today - timedelta(days=1))

    def test_bell_lists_overdue_and_soon_only(self):
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p',
                                                 'year': str(date.today().year)})
        r = self.client.get(reverse('Core:index'))
        self.assertEqual(r.context['bell_total'], 2)
        body = r.content.decode()
        self.assertIn('LATE1', body)       # overdue, from 2025 - alerts ignore the selected year
        self.assertIn('SOON1', body)
        self.assertNotIn('FAR1', body)     # due in 60 days
        self.assertNotIn('DONE1', body)    # already cleared

    def test_bell_hidden_without_treasury_permission(self):
        from Core.models import SystemSettings
        SystemSettings.objects.update_or_create(id=1, defaults={'treasury_user': False})
        User.objects.create_user('n', password='p')
        self.client.post(reverse('Auth:login'), {'username': 'n', 'password': 'p',
                                                 'year': str(date.today().year)})
        r = self.client.get(reverse('Core:index'))
        self.assertEqual(r.context['bell_total'], 0)
        self.assertNotIn('LATE1', r.content.decode())


class ChequeImageTests(TestCase):
    def setUp(self):
        import tempfile
        from django.test import override_settings
        self.tmp = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.tmp)
        self.override.enable()
        self.user = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p',
                                                 'year': str(date.today().year)})

    def tearDown(self):
        self.override.disable()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _png(self, name='cheque.png'):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        buf = io.BytesIO()
        Image.new('RGB', (20, 10), (10, 100, 200)).save(buf, 'PNG')
        return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')

    def _post(self, **extra):
        data = {'direction': INCOMING, 'party_type': PARTY_OTHER, 'party_name': 'Ali',
                'cheque_no': '9', 'bank_name': 'b', 'amount': '10',
                'issue_date': date.today().isoformat(), 'due_date': date.today().isoformat()}
        data.update(extra)
        return self.client.post(reverse('Cheques:ChequeCreate'), data)

    def test_upload_shows_in_detail_list_and_edit(self):
        r = self._post(image=self._png())
        self.assertEqual(r.status_code, 302)
        c = Cheque.objects.get(cheque_no='9')
        self.assertTrue(c.image.name.startswith('cheques/'))
        url = c.image.url
        self.assertContains(self.client.get(reverse('Cheques:ChequeDetail', args=[c.pk])), url)
        self.assertContains(self.client.get(reverse('Cheques:ChequeList')), url)
        self.assertContains(self.client.get(reverse('Cheques:ChequeUpdate', args=[c.pk])), url)

    def test_bad_image_shows_clear_error(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        bad = SimpleUploadedFile('x.png', b'not an image', content_type='image/png')
        r = self._post(image=bad)
        self.assertEqual(r.status_code, 200)               # stays on the form
        self.assertContains(r, 'لم يتم الحفظ')
        self.assertFalse(Cheque.objects.filter(cheque_no='9').exists())

    def test_media_is_served_when_logged_in(self):
        # the test runner runs with DEBUG=False, i.e. like production
        self._post(image=self._png())
        c = Cheque.objects.get(cheque_no='9')
        r = self.client.get(c.image.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/png')


class ChequePdfTests(TestCase):
    def setUp(self):
        import io, tempfile
        from django.test import override_settings
        from PIL import Image
        from django.core.files.base import ContentFile
        self.tmp = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.tmp)
        self.override.enable()
        self.user = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.seller = ProductSellers.objects.create(name='trader', initial_balance_debit=0, initial_balance_type=1)
        today = date.today()
        buf = io.BytesIO()
        Image.new('RGB', (30, 15), (200, 50, 50)).save(buf, 'PNG')
        self.c1 = Cheque.objects.create(direction=INCOMING, cheque_no='A1', bank_name='NBE', amount=1500,
                                        party_type=PARTY_SELLER, seller=self.seller,
                                        issue_date=today, due_date=today - timedelta(days=3))
        self.c1.image.save('c.png', ContentFile(buf.getvalue()))
        self.c2 = Cheque.objects.create(direction=OUTGOING, cheque_no='B2', bank_name='CIB', amount=700,
                                        party_type=PARTY_SELLER, seller=self.seller, status=CLEARED,
                                        issue_date=today, due_date=today)
        self.c3 = Cheque.objects.create(direction=INCOMING, cheque_no='OLD3', bank_name='NBE', amount=90,
                                        party_type=PARTY_SELLER, seller=self.seller,
                                        issue_date=date(2025, 5, 1), due_date=date(2025, 6, 1))
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(today.year)})

    def tearDown(self):
        self.override.disable()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
        set_year(None)

    def _ctx(self, url_name, args=None, query=''):
        from unittest import mock
        from django.http import HttpResponse
        captured = {}

        def fake(request, template, context, filename='x.pdf'):
            captured.update(context, _template=template)
            return HttpResponse(b'x')
        with mock.patch('Cheques.views.render_pdf', side_effect=fake):
            r = self.client.get(reverse(url_name, args=args) + query)
        self.assertEqual(r.status_code, 200)
        return captured

    def test_all_pdfs_render_for_real(self):
        for name, args, q in (('Cheques:ChequeListPdf', None, ''),
                              ('Cheques:ChequePdf', [self.c1.pk], ''),
                              ('Cheques:ChequePartyPdf', ['seller', self.seller.pk], '')):
            r = self.client.get(reverse(name, args=args) + q)
            self.assertEqual(r.status_code, 200, name)
            self.assertEqual(r['Content-Type'], 'application/pdf')
            self.assertTrue(r.content.startswith(b'%PDF'))

    def test_list_pdf_follows_filters_and_year(self):
        ctx = self._ctx('Cheques:ChequeListPdf')
        self.assertEqual({c.cheque_no for c in ctx['cheques']}, {'A1', 'B2'})      # 2025 hidden
        self.assertEqual(ctx['totals']['in_sum'], 1500)
        self.assertEqual(ctx['totals']['out_sum'], 700)
        ctx = self._ctx('Cheques:ChequeListPdf', query='?direction=1&status=overdue')
        self.assertEqual([c.cheque_no for c in ctx['cheques']], ['A1'])
        self.assertIn('النوع: شيك وارد', ctx['filters_text'])

    def test_party_pdf_scope(self):
        ctx = self._ctx('Cheques:ChequePartyPdf', ['seller', self.seller.pk])
        self.assertEqual({c.cheque_no for c in ctx['cheques']}, {'A1', 'B2'})
        self.assertEqual(ctx['open_in'], 1500)
        ctx = self._ctx('Cheques:ChequePartyPdf', ['seller', self.seller.pk], '?all=1')
        self.assertEqual({c.cheque_no for c in ctx['cheques']}, {'A1', 'B2', 'OLD3'})
        self.assertEqual(ctx['open_in'], 1590)
        self.assertEqual(ctx['cleared_out'], 700)

    def test_single_pdf_embeds_image_and_bad_party_404(self):
        ctx = self._ctx('Cheques:ChequePdf', [self.c1.pk])
        self.assertTrue(ctx['image_uri'].startswith('data:image/png;base64,'))
        r = self.client.get('/cheques/party/hacker/1/pdf/')
        self.assertEqual(r.status_code, 404)

    def test_buttons_present(self):
        body = self.client.get(reverse('Cheques:ChequeDetail', args=[self.c1.pk])).content.decode()
        self.assertIn(reverse('Cheques:ChequePdf', args=[self.c1.pk]), body)
        self.assertIn(reverse('Cheques:ChequePartyPdf', args=['seller', self.seller.pk]) + '?all=1', body)
        body = self.client.get(reverse('Cheques:ChequeList') + '?direction=1').content.decode()
        self.assertIn(reverse('Cheques:ChequeListPdf') + '?direction=1', body)


class ForecastTests(TestCase):
    def setUp(self):
        from Core.models import Modules
        Modules.objects.create(treasury_active=True)
        self.admin = User.objects.create_superuser('a', 'a@a.com', 'p')
        self.today = date.today()
        t = Treasury.objects.create(name='t1', balance=0)
        Treasury.all_years.filter(pk=t.pk).update(balance=1000)
        t2 = Treasury.objects.create(name='deleted', balance=0, deleted=True)
        Treasury.all_years.filter(pk=t2.pk).update(balance=99999)       # must be ignored

    def cheque(self, direction, amount, offset, status=PENDING, **kw):
        return Cheque.objects.create(direction=direction, cheque_no=f'{direction}{amount}{offset}',
                                     bank_name='b', amount=amount, party_type=PARTY_OTHER,
                                     party_name='x', status=status, issue_date=self.today,
                                     due_date=self.today + timedelta(days=offset), **kw)

    def test_weekly_projection(self):
        from .forecast import build_forecast
        self.cheque(INCOMING, 500, 2)        # week 1
        self.cheque(OUTGOING, 300, 3)        # week 1
        self.cheque(OUTGOING, 2500, 9)       # week 2  -> balance goes negative
        self.cheque(INCOMING, 4000, 70)      # beyond the 8 weeks
        self.cheque(OUTGOING, 100, 1, status=CLEARED)      # already cleared: ignored
        self.cheque(OUTGOING, 100, 1, status=CANCELLED)    # cancelled: ignored
        f = build_forecast()
        self.assertEqual(f.cash, 1000)       # deleted treasury excluded
        self.assertEqual(f.projected_1w, 1200)
        self.assertEqual(f.projected_2w, -1300)
        self.assertEqual(f.first_shortfall['index'], 2)
        self.assertEqual(f.worst_balance, -1300)
        self.assertEqual((f.later_in, f.later_out), (4000, 0))
        self.assertEqual(f.final_balance, 2700)

    def test_overdue_handling(self):
        from .forecast import build_forecast
        self.cheque(OUTGOING, 400, -5)       # overdue outgoing: owed now
        self.cheque(INCOMING, 700, -2)       # overdue incoming
        f = build_forecast()
        self.assertEqual((f.overdue_out, f.overdue_in), (400, 700))
        self.assertEqual(f.starting, 600)            # 1000 - 400, incoming not counted
        f = build_forecast(include_overdue_in=True)
        self.assertEqual(f.starting, 1300)

    def test_all_years_are_included(self):
        from .forecast import build_forecast
        old = Cheque.objects.create(direction=OUTGOING, cheque_no='Y25', bank_name='b', amount=250,
                                    party_type=PARTY_OTHER, party_name='x',
                                    issue_date=date(2025, 1, 1), due_date=self.today + timedelta(days=1))
        set_year(2026)
        try:
            self.assertEqual(build_forecast().projected_1w, 750)
        finally:
            set_year(None)

    def test_page_dashboard_and_permission(self):
        self.cheque(OUTGOING, 5000, 4)
        self.client.post(reverse('Auth:login'), {'username': 'a', 'password': 'p', 'year': str(self.today.year)})
        r = self.client.get(reverse('Cheques:ChequeForecast'))
        self.assertContains(r, 'تحذير')
        self.assertContains(r, 'التفصيل الأسبوعي')
        self.assertContains(self.client.get(reverse('Cheques:ChequeForecast') + '?overdue_in=1'), 'checked')
        dash = self.client.get(reverse('Core:index'))
        self.assertContains(dash, 'السيولة المتوقعة (4 أسابيع)')
        # a user without the treasury permission gets nothing
        from Core.models import SystemSettings
        SystemSettings.objects.update_or_create(id=1, defaults={'treasury_user': False})
        User.objects.create_user('n', password='p')
        c2 = self.client_class()
        c2.post(reverse('Auth:login'), {'username': 'n', 'password': 'p', 'year': str(self.today.year)})
        self.assertEqual(c2.get(reverse('Cheques:ChequeForecast')).status_code, 404)
        self.assertNotContains(c2.get(reverse('Core:index')), 'السيولة المتوقعة (4 أسابيع)')


class EndorsementTests(TestCase):
    def setUp(self):
        from Wool.models import WoolSupplier, WoolSupplierPayment
        from Factories.models import SupplierPayment
        self.user = User.objects.create_superuser('u', 'u@u.com', 'p')
        self.seller = ProductSellers.objects.create(name='ahmed', initial_balance_debit=0, initial_balance_type=1)
        self.supplier = Supplier.objects.create(name='mahmoud', type=1)
        self.importer = Supplier.objects.create(name='imp', type=2)
        self.factory = Factory.objects.create(name='fac')
        self.wool = WoolSupplier.objects.create(name='wool')
        self.treasury = make_treasury(5000)
        self.cheque = Cheque.objects.create(
            direction=INCOMING, cheque_no='E1', bank_name='NBE', amount=1000, party_type=PARTY_SELLER,
            seller=self.seller, admin=self.user, issue_date=date.today(), due_date=date.today() + timedelta(days=10))
        self.SupplierPayment, self.WoolSupplierPayment = SupplierPayment, WoolSupplierPayment

    def tearDown(self):
        set_year(None)

    def counts(self):
        return (SellerPayments.all_years.count(), self.SupplierPayment.all_years.count(),
                Payment.all_years.count(), self.WoolSupplierPayment.all_years.count())

    def test_endorse_to_supplier_no_treasury_movement(self):
        from .services import endorse_cheque
        before_debit = sellers_debit(self.seller.id)
        endorse_cheque(self.cheque, PARTY_SUPPLIER, self.supplier.pk, self.user)
        c = Cheque.all_years.get(pk=self.cheque.pk)
        self.assertEqual(c.status, ENDORSED)
        self.assertEqual(c.endorsed_party.name, 'mahmoud')
        self.assertEqual(self.counts(), (1, 1, 0, 0))          # receipt from ahmed + payment to mahmoud
        self.assertEqual(sellers_debit(self.seller.id), before_debit + 1000)
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 5000)           # untouched
        self.assertEqual(TreasuryOperation.all_years.filter(treasury=self.treasury, is_system_generated=True).count(), 0)
        self.assertEqual(c.logs.count(), 1)

    def test_endorse_to_factory_and_wool(self):
        from .services import endorse_cheque
        endorse_cheque(self.cheque, PARTY_FACTORY, self.factory.pk, self.user)
        self.assertEqual(self.counts(), (1, 0, 1, 0))
        c2 = Cheque.objects.create(direction=INCOMING, cheque_no='E2', bank_name='b', amount=50,
                                   party_type=PARTY_OTHER, party_name='someone',
                                   issue_date=date.today(), due_date=date.today())
        endorse_cheque(c2, PARTY_WOOL, self.wool.pk, self.user)
        self.assertEqual(self.counts(), (1, 0, 1, 1))           # 'other' has no account -> only the payment

    def test_return_reverses_everything(self):
        from .services import endorse_cheque
        endorse_cheque(self.cheque, PARTY_SUPPLIER, self.supplier.pk, self.user)
        change_status(self.cheque, RETURNED, self.user)
        c = Cheque.all_years.get(pk=self.cheque.pk)
        self.assertEqual(c.status, RETURNED)
        self.assertEqual(self.counts(), (0, 0, 0, 0))
        self.assertIsNone(c.endorsed_party_type)
        self.assertIsNone(c.endorse_in_object_id)
        self.assertEqual(sellers_debit(self.seller.id), 0)

    def test_endorsed_then_cashed_by_endorsee_then_returned(self):
        from .services import endorse_cheque
        endorse_cheque(self.cheque, PARTY_SUPPLIER, self.supplier.pk, self.user)
        change_status(self.cheque, CLEARED, self.user)           # no treasury needed
        c = Cheque.all_years.get(pk=self.cheque.pk)
        self.assertEqual(c.status, CLEARED)
        self.assertEqual(self.counts(), (1, 1, 0, 0))            # entries stay
        self.treasury.refresh_from_db()
        self.assertEqual(self.treasury.balance, 5000)
        change_status(self.cheque, RETURNED, self.user)          # bounced later -> all reversed
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_undo_endorsement_back_to_pending(self):
        from .services import endorse_cheque
        endorse_cheque(self.cheque, PARTY_SUPPLIER, self.supplier.pk, self.user)
        change_status(self.cheque, PENDING, self.user)
        self.assertEqual(Cheque.all_years.get(pk=self.cheque.pk).status, PENDING)
        self.assertEqual(self.counts(), (0, 0, 0, 0))
        self.assertTrue(Cheque.all_years.get(pk=self.cheque.pk).can_endorse)

    def test_guards(self):
        from .services import endorse_cheque
        with self.assertRaises(ChequeError):                      # same party
            endorse_cheque(self.cheque, PARTY_SELLER, self.seller.pk, self.user)
        with self.assertRaises(ChequeError):                      # importer cannot be paid
            endorse_cheque(self.cheque, PARTY_SUPPLIER, self.importer.pk, self.user)
        with self.assertRaises(ChequeError):                      # unknown / missing party
            endorse_cheque(self.cheque, PARTY_SUPPLIER, 99999, self.user)
        with self.assertRaises(ChequeError):                      # not via the status form
            change_status(self.cheque, ENDORSED, self.user)
        out = Cheque.objects.create(direction=OUTGOING, cheque_no='O', bank_name='b', amount=5,
                                    party_type=PARTY_OTHER, party_name='x',
                                    issue_date=date.today(), due_date=date.today())
        with self.assertRaises(ChequeError):                      # outgoing cannot be endorsed
            endorse_cheque(out, PARTY_SUPPLIER, self.supplier.pk, self.user)
        change_status(self.cheque, DEPOSITED, self.user)
        with self.assertRaises(ChequeError):                      # only pending cheques
            endorse_cheque(self.cheque, PARTY_SUPPLIER, self.supplier.pk, self.user)
        self.assertEqual(self.counts(), (0, 0, 0, 0))            # nothing leaked from the failures

    def test_locked_and_not_open(self):
        from .services import endorse_cheque
        endorse_cheque(self.cheque, PARTY_SUPPLIER, self.supplier.pk, self.user)
        c = Cheque.all_years.get(pk=self.cheque.pk)
        with self.assertRaises(ChequeError):
            delete_cheque(c, self.user)
        with self.assertRaises(ChequeError):
            change_status(c, DEPOSITED, self.user)
        self.assertTrue(c.is_locked)
        self.assertFalse(c.is_open)                               # not part of the liquidity forecast
        from .forecast import build_forecast
        self.assertEqual(build_forecast().later_in + sum(r['incoming'] for r in build_forecast().rows), 0)

    def test_views(self):
        self.client.post(reverse('Auth:login'), {'username': 'u', 'password': 'p', 'year': str(date.today().year)})
        r = self.client.get(reverse('Cheques:ChequeDetail', args=[self.cheque.pk]))
        self.assertContains(r, 'تظهير الشيك')
        # supplier list excludes importers
        self.assertContains(r, 'mahmoud')
        self.assertNotContains(r, '>imp<')
        r = self.client.post(reverse('Cheques:ChequeEndorse', args=[self.cheque.pk]), {
            'party_type': 'supplier', 'supplier': self.supplier.pk, 'date': date.today().isoformat()})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Cheque.all_years.get(pk=self.cheque.pk).status, ENDORSED)
        r = self.client.get(reverse('Cheques:ChequeDetail', args=[self.cheque.pk]))
        self.assertContains(r, 'مُظهَّر إلى')
        self.assertNotContains(r, 'تظهير</button>')               # endorse card gone
        self.assertContains(self.client.get(reverse('Cheques:ChequeList')), 'mahmoud')
        # editing a locked cheque redirects back
        self.assertEqual(self.client.get(reverse('Cheques:ChequeUpdate', args=[self.cheque.pk])).status_code, 302)
        # missing target -> error message, nothing created
        c2 = Cheque.objects.create(direction=INCOMING, cheque_no='E9', bank_name='b', amount=5,
                                   party_type=PARTY_OTHER, party_name='x',
                                   issue_date=date.today(), due_date=date.today())
        r = self.client.post(reverse('Cheques:ChequeEndorse', args=[c2.pk]), {'party_type': 'factory'}, follow=True)
        self.assertEqual(Cheque.all_years.get(pk=c2.pk).status, PENDING)
        # PDF of an endorsed cheque renders
        r = self.client.get(reverse('Cheques:ChequePdf', args=[self.cheque.pk]))
        self.assertEqual(r.status_code, 200)
