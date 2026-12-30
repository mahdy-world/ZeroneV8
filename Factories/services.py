from types import SimpleNamespace

from django.db.models import Sum

from Auth.year import carries_over
from Core.models import Color
from .models import FactoryInSide, FactoryReturned, SupplierPayment, SupplierQuantity


@carries_over
def supplier_account(supplier):
    """
    (goods value, paid, remaining) up to the end of the selected year.
    remaining > 0: we owe a مورد / a مستورد owes us. remaining < 0: the opposite.
    """
    goods = SupplierQuantity.objects.filter(supplier=supplier).aggregate(s=Sum('total_account'))['s'] or 0
    paid = SupplierPayment.objects.filter(supplier=supplier).aggregate(s=Sum('value'))['s'] or 0
    return goods, paid, round(goods - paid, 2)


def _net(factory, product, **color):
    inside = FactoryInSide.all_years.filter(factory=factory, product=product, **color)
    returned = FactoryReturned.all_years.filter(factory=factory, product=product, **color)
    return float((inside.aggregate(s=Sum('product_count'))['s'] or 0)
                 - (returned.aggregate(s=Sum('item_count'))['s'] or 0))


def returnable(factory, product, color_id, own=None):
    """
    (in stock, left with this factory) for one colour. A return can't exceed
    either. `own` is the stored return being edited: its pieces are given back.
    """
    from Products import stock
    given_back = None
    if own is not None:
        # stock.available() adds product_count of the line being edited
        given_back = SimpleNamespace(product_id=own.product_id, color_id=own.color_id, product_count=own.item_count)
    in_stock = stock.available(product, color_id, own=given_back)

    by_color = _net(factory, product, color=color_id)
    altogether = _net(factory, product)
    if own is not None and own.factory_id == factory.id and own.product_id == product.id:
        altogether += own.item_count
        if own.color_id == color_id:
            by_color += own.item_count
    return in_stock, max(0.0, min(by_color, altogether))


def return_options(factory, product, keep=None, own=None):
    """Choices for the colour list of a return: [(id or '', label)]."""
    from Products import stock
    delivered = set(FactoryInSide.all_years.filter(factory=factory, product=product).values_list('color', flat=True))
    if own is not None:
        delivered.add(own.color_id)
    colors = [None] if None in delivered else []
    colors += list(Color.objects.filter(id__in=[i for i in delivered if i]).order_by('color_name'))
    options = []
    for color in colors:
        color_id = color.id if color else None
        limit = min(returnable(factory, product, color_id, own))
        if limit > 0 or (own is not None and color_id == keep):
            name = color.color_name if color else 'بدون لون'
            options.append((color_id or '', '%s (متاح %s قطعة)' % (name, stock.fmt(limit))))
    return options
