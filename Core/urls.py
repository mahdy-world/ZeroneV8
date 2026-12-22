from django.urls import path 
from . import views

app_name = 'Core'
urlpatterns = [
    path('', views.Index, name='index'),

    path('ColorList/', views.ColorList.as_view(), name='ColorList'),
    path('ColorTrashList/', views.ColorTrashList.as_view(), name='ColorTrashList'),
    path('ColorCreate/', views.ColorCreate.as_view(), name='ColorCreate'),
    path('ColorUpdate/<int:pk>/', views.ColorUpdate.as_view(), name='ColorUpdate'),
    path('ColorDelete/<int:pk>/', views.ColorDelete.as_view(), name='ColorDelete'),
    path('ColorRestore/<int:pk>/', views.ColorRestore.as_view(), name='ColorRestore'),
    path('ColorSuperDelete/<int:pk>/', views.ColorSuperDelete.as_view(), name='ColorSuperDelete'),

    path('ExpensessTypeList/', views.ExpensessTypeList.as_view(), name='ExpensessTypeList'),
    path('ExpensessTypeTrashList/', views.ExpensessTypeTrashList.as_view(), name='ExpensessTypeTrashList'),
    path('ExpensessTypeCreate/', views.ExpensessTypeCreate.as_view(), name='ExpensessTypeCreate'),
    path('ExpensessTypeUpdate/<int:pk>/', views.ExpensessTypeUpdate.as_view(), name='ExpensessTypeUpdate'),
    path('ExpensessTypeDelete/<int:pk>/', views.ExpensessTypeDelete.as_view(), name='ExpensessTypeDelete'),
    path('ExpensessTypeRestore/<int:pk>/', views.ExpensessTypeRestore.as_view(), name='ExpensessTypeRestore'),
    path('ExpensessTypeSuperDelete/<int:pk>/', views.ExpensessTypeSuperDelete.as_view(), name='ExpensessTypeSuperDelete'),

    path('ExpensessDetail/', views.ExpensessDetail, name='ExpensessDetail'),
    path('ExpensessCreate/', views.ExpensessCreate, name='ExpensessCreate'),
    path('ExpensessUpdate/<int:pk>/', views.ExpensessUpdate.as_view(), name="ExpensessUpdate"),
    path('ExpensessDelete/<int:pk>/', views.ExpensessDelete, name='ExpensessDelete'),

    path('factory_search/', views.FactorySearch.as_view(), name='FactorySearch'),
    path('product_search/', views.ProductSearch.as_view(), name='ProductSearch'),
    path('ProductSearch_size/', views.ProductSearch_size.as_view(), name='ProductSearch_size'),
    path('ProductSearch_category/', views.ProductSearch_category.as_view(), name='ProductSearch_category'),
    path('seller_search/', views.SellerSearch.as_view(), name='SellerSearch'),
    path('worker_search/', views.WorkerSearch.as_view(), name='WorkerSearch'),
    path('invoice_search/', views.InvoiceSearch.as_view(), name='InvoiceSearch'),
    path('treasury_search/', views.TreasurySearch.as_view(), name='TreasurySearch'),
    path('sp_invoice_search/<int:type>/', views.SpInvoiceSearch.as_view(), name='SpInvoiceSearch'),
    path('sp_supplier_search/<int:type>/', views.SpSupplierSearch.as_view(), name='SpSupplierSearch'),
    path('seller_invoice_search/<int:type>/', views.SellerInvoiceSearch.as_view(), name='SellerInvoiceSearch'),
    path('client_invoice_search/<int:type>/', views.ClientInvoiceSearch.as_view(), name='ClientInvoiceSearch'),
    path('wool_supplier_search/', views.WoolSupplierSearch.as_view(), name='WoolSupplierSearch'),
    path('wool_search/', views.WoolSearch.as_view(), name='WoolSearch'),

    path('manual_backup/', views.manual_backup_to_drive, name='manual_backup'),
    path('system_statistics/', views.SystemStatistics, name='system_statistics'),

    path('systemInfoCreate/', views.SystemInfoCreate.as_view(), name='SystemInfoCreate'),
    path('systemInfoUpdate/<int:pk>/', views.SystemInfoUpdate.as_view(), name='SystemInfoUpdate'),
    path('SystemSettingsCreate/', views.SystemSettingsCreate.as_view(), name='SystemSettingsCreate'),
    path('SystemSettingsUpdate/<int:pk>/', views.SystemSettingsUpdate.as_view(), name='SystemSettingsUpdate'),

    path('system_reports/', views.SystemReports, name='SystemReports'),
    path('system_reports/print/<int:no>/', views.PrintSystemReports, name='PrintSystemReports'),
]
