from django.db import migrations


def align_line_dates(apps, schema_editor):
    """Invoice lines take their invoice's date, so both stay in the same year."""
    InvoiceItem = apps.get_model('Invoices', 'InvoiceItem')
    for line in InvoiceItem._base_manager.select_related('invoice').iterator():
        if line.date != line.invoice.date:
            InvoiceItem._base_manager.filter(pk=line.pk).update(date=line.invoice.date)


class Migration(migrations.Migration):

    dependencies = [
        ('Invoices', '0004_invoiceitem_color'),
    ]

    operations = [
        migrations.RunPython(align_line_dates, migrations.RunPython.noop),
    ]
