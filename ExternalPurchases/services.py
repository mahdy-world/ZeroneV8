"""Vendor account calculations."""
from datetime import date

from django.db.models import Sum

from Auth.year import carries_over, get_year

from .models import ExternalPayment, ExternalPurchase


def _sum(qs, field):
    return float(qs.aggregate(s=Sum(field))['s'] or 0)


@carries_over
def vendor_balance(vendor):
    """
    Balance up to the end of the selected year (all years when none is selected):
    positive = we owe the vendor, negative = the vendor owes us.
    """
    purchases = ExternalPurchase.objects.filter(vendor=vendor, deleted=False)
    payments = ExternalPayment.objects.filter(vendor=vendor)
    return round(vendor.signed_opening + _sum(purchases, 'total') - _sum(payments, 'value'), 2)


def cheques_for_payments(payment_ids, model=None):
    """
    {payment_id: cheque} for payments that were created by a cheque (clearing or endorsement).
    Those payments belong to the cheque - they are changed from the cheque, not by hand.
    """
    from django.contrib.contenttypes.models import ContentType
    from Cheques.models import Cheque

    ids = list(payment_ids)
    if not ids:
        return {}
    ct = ContentType.objects.get_for_model(model or ExternalPayment)
    found = {}
    for ct_field, id_field in (('payment_content_type', 'payment_object_id'),
                               ('endorse_out_content_type', 'endorse_out_object_id'),
                               ('endorse_in_content_type', 'endorse_in_object_id')):
        qs = Cheque.all_years.filter(deleted=False, **{ct_field: ct, id_field + '__in': ids})
        for cheque in qs:
            found[getattr(cheque, id_field)] = cheque
    return found


def source_cheque(payment):
    return cheques_for_payments([payment.pk]).get(payment.pk)


def statement_range(date_from=None, date_to=None):
    """Default period = the selected year; explicit dates win."""
    year = get_year()
    start = date_from or (date(year, 1, 1) if year else None)
    end = date_to or (date(year, 12, 31) if year else None)
    return start, end


def vendor_statement(vendor, date_from=None, date_to=None):
    """
    The vendor's account for a period: opening balance (everything before the period,
    from ALL years), the movements inside it with a running balance, and the closing balance.
    """
    start, end = statement_range(date_from, date_to)

    purchases = ExternalPurchase.all_years.filter(vendor=vendor, deleted=False)
    payments = ExternalPayment.all_years.filter(vendor=vendor)

    opening = vendor.signed_opening
    if start:
        opening += _sum(purchases.filter(date__lt=start), 'total') - _sum(payments.filter(date__lt=start), 'value')
        purchases = purchases.filter(date__gte=start)
        payments = payments.filter(date__gte=start)
    if end:
        purchases = purchases.filter(date__lte=end)
        payments = payments.filter(date__lte=end)

    entries = []
    for p in purchases.select_related('vendor'):
        entries.append({
            'date': p.date, 'order': (p.date, 0, p.pk), 'kind': 'purchase', 'kind_label': 'فاتورة شراء',
            'ref': f"#{p.pk}" + (f" / {p.invoice_no}" if p.invoice_no else ''), 'pk': p.pk,
            'text': p.notes or '', 'purchase': float(p.total), 'payment': 0.0,
        })
    for p in payments:
        entries.append({
            'date': p.date, 'order': (p.date, 1, p.pk), 'kind': 'payment', 'kind_label': 'دفعة',
            'ref': f"#{p.pk}", 'pk': p.pk, 'text': p.reason or '',
            'purchase': 0.0, 'payment': float(p.value),
        })
    by_cheque = cheques_for_payments([e['pk'] for e in entries if e['kind'] == 'payment'])
    for e in entries:
        c = by_cheque.get(e['pk']) if e['kind'] == 'payment' else None
        e['cheque_id'] = c.pk if c else None
        e['cheque_no'] = c.cheque_no if c else None
    entries.sort(key=lambda e: e['order'])

    balance = opening
    for e in entries:
        balance += e['purchase'] - e['payment']
        e['balance'] = round(balance, 2)

    total_purchases = sum(e['purchase'] for e in entries)
    total_payments = sum(e['payment'] for e in entries)
    return {
        'start': start, 'end': end, 'opening': round(opening, 2), 'entries': entries,
        'total_purchases': round(total_purchases, 2), 'total_payments': round(total_payments, 2),
        'closing': round(opening + total_purchases - total_payments, 2),
    }
