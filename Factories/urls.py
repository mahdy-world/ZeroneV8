from django.urls import path
from .views import * 

app_name = 'Factories'
urlpatterns = [
    path('list/', FactoryList.as_view(), name="FactoryList"),
    path('details/<int:pk>', FactoryDetails.as_view(), name="FactoryDetails"),
    path('trach/', FactoryTrachList.as_view(), name="FactoryTrachList"),
    path('create/', FactoryCreate.as_view(), name="FactoryCreate"),
    path('update/<int:pk>', FactoryUpdate.as_view(), name="FactoryUpdate"),
    path('delete/<int:pk>', FactoryDelete.as_view(), name="FactoryDelete"),
    path('restore/<int:pk>', FactoryRestore.as_view(), name="FactoryRestore"),
    path('superDelete/<int:pk>', FactorySuperDelete.as_view(), name="FactorySuperDelete"),

    path('outside/<int:pk>/div/', FactoryOutSide_div.as_view(), name="FactoryOutSide_div"),
    path('detail/returned_wool/<int:pk>/div/', FactoryReturnedWool_div.as_view(), name="FactoryReturnedWool_div"),
    path('inside/<int:pk>/div/', FactoryInSide_div.as_view(), name="FactoryInSide_div"),
    path('detail/returned/<int:pk>/div/', FactoryReturned_div.as_view(), name="FactoryReturned_div"),
    path('detail/payment/<int:pk>/div/', FactoryPayment_div.as_view(), name="FactoryPayment_div"),
    path('outside/create/', FactoryOutSideCreate, name="FactoryOutSideCreate"),
    path('FactoryOutSideUpdate/<int:pk>/', FactoryOutSideUpdate.as_view(), name="FactoryOutSideUpdate"),
    path('outside/delete/', FactoryOutsideDelete, name="FactoryOutsideDelete"),
    path('return_wool/create/', ReturnWoolCreate, name="ReturnWoolCreate"),
    path('ReturnWoolUpdate/<int:pk>/', ReturnWoolUpdate.as_view(), name="ReturnWoolUpdate"),
    path('return_wool/delete/', ReturnWoolDelete, name="ReturnWoolDelete"),
    path('inside/create/', FactoryInSideCreate, name="FactoryInSideCreate"),
    path('FactoryInSideUpdate/<int:pk>/', FactoryInSideUpdate.as_view(), name="FactoryInSideUpdate"),
    path('inside/delete/', FactoryInsideDelete, name="FactoryInsideDelete"),
    path('returned/create/', FactoryReturnedCreate, name="FactoryReturnedCreate"),
    path('FactoryReturnedUpdate/<int:pk>/', FactoryReturnedUpdate.as_view(), name="FactoryReturnedUpdate"),
    path('returned/delete/', ReturnedDelete, name="ReturnedDelete"),
    path('returned/colors/<int:pk>/', factory_return_colors, name="ReturnColors"),
    path('payment/create/', FactoryPaymentCreate, name="FactoryPaymentCreate"),
    path('FactoryPaymentUpdate/<int:pk>/', FactoryPaymentUpdate.as_view(), name="FactoryPaymentUpdate"),
    path('payment/delete/', FactoryPaymentDelete, name="FactoryPaymentDelete"),
    path('outside/print/<int:pk>/', PrintOutside, name="PrintOutside"),
    path('return_wool/print/<int:pk>/', PrintWoolReturned, name="PrintWoolReturned"),
    path('inside/print/<int:pk>/', PrintInside, name="PrintInside"),
    path('returned/print/<int:pk>/', PrintReturned, name="PrintReturned"),
    path('payment/print/<int:pk>/', PrintPayment, name="PrintPayment"),
    path('all/print/<int:pk>/', PrintAll, name="PrintAll"),

    path('FactoryOutSide_color_filter/', FactoryOutSide_color_filter, name="FactoryOutSide_color_filter"),
    path('get_product_weight_time/', get_product_weight_time, name="get_product_weight_time"),
    path('factory_outside_loss/<int:pk>/', UpdateFactoryOutsideLoss, name="UpdateFactoryOutsideLoss"),
    path('factory_inside_hour/<int:pk>/', UpdateFactoryHourPrice, name="UpdateFactoryHourPrice"),

    ########################################################

    path('SupplierList/<int:type>/', SupplierList.as_view(), name="SupplierList"),
    path('SupplierTrashList/<int:type>/', SupplierTrashList.as_view(), name="SupplierTrashList"),
    path('SupplierCreate/<int:type>/', SupplierCreate.as_view(), name="SupplierCreate"),
    path('SupplierUpdate/<int:pk>/', SupplierUpdate.as_view(), name="SupplierUpdate"),
    path('SupplierDelete/<int:pk>/', SupplierDelete.as_view(), name="SupplierDelete"),
    path('SupplierRestore/<int:pk>/', SupplierRestore.as_view(), name="SupplierRestore"),
    path('SupplierSuperDelete/<int:pk>/', SupplierSuperDelete.as_view(), name="SupplierSuperDelete"),

    path('supplier_stock/<int:pk>/', supplier_stock, name="SupplierStock"),
    path('SupplierQuantity/<int:pk>/', SupplierQuantityDetail, name="SupplierQuantity"),
    path('AddSupplierQuantity/<int:pk>/', AddSupplierQuantity, name="AddSupplierQuantity"),
    path('SupplierQuantityUpdate/<int:pk>/', SupplierQuantityUpdate.as_view(), name="SupplierQuantityUpdate"),
    path('DelSupplierQuantity/<int:pk>/', DelSupplierQuantity, name="DelSupplierQuantity"),

    path('SupplierPayment/<int:pk>/', SupplierPaymentDetail, name="SupplierPayment"),
    path('AddSupplierPayment/<int:pk>/', AddSupplierPayment, name="AddSupplierPayment"),
    path('SupplierPaymentUpdate/<int:pk>/', SupplierPaymentUpdate.as_view(), name="SupplierPaymentUpdate"),
    path('DelSupplierPayment/<int:pk>/', DelSupplierPayment, name="DelSupplierPayment"),

    path('supplier/all/print/<int:pk>/', PrintSupplierAll , name="PrintSupplierAll"),
    
    path('ProductQuantityInsideCreate/<int:pk>/', ProductQuantityInsideCreate, name="ProductQuantityInsideCreate"),
    path('ProductQuantityInsideUpdate/<int:pk>/', ProductQuantityInsideUpdate.as_view(), name="ProductQuantityInsideUpdate"),
    path('DelProductQuantity/<int:pk>/', DelProductQuantity, name="DelProductQuantity"),

]
