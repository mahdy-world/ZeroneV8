"""
Business rules for cheques.

Clearing a cheque (status -> "تم الصرف") moves the money for real:
  * seller / supplier / factory / wool supplier  -> a normal payment is created in that
    party's account (so its balance is updated) and that payment creates the treasury
    operation and updates the treasury balance;
  * any other party -> a plain treasury operation is created.
Moving a cleared cheque to any other status (e.g. returned) reverses all of it.

Endorsing (تظهير) an incoming cheque hands it to another party instead of cashing it:
  * the original party gets a receipt (his balance goes down),
  * the endorsee gets a payment (our debt to him goes down),
  * NO treasury movement - the money never passed through a treasury.
Returning / cancelling an endorsed cheque reverses both entries.
"""
from datetime import datetime, time

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from Factories.models import Factory, Payment, Supplier, SupplierPayment
from Products.models import ProductSellers, SellerPayments
from Treasury.models import TreasuryOperation
from Wool.models import WoolSupplier, WoolSupplierPayment

from ExternalPurchases.models import ExternalPayment, ExternalVendor

from .models import (
    CANCELLED, CLEARED, DEPOSITED, ENDORSED, INCOMING, OUTGOING, PARTY_EXTERNAL, PARTY_FACTORY, PARTY_OTHER,
    PARTY_SELLER, PARTY_SUPPLIER, PARTY_WOOL, PENDING, RETURNED, STATUS, Cheque, ChequeLog,
)

# who a cheque can be endorsed to: they must be able to receive a payment from us
ENDORSE_MODELS = {
    PARTY_SELLER: ProductSellers,
    PARTY_SUPPLIER: Supplier,
    PARTY_FACTORY: Factory,
    PARTY_WOOL: WoolSupplier,
    PARTY_EXTERNAL: ExternalVendor,
}


class ChequeError(Exception):
    """A rule was broken - the message is meant to be shown to the user."""


def status_label(status):
    return dict(STATUS).get(status, '')


def validate_direction_for_party(direction, party_type, supplier=None):
    """Which direction a party can have. Returns an error message or None."""
    if party_type == PARTY_FACTORY and direction == INCOMING:
        return "المصانع لا تصدر شيكات واردة - الشيك مع المصنع يكون صادر فقط"
    if party_type == PARTY_WOOL and direction == INCOMING:
        return "تجار الخامات: الشيك يكون صادر فقط"
    if party_type == PARTY_EXTERNAL and direction == INCOMING:
        return "المورد الخارجي: الشيك يكون صادر فقط"
    if party_type == PARTY_SUPPLIER and supplier is not None:
        # type 2 = importer (money comes from him), type 1 = supplier (we pay him)
        if supplier.type == 2 and direction == OUTGOING:
            return "المستورد: الشيك يكون وارد فقط"
        if supplier.type != 2 and direction == INCOMING:
            return "المورد: الشيك يكون صادر فقط"
    return None


def _as_datetime(day):
    """A date -> aware datetime (for DateTimeField payments)."""
    return timezone.make_aware(datetime.combine(day, time(12, 0)))


def _description(cheque):
    return f"شيك رقم {cheque.cheque_no} - {cheque.bank_name}"


def _build_payment(party_type, party, incoming, amount, reason, user, when, treasury):
    """
    An (unsaved) payment in `party`'s account. incoming=True: the party pays us;
    incoming=False: we pay the party. Returns None for a party with no account.
    """
    if party_type == PARTY_SELLER:
        return SellerPayments(
            seller=party, paid_value=amount, paid_reason=reason,
            paid_type=1 if incoming else 2,
            date=_as_datetime(when), op=True, admin=user, treasury=treasury,
        )
    if party_type == PARTY_SUPPLIER:
        return SupplierPayment(
            supplier=party, value=amount, reason=reason,
            date=when, admin=user, treasury=treasury,
        )
    if party_type == PARTY_FACTORY:
        return Payment(
            factory=party, price=amount, recipient=reason,
            date=when, admin=user, treasury=treasury,
        )
    if party_type == PARTY_WOOL:
        return WoolSupplierPayment(
            supplier=party, value=amount, reason=reason,
            date=when, admin=user, treasury=treasury,
        )
    if party_type == PARTY_EXTERNAL:
        return ExternalPayment(
            vendor=party, value=amount, reason=reason,
            date=when, admin=user, treasury=treasury,
        )
    return None


def _create_party_payment(cheque, treasury, user, when):
    return _build_payment(cheque.party_type, cheque.party, cheque.direction == INCOMING,
                          float(cheque.amount), _description(cheque), user, when, treasury)


def _clear(cheque, treasury, user, when):
    if treasury is None:
        raise ChequeError("اختر الخزنة التي سيتم الصرف منها / إليها")

    err = validate_direction_for_party(cheque.direction, cheque.party_type, cheque.supplier)
    if err:
        raise ChequeError(err)

    payment = _create_party_payment(cheque, treasury, user, when)
    try:
        if payment is not None:
            payment.save()                      # creates the treasury operation as well
            cheque.payment = payment
        else:
            amount = float(cheque.amount)
            if cheque.direction == OUTGOING and treasury.balance < amount:
                raise ValidationError("رصيد الخزنة غير كافي")
            op = TreasuryOperation.objects.create(
                treasury=treasury,
                operation_type=1 if cheque.direction == INCOMING else 2,
                operation_value=amount,
                operation_description=f"{_description(cheque)} - {cheque.party_display}",
                operation_user=user,
                operation_date=_as_datetime(when),
                is_system_generated=True,
                source_content_type=ContentType.objects.get_for_model(cheque),
                source_object_id=cheque.pk,
            )
            treasury.balance += amount if cheque.direction == INCOMING else -amount
            treasury.save(update_fields=['balance'])
            cheque.treasury_op = op
    except ValidationError as e:
        raise ChequeError(" ".join(e.messages))

    cheque.treasury = treasury
    cheque.cleared_date = when


def _reverse(cheque):
    """Undo the money movement of a cleared cheque."""
    try:
        if cheque.payment_content_type_id and cheque.payment_object_id:
            payment = cheque.payment_content_type.model_class()._base_manager.filter(
                pk=cheque.payment_object_id).first()
            if payment is not None:             # (already gone = nothing left to reverse)
                payment.delete()                # reverses balance + deletes treasury operation
        elif cheque.treasury_op_id:
            op = cheque.treasury_op
            treasury = op.treasury
            if op.operation_type == 1:
                if treasury.balance < op.operation_value:
                    raise ValidationError("لا يمكن التراجع لأن رصيد الخزنة لا يكفي")
                treasury.balance -= op.operation_value
            else:
                treasury.balance += op.operation_value
            treasury.save(update_fields=['balance'])
            op.delete()
    except ValidationError as e:
        raise ChequeError(" ".join(e.messages))

    cheque.payment_content_type = None
    cheque.payment_object_id = None
    cheque.treasury_op = None
    cheque.cleared_date = None


# --------------------------------------------------------------- endorsement
def _delete_linked(content_type, object_id):
    """Delete a payment created by the endorsement (ignore it if somebody removed it already)."""
    if not (content_type and object_id):
        return
    obj = content_type.model_class()._base_manager.filter(pk=object_id).first()
    if obj is not None:
        obj.delete()


def _reverse_endorsement(cheque):
    """Undo both account entries of an endorsement (no-op if the cheque was never endorsed)."""
    try:
        _delete_linked(cheque.endorse_in_content_type, cheque.endorse_in_object_id)
        _delete_linked(cheque.endorse_out_content_type, cheque.endorse_out_object_id)
    except ValidationError as e:
        raise ChequeError(" ".join(e.messages))
    cheque.endorse_in_content_type = None
    cheque.endorse_in_object_id = None
    cheque.endorse_out_content_type = None
    cheque.endorse_out_object_id = None
    cheque.endorsed_party_type = None
    cheque.endorsed_party_id = None
    cheque.endorsed_date = None


@transaction.atomic
def endorse_cheque(cheque, party_type, party_id, user, when=None, note=None):
    """Hand an incoming, pending cheque to another party (تظهير)."""
    cheque = Cheque.all_years.select_for_update().get(pk=cheque.pk)
    if cheque.deleted:
        raise ChequeError("الشيك محذوف")
    if cheque.direction != INCOMING:
        raise ChequeError("التظهير للشيكات الواردة فقط")
    if cheque.status != PENDING:
        raise ChequeError("يمكن تظهير الشيك وهو في حالة (معلق) فقط")

    model = ENDORSE_MODELS.get(party_type)
    if model is None:
        raise ChequeError("اختر الجهة التي سيُظهَّر لها الشيك")
    target = model.all_years.filter(pk=party_id, deleted=False).first()
    if target is None:
        raise ChequeError("الجهة المختارة غير موجودة")
    if party_type == cheque.party_type and target.pk == cheque.party_pk:
        raise ChequeError("لا يمكن تظهير الشيك لنفس الجهة التي استلمته منها")
    err = validate_direction_for_party(OUTGOING, party_type, target if party_type == PARTY_SUPPLIER else None)
    if err:
        raise ChequeError("لا يمكن التظهير لهذه الجهة: " + err)

    when = when or timezone.localdate()
    amount = float(cheque.amount)
    base = _description(cheque)

    # 1) receipt from the original party (reduces what he owes us) - no treasury
    receipt = _build_payment(cheque.party_type, cheque.party, True, amount,
                             f"{base} - تظهير إلى {target.name}", user, when, None)
    # 2) payment to the endorsee (reduces what we owe him) - no treasury
    payment = _build_payment(party_type, target, False, amount,
                             f"{base} - تظهير من {cheque.party_display}", user, when, None)
    try:
        if receipt is not None:
            receipt.save()
            cheque.endorse_in_content_type = ContentType.objects.get_for_model(receipt)
            cheque.endorse_in_object_id = receipt.pk
        payment.save()
        cheque.endorse_out_content_type = ContentType.objects.get_for_model(payment)
        cheque.endorse_out_object_id = payment.pk
    except ValidationError as e:
        raise ChequeError(" ".join(e.messages))

    cheque.endorsed_party_type = party_type
    cheque.endorsed_party_id = target.pk
    cheque.endorsed_date = when
    old_status = cheque.status
    cheque.status = ENDORSED
    cheque.save()
    ChequeLog.objects.create(
        cheque=cheque, from_status=old_status, to_status=ENDORSED, user=user,
        note=(f"تظهير إلى {target.name}" + (f" - {note}" if note else "")))
    return cheque


@transaction.atomic
def change_status(cheque, new_status, user, treasury=None, when=None, note=None):
    """Move a cheque to a new status, doing / undoing the money movement as needed."""
    cheque = Cheque.all_years.select_for_update().get(pk=cheque.pk)
    old_status = cheque.status

    if new_status == old_status:
        raise ChequeError("الشيك بالفعل في هذه الحالة")
    if cheque.deleted:
        raise ChequeError("الشيك محذوف")
    if new_status == ENDORSED:
        raise ChequeError("لتظهير الشيك استخدم زر (تظهير الشيك)")
    if old_status == ENDORSED and new_status == DEPOSITED:
        raise ChequeError("الشيك مُظهَّر لجهة أخرى - لا يمكن إيداعه")

    if new_status == CLEARED:
        if old_status == ENDORSED:
            # the accounts were settled at endorsement; the endorsee cashed it - nothing to move
            cheque.cleared_date = when or timezone.localdate()
        else:
            _clear(cheque, treasury or cheque.treasury, user, when or timezone.localdate())
    elif old_status in (CLEARED, ENDORSED):
        if old_status == CLEARED:
            _reverse(cheque)
        _reverse_endorsement(cheque)

    cheque.status = new_status
    cheque.save()
    ChequeLog.objects.create(cheque=cheque, from_status=old_status, to_status=new_status,
                             note=note, user=user)
    return cheque


@transaction.atomic
def delete_cheque(cheque, user):
    cheque = Cheque.all_years.select_for_update().get(pk=cheque.pk)
    if cheque.is_locked:
        raise ChequeError("لا يمكن حذف شيك تم صرفه أو تظهيره - غيّر حالته أولاً (مثلاً: مرتد أو ملغي) ليتم عكس القيود")
    cheque.deleted = True
    cheque.save(update_fields=['deleted'])
