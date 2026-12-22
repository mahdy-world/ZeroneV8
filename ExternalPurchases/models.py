"""
External purchases: accessories / complements bought from outside vendors.
Every vendor has an independent account:

    balance = opening balance + purchases - payments      (positive = we owe the vendor)

Items are a plain catalogue for now (no stock) - stock tracking can be added on top later.
"""
from datetime import date

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from Auth.models import User
from Auth.year import UpToYearManager, YearManager
from Treasury.models import TreasuryTransactionMixin

# opening balance direction
OWE_HIM = 1      # we owe the vendor (credit)
HE_OWES = 2      # the vendor owes us (debit)
BALANCE_TYPE = (
    (OWE_HIM, "علينا له (مستحق للمورد)"),
    (HE_OWES, "له عندنا (مستحق لنا)"),
)

UNITS = (
    ('قطعة', 'قطعة'), ('كيلو', 'كيلو'), ('متر', 'متر'), ('علبة', 'علبة'), ('كرتونة', 'كرتونة'),
    ('طقم', 'طقم'), ('دستة', 'دستة'), ('لفة', 'لفة'), ('كيس', 'كيس'),
)
CATEGORIES = (
    ('accessory', 'اكسسوار'), ('packaging', 'تغليف'), ('complement', 'مكمل للمنتج'),
    ('thread', 'خيوط ومستلزمات'), ('other', 'أخرى'),
)


class ExternalVendor(models.Model):
    # visible from the year the dealing started (editable, so old data can be entered)
    objects = UpToYearManager('start_date')
    all_years = models.Manager()

    name = models.CharField(max_length=100, verbose_name="اسم المورد")
    phone = models.CharField(max_length=30, null=True, blank=True, verbose_name="التليفون")
    address = models.CharField(max_length=200, null=True, blank=True, verbose_name="العنوان")
    start_date = models.DateField(default=date.today, verbose_name="بداية التعامل")
    initial_balance = models.FloatField(default=0.0, validators=[MinValueValidator(0)], verbose_name="الرصيد الافتتاحي")
    initial_balance_type = models.IntegerField(choices=BALANCE_TYPE, default=OWE_HIM, verbose_name="نوع الرصيد الافتتاحي")
    notes = models.TextField(null=True, blank=True, verbose_name="ملاحظات")
    created = models.DateTimeField(auto_now_add=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def signed_opening(self):
        """Opening balance as a signed number: + we owe him, - he owes us."""
        value = float(self.initial_balance or 0)
        return value if self.initial_balance_type == OWE_HIM else -value

    @property
    def has_transactions(self):
        return (ExternalPurchase.all_years.filter(vendor=self, deleted=False).exists()
                or ExternalPayment.all_years.filter(vendor=self).exists())


class ExternalItem(models.Model):
    name = models.CharField(max_length=100, verbose_name="اسم الصنف")
    category = models.CharField(max_length=20, choices=CATEGORIES, default='accessory', verbose_name="التصنيف")
    unit = models.CharField(max_length=20, choices=UNITS, default='قطعة', verbose_name="الوحدة")
    reference_price = models.FloatField(default=0.0, validators=[MinValueValidator(0)], verbose_name="سعر مرجعي")
    notes = models.CharField(max_length=200, null=True, blank=True, verbose_name="ملاحظات")
    created = models.DateTimeField(auto_now_add=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class ExternalPurchase(models.Model):
    objects = YearManager('date')
    all_years = models.Manager()

    vendor = models.ForeignKey(ExternalVendor, on_delete=models.PROTECT, verbose_name="المورد")
    date = models.DateField(default=date.today, verbose_name="التاريخ")
    invoice_no = models.CharField(max_length=50, null=True, blank=True, verbose_name="رقم فاتورة المورد")
    discount = models.FloatField(default=0.0, validators=[MinValueValidator(0)], verbose_name="الخصم")
    total = models.FloatField(default=0.0, verbose_name="الصافي")      # subtotal - discount, kept in sync
    notes = models.TextField(null=True, blank=True, verbose_name="ملاحظات")
    image = models.ImageField(upload_to='external_purchases/', null=True, blank=True, verbose_name="صورة الفاتورة")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="المسئول")
    created = models.DateTimeField(auto_now_add=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f"فاتورة شراء #{self.pk} - {self.vendor.name}"

    @property
    def subtotal(self):
        return sum(i.line_total for i in self.items.all())

    def recalc(self):
        """Keep the stored net total in sync with the items and the discount."""
        self.total = round(self.subtotal - float(self.discount or 0), 2)
        self.save(update_fields=['total'])


class ExternalPurchaseItem(models.Model):
    purchase = models.ForeignKey(ExternalPurchase, on_delete=models.CASCADE, related_name='items')
    item = models.ForeignKey(ExternalItem, on_delete=models.PROTECT, verbose_name="الصنف")
    quantity = models.FloatField(validators=[MinValueValidator(0.001)], verbose_name="الكمية")
    unit_price = models.FloatField(validators=[MinValueValidator(0)], verbose_name="سعر الوحدة")

    class Meta:
        ordering = ['id']

    @property
    def line_total(self):
        return round(float(self.quantity) * float(self.unit_price), 2)


class ExternalPayment(TreasuryTransactionMixin):
    """A payment to a vendor - taken from a treasury (when one is chosen)."""
    objects = YearManager('date')
    all_years = models.Manager()

    vendor = models.ForeignKey(ExternalVendor, on_delete=models.PROTECT, verbose_name="المورد")
    date = models.DateField(default=date.today, verbose_name="التاريخ")
    value = models.FloatField(validators=[MinValueValidator(0.01)], verbose_name="المبلغ")
    reason = models.CharField(max_length=250, null=True, blank=True, verbose_name="الوصف / السبب")
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="المسئول")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    # ---- treasury hooks (same pattern as the other payment models)
    def get_amount(self):
        return float(self.value)

    def get_operation_type(self):
        return 2                      # money goes out

    def get_operation_description(self):
        return f"دفعة لمورد مشتريات خارجية {self.vendor.name}"

    def get_operation_user(self):
        return self.admin

    def save(self, *args, **kwargs):
        self.treasury_save()

    def delete(self, *args, **kwargs):
        self.treasury_delete()

    def __str__(self):
        return f"دفعة {self.value} - {self.vendor.name}"
