from django.core.management.base import BaseCommand
from django.db import transaction

from Wool.models import WoolSupplierQuantity


class Command(BaseCommand):

    help = 'Assign one invoice number to all records with the same supplier and date'

    def handle(self, *args, **options):

        with transaction.atomic():

            records = (
                WoolSupplierQuantity.objects
                .filter(wool_invoice_number__isnull=True)
                .exclude(supplier__isnull=True)
                .exclude(date__isnull=True)
                .order_by('supplier_id', 'date', 'id')
            )

            counters = {}
            updated_count = 0

            for obj in records:

                key = (obj.supplier_id, obj.date)

                # إنشاء رقم فاتورة واحد فقط للمورد + التاريخ
                if key not in counters:

                    counters[key] = (
                        f"SUP{obj.supplier_id}-"
                        f"{obj.date.strftime('%Y%m%d')}-"
                        f"001"
                    )

                invoice_number = counters[key]

                obj.wool_invoice_number = invoice_number
                obj.save(update_fields=['wool_invoice_number'])

                updated_count += 1

                self.stdout.write(
                    f"{obj.id} -> {invoice_number}"
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"\nتم تحديث {updated_count} سجل بنجاح."
            )
        )