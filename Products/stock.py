"""
Stock per colour.

Nothing is stored as a running counter: every figure is derived from the
movements, so it can never drift away from the product's total quantity.

    colour = production (factories + internal) - sales + returns + stocktake
    unassigned ("بدون لون") = product total - sum of all colours
"""
from contextlib import contextmanager

from django.db.models import F, Sum

from Auth.year import carries_over, cumulative, get_year, set_year
from Core.models import Color
from Factories.models import FactoryInSide, FactoryReturned, ProductQuantityInside, SupplierQuantity
from Invoices.models import InvoiceItem
from Products.models import ProductColorEntry
from Products.utils import get_product_balance

SALE_TYPES = (1, 3)
RETURN_TYPE = 2


@contextmanager
def all_time():
    """The real stock right now, whatever year is selected."""
    year = get_year()
    set_year(None)
    try:
        yield
    finally:
        set_year(year)


def fmt(value):
    value = round(float(value or 0), 2)
    return str(int(value)) if value == int(value) else str(value)


def _by_color(queryset, color_field, expression):
    rows = queryset.values(color_field).annotate(s=Sum(expression)).order_by()
    return {row[color_field]: float(row['s'] or 0) for row in rows if row[color_field]}


def _levels(product):
    """(total, {color_id: quantity}) using whatever year context is active."""
    pieces = F('quantity') * F('unit')
    items = InvoiceItem.objects.filter(item=product, invoice__saved=True)
    movements = (
        (1, _by_color(FactoryInSide.objects.filter(product=product), 'color', 'product_count')),
        (-1, _by_color(FactoryReturned.objects.filter(product=product), 'color', 'item_count')),
        (1, _by_color(ProductQuantityInside.objects.filter(product_item=product), 'product_color', 'product_count')),
        (-1, _by_color(items.filter(invoice__invoice_type__in=SALE_TYPES), 'color', pieces)),
        (1, _by_color(items.filter(invoice__invoice_type=RETURN_TYPE), 'color', pieces)),
        (1, _by_color(SupplierQuantity.objects.filter(product=product, supplier__type=1), 'color', 'product_count')),
        (-1, _by_color(SupplierQuantity.objects.filter(product=product, supplier__type=2), 'color', 'product_count')),
        (1, _by_color(ProductColorEntry.objects.filter(product=product), 'color', 'quantity')),
    )
    colors = {}
    for sign, values in movements:
        for color_id, quantity in values.items():
            colors[color_id] = colors.get(color_id, 0) + sign * quantity
    return float(get_product_balance(product)), colors


def current_levels(product):
    """(total, colors, unassigned) - the real stock now."""
    with all_time():
        total, colors = _levels(product)
    return total, colors, total - sum(colors.values())


@carries_over
def color_summary(product):
    """[(Color, quantity)] with stock, as of the end of the selected year."""
    total, colors = _levels(product)
    names = {c.id: c for c in Color.objects.filter(id__in=colors)}
    return sorted(
        ((names[i], fmt(q)) for i, q in colors.items() if round(q, 2) != 0),
        key=lambda pair: pair[0].color_name,
    )


def available(product, color_id, invoice=None, exclude_item=None, own=None):
    """
    Pieces that can still be sold from one colour (color_id=None means the
    stock that has no colour). Lines already on this unsaved invoice are
    taken into account. `own` is a stored مستورد line being edited: its pieces
    are given back before checking.
    """
    total, colors, unassigned = current_levels(product)
    bucket = colors.get(color_id, 0) if color_id else unassigned

    if own is not None and own.product_id == product.id:
        total += own.product_count
        if own.color_id == color_id:
            bucket += own.product_count

    if invoice is not None:
        lines = InvoiceItem.all_years.filter(invoice=invoice, item=product)
        if invoice.saved:
            # Saved lines are already counted - give the edited line back.
            own = lines.filter(pk=exclude_item)
            for line in own:
                total += line.quantity * line.unit
                if line.color_id == color_id:
                    bucket += line.quantity * line.unit
        else:
            for line in lines.exclude(pk=exclude_item):
                total -= line.quantity * line.unit
                if line.color_id == color_id:
                    bucket -= line.quantity * line.unit

    # A colour can never offer more than the product holds altogether.
    return max(0.0, min(bucket, total))


def stock_options(product, invoice=None, exclude_item=None, keep=None, own=None):
    """
    Choices for the colour list on an invoice line: [(id or '', label)].
    Sales and مستورد lines (invoice=None) show only what is in stock; returns show every colour.
    """
    if invoice is not None and invoice.invoice_type == RETURN_TYPE:
        options = [('', 'بدون لون')]
        options += [(c.id, c.color_name) for c in Color.objects.filter(deleted=False).order_by('color_name')]
        return options

    options = []
    free = available(product, None, invoice, exclude_item, own)
    if free > 0 or ((exclude_item or own) and keep is None):
        options.append(('', 'بدون لون (متاح %s قطعة)' % fmt(free)))
    _, colors, _ = current_levels(product)
    ids = set(colors) | ({keep} if keep else set())
    for color in Color.objects.filter(id__in=ids).order_by('color_name'):
        quantity = available(product, color.id, invoice, exclude_item, own)
        if quantity > 0 or color.id == keep:
            options.append((color.id, '%s (متاح %s قطعة)' % (color.color_name, fmt(quantity))))
    return options


def shortage_message(product, color, have, wanted):
    name = 'لون %s' % color.color_name if color else 'بدون لون'
    return 'الكمية غير متاحة: المتاح من «%s» (%s) هو %s قطعة، والمطلوب %s قطعة' % (
        product.name, name, fmt(have), fmt(wanted))


def invoice_shortages(invoice):
    """Messages for every line of a sales invoice that stock cannot cover."""
    if invoice.invoice_type not in SALE_TYPES or invoice.saved:
        return []
    groups, products = {}, {}
    for line in InvoiceItem.all_years.filter(invoice=invoice).select_related('item', 'color'):
        if not line.item:
            continue
        key = (line.item_id, line.color_id)
        wanted, color = groups.get(key, (0, line.color))
        groups[key] = (wanted + line.quantity * line.unit, color)
        products[line.item_id] = line.item

    messages, totals = [], {}
    for (item_id, color_id), (wanted, color) in groups.items():
        total, colors, unassigned = current_levels(products[item_id])
        have = max(0.0, min(colors.get(color_id, 0) if color_id else unassigned, total))
        totals[item_id] = (totals.get(item_id, (0, 0))[0] + wanted, total)
        if wanted > have + 1e-6:
            messages.append(shortage_message(products[item_id], color, have, wanted))
    if not messages:
        for item_id, (wanted, total) in totals.items():
            if wanted > total + 1e-6:
                messages.append('الكمية غير متاحة: إجمالي «%s» في المخزن %s قطعة، والمطلوب %s قطعة' % (
                    products[item_id].name, fmt(max(total, 0)), fmt(wanted)))
    return messages
