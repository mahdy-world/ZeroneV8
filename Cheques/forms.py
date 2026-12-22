from django import forms

from ExternalPurchases.models import ExternalVendor
from Factories.models import Factory, Supplier
from Products.models import ProductSellers
from Treasury.models import Treasury
from Wool.models import WoolSupplier

from .models import (
    CLEARED, ENDORSED, PARTY_EXTERNAL, PARTY_FACTORY, PARTY_OTHER, PARTY_SELLER, PARTY_SUPPLIER, PARTY_WOOL, STATUS, Cheque,
)
from .services import validate_direction_for_party


class ChequeForm(forms.ModelForm):
    class Meta:
        model = Cheque
        fields = [
            'direction', 'party_type', 'seller', 'supplier', 'factory', 'wool_supplier', 'external_vendor', 'party_name',
            'cheque_no', 'bank_name', 'amount', 'issue_date', 'due_date',
            'invoice', 'treasury', 'image', 'notes',
        ]
        widgets = {
            'issue_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'due_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'amount': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = 'form-control-file' if name == 'image' else 'form-control'
            field.widget.attrs.setdefault('class', css)
        # only live records can be picked
        self.fields['seller'].queryset = self.fields['seller'].queryset.filter(deleted=False)
        self.fields['supplier'].queryset = self.fields['supplier'].queryset.filter(deleted=False)
        self.fields['factory'].queryset = self.fields['factory'].queryset.filter(deleted=False)
        self.fields['wool_supplier'].queryset = self.fields['wool_supplier'].queryset.filter(deleted=False)
        self.fields['external_vendor'].queryset = ExternalVendor.objects.filter(deleted=False)
        self.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
        self.fields['treasury'].help_text = "اختياري الآن - تختارها وقت الصرف"
        # a cleared cheque is locked: money already moved
        if self.instance.pk and self.instance.is_locked:
            for field in self.fields.values():
                field.disabled = True

    def clean(self):
        data = super().clean()
        party = data.get('party_type')
        direction = data.get('direction')

        needed = {
            PARTY_SELLER: 'seller', PARTY_SUPPLIER: 'supplier',
            PARTY_FACTORY: 'factory', PARTY_WOOL: 'wool_supplier', PARTY_EXTERNAL: 'external_vendor',
        }
        if party in needed:
            if not data.get(needed[party]):
                self.add_error(needed[party], "اختر الطرف")
            # keep only the selected party, clear the others
            for key in needed.values():
                if key != needed.get(party):
                    data[key] = None
            data['party_name'] = None
        elif party == PARTY_OTHER:
            for key in needed.values():
                data[key] = None
            if not (data.get('party_name') or '').strip():
                self.add_error('party_name', "اكتب اسم الجهة")

        msg = validate_direction_for_party(direction, party, data.get('supplier'))
        if msg:
            self.add_error('direction', msg)

        issue, due = data.get('issue_date'), data.get('due_date')
        if issue and due and due < issue:
            self.add_error('due_date', "تاريخ الاستحقاق لا يمكن أن يسبق تاريخ الإصدار")
        return data


class ChequeStatusForm(forms.Form):
    status = forms.ChoiceField(choices=[c for c in STATUS if c[0] != ENDORSED], label="الحالة الجديدة")
    treasury = forms.ModelChoiceField(queryset=Treasury.objects.none(), required=False, label="الخزنة")
    date = forms.DateField(required=False, label="تاريخ الصرف",
                           widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    note = forms.CharField(required=False, max_length=250, label="ملاحظة")

    def __init__(self, *args, **kwargs):
        self.cheque = kwargs.pop('cheque', None)
        super().__init__(*args, **kwargs)
        self.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean(self):
        data = super().clean()
        # an endorsed cheque that is cashed by the endorsee needs no treasury
        needs_treasury = not (self.cheque is not None and self.cheque.status == ENDORSED)
        if str(data.get('status')) == str(CLEARED) and needs_treasury and not data.get('treasury'):
            self.add_error('treasury', "اختر الخزنة عند الصرف")
        return data


ENDORSE_PARTY_TYPES = [
    (PARTY_SELLER, "تاجر"), (PARTY_SUPPLIER, "مورد"), (PARTY_FACTORY, "مصنع"), (PARTY_WOOL, "تاجر خامات"),
    (PARTY_EXTERNAL, "مورد خارجي"),
]


class ChequeEndorseForm(forms.Form):
    party_type = forms.ChoiceField(choices=ENDORSE_PARTY_TYPES, label="تظهير الشيك إلى")
    seller = forms.ModelChoiceField(queryset=ProductSellers.objects.none(), required=False, label="التاجر")
    supplier = forms.ModelChoiceField(queryset=Supplier.objects.none(), required=False, label="المورد")
    factory = forms.ModelChoiceField(queryset=Factory.objects.none(), required=False, label="المصنع")
    wool_supplier = forms.ModelChoiceField(queryset=WoolSupplier.objects.none(), required=False, label="تاجر الخامات")
    external_vendor = forms.ModelChoiceField(queryset=ExternalVendor.objects.none(), required=False, label="المورد الخارجي")
    date = forms.DateField(required=False, label="تاريخ التظهير",
                           widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    note = forms.CharField(required=False, max_length=200, label="ملاحظة")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['seller'].queryset = ProductSellers.objects.filter(deleted=False)
        # importers pay us - only real suppliers can be paid with a cheque
        self.fields['supplier'].queryset = Supplier.objects.filter(deleted=False).exclude(type=2)
        self.fields['factory'].queryset = Factory.objects.filter(deleted=False)
        self.fields['wool_supplier'].queryset = WoolSupplier.objects.filter(deleted=False)
        self.fields['external_vendor'].queryset = ExternalVendor.objects.filter(deleted=False)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean(self):
        data = super().clean()
        party_type = data.get('party_type')
        target = data.get(party_type) if party_type else None
        if party_type and target is None:
            self.add_error(party_type, "اختر الجهة")
        data['party_id'] = target.pk if target is not None else None
        return data
