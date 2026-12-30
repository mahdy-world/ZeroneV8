from Auth.year import YearManager, UpToYearManager
from django.db import models
from datetime import date, datetime
from Auth.models import User
from Core.models import Color
from Treasury.models import TreasuryTransactionMixin


# Create your models here.
# class Color(models.Model):
#     created = models.DateTimeField(auto_now_add =True, verbose_name="تاريخ الاضافة")
#     name = models.CharField(max_length=50 , verbose_name="اسم اللون")
#     code = models.CharField(max_length=20, verbose_name="كود اللون")
#
#     def __str__(self):
#         return self.name


CATEGORY= (
    ('', "غير محدد"),
    (1, "شبابي"),
    (2, "حريمي"),
    (3, "اطفالي اولادي"),
    (4, "اطفالي بناتي"),
    )

SIZE= (
    ('', "غير محدد"),
    # (1, "S"),
    # (2, "M"),
    # (3, "L"),
    # (3, "XL"),
    # (3, "XXL"),
    (1, "40"),
    (2, "45"),
    (3, "50"),
    (4, "55"),
    (5, "60"),
    (6, "65"),
    (7, "70")
    )

class Product(models.Model):
    objects = UpToYearManager('created')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    name = models.CharField(max_length=50, verbose_name="رقم/اسم الموديل")
    # code = models.IntegerField(null=True, blank=True, verbose_name="كود الموديل")
    image = models.ImageField(null=True, blank=True, verbose_name="صورة الموديل")
    weight = models.FloatField(null=True, blank=True,  verbose_name="وزن الموديل")
    time = models.FloatField(null=True, blank=True,  verbose_name="زمن الموديل")
    cost = models.FloatField(null=True, blank=True, max_length=15, verbose_name="التكلفة")
    price = models.FloatField(null=True, blank=True, verbose_name="سعر البيع")
    # color = models.ForeignKey(Color, null=True,  on_delete=models.PROTECT, verbose_name= "اللون")
    size = models.IntegerField(choices=SIZE, null=True, blank=True, verbose_name="المقاس")
    category = models.IntegerField(choices=CATEGORY, null=True, blank=True, verbose_name="التصنيف")
    quantity = models.IntegerField(null=True, blank=True, verbose_name="الكمية")
    deleted = models.BooleanField(default=False)
    
    # To create random code for product
    # def save(self, **kwargs):
    #     if not self.code:
    #         self.code = randint(10000, 99999)
    #     return super(Product, self).save(**kwargs)   
    
    def __str__(self):
        return self.name


Balance_Type = (
    (1, "للتاجر"),
    (2, "علي التاجر"),
    )

Paid_Type = (
    (1, "التاجر يدفع لك"),
    (2, "أنت تدفع للتاجر"),
    )

class ProductSellers(models.Model):
    objects = UpToYearManager('created')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, null=True, blank=True, verbose_name="تاريخ الاضافة")
    name = models.CharField(max_length=250, verbose_name='اسم التاجر')
    phone = models.CharField(max_length=11, null=True, blank=True, verbose_name='رقم الهاتف')
    address = models.CharField(max_length=250, verbose_name='العنوان', null=True, blank=True)
    nation_no = models.CharField(max_length=14, verbose_name='الرقم القومي', null=True, blank=True)
    initial_balance_debit = models.FloatField(default=0, verbose_name='القيمة الافتتاحية')
    initial_balance_type = models.IntegerField(choices=Balance_Type, default=0, verbose_name="نوع القيمة الافتتاحية")
    deleted = models.BooleanField(default=False, verbose_name='حذف')
    agreement = models.CharField(max_length=500, verbose_name='اتفاق مسبق (يظهر في شاشة الفاتورة)', null=True, blank=True)
    settings_discount_percentage = models.BooleanField(default=True, verbose_name='تفعيل نسبة الخصم (إعدادت النظام)')

    def __str__(self):
        return self.name


class SellerPayments(TreasuryTransactionMixin):
    objects = YearManager('date')
    all_years = models.Manager()

    seller = models.ForeignKey(ProductSellers, on_delete=models.PROTECT, null=True, verbose_name='التاجر')
    paid_value = models.FloatField(default=0.0, verbose_name='القيمة المدفوعة')
    paid_reason = models.CharField(max_length=250, null=True, blank=True, verbose_name='الوصف/السبب')
    paid_type = models.IntegerField(choices=Paid_Type, default=0, verbose_name="نوع الدفع")
    date = models.DateTimeField(default=datetime.now, verbose_name='التاريخ')
    op = models.BooleanField(null=True, default=False)
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")

    def is_deposit(self):
        return self.paid_type == 1

    def get_amount(self):
        return float(self.paid_value)

    def get_operation_type(self):
        return int(self.paid_type)

    def get_operation_description(self):
        if self.paid_type == 1:
            if self.op:
                return f"استلام مبلغ من التاجر {self.seller.name}"
            return f"دفعة فاتورة من التاجر {self.seller.name}"
        return f"تسليم مبلغ الي التاجر {self.seller.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return self.seller


class ProductColorEntry(models.Model):
    """
    Stocktake line: moves pieces from the uncoloured stock to a colour (or back
    when negative). It never changes the product's total quantity.
    """
    objects = YearManager('date')
    all_years = models.Manager()

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='color_entries', verbose_name='المنتج')
    color = models.ForeignKey(Color, on_delete=models.PROTECT, verbose_name='اللون')
    quantity = models.FloatField(verbose_name='الفرق بالقطعة')
    date = models.DateField(default=date.today, verbose_name='التاريخ')
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='المسئول')

    def __str__(self):
        return '%s - %s' % (self.product, self.color)
