from Auth.year import YearManager, UpToYearManager
from decimal import Decimal
import django
from django.utils import timezone
from django.db import models
from Treasury.models import TreasuryTransactionMixin
from Auth.models import User
from Products.models import Product

# Create your models here.

WORKER_TYPE = (
    (5, "عامل يوميه"),
    (6, "عامل انتاج"),
)


class Worker(models.Model):
    objects = UpToYearManager('created')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, null=True, blank=True, verbose_name="تاريخ الاضافة")
    name = models.CharField(max_length=30, verbose_name="اسم العامل")
    image = models.ImageField(verbose_name="صورة العامل", null=True, blank=True)
    phone = models.IntegerField(null=True, blank=True, verbose_name="رقم الموبيل")
    worker_type = models.IntegerField(choices=WORKER_TYPE, null=True, verbose_name="نوع العامل")
    day_cost = models.FloatField(default=0, null=True, verbose_name="التكلفة (*حساب اليومية في حالة عامل اليومية *حساب القطعة في حالة عامل الانتاج)")
    deleted = models.BooleanField(default=False, verbose_name="حذف")
    
    def __str__(self):
        return self.name
    
    
HOUR_COUNT = (
    (1, "1"),
    (2, "2"),
    (3, "3"),
    (4, "4"),
    (5, "5"),
    (6, "6"),
    (7, "7"),
    (8, "8"),
    (9, "9"),
    (10, "10"),
    (11, "11"),
    (12, "12"),
    (13, "13"),
    (14, "14"),
    (15, "15"),
    (16, "16"),
    (17, "17"),
    (18, "18"),
    (19, "19"),
    (20, "20"),
    (21, "21"),
    (22, "22"),
    (23, "23"),
    (24, "24"),
    (25, "غياب")
)


class WorkerAttendance(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    date = models.DateField(verbose_name="تاريخ الحضور", default=django.utils.timezone.now)
    day = models.CharField(max_length=30, verbose_name="اليوم")
    worker = models.ForeignKey(Worker, on_delete=models.PROTECT, verbose_name="العامل")
    hour_count = models.IntegerField(choices=HOUR_COUNT, null=True, verbose_name="عدد الساعات")
    attend = models.BooleanField(default=0, verbose_name="حضر")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")
    
    def __str__(self):
        return self.worker.name


class WorkerPayment(TreasuryTransactionMixin):
    objects = YearManager('date')
    all_years = models.Manager()

    created = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    date = models.DateField(verbose_name="تاريخ السحب", default=django.utils.timezone.now)
    worker = models.ForeignKey(Worker, on_delete=models.PROTECT, verbose_name=" العامل")
    price = models.FloatField(verbose_name="المبلغ")
    description = models.CharField(max_length=250, blank=True, null=True, verbose_name="وصف")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")

    def get_amount(self):
        return float(self.price)

    def get_operation_type(self):
        return 2

    def get_operation_description(self):
        return f"دفعة للعامل {self.worker.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return self.worker.name


class WorkerProduction(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    # date = models.DateField(verbose_name="تاريخ الاستلام", default=django.utils.timezone.now)
    # day = models.CharField(max_length=30, verbose_name="اليوم")
    # worker = models.ForeignKey(Worker, on_delete=models.PROTECT, verbose_name="العامل")
    # quantity = models.FloatField(default=0, verbose_name="الكمية بالقطعة")
    # price = models.FloatField(default=0, verbose_name="فئة السعر")
    # total = models.FloatField(default=0, verbose_name="الإجمالي")
    # product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="المنتج", null=True, blank=True)
    # admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")

    date = models.DateField(verbose_name="تاريخ الاستلام", default=timezone.now)
    day = models.CharField(max_length=30, verbose_name="اليوم")
    worker = models.ForeignKey(Worker, on_delete=models.PROTECT, verbose_name="العامل")

    work_step = models.CharField(max_length=100, null=True, blank=True, verbose_name="مرحلة العمل")
    
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"), verbose_name="الكمية بالقطعة")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"), verbose_name="فئة السعر")
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), verbose_name="الإجمالي")
    
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="المنتج", null=True, blank=True)
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")

    def __str__(self):
        return self.worker.name