from Auth.year import carries_over
from django import template
from django.db.models import Sum
from Factories.models import ProductQuantityInside, SupplierQuantity, FactoryInSide, FactoryReturned
from Invoices.models import *
from django.db.models import F

register = template.Library()


@register.simple_tag(name='supplier_balance')
def supplier_balance(supplier):
    from Factories.services import supplier_account
    remaining = supplier_account(supplier)[2]
    # state is from our side: "owes" = we owe them, "has" = they owe us
    ours = remaining if supplier.type == 1 else -remaining
    state = 'owes' if ours > 0 else 'has' if ours < 0 else 'even'
    label = {'owes': 'له عندنا', 'has': 'عليه لنا', 'even': 'خالص'}[state]
    return {'value': abs(remaining), 'state': state, 'label': label, 'open': remaining != 0}


@register.simple_tag(name='product_colors')
def product_colors(product):
    # imported here: Products.stock imports modules that load this library
    from Products.stock import color_summary
    return color_summary(product)


@register.simple_tag(name='sellers_debit')
@carries_over
def sellers_debit(seller_id):
    seller = ProductSellers.all_years.filter(id=seller_id).first()
    seller_payments_from = SellerPayments.objects.filter(seller__id=seller_id, paid_type=1)
    seller_payments_to = SellerPayments.objects.filter(seller__id=seller_id, paid_type=2)

    if seller:
        initial_debit = seller.initial_balance_debit
    else:
        initial_debit = 0

    if seller_payments_from:
        payments_from = seller_payments_from.aggregate(sum=Sum('paid_value')).get('sum')
    else:
        payments_from = 0

    if seller_payments_to:
        payments_to = seller_payments_to.aggregate(sum=Sum('paid_value')).get('sum')
    else:
        payments_to = 0

    if seller.initial_balance_type == 1:
        sum1 = (payments_from - payments_to) + initial_debit
    else:
        sum1 = (payments_from - payments_to) - initial_debit

    invoices = Invoice.objects.filter(seller=seller, invoice_type=1, saved=True)
    # invoices_return_value = invoices.aggregate(sum=Sum('return_value')).get('sum')
    invoices_return_total = invoices.aggregate(sum=Sum(F('total') - F('discount'))).get('sum')

    # if invoices_return_value:
    #     invoices_return_value = invoices_return_value
    # else:
    #     invoices_return_value = 0

    if invoices_return_total:
        invoices_return_total = invoices_return_total
    else:
        invoices_return_total = 0

    r_invoices = Invoice.objects.filter(seller=seller, invoice_type=2, saved=True)
    r_invoices_return_total = r_invoices.aggregate(sum=Sum(F('total') - F('discount'))).get('sum')

    if r_invoices_return_total:
        r_invoices_return_total = r_invoices_return_total
    else:
        r_invoices_return_total = 0

    # sum2 = invoices_return_total - invoices_return_value - r_invoices_return_total
    sum2 = invoices_return_total - r_invoices_return_total

    total = sum1 - sum2
    return float(total)


@register.simple_tag(name='product_quantity')
@carries_over
def product_quantity(product_id):
    prod = Product.objects.get(id=product_id)

    sp_factory_in_sum = ProductQuantityInside.objects.filter(product_item=prod).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if sp_factory_in_sum:
        sp_factory_in_sum = sp_factory_in_sum
    else:
        sp_factory_in_sum = 0

    factory_in_sum = FactoryInSide.objects.filter(product=prod).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if factory_in_sum:
        factory_in_sum = factory_in_sum
    else:
        factory_in_sum = 0

    re_factory_in_sum = FactoryReturned.objects.filter(product=prod).order_by('-date', '-id').aggregate(sum=Sum('item_count')).get('sum')
    if re_factory_in_sum:
        re_factory_in_sum = re_factory_in_sum
    else:
        re_factory_in_sum = 0

    if prod.quantity:
        product_quantity = prod.quantity    
    else:
        product_quantity = 0

    invoices_sum = InvoiceItem.objects.filter(item=prod, invoice__invoice_type__in=[1, 3], invoice__saved=True).order_by('-date', '-id').aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')
    if invoices_sum:
        invoices_sum = invoices_sum
    else:
        invoices_sum = 0
    
    r_invoices_sum = InvoiceItem.objects.filter(item=prod, invoice__invoice_type=2, invoice__saved=True).order_by('-date', '-id').aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')
    if r_invoices_sum:
        r_invoices_sum = r_invoices_sum
    else:
        r_invoices_sum = 0
    
    importer_sum = SupplierQuantity.objects.filter(product=prod, supplier__type=2).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if importer_sum:
        importer_sum = importer_sum
    else:
        importer_sum = 0
    
    supplier_sum = SupplierQuantity.objects.filter(product=prod, supplier__type=1).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if supplier_sum:
        supplier_sum = supplier_sum 
    else:
        supplier_sum = 0
    
    quant = sp_factory_in_sum + (factory_in_sum - re_factory_in_sum) + product_quantity - (invoices_sum - r_invoices_sum) - (importer_sum - supplier_sum)
    
    return int(quant)


@register.simple_tag(name='product_12_quantity')
@carries_over
def product_12_quantity(product_id):
    prod = Product.objects.get(id=product_id)

    sp_factory_in_sum = ProductQuantityInside.objects.filter(product_item=prod).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if sp_factory_in_sum:
        sp_factory_in_sum = sp_factory_in_sum
    else:
        sp_factory_in_sum = 0

    factory_in_sum = FactoryInSide.objects.filter(product=prod).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if factory_in_sum:
        factory_in_sum = factory_in_sum
    else:
        factory_in_sum = 0

    re_factory_in_sum = FactoryReturned.objects.filter(product=prod).order_by('-date', '-id').aggregate(sum=Sum('item_count')).get('sum')
    if re_factory_in_sum:
        re_factory_in_sum = re_factory_in_sum
    else:
        re_factory_in_sum = 0

    if prod.quantity:
        product_quantity = prod.quantity
    else:
        product_quantity = 0

    invoices_sum = InvoiceItem.objects.filter(item=prod, invoice__invoice_type__in=[1, 3], invoice__saved=True).order_by('-date', '-id').aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')
    if invoices_sum:
        invoices_sum = invoices_sum
    else:
        invoices_sum = 0

    r_invoices_sum = InvoiceItem.objects.filter(item=prod, invoice__invoice_type=2, invoice__saved=True).order_by('-date', '-id').aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')
    if r_invoices_sum:
        r_invoices_sum = r_invoices_sum
    else:
        r_invoices_sum = 0

    importer_sum = SupplierQuantity.objects.filter(product=prod, supplier__type=2).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if importer_sum:
        importer_sum = importer_sum
    else:
        importer_sum = 0

    supplier_sum = SupplierQuantity.objects.filter(product=prod, supplier__type=1).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
    if supplier_sum:
        supplier_sum = supplier_sum
    else:
        supplier_sum = 0

    quant = sp_factory_in_sum + (factory_in_sum - re_factory_in_sum) + product_quantity - (invoices_sum - r_invoices_sum) - (importer_sum - supplier_sum)

    quant = int(quant)

    if quant > 0:
        quant = quant / 12
        if quant % 12 == 0:
            quant = quant
        else:
            quant = '＋' + str(int(quant))
    else:
        quant = quant

    return quant
