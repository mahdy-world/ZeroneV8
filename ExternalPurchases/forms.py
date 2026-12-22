from django import forms
from django.forms import inlineformset_factory

from Treasury.models import Treasury

from .models import (
    ExternalItem, ExternalPayment, ExternalPurchase, ExternalPurchaseItem, ExternalVendor,
)

DATE = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = 'form-control-file' if isinstance(field.widget, forms.ClearableFileInput) else 'form-control'
            field.widget.attrs.setdefault('class', css)


class VendorForm(StyledModelForm):
    class Meta:
        model = ExternalVendor
        fields = ['name', 'phone', 'address', 'start_date', 'initial_balance', 'initial_balance_type', 'notes']
        widgets = {'start_date': DATE, 'notes': forms.Textarea(attrs={'rows': 3}),
                   'initial_balance': forms.NumberInput(attrs={'step': '0.01', 'min': '0'})}

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        dup = ExternalVendor.all_years.filter(name__iexact=name, deleted=False)
        if self.instance.pk:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise forms.ValidationError("يوجد مورد بنفس الاسم")
        return name


class ItemForm(StyledModelForm):
    class Meta:
        model = ExternalItem
        fields = ['name', 'category', 'unit', 'reference_price', 'notes']
        widgets = {'reference_price': forms.NumberInput(attrs={'step': '0.01', 'min': '0'})}

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        dup = ExternalItem.objects.filter(name__iexact=name, deleted=False)
        if self.instance.pk:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise forms.ValidationError("يوجد صنف بنفس الاسم")
        return name


class PurchaseForm(StyledModelForm):
    class Meta:
        model = ExternalPurchase
        fields = ['vendor', 'date', 'invoice_no', 'discount', 'notes', 'image']
        widgets = {'date': DATE, 'notes': forms.Textarea(attrs={'rows': 2}),
                   'discount': forms.NumberInput(attrs={'step': '0.01', 'min': '0'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['vendor'].queryset = ExternalVendor.objects.filter(deleted=False)


class PurchaseItemForm(forms.ModelForm):
    class Meta:
        model = ExternalPurchaseItem
        fields = ['item', 'quantity', 'unit_price']
        widgets = {'quantity': forms.NumberInput(attrs={'step': '0.001', 'min': '0'}),
                   'unit_price': forms.NumberInput(attrs={'step': '0.01', 'min': '0'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['item'].queryset = ExternalItem.objects.filter(deleted=False)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


class BaseItemFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        live = [f for f in self.forms
                if f.cleaned_data and not f.cleaned_data.get('DELETE') and f.cleaned_data.get('item')]
        if not live:
            raise forms.ValidationError("أضف بندًا واحدًا على الأقل في الفاتورة")


ItemFormSet = inlineformset_factory(
    ExternalPurchase, ExternalPurchaseItem, form=PurchaseItemForm, formset=BaseItemFormSet,
    extra=4, can_delete=True,
)


class PaymentForm(StyledModelForm):
    class Meta:
        model = ExternalPayment
        fields = ['vendor', 'date', 'value', 'treasury', 'reason']
        widgets = {'date': DATE, 'value': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['vendor'].queryset = ExternalVendor.objects.filter(deleted=False)
        self.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
        self.fields['treasury'].help_text = "الخزنة التي سيُدفع منها (اختياري - لو فاضية لا تُسجَّل حركة خزنة)"
