from django import forms
from .models import *


class TreasuryForm(forms.ModelForm):
    class Meta:
        model = Treasury
        exclude = ['deleted']
        widgets = {
            'name' : forms.TextInput(attrs={'class':'form-control'}),
            'balance' : forms.NumberInput(attrs={'class':'form-control', 'min':0}),
        }


class TreasuryFormUpdate(forms.ModelForm):
    class Meta:
        model = Treasury
        fields = ['name']
        widgets = {
            'name' : forms.TextInput(attrs={'class':'form-control'}),
        }


class TreasuryDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = Treasury
        widgets = {
            'deleted' : forms.HiddenInput()
        }        


class TreasuryOperationForm(forms.ModelForm):
    class Meta:
        fields = ['operation_type', 'operation_date', 'operation_value', 'operation_description']
        model = TreasuryOperation
        widgets = {
            'operation_type': forms.Select(attrs={'class': 'form-control', 'id': 'operation_type'}),
            'operation_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control', 'placeholder': 'تاريخ العملية...'}),
            'operation_value' : forms.NumberInput(attrs={'class':'form-control', 'min':'0.01'}),
            'operation_description' : forms.TextInput(attrs={'class':'form-control', 'placeholder':'تفاصيل العملية......'}),
        }

    def __init__(self, *args, **kwargs):
        treasury_id = kwargs.pop('treasury_id', None)
        show_operation_type = kwargs.pop('show_operation_type', False)
        super(TreasuryOperationForm, self).__init__(*args, **kwargs)
        self.fields['operation_date'].widget.attrs['min'] = Treasury.objects.get(id=treasury_id).date.date()
        if not self.instance.pk:
            self.fields['operation_date'].initial = date.today()
        if not show_operation_type:
            self.fields.pop('operation_type')


class TreasuryOperationDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted_operation']
        model = TreasuryOperation
        widgets = {
            'deleted_operation' : forms.HiddenInput()
        }        

