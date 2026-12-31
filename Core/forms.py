from django import forms
from .models import *


class SystemInfoForm(forms.ModelForm):
    class Meta:
        model = SystemInformation
        fields = '__all__'


class ColorInput(forms.TextInput):
    input_type = 'color'


class ColorForm(forms.ModelForm):
    class Meta:
        model = Color
        exclude = ['deleted']
        widgets = {
            'color_name': forms.TextInput(attrs={'class': 'form-control', 'id': 'color_name'}),
            'color_hex_code': ColorInput(attrs={'class': 'form-control', 'id': 'color_hex_code', 'style': 'height:48px;padding:4px;cursor:pointer'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['color_hex_code'].initial = '#000000'


class ColorDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = Color
        widgets = {
            'deleted': forms.HiddenInput()
        }


class ExpensessTypeForm(forms.ModelForm):
    class Meta:
        model = ExpnsessType
        exclude = ['deleted']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'id': 'name'}),
        }


class ExpensessTypeDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = Color
        widgets = {
            'deleted': forms.HiddenInput()
        }


class ExpensessForm(forms.ModelForm):
    class Meta:
        model = Expnsess
        fields = ['expnsess_date', 'expnsess_type', 'expnsess_amount', 'treasury', 'expnsess_details']
        widgets = {
            'expnsess_date': forms.DateInput(attrs={'class': 'form-control', 'id': 'expnsess_date', 'type': 'date'}),
            'expnsess_type': forms.Select(attrs={'class': 'form-control', 'id':'expnsess_type'}),
            'expnsess_amount': forms.NumberInput(attrs={'class': 'form-control', 'min':'0.01', 'id':'expnsess_amount'}),
            'expnsess_details': forms.TextInput(attrs={'class': 'form-control', 'id':'expnsess_details'}),
            # 'expnsess_notes': forms.TextInput(attrs={'class': 'form-control', 'id':'expnsess_notes'}),
            'admin': forms.Select(attrs={'class':'form-control',  'placeholder':'المسؤول...', 'id':'admin'}),
            'treasury': forms.Select(attrs={'class': 'form-control', 'id': 'treasury'}),
        }


class SystemSettingsForm(forms.ModelForm):
    class Meta:
        model = SystemSettings
        fields = '__all__'

        widgets = {
            'invoice_discount_percentage_amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
                'max': 100,
                'step': '0.01',
            }),
            'invoice_discount_percentage_user': forms.Select(attrs={'class': 'form-control', 'id': 'invoice_discount_percentage_user'}),

            'invoice_max_days_bool': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'invoice_max_days': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
                'max': 30,
            }),

            'seller_invoice_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'product_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'wool_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'supplier_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'treasury_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'pay_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
            'backup_user': forms.CheckboxInput(attrs={'style': 'transform: scale(1.2)'}),
        }
