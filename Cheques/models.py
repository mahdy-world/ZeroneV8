from datetime import date, timedelta

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.validators import MinValueValidator
from django.db import models

from Auth.models import User
from Auth.year import YearManager
from ExternalPurchases.models import ExternalVendor
from Factories.models import Factory, Supplier
from Products.models import ProductSellers
from Treasury.models import Treasury, TreasuryOperation
from Wool.models import WoolSupplier

DUE_SOON_DAYS = 7

# direction
INCOMING = 1
OUTGOING = 2
DIRECTION = (
    (INCOMING, "شيك وارد (استلام)"),
    (OUTGOING, "شيك صادر (دفع)"),
)

# who the cheque is from / to
PARTY_SELLER = 'seller'
PARTY_SUPPLIER = 'supplier'
PARTY_FACTORY = 'factory'
PARTY_WOOL = 'wool_supplier'
PARTY_EXTERNAL = 'external_vendor'
PARTY_OTHER = 'other'
PARTY_TYPE = (
    (PARTY_SELLER, "تاجر"),
    (PARTY_SUPPLIER, "مورد / مستورد"),
    (PARTY_FACTORY, "مصنع"),
    (PARTY_WOOL, "تاجر خامات"),
    (PARTY_EXTERNAL, "مورد خارجي (اكسسوارات)"),
    (PARTY_OTHER, "جهة أخرى"),
)

# status
PENDING = 1
DEPOSITED = 2
CLEARED = 3
RETURNED = 4
CANCELLED = 5
ENDORSED = 6
STATUS = (
    (PENDING, "معلق"),
    (DEPOSITED, "مودع بالبنك"),
    (CLEARED, "تم الصرف"),
    (RETURNED, "مرتد"),
    (CANCELLED, "ملغي"),
    (ENDORSED, "مُظهَّر"),
)
OPEN_STATUSES = (PENDING, DEPOSITED)
STATUS_BADGE = {
    PENDING: 'warning',
    DEPOSITED: 'info',
    CLEARED: 'success',
    RETURNED: 'danger',
    CANCELLED: 'secondary',
    ENDORSED: 'primary',
}


class Cheque(models.Model):
    # default manager follows the year chosen at login (by issue date);
    # all_years is used for alerts and for opening a cheque from any year.
    objects = YearManager('issue_date')
    all_years = models.Manager()

    direction = models.IntegerField(choices=DIRECTION, default=INCOMING, verbose_name="نوع الشيك")
    cheque_no = models.CharField(max_length=50, verbose_name="رقم الشيك")
    bank_name = models.CharField(max_length=100, verbose_name="البنك")
    amount = models.FloatField(validators=[MinValueValidator(0.01)], verbose_name="المبلغ")
    issue_date = models.DateField(default=date.today, verbose_name="تاريخ الإصدار")
    due_date = models.DateField(default=date.today, verbose_name="تاريخ الاستحقاق")

    party_type = models.CharField(max_length=20, choices=PARTY_TYPE, default=PARTY_SELLER, verbose_name="الطرف")
    seller = models.ForeignKey(ProductSellers, on_delete=models.PROTECT, null=True, blank=True, verbose_name="التاجر")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المورد / المستورد")
    factory = models.ForeignKey(Factory, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المصنع")
    wool_supplier = models.ForeignKey(WoolSupplier, on_delete=models.PROTECT, null=True, blank=True, verbose_name="تاجر الخامات")
    external_vendor = models.ForeignKey(ExternalVendor, on_delete=models.PROTECT, null=True, blank=True, verbose_name="المورد الخارجي")
    party_name = models.CharField(max_length=100, null=True, blank=True, verbose_name="اسم الجهة")

    invoice = models.ForeignKey('Invoices.Invoice', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='cheques', verbose_name="الفاتورة المرتبطة")
    treasury = models.ForeignKey(Treasury, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="الخزنة")
    image = models.ImageField(upload_to='cheques/', null=True, blank=True, verbose_name="صورة الشيك")
    notes = models.TextField(null=True, blank=True, verbose_name="ملاحظات")

    status = models.IntegerField(choices=STATUS, default=PENDING, verbose_name="الحالة")
    cleared_date = models.DateField(null=True, blank=True, verbose_name="تاريخ الصرف")

    # what the clearing created (payment in the party's account, or a plain treasury operation)
    payment_content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    payment_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    payment = GenericForeignKey('payment_content_type', 'payment_object_id')
    treasury_op = models.ForeignKey(TreasuryOperation, on_delete=models.SET_NULL, null=True, blank=True)

    # endorsement: the incoming cheque was handed to another party instead of being cashed
    endorsed_party_type = models.CharField(max_length=20, null=True, blank=True)
    endorsed_party_id = models.PositiveBigIntegerField(null=True, blank=True)
    endorsed_date = models.DateField(null=True, blank=True, verbose_name="تاريخ التظهير")
    # the two account entries the endorsement created (no treasury movement)
    endorse_in_content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    endorse_in_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    endorse_out_content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    endorse_out_object_id = models.PositiveBigIntegerField(null=True, blank=True)

    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="المسئول")
    created = models.DateTimeField(auto_now_add=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['due_date', 'id']

    def __str__(self):
        return f"{self.cheque_no} - {self.bank_name}"

    # ---- display helpers ----
    @property
    def party(self):
        if self.party_type == PARTY_SELLER:
            return self.seller
        if self.party_type == PARTY_SUPPLIER:
            return self.supplier
        if self.party_type == PARTY_FACTORY:
            return self.factory
        if self.party_type == PARTY_WOOL:
            return self.wool_supplier
        if self.party_type == PARTY_EXTERNAL:
            return self.external_vendor
        return None

    @property
    def party_pk(self):
        obj = self.party
        return obj.pk if obj is not None else None

    @property
    def party_display(self):
        obj = self.party
        if obj is not None:
            return obj.name
        return self.party_name or '-'

    @property
    def endorsed_party(self):
        model = {PARTY_SELLER: ProductSellers, PARTY_SUPPLIER: Supplier, PARTY_FACTORY: Factory,
                 PARTY_WOOL: WoolSupplier, PARTY_EXTERNAL: ExternalVendor}.get(self.endorsed_party_type)
        if model is None or not self.endorsed_party_id:
            return None
        return model.all_years.filter(pk=self.endorsed_party_id).first()

    @property
    def endorsed_party_display(self):
        obj = self.endorsed_party
        if obj is None:
            return '-'
        return f"{dict(PARTY_TYPE).get(self.endorsed_party_type, '')}: {obj.name}"

    @property
    def can_endorse(self):
        return (not self.deleted) and self.direction == INCOMING and self.status == PENDING

    @property
    def is_locked(self):
        """Money / accounts already moved - the cheque cannot be edited or deleted."""
        return self.status in (CLEARED, ENDORSED)

    @property
    def status_badge(self):
        return STATUS_BADGE.get(self.status, 'secondary')

    @property
    def is_open(self):
        return self.status in OPEN_STATUSES

    @property
    def days_to_due(self):
        return (self.due_date - date.today()).days

    @property
    def is_overdue(self):
        return self.is_open and self.days_to_due < 0

    @property
    def is_due_soon(self):
        return self.is_open and 0 <= self.days_to_due <= DUE_SOON_DAYS

    @property
    def row_class(self):
        if self.is_overdue:
            return 'table-danger'
        if self.is_due_soon:
            return 'table-warning'
        if self.status == CLEARED:
            return 'table-success'
        return ''


class ChequeLog(models.Model):
    """History of every status change."""
    cheque = models.ForeignKey(Cheque, on_delete=models.CASCADE, related_name='logs')
    from_status = models.IntegerField(choices=STATUS, null=True, blank=True)
    to_status = models.IntegerField(choices=STATUS)
    note = models.CharField(max_length=250, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created', '-id']


def cheque_alerts():
    """Open cheques that are overdue or due within the next week - across ALL years."""
    today = date.today()
    open_qs = Cheque.all_years.filter(deleted=False, status__in=OPEN_STATUSES)
    overdue = open_qs.filter(due_date__lt=today)
    soon = open_qs.filter(due_date__gte=today, due_date__lte=today + timedelta(days=DUE_SOON_DAYS))
    return overdue, soon
