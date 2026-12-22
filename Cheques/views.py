from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from Auth.year import get_year
from Core.models import SystemSettings
from ExternalPurchases.models import ExternalVendor
from Factories.models import Factory, Supplier
from Products.models import ProductSellers
from Wool.models import WoolSupplier

from .forms import ChequeEndorseForm, ChequeForm, ChequeStatusForm
from .models import (
    CLEARED, DEPOSITED, DIRECTION, ENDORSED, INCOMING, OPEN_STATUSES, OUTGOING, PARTY_TYPE, PENDING, RETURNED, STATUS,
    Cheque, cheque_alerts,
)
from .forecast import build_forecast
from .pdf import file_to_data_uri, render_pdf
from .services import ChequeError, change_status, delete_cheque, endorse_cheque

PAGE_SIZE = 25


def _allowed(user):
    """Cheques follow the treasury permission."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    settings = SystemSettings.objects.filter(id=1).first()
    return bool(settings and settings.treasury_user)


def cheques_access(view):
    def wrapper(request, *args, **kwargs):
        if not _allowed(request.user):
            raise Http404()
        return view(request, *args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def _get(pk):
    """Any year - a cheque opened from an alert may belong to another year."""
    return get_object_or_404(Cheque.all_years, pk=pk, deleted=False)


def _filtered(request):
    """The cheques matching the filters in the query string (selected year)."""
    qs = Cheque.objects.filter(deleted=False).select_related(
        'seller', 'supplier', 'factory', 'wool_supplier', 'external_vendor', 'treasury')

    g = request.GET
    if g.get('direction') in ('1', '2'):
        qs = qs.filter(direction=g['direction'])
    if g.get('party_type') in dict(PARTY_TYPE):
        qs = qs.filter(party_type=g['party_type'])

    today = date.today()
    st = g.get('status', '')
    if st == 'open':
        qs = qs.filter(status__in=OPEN_STATUSES)
    elif st == 'overdue':
        qs = qs.filter(status__in=OPEN_STATUSES, due_date__lt=today)
    elif st.isdigit() and int(st) in dict(STATUS):
        qs = qs.filter(status=int(st))

    if g.get('external_vendor', '').isdigit():
        qs = qs.filter(external_vendor_id=int(g['external_vendor']))

    q = (g.get('q') or '').strip()
    if q:
        qs = qs.filter(
            Q(cheque_no__icontains=q) | Q(bank_name__icontains=q) | Q(party_name__icontains=q) |
            Q(seller__name__icontains=q) | Q(supplier__name__icontains=q) |
            Q(factory__name__icontains=q) | Q(wool_supplier__name__icontains=q) |
            Q(external_vendor__name__icontains=q))

    if g.get('due_from'):
        qs = qs.filter(due_date__gte=g['due_from'])
    if g.get('due_to'):
        qs = qs.filter(due_date__lte=g['due_to'])
    return qs


@cheques_access
def cheque_list(request):
    qs = _filtered(request)
    g = request.GET

    # summary for the selected year (not affected by the filters above)
    year_qs = Cheque.objects.filter(deleted=False, status__in=OPEN_STATUSES)

    def total(direction):
        return year_qs.filter(direction=direction).aggregate(s=Sum('amount'))['s'] or 0

    overdue, soon = cheque_alerts()
    page = Paginator(qs.order_by('due_date', 'id'), PAGE_SIZE).get_page(g.get('page'))

    params = g.copy()
    params.pop('page', None)
    return render(request, 'Cheques/cheque_list.html', {
        'page': page,
        'count': page.paginator.count,
        'filtered_total': qs.aggregate(s=Sum('amount'))['s'] or 0,
        'incoming_open': total(INCOMING),
        'outgoing_open': total(OUTGOING),
        'overdue_count': overdue.count(),
        'soon_count': soon.count(),
        'directions': DIRECTION, 'party_types': PARTY_TYPE, 'statuses': STATUS,
        'f': g, 'qs_params': params.urlencode(),
    })


def _initial_from_query(request):
    g = request.GET
    initial = {}
    if g.get('direction') in ('1', '2'):
        initial['direction'] = int(g['direction'])
    if g.get('party_type') in dict(PARTY_TYPE):
        initial['party_type'] = g['party_type']
    for key in ('seller', 'supplier', 'factory', 'wool_supplier', 'external_vendor'):
        if g.get(key, '').isdigit():
            initial[key] = int(g[key])
    return initial


def _save_form(request, instance=None):
    initial = _initial_from_query(request) if instance is None else None
    form = ChequeForm(request.POST or None, request.FILES or None, instance=instance, initial=initial)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        if instance is None:
            obj.admin = request.user
        obj.save()
        return form, obj
    return form, None


@cheques_access
def cheque_create(request):
    form, obj = _save_form(request)
    if obj:
        messages.success(request, "تم تسجيل الشيك بنجاح")
        return redirect('Cheques:ChequeDetail', pk=obj.pk)
    return render(request, 'Cheques/cheque_form.html', {'form': form, 'title': 'شيك جديد'})


@cheques_access
def cheque_update(request, pk):
    cheque = _get(pk)
    if cheque.is_locked:
        messages.warning(request, "الشيك تم صرفه أو تظهيره ولا يمكن تعديله - غيّر حالته أولاً لو محتاج تعدّل")
        return redirect('Cheques:ChequeDetail', pk=cheque.pk)
    form, obj = _save_form(request, cheque)
    if obj:
        messages.success(request, "تم تعديل الشيك")
        return redirect('Cheques:ChequeDetail', pk=obj.pk)
    return render(request, 'Cheques/cheque_form.html',
                  {'form': form, 'title': f'تعديل شيك {cheque.cheque_no}', 'cheque': cheque})


@cheques_access
def cheque_detail(request, pk):
    cheque = _get(pk)
    form = ChequeStatusForm(initial={'treasury': cheque.treasury, 'date': date.today()}, cheque=cheque)
    endorse_form = ChequeEndorseForm(initial={'date': date.today()}) if cheque.can_endorse else None
    return render(request, 'Cheques/cheque_detail.html', {
        'cheque': cheque, 'logs': cheque.logs.select_related('user'),
        'status_form': form, 'endorse_form': endorse_form,
        'CLEARED': CLEARED, 'ENDORSED': ENDORSED,
    })


@cheques_access
@require_POST
def cheque_status(request, pk):
    cheque = _get(pk)
    form = ChequeStatusForm(request.POST, cheque=cheque)
    if not form.is_valid():
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, e)
        return redirect('Cheques:ChequeDetail', pk=cheque.pk)
    d = form.cleaned_data
    try:
        change_status(cheque, int(d['status']), request.user, treasury=d['treasury'],
                      when=d['date'], note=d['note'] or None)
        messages.success(request, "تم تحديث حالة الشيك")
    except ChequeError as e:
        messages.error(request, str(e))
    return redirect('Cheques:ChequeDetail', pk=cheque.pk)


@cheques_access
@require_POST
def cheque_endorse(request, pk):
    cheque = _get(pk)
    form = ChequeEndorseForm(request.POST)
    if not form.is_valid():
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, e)
        return redirect('Cheques:ChequeDetail', pk=cheque.pk)
    d = form.cleaned_data
    try:
        endorse_cheque(cheque, d['party_type'], d['party_id'], request.user,
                       when=d['date'], note=d['note'] or None)
        messages.success(request, "تم تظهير الشيك وتسجيل القيود في الحسابات (بدون حركة خزنة)")
    except ChequeError as e:
        messages.error(request, str(e))
    return redirect('Cheques:ChequeDetail', pk=cheque.pk)


@cheques_access
@require_POST
def cheque_delete(request, pk):
    cheque = _get(pk)
    try:
        delete_cheque(cheque, request.user)
        messages.success(request, "تم حذف الشيك")
        return redirect('Cheques:ChequeList')
    except ChequeError as e:
        messages.error(request, str(e))
        return redirect('Cheques:ChequeDetail', pk=cheque.pk)


# ------------------------------------------------------------------ PDF
def _year_label():
    return get_year() or 'كل السنوات'


def _filters_text(request):
    g = request.GET
    parts = []
    if g.get('direction') in ('1', '2'):
        parts.append('النوع: ' + dict(DIRECTION)[int(g['direction'])])
    st = g.get('status', '')
    if st == 'open':
        parts.append('الحالة: غير مصروف')
    elif st == 'overdue':
        parts.append('الحالة: متأخر')
    elif st.isdigit() and int(st) in dict(STATUS):
        parts.append('الحالة: ' + dict(STATUS)[int(st)])
    if g.get('party_type') in dict(PARTY_TYPE):
        parts.append('الطرف: ' + dict(PARTY_TYPE)[g['party_type']])
    if g.get('due_from'):
        parts.append('استحقاق من ' + g['due_from'])
    if g.get('due_to'):
        parts.append('استحقاق إلى ' + g['due_to'])
    if (g.get('q') or '').strip():
        parts.append('بحث: ' + g['q'].strip())
    return ' | '.join(parts)


@cheques_access
def cheque_list_pdf(request):
    cheques = list(_filtered(request).order_by('due_date', 'id'))

    rows = []
    totals = {'in_count': 0, 'in_sum': 0, 'out_count': 0, 'out_sum': 0}
    for code, label in STATUS:
        r = {'label': label, 'in_count': 0, 'in_sum': 0, 'out_count': 0, 'out_sum': 0}
        for c in cheques:
            if c.status != code:
                continue
            k = 'in' if c.direction == INCOMING else 'out'
            r[k + '_count'] += 1
            r[k + '_sum'] += c.amount
        for k in totals:
            totals[k] += r[k]
        rows.append(r)

    return render_pdf(request, 'Cheques/pdf/list.html', {
        'cheques': cheques, 'summary': rows, 'totals': totals,
        'filters_text': _filters_text(request), 'year_label': _year_label(),
    }, 'cheques.pdf')


PARTY_MODELS = {
    'seller': (ProductSellers, 'seller'),
    'supplier': (Supplier, 'supplier'),
    'factory': (Factory, 'factory'),
    'wool_supplier': (WoolSupplier, 'wool_supplier'),
    'external_vendor': (ExternalVendor, 'external_vendor'),
}


@cheques_access
def cheque_party_pdf(request, party_type, pk):
    if party_type not in PARTY_MODELS:
        raise Http404()
    model, field = PARTY_MODELS[party_type]
    party = get_object_or_404(model.all_years, pk=pk)

    all_years = request.GET.get('all') == '1'
    manager = Cheque.all_years if all_years else Cheque.objects
    cheques = list(manager.filter(deleted=False, **{field: party}).order_by('due_date', 'id'))

    def total(direction, statuses):
        return sum(c.amount for c in cheques if c.direction == direction and c.status in statuses)

    return render_pdf(request, 'Cheques/pdf/party.html', {
        'cheques': cheques, 'party_name': party.name,
        'party_label': dict(PARTY_TYPE)[party_type], 'all_years': all_years,
        'open_in': total(INCOMING, OPEN_STATUSES), 'open_out': total(OUTGOING, OPEN_STATUSES),
        'cleared_in': total(INCOMING, (CLEARED,)), 'cleared_out': total(OUTGOING, (CLEARED,)),
        'returned_count': sum(1 for c in cheques if c.status == RETURNED),
        'year_label': 'كل السنوات' if all_years else _year_label(),
    }, f'cheques_{party_type}_{pk}.pdf')


@cheques_access
def cheque_pdf(request, pk):
    cheque = _get(pk)
    return render_pdf(request, 'Cheques/pdf/single.html', {
        'cheque': cheque, 'logs': cheque.logs.select_related('user').order_by('created', 'id'),
        'image_uri': file_to_data_uri(cheque.image), 'year_label': _year_label(),
    }, f'cheque_{cheque.cheque_no}.pdf')


@cheques_access
def cheque_forecast(request):
    include = request.GET.get('overdue_in') == '1'
    return render(request, 'Cheques/forecast.html', {
        'f': build_forecast(include_overdue_in=include),
        'include': include,
    })
