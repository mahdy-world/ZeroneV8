from django.db.models import Sum
from Wool.models import Wool, WoolColor


def get_wool_balance(wool):
    colors_data = list(
        WoolColor.objects.filter(
            wool=wool,
            weight__gt=0
        ).values(
            'color__color_name',
        ).annotate(
            total_count=Sum('count'),
            total_weight=Sum('weight')
        )
    )

    total_weight = sum(i['total_weight'] or 0 for i in colors_data)
    total_count = sum(i['total_count'] or 0 for i in colors_data)

    return colors_data, total_weight, total_count