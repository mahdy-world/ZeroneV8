from Auth.year import YearManager, UpToYearManager
from django.db import models
from datetime import date
from Auth.models import User
from Core.models import Color
from Treasury.models import TreasuryTransactionMixin

# Create your models here.


class WoolSupplier(models.Model):
    objects = UpToYearManager('created')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    name = models.CharField(max_length=50, verbose_name="إسم التاجر")
    phone = models.CharField(max_length=11, null=True, blank=True, verbose_name='رقم الهاتف')
    address = models.CharField(max_length=250, verbose_name='العنوان', null=True, blank=True)
    deleted = models.BooleanField(default=False)

    def __str__(self):
        return self.name


WOOL_TYPE = (
    (1,"قطن"),
    (2,"صوف"),
    (3,"عجينة"),
    (4,"سبن"),
    (5,"لكرة"),
    (6,"رمش"),
    (7,"عصب"),
    (8,"بلستر"),
    (9,"استك"),
    (10,"أندي"),
    (11,"قطوع"),
    (12,"موهير"),
)


class Wool(models.Model):
    objects = UpToYearManager('wool_date')
    all_years = models.Manager()

    wool_date = models.DateField(null=True, default=date.today, verbose_name="التاريخ")
    wool_name = models.CharField(max_length=50, verbose_name="اسم الخامه")
    wool_type = models.IntegerField(choices=WOOL_TYPE, verbose_name="نوع الخامة")
    wool_company = models.CharField(max_length=50,  verbose_name="الشركة")
    wool_number = models.IntegerField(verbose_name="رقم نوع الخامة...")
    wool_user_created = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    deleted = models.BooleanField(default=False)

    def __str__(self):
        return self.wool_name


# الالوان المتاحة
class WoolColor(models.Model):
    wool = models.ForeignKey(Wool, on_delete=models.PROTECT, verbose_name="الخامة")
    color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, verbose_name="اللون")
    count = models.FloatField(default=0.0, verbose_name="العدد")
    weight = models.FloatField(default=0.0, verbose_name="الوزن")
    
    def __str__(self):
        return f'{self.wool} - {self.color}'


class WoolSupplierQuantity(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    supplier = models.ForeignKey(WoolSupplier, on_delete=models.PROTECT, null=True, verbose_name="المورد")
    # wool_type = models.IntegerField(choices=WOOL_TYPE, verbose_name="نوع الخيط")
    wool = models.ForeignKey(Wool, on_delete=models.PROTECT, verbose_name='الخامة')
    wool_color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, verbose_name="اللون")
    wool_item_count = models.FloatField(default=0.0, verbose_name="عدد الشكاير")
    wool_weight = models.FloatField(default=0.0, verbose_name="الوزن بالكيلو")
    wool_price = models.FloatField(default=0.0, verbose_name="سعر الكيلو")
    total_account = models.FloatField(default=0.0, verbose_name="اجمالي الحساب")
    wool_invoice_number = models.CharField(max_length=100, null=True, blank=True, db_index=True, verbose_name="رقم الفاتورة")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسؤول")

    def __str__(self):
        return self.supplier


class WoolSupplierPayment(TreasuryTransactionMixin):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    supplier = models.ForeignKey(WoolSupplier, on_delete=models.PROTECT, verbose_name="المورد")
    value = models.FloatField(default=0.0, verbose_name="المبلغ")
    reason = models.CharField(max_length=250, null=True, blank=True, verbose_name='الوصف/السبب')
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسؤول")

    def get_amount(self):
        return float(self.value)

    def get_operation_type(self):
        return 2

    def get_operation_description(self):
        return f"تسليم مبلغ الي تاجر الخامات {self.supplier.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return self.supplier
    

class WoolReturn(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    factory_name = models.ForeignKey('Factories.Factory', on_delete=models.PROTECT, verbose_name="المصنع")
    # wool_name = models.CharField(max_length=50, verbose_name="اسم الخامه")
    wool_name = models.ForeignKey(Wool, on_delete=models.PROTECT, null=True, verbose_name='الخامة')
    wool_retuern_color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, verbose_name="اللون")
    wool_return_count = models.FloatField(default=0.0, verbose_name="عدد الشكاير")
    wool_return_weight = models.FloatField(default=0.0, verbose_name="الوزن بالكيلو")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسؤول")

    def __str__(self):
        return self.factory_name


class WoolUnit(models.Model):
    """A package that wool arrives or leaves in (sack, carton...). The spool is the smallest unit."""
    name = models.CharField(max_length=30, verbose_name="اسم الوحدة")
    deleted = models.BooleanField(default=False)

    def __str__(self):
        return self.name
