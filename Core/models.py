from Auth.year import YearManager
from django.db import models
from datetime import date
from Auth.models import User
from Treasury.models import Treasury, TreasuryOperation, TreasuryTransactionMixin
from django.core.validators import MinValueValidator, MaxValueValidator

# Create your models here.


class SystemInformation(models.Model):
    logo = models.ImageField(null=True, blank=True, verbose_name="شعارالنظام")
    name = models.CharField(null=True, max_length=50, verbose_name="اسم النظام")
    type = models.CharField(null=True, max_length=50, verbose_name="نوع النظام")
    manage = models.CharField(null=True, max_length=50, verbose_name="إدارة")
    phone = models.CharField(null=True, max_length=11, verbose_name="هاتف 1")
    phone2 = models.CharField(null=True, blank=True, max_length=11, verbose_name="هاتف 2")
    address = models.CharField(max_length=150, null=True, verbose_name="العنوان")
    geo_site = models.CharField(max_length=150, null=True, blank=True, verbose_name="موقعك الجغرافي")

    def __str__(self):
        return 'معلومات النظام'
    
    
class Modules(models.Model):
    stop_date = models.DateField(null=True, blank=True, verbose_name="فترة تجريبية")
    factory_active = models.BooleanField(default=True, verbose_name="تنشيط المصانع")
    product_active = models.BooleanField(default=True, verbose_name="تنشيط المنتجات")
    seller_active = models.BooleanField(default=True, verbose_name="تنشيط التجار")
    invoice_active = models.BooleanField(default=True, verbose_name="تنشيط الفواتير")
    worker_active = models.BooleanField(default=True, verbose_name="تنشيط العمال")
    supplier_active = models.BooleanField(default=True, verbose_name="تنشيط التوريد")
    wool_active = models.BooleanField(default=True, verbose_name="تنشيط الخامات")
    treasury_active = models.BooleanField(default=True, verbose_name="تنشيط الخزائن")
    pay_active = models.BooleanField(default=True, verbose_name="تنشيط المصروفات")

    class Meta:
        verbose_name = "عناصر النظام"
        verbose_name_plural = "عناصر النظام"

    def __str__(self):
        return 'عناصر النظام'


class Backup(models.Model):
    backup_date = models.DateField(null=True)

    def __str__(self):
        return f"تاريخ النسخ: {self.backup_date} "


class Color(models.Model):
    color_name = models.CharField(max_length=50, verbose_name="اسم اللون / كود اللون")
    color_hex_code = models.CharField(max_length=7, verbose_name="درجة اللون")
    deleted = models.BooleanField(default=False)
    
    def __str__(self):
        return self.color_name
    
    
class ExpnsessType(models.Model):
    name = models.CharField(max_length=100, verbose_name="بند المصروفات")
    deleted = models.BooleanField(default=False)
    
    def __str__(self):
        return self.name


class Expnsess(TreasuryTransactionMixin):
    objects = YearManager('expnsess_date')
    all_years = models.Manager()

    expnsess_date = models.DateField(verbose_name="التاريخ", default=date.today)
    expnsess_type = models.ForeignKey(ExpnsessType, on_delete=models.PROTECT, verbose_name="بند المصروفات")
    expnsess_amount = models.FloatField(default=0.0, verbose_name="قيمة المصروف")
    expnsess_details = models.CharField(max_length=200, null=True, blank=True, verbose_name="وصف المصروف")
    # expnsess_notes = models.TextField(null=True, blank=True, verbose_name= "ملاحظات")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="المسئول")

    def get_amount(self):
        return float(self.expnsess_amount)

    def get_operation_type(self):
        return 2

    def get_operation_description(self):
        return f"مصروف {self.expnsess_type.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return self.expnsess_details


SystemSettings_Users = (
    ('all', "كل المستخدمين"),
    ('super', "المسؤولون فقط"),
)

class SystemSettings(models.Model):
    invoice_discount_percentage_amount = models.FloatField(default=0.0, verbose_name="نسبة خصم علي فواتير المبيعات", validators=[MinValueValidator(0), MaxValueValidator(100)])
    invoice_discount_percentage_user = models.CharField(max_length=50, choices=SystemSettings_Users, default='all', verbose_name="مستخدمين الخصم علي فواتير المبيعات")

    invoice_max_days_bool = models.BooleanField(default=False, verbose_name="تفعيل/ظهور الإستبدال والإسترجاع في الفاتورة")
    invoice_max_days = models.IntegerField(default=0, verbose_name='الإستبدال والإسترجاع خلال فترة كم يوم من تاريخ الفاتورة', validators=[MinValueValidator(0), MaxValueValidator(30)])

    seller_invoice_user = models.BooleanField(default=True, verbose_name="التجار والفواتير")
    product_user = models.BooleanField(default=True, verbose_name="مخزن المنتجات")
    wool_user = models.BooleanField(default=True, verbose_name="مخزن الخامات وتجار الخامات")
    supplier_user = models.BooleanField(default=True, verbose_name="التوريد (موردين ومستوردين)")
    treasury_user = models.BooleanField(default=False, verbose_name="الخزائن")
    pay_user = models.BooleanField(default=True, verbose_name="المصروفات")
    backup_user = models.BooleanField(default=False, verbose_name="نسخ احتياطي للبيانات")

    def __str__(self):
        return 'اعدادات النظام'