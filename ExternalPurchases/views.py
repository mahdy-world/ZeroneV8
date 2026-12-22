from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from Auth.year import get_year
from Cheques.models import OPEN_STATUSES, Cheque
from Cheques.pdf import file_to_data_uri, render_pdf
from Core.models import SystemSettings

from .forms import (
    ItemForm, ItemFormSet, PaymentForm, PurchaseForm, VendorForm,
)
from .models import (
    CATEGORIES, ExternalItem, ExternalPayment, ExternalPurchase, ExternalVendor,
)
from . import reports
from .services import source_cheque, vendor_balance, vendor_statement

PAGE_SIZE = 25


# ------------------------------------------------------------------ access
def _allowed(user):
    """Follows the "التوريد" permission (suppliers / importers)."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    settings = SystemSettings.objects.filter(id=1).first()
    return bool(settings and settings.supplier_user)


def purchases_access(view):
    def wrapper(request, *args, **kwargs):
        if not _allowed(request.user):
            raise Http404()
        return view(request, *args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def _year_label():
    return get_year() or 'كل السنوات'


def _page(request, qs):
    return Paginator(qs, PAGE_SIZE).get_page(request.GET.get('page'))


def _qs_params(request):
    params = request.GET.copy()
    params.pop('page', None)
    return params.urlencode()


def _generic_form(request, form, title, back, extra=None):
    ctx = {'form': form, 'title': title, 'back': back}
    ctx.update(extra or {})
    return render(request, 'ExternalPurchases/form.html', ctx)


# ------------------------------------------------------------------ vendors
@purchases_access
def vendor_list(request):
    qs = ExternalVendor.objects.filter(deleted=False)
    q = (request.GET.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    page = _page(request, qs)
    rows = [{'vendor': v, 'balance': vendor_balance(v)} for v in page.object_list]
    all_balances = [vendor_balance(v) for v in qs]
    return render(request, 'ExternalPurchases/vendor_list.html', {
        'page': page, 'rows': rows, 'q': q, 'qs_params': _qs_params(request), 'count': page.paginator.count,
        'total_we_owe': sum(b for b in all_balances if b > 0),
        'total_they_owe': -sum(b for b in all_balances if b < 0),
    })


@purchases_access
def vendor_create(request):
    form = VendorForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        v = form.save()
        messages.success(request, "تم إضافة المورد")
        return redirect('ExternalPurchases:VendorDetail', pk=v.pk)
    return _generic_form(request, form, 'مورد خارجي جديد', 'ExternalPurchases:VendorList')


def _vendor(pk):
    return get_object_or_404(ExternalVendor.all_years, pk=pk, deleted=False)


@purchases_access
def vendor_update(request, pk):
    vendor = _vendor(pk)
    form = VendorForm(request.POST or None, instance=vendor)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "تم تعديل المورد")
        return redirect('ExternalPurchases:VendorDetail', pk=vendor.pk)
    return _generic_form(request, form, f'تعديل المورد {vendor.name}', 'ExternalPurchases:VendorList')


@purchases_access
@require_POST
def vendor_delete(request, pk):
    vendor = _vendor(pk)
    if vendor.has_transactions:
        messages.error(request, "لا يمكن حذف مورد له فواتير أو دفعات")
        return redirect('ExternalPurchases:VendorDetail', pk=vendor.pk)
    vendor.deleted = True
    vendor.save(update_fields=['deleted'])
    messages.success(request, "تم حذف المورد")
    return redirect('ExternalPurchases:VendorList')


def _parse_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


@purchases_access
def vendor_detail(request, pk):
    vendor = _vendor(pk)
    d_from, d_to = _parse_date(request.GET.get('from')), _parse_date(request.GET.get('to'))
    st = vendor_statement(vendor, d_from, d_to)
    balance = vendor_balance(vendor)
    # outgoing cheques given to this vendor that have not cleared yet (all years)
    open_cheques = Cheque.all_years.filter(external_vendor=vendor, deleted=False, status__in=OPEN_STATUSES)
    open_total = sum(c.amount for c in open_cheques)
    return render(request, 'ExternalPurchases/vendor_detail.html', {
        'vendor': vendor, 'st': st, 'f': request.GET, 'year_label': _year_label(),
        'balance': balance, 'qs_params': _qs_params(request),
        'open_cheques': open_cheques, 'open_total': open_total, 'after_cheques': round(balance - open_total, 2),
    })


@purchases_access
def vendor_pdf(request, pk):
    vendor = _vendor(pk)
    d_from, d_to = _parse_date(request.GET.get('from')), _parse_date(request.GET.get('to'))
    return render_pdf(request, 'ExternalPurchases/pdf/statement.html', {
        'vendor': vendor, 'st': vendor_statement(vendor, d_from, d_to), 'year_label': _year_label(),
    }, f'vendor_{vendor.pk}.pdf')


# ------------------------------------------------------------------ items
@purchases_access
def item_list(request):
    qs = ExternalItem.objects.filter(deleted=False)
    q = (request.GET.get('q') or '').strip()
    if q:
        qs = qs.filter(name__icontains=q)
    cat = request.GET.get('category')
    if cat in dict(CATEGORIES):
        qs = qs.filter(category=cat)
    page = _page(request, qs)
    return render(request, 'ExternalPurchases/item_list.html', {
        'page': page, 'q': q, 'category': cat, 'categories': CATEGORIES,
        'qs_params': _qs_params(request), 'count': page.paginator.count,
    })


@purchases_access
def item_create(request):
    form = ItemForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "تم إضافة الصنف")
        return redirect('ExternalPurchases:ItemList')
    return _generic_form(request, form, 'صنف جديد', 'ExternalPurchases:ItemList')


@purchases_access
def item_update(request, pk):
    item = get_object_or_404(ExternalItem, pk=pk, deleted=False)
    form = ItemForm(request.POST or None, instance=item)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "تم تعديل الصنف")
        return redirect('ExternalPurchases:ItemList')
    return _generic_form(request, form, f'تعديل الصنف {item.name}', 'ExternalPurchases:ItemList')


@purchases_access
@require_POST
def item_delete(request, pk):
    item = get_object_or_404(ExternalItem, pk=pk, deleted=False)
    item.deleted = True
    item.save(update_fields=['deleted'])
    messages.success(request, "تم حذف الصنف")
    return redirect('ExternalPurchases:ItemList')


# ------------------------------------------------------------------ purchases
@purchases_access
def purchase_list(request):
    qs = ExternalPurchase.objects.filter(deleted=False).select_related('vendor')
    g = request.GET
    if g.get('vendor', '').isdigit():
        qs = qs.filter(vendor_id=int(g['vendor']))
    if _parse_date(g.get('from')):
        qs = qs.filter(date__gte=g['from'])
    if _parse_date(g.get('to')):
        qs = qs.filter(date__lte=g['to'])
    q = (g.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(invoice_no__icontains=q) | Q(vendor__name__icontains=q) | Q(notes__icontains=q))
    page = _page(request, qs)
    return render(request, 'ExternalPurchases/purchase_list.html', {
        'page': page, 'f': g, 'qs_params': _qs_params(request), 'count': page.paginator.count,
        'total': qs.aggregate(s=Sum('total'))['s'] or 0,
        'vendors': ExternalVendor.objects.filter(deleted=False),
    })


def _purchase(pk):
    return get_object_or_404(ExternalPurchase.all_years, pk=pk, deleted=False)


def _item_prices():
    return {i.pk: i.reference_price for i in ExternalItem.objects.filter(deleted=False)}


def _save_purchase(request, instance=None, initial=None):
    form = PurchaseForm(request.POST or None, request.FILES or None, instance=instance, initial=initial)
    formset = ItemFormSet(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        subtotal = sum(
            round(float(f.cleaned_data['quantity']) * float(f.cleaned_data['unit_price']), 2)
            for f in formset.forms
            if f.cleaned_data and not f.cleaned_data.get('DELETE') and f.cleaned_data.get('item'))
        if float(form.cleaned_data.get('discount') or 0) > subtotal:
            form.add_error('discount', "الخصم أكبر من إجمالي البنود")
        else:
            with transaction.atomic():
                purchase = form.save(commit=False)
                if instance is None:
                    purchase.admin = request.user
                purchase.save()
                formset.instance = purchase
                formset.save()
                purchase.recalc()
            return form, formset, purchase
    return form, formset, None


@purchases_access
def purchase_create(request):
    initial = {}
    if request.GET.get('vendor', '').isdigit():
        initial['vendor'] = int(request.GET['vendor'])
    form, formset, purchase = _save_purchase(request, initial=initial)
    if purchase:
        messages.success(request, "تم تسجيل فاتورة الشراء وإضافتها لحساب المورد")
        return redirect('ExternalPurchases:PurchaseDetail', pk=purchase.pk)
    return render(request, 'ExternalPurchases/purchase_form.html', {
        'form': form, 'formset': formset, 'title': 'فاتورة شراء خارجية جديدة', 'prices': _item_prices(),
    })


@purchases_access
def purchase_update(request, pk):
    purchase = _purchase(pk)
    form, formset, saved = _save_purchase(request, instance=purchase)
    if saved:
        messages.success(request, "تم تعديل الفاتورة وتحديث حساب المورد")
        return redirect('ExternalPurchases:PurchaseDetail', pk=purchase.pk)
    return render(request, 'ExternalPurchases/purchase_form.html', {
        'form': form, 'formset': formset, 'title': f'تعديل فاتورة شراء #{purchase.pk}',
        'purchase': purchase, 'prices': _item_prices(),
    })


@purchases_access
def purchase_detail(request, pk):
    purchase = _purchase(pk)
    return render(request, 'ExternalPurchases/purchase_detail.html', {
        'purchase': purchase, 'items': purchase.items.select_related('item'),
    })


@purchases_access
@require_POST
def purchase_delete(request, pk):
    purchase = _purchase(pk)
    purchase.deleted = True
    purchase.save(update_fields=['deleted'])
    messages.success(request, "تم حذف الفاتورة وخصمها من حساب المورد")
    return redirect('ExternalPurchases:PurchaseList')


@purchases_access
def purchase_pdf(request, pk):
    purchase = _purchase(pk)
    return render_pdf(request, 'ExternalPurchases/pdf/purchase.html', {
        'purchase': purchase, 'items': purchase.items.select_related('item'),
        'image_uri': file_to_data_uri(purchase.image), 'year_label': _year_label(),
    }, f'purchase_{purchase.pk}.pdf')


# ------------------------------------------------------------------ payments
@purchases_access
def payment_list(request):
    qs = ExternalPayment.objects.select_related('vendor', 'treasury')
    g = request.GET
    if g.get('vendor', '').isdigit():
        qs = qs.filter(vendor_id=int(g['vendor']))
    if _parse_date(g.get('from')):
        qs = qs.filter(date__gte=g['from'])
    if _parse_date(g.get('to')):
        qs = qs.filter(date__lte=g['to'])
    page = _page(request, qs)
    return render(request, 'ExternalPurchases/payment_list.html', {
        'page': page, 'f': g, 'qs_params': _qs_params(request), 'count': page.paginator.count,
        'total': qs.aggregate(s=Sum('value'))['s'] or 0,
        'vendors': ExternalVendor.objects.filter(deleted=False),
    })


def _save_payment(request, form):
    """Save a payment; the treasury can refuse it (not enough balance) - show that on the form."""
    try:
        with transaction.atomic():
            payment = form.save(commit=False)
            if payment.pk is None:
                payment.admin = request.user
            payment.save()
        return payment
    except ValidationError as e:
        form.add_error(None, " ".join(e.messages))
        return None


@purchases_access
def payment_create(request):
    initial = {}
    if request.GET.get('vendor', '').isdigit():
        initial['vendor'] = int(request.GET['vendor'])
    form = PaymentForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        payment = _save_payment(request, form)
        if payment:
            messages.success(request, "تم تسجيل الدفعة")
            return redirect('ExternalPurchases:VendorDetail', pk=payment.vendor_id)
    return _generic_form(request, form, 'دفعة لمورد خارجي', 'ExternalPurchases:PaymentList')


@purchases_access
def payment_update(request, pk):
    payment = get_object_or_404(ExternalPayment.all_years, pk=pk)
    cheque = source_cheque(payment)
    if cheque is not None:
        messages.error(request, f"هذه الدفعة ناتجة عن شيك رقم {cheque.cheque_no} - عدّلها أو ألغها من الشيك نفسه")
        return redirect('Cheques:ChequeDetail', pk=cheque.pk)
    form = PaymentForm(request.POST or None, instance=payment)
    if request.method == 'POST' and form.is_valid():
        if _save_payment(request, form):
            messages.success(request, "تم تعديل الدفعة")
            return redirect('ExternalPurchases:VendorDetail', pk=payment.vendor_id)
    return _generic_form(request, form, 'تعديل دفعة', 'ExternalPurchases:PaymentList')


@purchases_access
@require_POST
def payment_delete(request, pk):
    payment = get_object_or_404(ExternalPayment.all_years, pk=pk)
    cheque = source_cheque(payment)
    if cheque is not None:
        messages.error(request, f"هذه الدفعة ناتجة عن شيك رقم {cheque.cheque_no} - عدّلها أو ألغها من الشيك نفسه")
        return redirect('Cheques:ChequeDetail', pk=cheque.pk)
    vendor_id = payment.vendor_id
    try:
        payment.delete()                       # gives the money back to the treasury
        messages.success(request, "تم حذف الدفعة")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect('ExternalPurchases:VendorDetail', pk=vendor_id)


# ------------------------------------------------------------------ reports
def _report_params(request):
    g = request.GET
    vendor = None
    if g.get('vendor', '').isdigit():
        vendor = ExternalVendor.all_years.filter(pk=int(g['vendor']), deleted=False).first()
    return _parse_date(g.get('from')), _parse_date(g.get('to')), vendor


def _report_context(request, **extra):
    ctx = {
        'f': request.GET, 'qs_params': _qs_params(request), 'year_label': _year_label(),
        'vendors': ExternalVendor.objects.filter(deleted=False),
        'categories': CATEGORIES, 'sorts': reports.SORTS,
    }
    ctx.update(extra)
    return ctx


@purchases_access
def report_purchases(request):
    d_from, d_to, vendor = _report_params(request)
    return render(request, 'ExternalPurchases/report_purchases.html',
                  _report_context(request, r=reports.build_purchases_report(d_from, d_to, vendor)))


@purchases_access
def report_purchases_pdf(request):
    d_from, d_to, vendor = _report_params(request)
    return render_pdf(request, 'ExternalPurchases/pdf/report_purchases.html', {
        'r': reports.build_purchases_report(d_from, d_to, vendor), 'year_label': _year_label(),
    }, 'external_purchases_report.pdf')


def _items_args(request):
    d_from, d_to, vendor = _report_params(request)
    g = request.GET
    category = g.get('category') if g.get('category') in dict(CATEGORIES) else None
    sort = g.get('sort') if g.get('sort') in dict(reports.SORTS) else 'value'
    return d_from, d_to, vendor, category, (g.get('q') or '').strip(), sort


@purchases_access
def report_items(request):
    d_from, d_to, vendor, category, q, sort = _items_args(request)
    return render(request, 'ExternalPurchases/report_items.html', _report_context(
        request, r=reports.build_items_report(d_from, d_to, vendor, category, q, sort)))


@purchases_access
def report_items_pdf(request):
    d_from, d_to, vendor, category, q, sort = _items_args(request)
    return render_pdf(request, 'ExternalPurchases/pdf/report_items.html', {
        'r': reports.build_items_report(d_from, d_to, vendor, category, q, sort), 'year_label': _year_label(),
    }, 'external_items_report.pdf')


@purchases_access
def report_item(request, pk):
    item = get_object_or_404(ExternalItem, pk=pk)
    d_from, d_to, vendor = _report_params(request)
    return render(request, 'ExternalPurchases/report_item.html', _report_context(
        request, r=reports.build_item_detail(item, d_from, d_to, vendor)))


@purchases_access
def report_item_pdf(request, pk):
    item = get_object_or_404(ExternalItem, pk=pk)
    d_from, d_to, vendor = _report_params(request)
    return render_pdf(request, 'ExternalPurchases/pdf/report_item.html', {
        'r': reports.build_item_detail(item, d_from, d_to, vendor), 'year_label': _year_label(),
    }, f'external_item_{item.pk}.pdf')
