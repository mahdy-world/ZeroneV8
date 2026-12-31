from django import forms
from .models import *


class WoolSupplierForm(forms.ModelForm):
    class Meta:
        model = WoolSupplier
        exclude = ['deleted']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
        }
        
        
class WoolForm(forms.ModelForm):
    class Meta:
        model = Wool
        exclude = ['wool_user_created', 'deleted']
        widgets = {
            'wool_date': forms.DateInput(attrs={'class': 'form-control', 'id': 'wool_date', 'type': 'date'}),
            'wool_name': forms.TextInput(attrs={'class': 'form-control', 'id':'wool_name'}),
            'wool_type': forms.Select(attrs={'class': 'form-control', 'id':'wool_type'}),
            'wool_company': forms.TextInput(attrs={'class': 'form-control', 'id':'wool_company'}),
            'wool_number': forms.NumberInput(attrs={'class': 'form-control', 'min':'1', 'id':'wool_number'}),
        }


class WoolSupplierDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = WoolSupplier
        widgets = {
            'deleted': forms.HiddenInput()
        }


class WoolDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = Wool
        widgets = {
            'deleted': forms.HiddenInput()
        }


# form on the supplier details to add new quantity for supplier
class WoolSupplierQuantityForm(forms.ModelForm):
    class Meta:
        model = WoolSupplierQuantity
        fields = ['date', 'wool', 'wool_color', 'wool_item_count','wool_weight', 'wool_price', 'total_account', 'wool_invoice_number']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-control', 'id': 'date', 'type': 'date'}),
            'wool': forms.Select(attrs={'class': 'form-control', 'id': 'wool'}),
            'wool_color': forms.Select(attrs={'class': 'form-control', 'id': 'wool_color'}),
            'wool_item_count': forms.NumberInput(attrs={'class': 'form-control', 'min':'0', 'id': 'wool_item_count'}),
            'wool_weight': forms.NumberInput(attrs={'class': 'form-control', 'min': '0.001', 'id': 'wool_weight'}),
            'wool_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'id': 'wool_price'}),
            'total_account': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'id': 'total_account', 'readonly': 'readonly'}),
            'wool_invoice_number': forms.Select(
                attrs={
                    'class': 'form-control',
                    'id': 'wool_invoice_number',
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['wool'].queryset = Wool.objects.filter(deleted=False)
        self.fields['wool_color'].queryset = Color.objects.filter(deleted=False)
        self.fields['wool_invoice_number'].required = False
        self.fields['wool_invoice_number'].choices = []


# form on the wool details to add new quntity on for wool 
class WoolQuantityForm(forms.ModelForm):
    class Meta:
        model = WoolSupplierQuantity
        fields = ['date', 'supplier', 'wool_color', 'wool_item_count','wool_weight', 'wool_price', 'total_account', 'wool_invoice_number']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-control', 'id': 'date', 'type': 'date'}),
            'supplier': forms.Select(attrs={'class': 'form-control', 'id': 'supplier'}),
            'wool_color': forms.Select(attrs={'class': 'form-control', 'id': 'wool_color'}),
            'wool_item_count': forms.NumberInput(attrs={'class': 'form-control', 'min':'0', 'id': 'wool_item_count'}),
            'wool_weight': forms.NumberInput(attrs={'class': 'form-control', 'min': '0.001', 'id': 'wool_weight'}),
            'wool_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'id': 'wool_price'}),
            'total_account': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'id': 'total_account', 'readonly': 'readonly'}),
            'wool_invoice_number': forms.Select(
                attrs={
                    'class': 'form-control',
                    'id': 'wool_invoice_number',
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['supplier'].queryset = WoolSupplier.objects.filter(deleted=False)
        self.fields['wool_color'].queryset = Color.objects.filter(deleted=False)
        self.fields['wool_invoice_number'].required = False
        self.fields['wool_invoice_number'].choices = []


class WoolSupplierPaymentForm(forms.ModelForm):
    class Meta:
        model = WoolSupplierPayment
        fields = ['date', 'value', 'treasury', 'reason']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-control', 'id': 'date', 'type':'date'}),
            'value': forms.NumberInput(attrs={'class': 'form-control', 'min': '0.01', 'id': 'value'}),
            'treasury': forms.Select(attrs={'class': 'form-control', 'placeholder': 'الخزنة...', 'id': 'treasury'}),
            'reason': forms.TextInput(attrs={'class': 'form-control', 'id': 'reason'}),
        }


class WoolUnitForm(forms.ModelForm):
    class Meta:
        model = WoolUnit
        fields = ['name']
        widgets = {'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'مثال: شوال'})}

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if name == 'بكرة':
            raise forms.ValidationError('البكرة هي أصغر وحدة وموجودة بالفعل.')
        other = WoolUnit.objects.filter(name=name).exclude(pk=self.instance.pk).first()
        if other:
            raise forms.ValidationError('الوحدة دي محذوفة، استرجعها من القائمة.' if other.deleted else 'الوحدة دي موجودة بالفعل.')
        return name


class WoolUnitDeleteForm(forms.ModelForm):
    class Meta:
        model = WoolUnit
        fields = ['deleted']
        widgets = {'deleted': forms.HiddenInput()}
