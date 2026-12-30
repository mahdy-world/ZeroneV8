from Auth.year import YearManager, UpToYearManager
from datetime import date
from Treasury.models import TreasuryTransactionMixin
from Wool.models import Wool
from django.db import models
from Auth.models import User
from Core.models import Color
from Products.models import Product

# Create your models here.

class Factory(models.Model):
    objects = UpToYearManager('created')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    name = models.CharField(max_length=50, verbose_name="اسم المصنع")
    hour_price = models.FloatField(null=True, blank=True, verbose_name="حساب الساعه")
    machine_type = models.CharField(null=True, blank=True, max_length=50, verbose_name="نوع المكن")
    machine_count = models.IntegerField(null=True, blank=True, verbose_name="عدد المكن")
    phone = models.CharField(null=True, blank=True, max_length=12, verbose_name="رقم الهاتف")
    active = models.BooleanField(default=True, verbose_name="يعمل")
    start_date = models.DateField(null=True, blank=True, verbose_name="تاريخ البداية", default=date.today)
    deleted = models.BooleanField(default=False)
    
    def __str__(self):
        return self.name


class FactoryVisit(models.Model):
    factory = models.ForeignKey(
        Factory,
        on_delete=models.CASCADE,
        related_name='visits'
    )
    viewed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return '{} - {}'.format(self.factory.name, self.viewed_at)


class Payment(TreasuryTransactionMixin):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    price = models.FloatField(verbose_name="المبلغ")
    factory = models.ForeignKey(Factory, on_delete=models.PROTECT, verbose_name="المصنع")
    recipient = models.CharField(max_length=50, null=True, blank=True, verbose_name="المستلم")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)

    def get_amount(self):
        return float(self.price)

    def get_operation_type(self):
        return 2

    def get_operation_description(self):
        return f"دفعة لمصنع {self.factory.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return self.factory

    
class FactoryReturned(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    item_count = models.FloatField(verbose_name="العدد")
    factory = models.ForeignKey(Factory, on_delete=models.PROTECT, verbose_name="المصنع")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="الموديل")
    color = models.ForeignKey(Color, null=True, blank=True, on_delete=models.PROTECT, verbose_name="اللون")
    item_price = models.FloatField(verbose_name="سعر القطعة")
    total_price = models.FloatField(verbose_name="اجمالي السعر")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    returned_details = models.TextField(null=True, blank=True, verbose_name='التفاصيل')
    
    def __str__(self):
        return self.factory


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
)
         

class FactoryOutSide(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    factory = models.ForeignKey(Factory, on_delete=models.PROTECT, verbose_name="المصنع")
    # weight = models.FloatField(null=True, verbose_name="الوزن بالكيلو")
    # wool_type = models.IntegerField(choices=WOOL_TYPE, null=True, blank=True, verbose_name="نوع الخامة")
    # color = models.CharField(null=True, max_length=50, blank=True, verbose_name="اللون")
    wool = models.ForeignKey('Wool.Wool', on_delete=models.PROTECT, null=True, verbose_name="الخامة")
    wool_count_item = models.FloatField(verbose_name="عدد الشكاير")
    color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, verbose_name="اللون")
    weight = models.FloatField(null=True, verbose_name="الوزن بالكيلو")
    percent_loss = models.FloatField(null=True, verbose_name="الهالك (نسبة مؤية)")
    weight_after_loss = models.FloatField(null=True, verbose_name="الوزن بعد الهالك")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    
    def __str__(self):
        return self.factory


PRODUCT_TYPE = (
    (1,"صدر"),
    (2,"ضهر"),
    (3,"كم"),
    (4,"لياقة"),
)    
     
class FactoryInSide(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    factory = models.ForeignKey(Factory, on_delete=models.PROTECT, verbose_name="المصنع")
    # color = models.CharField(null=True, max_length=50, blank=True, verbose_name="اللون")
    color = models.ForeignKey(Color, null=True, on_delete=models.PROTECT, verbose_name="اللون")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, verbose_name="الموديل")
    weight = models.FloatField(null=True, verbose_name="الوزن بالكيلو")
    product_weight = models.FloatField(null=True, verbose_name="وزن الموديل جرام")
    product_time = models.FloatField(null=True, verbose_name="زمن الموديل دقائق")
    product_count = models.IntegerField(null=True, verbose_name="عدد الموديل")
    # product_type = models.IntegerField(choices=PRODUCT_TYPE, null=True, blank=True, verbose_name="نوع القطع")
    wool_type = models.IntegerField(choices=WOOL_TYPE, null=True, blank=True, verbose_name="نوع الخامة")
    hour_count = models.FloatField(null=True, verbose_name="عدد الساعات")
    hour_price = models.FloatField(null=True, verbose_name="سعر الساعة")
    total_account = models.FloatField(null=True, verbose_name="اجمالي الحساب")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    
    def __str__(self):
        return self.factory


Fact_Type = (
    (1, "مصنع مورد"),
    (2, "مصنع مستورد"),
    )


class Supplier(models.Model):
    objects = UpToYearManager('created')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    name = models.CharField(max_length=50, verbose_name="إسم المصنع")
    # name = models.CharField(max_length=50, verbose_name="الاسم")
    phone = models.CharField(max_length=11, null=True, blank=True, verbose_name='رقم الهاتف')
    address = models.CharField(max_length=250, verbose_name='العنوان', null=True, blank=True)
    type = models.IntegerField(choices=Fact_Type, default=0, verbose_name="نوع المصنع")
    deleted = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class SupplierQuantity(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, verbose_name="المورد/المستورد")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, verbose_name="الموديل")
    color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, blank=True, verbose_name="اللون")
    product_count = models.FloatField(default=0, verbose_name="عدد القطع")
    product_price = models.FloatField(default=0.0, verbose_name="سعر القطعة")
    total_account = models.FloatField(default=0.0, verbose_name="اجمالي الحساب")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسؤل")

    def __str__(self):
        return self.supplier


class SupplierPayment(TreasuryTransactionMixin):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, verbose_name="المورد/المستورد")
    value = models.FloatField(default=0.0, verbose_name="المبلغ")
    reason = models.CharField(max_length=250, null=True, blank=True, verbose_name='الوصف/السبب')
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسؤل")

    def is_deposit(self):
        return self.supplier.type == 2

    def get_amount(self):
        return float(self.value)

    def get_operation_type(self):
        return 1 if self.supplier.type == 2 else 2

    def get_operation_description(self):
        if self.supplier.type == 2:
            return f"استلام مبلغ من المستورد {self.supplier.name}"
        return f"تسليم مبلغ الي المورد {self.supplier.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return self.supplier


class ProductQuantityInside(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
    product_item = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, verbose_name="الموديل")
    factory_item = models.ForeignKey(Factory, on_delete=models.PROTECT, null=True, verbose_name='المصنع')
    product_count = models.IntegerField(default=0, null=True, verbose_name='الكمية')
    product_color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, blank=True, verbose_name='اللون')
    created_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name='المستخدم')
    
    def __str__(self):
        return self.product_item
    

# class FactoryReturnedWool(models.Model):
#     created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ العملية")
#     date = models.DateField(null=True, verbose_name="التاريخ", default=date.today)
#     factory = models.ForeignKey(Factory, on_delete=models.PROTECT, verbose_name="المصنع")
#     wool = models.ForeignKey(Wool, on_delete=models.PROTECT, null=True, verbose_name="الخامة")
#     wool_count_item = models.FloatField(verbose_name="عدد الشكاير")
#     color = models.ForeignKey(Color, on_delete=models.PROTECT, null=True, verbose_name="اللون")
#     weight = models.FloatField(null=True, verbose_name="الوزن بالكيلو")
#     percent_loss = models.FloatField(null=True, verbose_name="الهالك (نسبة مؤية)")
#     weight_after_loss = models.FloatField(null=True, verbose_name="الوزن بعد الهالك")
#     admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    
#     def __str__(self):
#         return self.factory.name
