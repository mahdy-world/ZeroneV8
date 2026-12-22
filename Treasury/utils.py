from datetime import date
from Auth.year import carries_over, get_year
from django.db.models import Sum
from Treasury.models import TreasuryOperation


@carries_over
def get_treasury_balance(treasury):

    treasury_operations = TreasuryOperation.objects.filter(
        treasury=treasury
    )

    # =========================
    # إجمالي الإيداع
    # =========================

    total_deposit = (
        treasury_operations.filter(
            operation_type=1
        ).aggregate(
            sum=Sum('operation_value')
        ).get('sum') or 0
    )

    # =========================
    # إجمالي السحب
    # =========================

    total_withdrawals = (
        treasury_operations.filter(
            operation_type=2
        ).aggregate(
            sum=Sum('operation_value')
        ).get('sum') or 0
    )

    # =========================
    # الرصيد الحالي
    # =========================

    current_balance = total_deposit - total_withdrawals

    # the stored balance is the balance as of today; for a past year the
    # computed balance (up to the end of that year) is the right one
    year = get_year()
    is_past_year = bool(year) and year < date.today().year

    if not is_past_year and float(current_balance) != float(treasury.balance):
        current_balance = treasury.balance

    return total_deposit, total_withdrawals, current_balance