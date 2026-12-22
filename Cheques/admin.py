from django.contrib import admin

from .models import Cheque, ChequeLog


@admin.register(Cheque)
class ChequeAdmin(admin.ModelAdmin):
    list_display = ('cheque_no', 'bank_name', 'direction', 'amount', 'due_date', 'status')
    list_filter = ('direction', 'status', 'party_type')
    search_fields = ('cheque_no', 'bank_name', 'party_name')

    def get_queryset(self, request):
        return Cheque.all_years.all()


admin.site.register(ChequeLog)
