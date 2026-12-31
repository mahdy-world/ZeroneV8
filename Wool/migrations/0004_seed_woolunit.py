from django.db import migrations


def seed(apps, schema_editor):
    unit = apps.get_model('Wool', 'WoolUnit')
    for name in ('شكارة', 'كرتونة'):
        unit.objects.get_or_create(name=name)


class Migration(migrations.Migration):

    dependencies = [
        ('Wool', '0003_woolunit'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
