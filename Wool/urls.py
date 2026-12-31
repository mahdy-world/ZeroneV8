from django.urls import path
from .views import *

app_name ="Wool"
from .unit_views import UnitCreate, UnitList, UnitToggle, UnitUpdate

urlpatterns = [
    path('WoolList/', WoolList.as_view(), name="WoolList"),
    path('WoolTrashList/', WoolTrashList.as_view(), name="WoolTrashList"),
    path('WoolCreate/', WoolCreate.as_view(), name="WoolCreate"),
    path('WoolUpdate/<int:pk>/', WoolUpdate.as_view(), name="WoolUpdate"),
    path('WoolDelete/<int:pk>/', WoolDelete.as_view(), name="WoolDelete"),
    path('WoolRestore/<int:pk>/', WoolRestore.as_view(), name="WoolRestore"),
    path('WoolSuperDelete/<int:pk>/', WoolSuperDelete.as_view(), name="WoolSuperDelete"),
    path('WoolDetails/<int:pk>/', WoolDetails, name="WoolDetails"),
    path('WoolQuantity/<int:pk>/', AddWoolQuantity, name="AddWoolQuantity"),
    path('WoolQuantityUpdate/<int:pk>/', WoolQuantityUpdate.as_view(), name="WoolQuantityUpdate"),
    path('DelWoolQuantity/<int:pk>/', DelWoolQuantity, name="DelWoolQuantity"),

    path(
        'get-wool-supplier-invoices/',
        GetWoolSupplierInvoices,
        name='GetWoolSupplierInvoices'
    ),
    path(
        'get-wool-invoices-by-supplier/<int:pk>/',
        GetWoolInvoicesBySupplier,
        name='GetWoolInvoicesBySupplier'
    ),

    path('WoolSupplierList/', WoolSupplierList.as_view(), name="WoolSupplierList"),
    path('WoolSupplierTrashList/', WoolSupplierTrashList.as_view(), name="WoolSupplierTrashList"),
    path('WoolSupplierCreate/', WoolSupplierCreate.as_view(), name="WoolSupplierCreate"),
    path('WoolSupplierUpdate/<int:pk>/', WoolSupplierUpdate.as_view(), name="WoolSupplierUpdate"),
    path('WoolSupplierDelete/<int:pk>/', WoolSupplierDelete.as_view(), name="WoolSupplierDelete"),
    path('WoolSupplierRestore/<int:pk>/', WoolSupplierRestore.as_view(), name="WoolSupplierRestore"),
    path('WoolSupplierSuperDelete/<int:pk>/', WoolSupplierSuperDelete.as_view(), name="WoolSupplierSuperDelete"),

    path('WoolSupplierQuantity/<int:pk>/', WoolSupplierQuantityDetail, name="WoolSupplierQuantity"),
    path('AddWoolSupplierQuantity/<int:pk>/', AddWoolSupplierQuantity, name="AddWoolSupplierQuantity"),
    path('WoolSupplierQuantityUpdate/<int:pk>/', WoolSupplierQuantityUpdate.as_view(), name="WoolSupplierQuantityUpdate"),
    path('DelWoolSupplierQuantity/<int:pk>/', DelWoolSupplierQuantity, name="DelWoolSupplierQuantity"),

    path('WoolSupplierPayment/<int:pk>/', WoolSupplierPaymentDetail, name="WoolSupplierPayment"),
    path('AddWoolSupplierPayment/<int:pk>/', AddWoolSupplierPayment, name="AddWoolSupplierPayment"),
    path('WoolSupplierPaymentUpdate/<int:pk>/', WoolSupplierPaymentUpdate.as_view(), name="WoolSupplierPaymentUpdate"),
    path('DelWoolSupplierPayment/<int:pk>/', DelWoolSupplierPayment, name="DelWoolSupplierPayment"),
    path('wool_supplier/all/print/<int:pk>/', PrintWoolSupplierAll, name="PrintWoolSupplierAll"),
    path('wool/all/print/<int:pk>/', PrintWoolAllDetails, name="PrintWoolAllDetails"),
    path('UnitList/', UnitList.as_view(), name="UnitList"),
    path('UnitCreate/', UnitCreate.as_view(), name="UnitCreate"),
    path('UnitUpdate/<int:pk>/', UnitUpdate.as_view(), name="UnitUpdate"),
    path('UnitDelete/<int:pk>/', UnitToggle.as_view(deleted=True), name="UnitDelete"),
    path('UnitRestore/<int:pk>/', UnitToggle.as_view(deleted=False), name="UnitRestore"),
]
