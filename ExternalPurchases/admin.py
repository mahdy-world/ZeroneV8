from django.contrib import admin

from .models import ExternalItem, ExternalPayment, ExternalPurchase, ExternalPurchaseItem, ExternalVendor

admin.site.register(ExternalItem)
admin.site.register(ExternalPurchaseItem)


@admin.register(ExternalVendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'start_date')

    def get_queryset(self, request):
        return ExternalVendor.all_years.all()


@admin.register(ExternalPurchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ('id', 'vendor', 'date', 'total')

    def get_queryset(self, request):
        return ExternalPurchase.all_years.all()


@admin.register(ExternalPayment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'vendor', 'date', 'value')

    def get_queryset(self, request):
        return ExternalPayment.all_years.all()
