from django.urls import path

from . import views

app_name = 'Cheques'

urlpatterns = [
    path('', views.cheque_list, name='ChequeList'),
    path('add/', views.cheque_create, name='ChequeCreate'),
    path('forecast/', views.cheque_forecast, name='ChequeForecast'),
    path('pdf/', views.cheque_list_pdf, name='ChequeListPdf'),
    path('party/<str:party_type>/<int:pk>/pdf/', views.cheque_party_pdf, name='ChequePartyPdf'),
    path('<int:pk>/pdf/', views.cheque_pdf, name='ChequePdf'),
    path('<int:pk>/', views.cheque_detail, name='ChequeDetail'),
    path('<int:pk>/edit/', views.cheque_update, name='ChequeUpdate'),
    path('<int:pk>/status/', views.cheque_status, name='ChequeStatus'),
    path('<int:pk>/endorse/', views.cheque_endorse, name='ChequeEndorse'),
    path('<int:pk>/delete/', views.cheque_delete, name='ChequeDelete'),
]
