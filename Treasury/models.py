from Auth.year import YearManager, UpToYearManager
from django.db.models.signals import post_save
from django.db import models, transaction
from django.core.exceptions import ValidationError
from django.dispatch import receiver
from Auth.models import User
from datetime import date
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse


class Treasury(models.Model):
    objects = UpToYearManager('date')
    all_years = models.Manager()

    name = models.CharField(max_length=100, verbose_name="اسم الخزنة")
    date = models.DateTimeField(auto_now_add=True, verbose_name="تاريخ الاضافة")
    balance = models.FloatField(default=0.00, verbose_name="رصيد الخزنة")
    deleted = models.BooleanField(default=False)

    def __str__(self):
        return self.name
    

OPERATION_TYPE = (
    (1, "إيداع رصيد"),
    (2, "سحب رصيد")
)

class TreasuryOperation(models.Model):
    objects = YearManager('operation_date')
    all_years = models.Manager()

    treasury = models.ForeignKey(Treasury, on_delete=models.PROTECT, null=True, blank=True, verbose_name="الخزنة")
    operation_type = models.IntegerField(choices=OPERATION_TYPE, default=0, verbose_name="نوع العملية")
    operation_value = models.FloatField(default=0.0, verbose_name="قيمة العملية")
    operation_description = models.TextField(max_length=200, null=True, blank=True, verbose_name="وصف العملية")
    operation_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="انشاء بواسطة")
    operation_date = models.DateTimeField(default=date.today, verbose_name="تاريخ العملية")
    deleted_operation = models.BooleanField(default=False)
    is_system_generated = models.BooleanField(default=False)

    # =========================
    # ربط العملية بالمصدر الأصلي
    # =========================

    source_content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    source_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    source_object = GenericForeignKey('source_content_type', 'source_object_id')

    def get_source_list_url(self):

        if not self.source_object:
            return None

        model_name = self.source_content_type.model

        # المصروفات
        if model_name == 'expnsess':
            return (
                    reverse('Core:ExpensessDetail')
                    + f'#row-{self.source_object.id}'
            )

        # الموردين / المستوردين
        if model_name == 'supplierpayment':

            supplier_id = getattr(self.source_object.supplier, 'id', None)

            if not supplier_id:
                return None

            return (
                    reverse(
                        'Factories:SupplierPayment',
                        kwargs={'pk': supplier_id}
                    )
                    + f'#row-{self.source_object.id}'
            )

        # تجار الخامات
        if model_name == 'woolsupplierpayment':

            supplier_id = getattr(self.source_object.supplier, 'id', None)

            if not supplier_id:
                return None

            return (
                    reverse(
                        'Wool:WoolSupplierPayment',
                        kwargs={'pk': supplier_id}
                    )
                    + f'#row-{self.source_object.id}'
            )

        # المصانع
        if model_name == 'payment':

            factory_id = getattr(self.source_object.factory, 'id', None)

            if not factory_id:
                return None

            return (
                    reverse(
                        'Factories:FactoryDetails',
                        kwargs={'pk': factory_id}
                    )
                    + f'#row-{self.source_object.id}'
            )

        # العمال
        if model_name == 'workerpayment':

            worker_id = getattr(self.source_object.worker, 'id', None)

            if not worker_id:
                return None

            return (
                    reverse(
                        'Workers:WorkerDetails',
                        kwargs={'pk': worker_id}
                    )
                    + f'#row-{self.source_object.id}'
            )

        # التجار
        if model_name == 'sellerpayments':

            seller_id = getattr(self.source_object.seller, 'id', None)

            if not seller_id:
                return None

            return (
                    reverse(
                        'Products:SellerDetails',
                        kwargs={'pk': seller_id}
                    )
                    + f'#row-{self.source_object.id}'
            )

        # الفواتير
        if model_name == 'invoice':

            invoice_id = getattr(self.source_object, 'id', None)

            if not invoice_id:
                return None

            return (
                    reverse(
                        'Invoices:InvoiceDetail',
                        kwargs={'pk': invoice_id}
                    )
                    + f'#row-{self.source_object.id}'
            )

        return None

    def __str__(self):
        return self.treasury.name
    

# signals function to create operation when user created new treasury 
@receiver(post_save, sender=Treasury)
def create_treasury_operatoin(sender, instance, created, **kwargs):
    if created:
        import inspect
        for frame_record in inspect.stack():
            if frame_record[3] == 'get_response':
                request = frame_record[0].f_locals['request']
                break
        else:
            request = None

        if instance.balance > 0:
            TreasuryOperation.objects.create(
                treasury=instance,
                operation_type=1,
                operation_value=instance.balance,
                operation_description="قيمة افتتاحية",
                operation_user=request.user
                )



############################################################


class TreasuryTransactionMixin(models.Model):

    treasury = models.ForeignKey(
        Treasury,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name='الخزنة'
    )

    treasury_op = models.ForeignKey(
        TreasuryOperation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    class Meta:
        abstract = True

    # =========================
    # يجب تخصيصهم في كل موديل
    # =========================

    def is_deposit(self):
        return False

    def get_amount(self):
        raise NotImplementedError

    def get_operation_type(self):
        raise NotImplementedError

    def get_operation_description(self):
        raise NotImplementedError

    def get_operation_user(self):
        raise NotImplementedError

    # =========================

    def clean_treasury_balance(self):

        if not self.treasury:
            return

        amount = self.get_amount()

        # تعديل
        if self.pk:

            old = self.__class__._base_manager.get(pk=self.pk)

            old_amount = old.get_amount()

            # نفس الخزنة
            if old.treasury == self.treasury:

                diff = amount - old_amount

                if not self.is_deposit():
                    if diff > 0 and self.treasury.balance < diff:
                        raise ValidationError(
                            "رصيد الخزنة غير كافي"
                        )

            else:

                if not self.is_deposit():
                    if self.treasury.balance < amount:
                        raise ValidationError(
                            "رصيد الخزنة غير كافي"
                        )
                else:
                    balance_after_reverse = (old.treasury.balance - old.get_amount())
                    if balance_after_reverse < 0:
                        raise ValidationError(
                            "التعديل سيؤدي إلى رصيد بالسالب في الخزنة القديمة"
                        )

        # انشاء
        else:

            if not self.is_deposit():
                if self.treasury.balance < amount:
                    raise ValidationError(
                        "رصيد الخزنة غير كافي"
                    )

    @transaction.atomic
    def treasury_save(self):

        self.clean_treasury_balance()

        is_new = not self.pk

        old = None

        if not is_new:
            old = self.__class__._base_manager.get(pk=self.pk)

        super().save()

        amount = self.get_amount()

        # =========================
        # إنشاء
        # =========================

        if is_new:

            if self.treasury:

                tr_op = TreasuryOperation.objects.create(
                    treasury=self.treasury,
                    operation_type=self.get_operation_type(),
                    operation_value=amount,
                    operation_description=self.get_operation_description(),
                    operation_user=self.get_operation_user(),
                    is_system_generated=True,
                    source_content_type=ContentType.objects.get_for_model(self),
                    source_object_id=self.pk
                )

                if self.is_deposit():
                    self.treasury.balance += amount
                else:
                    self.treasury.balance -= amount

                self.treasury.save(update_fields=['balance'])

                self.treasury_op = tr_op

                super().save(update_fields=['treasury_op'])

        # =========================
        # تعديل
        # =========================

        else:

            old_treasury = old.treasury
            new_treasury = self.treasury

            old_amount = old.get_amount()

            # نفس الخزنة
            if old_treasury == new_treasury and new_treasury:

                diff = amount - old_amount

                if diff != 0:

                    if self.is_deposit():
                        new_treasury.balance += diff
                    else:
                        new_treasury.balance -= diff

                    new_treasury.save(update_fields=['balance'])

                    if self.treasury_op:
                        self.treasury_op.operation_value = amount
                        self.treasury_op.operation_description = (
                            self.get_operation_description()
                        )
                        self.treasury_op.save()

            # خزنة مختلفة
            else:

                if old_treasury:
                    if old.is_deposit():
                        old_treasury.balance -= old_amount
                    else:
                        old_treasury.balance += old_amount

                    old_treasury.save(update_fields=['balance'])

                if old.treasury_op:
                    old.treasury_op.delete()

                if new_treasury:

                    tr_op = TreasuryOperation.objects.create(
                        treasury=new_treasury,
                        operation_type=self.get_operation_type(),
                        operation_value=amount,
                        operation_description=self.get_operation_description(),
                        operation_user=self.get_operation_user(),
                        is_system_generated=True,
                        source_content_type=ContentType.objects.get_for_model(self),
                        source_object_id=self.pk
                    )

                    if self.is_deposit():
                        new_treasury.balance += amount
                    else:
                        new_treasury.balance -= amount

                    new_treasury.save(update_fields=['balance'])

                    self.treasury_op = tr_op

                    super().save(update_fields=['treasury_op'])

    @transaction.atomic
    def treasury_delete(self):

        if self.treasury:
            amount = self.get_amount()

            if self.is_deposit():
                if self.treasury.balance < amount:
                    raise ValidationError(
                        "لا يمكن حذف العملية لأن الخزنة لم تعد تحتوي علي القيمة"
                    )
                self.treasury.balance -= self.get_amount()
            else:
                self.treasury.balance += self.get_amount()

            self.treasury.save(update_fields=['balance'])

        if self.treasury_op:
            self.treasury_op.delete()

        super().delete()