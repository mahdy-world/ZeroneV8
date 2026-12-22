from django.urls import path

from . import views

app_name = 'ExternalPurchases'

urlpatterns = [
    # vendors
    path('', views.vendor_list, name='VendorList'),
    path('vendors/add/', views.vendor_create, name='VendorCreate'),
    path('vendors/<int:pk>/', views.vendor_detail, name='VendorDetail'),
    path('vendors/<int:pk>/edit/', views.vendor_update, name='VendorUpdate'),
    path('vendors/<int:pk>/delete/', views.vendor_delete, name='VendorDelete'),
    path('vendors/<int:pk>/pdf/', views.vendor_pdf, name='VendorPdf'),
    # items
    path('items/', views.item_list, name='ItemList'),
    path('items/add/', views.item_create, name='ItemCreate'),
    path('items/<int:pk>/edit/', views.item_update, name='ItemUpdate'),
    path('items/<int:pk>/delete/', views.item_delete, name='ItemDelete'),
    # purchases
    path('purchases/', views.purchase_list, name='PurchaseList'),
    path('purchases/add/', views.purchase_create, name='PurchaseCreate'),
    path('purchases/<int:pk>/', views.purchase_detail, name='PurchaseDetail'),
    path('purchases/<int:pk>/edit/', views.purchase_update, name='PurchaseUpdate'),
    path('purchases/<int:pk>/delete/', views.purchase_delete, name='PurchaseDelete'),
    path('purchases/<int:pk>/pdf/', views.purchase_pdf, name='PurchasePdf'),
    # reports
    path('reports/', views.report_purchases, name='ReportPurchases'),
    path('reports/pdf/', views.report_purchases_pdf, name='ReportPurchasesPdf'),
    path('reports/items/', views.report_items, name='ReportItems'),
    path('reports/items/pdf/', views.report_items_pdf, name='ReportItemsPdf'),
    path('reports/items/<int:pk>/', views.report_item, name='ReportItem'),
    path('reports/items/<int:pk>/pdf/', views.report_item_pdf, name='ReportItemPdf'),
    # payments
    path('payments/', views.payment_list, name='PaymentList'),
    path('payments/add/', views.payment_create, name='PaymentCreate'),
    path('payments/<int:pk>/edit/', views.payment_update, name='PaymentUpdate'),
    path('payments/<int:pk>/delete/', views.payment_delete, name='PaymentDelete'),
]
