from Auth.year import carries_over
from django.db.models import Sum, F

from Factories.models import (
    ProductQuantityInside,
    FactoryInSide,
    FactoryReturned,
    SupplierQuantity
)

from Invoices.models import InvoiceItem


@carries_over
def get_product_balance(product):

    # =========================
    # إنتاج داخلي
    # =========================

    sp_factory_in_sum = (
        ProductQuantityInside.objects.filter(
            product_item=product
        ).aggregate(
            sum=Sum('product_count')
        ).get('sum') or 0
    )

    # =========================
    # إنتاج مصانع
    # =========================

    factory_in_sum = (
        FactoryInSide.objects.filter(
            product=product
        ).aggregate(
            sum=Sum('product_count')
        ).get('sum') or 0
    )

    # =========================
    # مرتجع مصانع
    # =========================

    re_factory_in_sum = (
        FactoryReturned.objects.filter(
            product=product
        ).aggregate(
            sum=Sum('item_count')
        ).get('sum') or 0
    )

    # =========================
    # المبيعات
    # =========================

    invoices_sum = (
        InvoiceItem.objects.filter(
            item=product,
            invoice__invoice_type__in=[1, 3],
            invoice__saved=True
        ).aggregate(
            sum=Sum(F('quantity') * F('unit'))
        ).get('sum') or 0
    )

    # =========================
    # مرتجع المبيعات
    # =========================

    r_invoices_sum = (
        InvoiceItem.objects.filter(
            item=product,
            invoice__invoice_type=2,
            invoice__saved=True
        ).aggregate(
            sum=Sum(F('quantity') * F('unit'))
        ).get('sum') or 0
    )

    # =========================
    # التوريد
    # =========================

    supplier_sum = (
        SupplierQuantity.objects.filter(
            product=product,
            supplier__type=1
        ).aggregate(
            sum=Sum('product_count')
        ).get('sum') or 0
    )

    # =========================
    # الاستيراد
    # =========================

    importer_sum = (
        SupplierQuantity.objects.filter(
            product=product,
            supplier__type=2
        ).aggregate(
            sum=Sum('product_count')
        ).get('sum') or 0
    )

    # =========================
    # افتتاحي
    # =========================

    opening_balance = product.quantity or 0

    # =========================
    # الرصيد النهائي
    # =========================

    total = (
        sp_factory_in_sum
        + (factory_in_sum - re_factory_in_sum)
        + opening_balance
        - (invoices_sum - r_invoices_sum)
        - (importer_sum - supplier_sum)
    )

    return total