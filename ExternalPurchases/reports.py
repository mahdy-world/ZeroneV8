"""
Reports for external purchases.

Period = the selected year unless explicit from / to dates are given (then those win and the
report can cross years). Deleted invoices never count. Invoice discounts are spread over the
invoice lines in proportion to their value, so every item gets a "net" (after-discount) cost.
"""
from collections import defaultdict

from .models import (
    CATEGORIES, ExternalItem, ExternalPayment, ExternalPurchase, ExternalPurchaseItem, ExternalVendor,
)
from .services import statement_range, vendor_statement

SORTS = (
    ('value', 'الأعلى قيمة'),
    ('quantity', 'الأعلى كمية'),
    ('count', 'الأكثر تكرارًا'),
    ('name', 'الاسم'),
)


def _purchases(start, end, vendor=None):
    qs = ExternalPurchase.all_years.filter(deleted=False)
    if start:
        qs = qs.filter(date__gte=start)
    if end:
        qs = qs.filter(date__lte=end)
    if vendor is not None:
        qs = qs.filter(vendor=vendor)
    return qs


def _payments(start, end, vendor=None):
    qs = ExternalPayment.all_years.all()
    if start:
        qs = qs.filter(date__gte=start)
    if end:
        qs = qs.filter(date__lte=end)
    if vendor is not None:
        qs = qs.filter(vendor=vendor)
    return qs


def _lines(start, end, vendor=None):
    qs = ExternalPurchaseItem.objects.filter(purchase__deleted=False).select_related(
        'item', 'purchase', 'purchase__vendor')
    if start:
        qs = qs.filter(purchase__date__gte=start)
    if end:
        qs = qs.filter(purchase__date__lte=end)
    if vendor is not None:
        qs = qs.filter(purchase__vendor=vendor)
    return qs


def _net_ratio(purchase):
    """net / gross of an invoice: how much of each line is really paid after the discount."""
    gross = float(purchase.total) + float(purchase.discount)
    return float(purchase.total) / gross if gross > 0 else 1.0


def _r(x):
    return round(float(x), 2)


# ------------------------------------------------------------------ purchases report
def build_purchases_report(date_from=None, date_to=None, vendor=None):
    start, end = statement_range(date_from, date_to)
    purchases = list(_purchases(start, end, vendor).select_related('vendor'))
    payments = list(_payments(start, end, vendor).select_related('vendor'))

    gross = sum(float(p.total) + float(p.discount) for p in purchases)
    discount = sum(float(p.discount) for p in purchases)
    net = sum(float(p.total) for p in purchases)
    paid = sum(float(p.value) for p in payments)

    # per vendor: a small trial balance for the period
    vendors = [vendor] if vendor is not None else list(ExternalVendor.all_years.filter(deleted=False))
    invoices_by_vendor = defaultdict(int)
    discount_by_vendor = defaultdict(float)
    for p in purchases:
        invoices_by_vendor[p.vendor_id] += 1
        discount_by_vendor[p.vendor_id] += float(p.discount)

    vendor_rows = []
    for v in vendors:
        st = vendor_statement(v, date_from, date_to)
        if not (st['opening'] or st['total_purchases'] or st['total_payments'] or st['closing']):
            continue
        vendor_rows.append({
            'vendor': v, 'invoices': invoices_by_vendor.get(v.pk, 0),
            'discount': _r(discount_by_vendor.get(v.pk, 0)),
            'opening': st['opening'], 'purchases': st['total_purchases'],
            'payments': st['total_payments'], 'closing': st['closing'],
        })
    vendor_rows.sort(key=lambda r: -r['purchases'])

    # per month
    months = defaultdict(lambda: {'invoices': 0, 'purchases': 0.0, 'payments': 0.0})
    for p in purchases:
        m = months[(p.date.year, p.date.month)]
        m['invoices'] += 1
        m['purchases'] += float(p.total)
    for pay in payments:
        months[(pay.date.year, pay.date.month)]['payments'] += float(pay.value)
    month_rows = [{'label': f"{y}-{m:02d}", **{k: (_r(v) if k != 'invoices' else v) for k, v in d.items()}}
                  for (y, m), d in sorted(months.items())]
    top = max([r['purchases'] for r in month_rows] or [0]) or 1
    for r in month_rows:
        r['bar'] = round(r['purchases'] / top * 100)

    items = build_items_report(date_from, date_to, vendor)

    return {
        'start': start, 'end': end, 'vendor': vendor,
        'invoice_count': len(purchases), 'payment_count': len(payments),
        'gross': _r(gross), 'discount': _r(discount), 'net': _r(net), 'paid': _r(paid),
        'net_change': _r(net - paid),
        'vendor_rows': vendor_rows, 'month_rows': month_rows,
        'top_items': items['rows'][:5],
        'totals_vendor': {
            'opening': _r(sum(r['opening'] for r in vendor_rows)),
            'purchases': _r(sum(r['purchases'] for r in vendor_rows)),
            'payments': _r(sum(r['payments'] for r in vendor_rows)),
            'closing': _r(sum(r['closing'] for r in vendor_rows)),
            'invoices': sum(r['invoices'] for r in vendor_rows),
            'discount': _r(sum(r['discount'] for r in vendor_rows)),
        },
    }


# ------------------------------------------------------------------ items report
def _metrics(lines):
    qty = gross = net = 0.0
    purchase_ids, vendor_ids = set(), set()
    prices = []
    last = None
    for ln in lines:
        p = ln.purchase
        line_gross = ln.line_total
        qty += float(ln.quantity)
        gross += line_gross
        net += line_gross * _net_ratio(p)
        purchase_ids.add(p.pk)
        vendor_ids.add(p.vendor_id)
        prices.append(float(ln.unit_price))
        key = (p.date, p.pk, ln.pk)
        if last is None or key > last[0]:
            last = (key, float(ln.unit_price), p.date)
    return {
        'quantity': round(qty, 3), 'gross': _r(gross), 'net': _r(net),
        'avg_price': _r(gross / qty) if qty else 0.0,
        'min_price': _r(min(prices)) if prices else 0.0,
        'max_price': _r(max(prices)) if prices else 0.0,
        'last_price': _r(last[1]) if last else 0.0, 'last_date': last[2] if last else None,
        'purchases': len(purchase_ids), 'vendors': len(vendor_ids),
    }


def build_items_report(date_from=None, date_to=None, vendor=None, category=None, q=None, sort='value'):
    start, end = statement_range(date_from, date_to)
    by_item = defaultdict(list)
    for ln in _lines(start, end, vendor):
        item = ln.item
        if category in dict(CATEGORIES) and item.category != category:
            continue
        if q and q.strip().lower() not in item.name.lower():
            continue
        by_item[item.pk].append(ln)

    rows = []
    for lines in by_item.values():
        item = lines[0].item
        rows.append({'item': item, **_metrics(lines)})

    keys = {
        'value': lambda r: -r['net'], 'quantity': lambda r: -r['quantity'],
        'count': lambda r: -r['purchases'], 'name': lambda r: r['item'].name,
    }
    rows.sort(key=keys.get(sort, keys['value']))

    totals = {
        'gross': _r(sum(r['gross'] for r in rows)), 'net': _r(sum(r['net'] for r in rows)),
        'items': len(rows), 'purchases': len({pid for lines in by_item.values() for pid in (l.purchase_id for l in lines)}),
    }
    return {'start': start, 'end': end, 'vendor': vendor, 'rows': rows, 'totals': totals}


def _price_chart(points):
    """points: [(date, price)] oldest -> newest. Returns data for an inline SVG line chart."""
    if len(points) < 2:
        return None
    w, h, pad = 600, 160, 22
    prices = [p for _, p in points]
    lo, hi = min(prices), max(prices)
    span = (hi - lo) or 1.0
    n = len(points)
    coords = []
    for i, (d, p) in enumerate(points):
        x = pad + i * (w - 2 * pad) / (n - 1)
        y = h - pad - (p - lo) / span * (h - 2 * pad)
        coords.append((round(x, 1), round(y, 1), d, p))
    return {
        'w': w, 'h': h, 'lo': _r(lo), 'hi': _r(hi),
        'points': ' '.join(f"{x},{y}" for x, y, _, _ in coords),
        'dots': [{'x': x, 'y': y, 'date': d, 'price': _r(p)} for x, y, d, p in coords],
        'first': points[0][0], 'last': points[-1][0],
    }


def build_item_detail(item, date_from=None, date_to=None, vendor=None):
    start, end = statement_range(date_from, date_to)
    lines = sorted(
        (ln for ln in _lines(start, end, vendor) if ln.item_id == item.pk),
        key=lambda ln: (ln.purchase.date, ln.purchase_id, ln.pk))
    summary = _metrics(lines)

    history = []
    for ln in lines:
        gross = ln.line_total
        history.append({
            'date': ln.purchase.date, 'purchase_id': ln.purchase_id, 'invoice_no': ln.purchase.invoice_no,
            'vendor': ln.purchase.vendor, 'quantity': float(ln.quantity), 'price': _r(ln.unit_price),
            'gross': _r(gross), 'net': _r(gross * _net_ratio(ln.purchase)),
        })

    by_vendor = defaultdict(list)
    for ln in lines:
        by_vendor[ln.purchase.vendor_id].append(ln)
    vendor_rows = []
    for vlines in by_vendor.values():
        vendor_rows.append({'vendor': vlines[0].purchase.vendor, **_metrics(vlines)})
    vendor_rows.sort(key=lambda r: r['avg_price'])
    cheapest = vendor_rows[0] if len(vendor_rows) > 1 else None

    return {
        'start': start, 'end': end, 'item': item, 'summary': summary, 'history': history,
        'vendor_rows': vendor_rows, 'cheapest': cheapest,
        'chart': _price_chart([(h['date'], h['price']) for h in history]),
    }
