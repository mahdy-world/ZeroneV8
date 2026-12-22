from Core.models import SystemInformation
from Factories.models import Factory, Supplier
from Invoices.models import *
from django.db.models import F
from Treasury.models import Treasury
from Wool.models import WoolSupplier, Wool
from Workers.models import Worker
from Core.models import *
from Products.models import SIZE
from datetime import date


def allcontext(request):
    info = SystemInformation.objects.filter(id=1)
    settings = SystemSettings.objects.filter(id=1)

    user_settings = SystemSettings.objects.filter(id=1).first() or SystemSettings()

    user_permissions = {
        field.name: (
            True if request.user.is_superuser
            else getattr(user_settings, field.name)
        )
        for field in user_settings._meta.fields
        if isinstance(field, models.BooleanField)
    }

    factorys = Factory.objects.filter(deleted=False)
    treasurys = Treasury.objects.filter(deleted=False)

    products = Product.objects.filter(deleted=False)
    used_sizes = (products.values_list('size', flat=True).distinct())
    used_categories = (products.values_list('category', flat=True).distinct())
    SIZE_DICT = dict(SIZE)
    CATEGORY_DICT = dict(CATEGORY)
    products_size = [
        (value, SIZE_DICT.get(value, "غير محدد"))
        for value in sorted(
            used_sizes,
            key=lambda x: (x not in ('', None, 0), x)
        )
    ]
    products_category = [
        (value, CATEGORY_DICT.get(value, "غير محدد"))
        for value in sorted(
            used_categories,
            key=lambda x: (x not in ('', None, 0), x)
        )
    ]

    sellers = ProductSellers.objects.filter(deleted=False)
    allsellers = ProductSellers.objects.all()
    workers = Worker.objects.filter(deleted=False)
    suppliers = Supplier.objects.filter(deleted=False)
    wool_object_serach = Wool.objects.filter(deleted=False)
    wool_suppliers = WoolSupplier.objects.filter(deleted=False)

    invoices_notify = Invoice.objects.filter(saved=False)
    invoices2_notify = Invoice.objects.filter(saved=True, close=False)
    products_notify = Product.objects.filter(price__lt=F('cost'))

    notification_count = invoices_notify.count() + invoices2_notify.count() + products_notify.count()

    from Cheques.models import cheque_alerts
    from Core.dashboard import DashboardStats
    from Cheques.forecast import build_forecast
    from django.utils.functional import SimpleLazyObject
    cheques_overdue, cheques_soon = cheque_alerts()
    cheques_total = cheques_overdue.count() + cheques_soon.count()
    cheques_notify = (cheques_overdue | cheques_soon).select_related(
        'seller', 'supplier', 'factory', 'wool_supplier').order_by('due_date', 'id')[:10]

    modules = Modules.objects.all().last()

    # bell badge: count only what this user is allowed to see
    bell_total = 0
    if modules and modules.invoice_active and user_permissions.get('seller_invoice_user'):
        bell_total += invoices_notify.count() + invoices2_notify.count()
    if modules and modules.product_active and user_permissions.get('product_user'):
        bell_total += products_notify.count()
    if modules and modules.treasury_active and user_permissions.get('treasury_user'):
        bell_total += cheques_total
    today = datetime.now().date()
    context = { 
        'info': info,
        'settings': settings,
        'user_permissions': user_permissions,
        'factorys' : factorys,
        'suppliers' : suppliers,
        'wool_object_serach' : wool_object_serach,
        'wool_suppliers' : wool_suppliers,
        'products':products,
        'products_size':products_size,
        'products_category':products_category,
        'sellers':sellers,
        'allsellers':allsellers,
        'workers':workers,
        'treasurys':treasurys,
        'invoices_notify':invoices_notify,
        'invoices2_notify':invoices2_notify,
        'products_notify':products_notify,
        'notification_count':notification_count,
        'modules':modules,
        'today':today,
        'base_day': date.today().strftime('%Y-%m-%d'),
        'cheques_overdue_count': cheques_overdue.count(),
        'cheques_soon_count': cheques_soon.count(),
        'cheques_notify': cheques_notify,
        'dash': DashboardStats(),
        'cheques_forecast': SimpleLazyObject(lambda: build_forecast()),
        'bell_total': bell_total,
        'selected_year': request.session.get('selected_year'),
        'available_years': request.session.get('available_years', []),
    }
    return context