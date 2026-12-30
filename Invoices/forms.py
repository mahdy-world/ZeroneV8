from django import forms
from .models import *
from Core.models import SystemSettings
from Treasury.models import Treasury
from Products import stock


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['date', 'seller']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'seller': forms.Select(attrs={'class': 'form-control', 'id': 'seller_s2', 'style': 'width:100%'}),
        }


class InvoiceForm2(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['date', 'customer']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
        }


class InvoiceSaveForm(forms.ModelForm):
    class Meta:
        model = Invoice
        # fields = ['old_value', 'total', 'discount', 'return_value', 'paid_value', 'overall', 'comment']
        fields = ['old_value', 'total', 'discount', 'paid_value', 'treasury', 'overall', 'comment']
        widgets = {
            'total': forms.NumberInput(attrs={'class': 'form-control', 'id': 'inv_total', 'readonly': 'readonly', 'min':0}),
            'old_value': forms.NumberInput(attrs={'class': 'form-control', 'id': 'inv_old_value', 'readonly': 'readonly'}),
            'overall': forms.HiddenInput(attrs={'class': 'form-control', 'id': 'inv_overall', 'readonly': 'readonly', 'min':0}),
            'treasury': forms.Select(attrs={'class': 'form-control', 'id': 'treasury_s2'}),
        }

    def __init__(self, *args, **kwargs):

        self.user = kwargs.pop('user', None)

        super().__init__(*args, **kwargs)

        old_value = float(self['old_value'].value() or 0)
        total_value = float(self['total'].value() or 0)

        self.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)

        self.fields['discount'].widget.attrs = {
            'class': 'form-control',
            'min': '0',
            'max': total_value,
            'step': '0.01',
            'id': 'inv_discount',
            'data-has-discount': 0,
            'data-auto-discount': 0,
            'data-auto-percentage': 0,
        }

        discount_help_text = ''
        discount_value = 0

        settings = SystemSettings.objects.filter(id=1).first()

        if settings and self.instance and self.instance.seller:

            seller = self.instance.seller

            if seller.settings_discount_percentage:

                allow_discount = False

                if settings.invoice_discount_percentage_user == 'all':
                    allow_discount = True

                elif (
                        settings.invoice_discount_percentage_user == 'super'
                        and self.user
                        and self.user.is_superuser
                ):
                    allow_discount = True

                if allow_discount:

                    percentage = float(
                        settings.invoice_discount_percentage_amount or 0
                    )

                    if percentage > 0:

                        auto_discount = round(
                            (total_value * percentage) / 100,
                            2
                        )

                        self.fields['discount'].widget.attrs['data-has-discount'] = 1
                        self.fields['discount'].widget.attrs['data-auto-discount'] = auto_discount
                        self.fields['discount'].widget.attrs['data-auto-percentage'] = percentage

                        # القيمة الحالية
                        current_discount = float(
                            self.data.get(
                                'discount',
                                self.instance.discount or 0
                            ) or 0
                        )

                        # أول إضافة
                        if (
                                not self.instance.discount_manual
                                and current_discount == 0
                        ):
                            current_discount = auto_discount

                            self.initial['discount'] = auto_discount

                        discount_value = current_discount

                        # هل الخصم تلقائي أم يدوي
                        if round(current_discount, 2) == round(auto_discount, 2):

                            discount_help_text = f'''
                                <span id="discount_help_text" style="color: blue">
                                    تم تطبيق خصم تلقائي بنسبة {percentage}%
                                </span>
                            '''

                        else:

                            manual_percentage = 0

                            if total_value > 0:
                                manual_percentage = round(
                                    (current_discount / total_value) * 100,
                                    2
                                )

                            discount_help_text = f'''
                                <span id="discount_help_text" style="color: red">
                                    تم تطبيق خصم يدوي بنسبة {manual_percentage}%
                                </span>
                            '''

        if not discount_help_text:
            current_discount = float(
                self.data.get(
                    'discount',
                    self.instance.discount or 0
                ) or 0
            )

            discount_value = current_discount

            if current_discount > 0:

                manual_percentage = 0

                if total_value > 0:
                    manual_percentage = round(
                        (current_discount / total_value) * 100,
                        2
                    )

                discount_help_text = f'''
                    <span id="discount_help_text" style="color: red">
                        تم تطبيق خصم يدوي بنسبة {manual_percentage}%
                    </span>
                '''
            else:
                discount_help_text = f'''
                    <span id="discount_help_text" style="color: blue"></span>
                '''

        wanted_value = round(
            old_value + total_value - discount_value,
            2
        )

        paid_help_text = f'''
            <span id="wanted_value_help_text" style="color: green">
                القيمة المطلوبة للدفع {wanted_value}
            </span>
        '''

        self.fields['discount'].help_text = discount_help_text
        self.fields['paid_value'].help_text = paid_help_text


class InvoiceSaveForm2(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['old_value', 'total', 'discount', 'overall', 'comment']
        widgets = {
            'total': forms.NumberInput(attrs={'class': 'form-control', 'id': 'inv_total', 'readonly': 'readonly', 'min':0}),
            'old_value': forms.NumberInput(attrs={'class': 'form-control', 'id': 'inv_old_value', 'readonly': 'readonly'}),
            'overall': forms.HiddenInput(attrs={'class': 'form-control', 'id': 'inv_overall', 'readonly': 'readonly', 'min':0}),
        }

    # def __init__(self, *args, **kwargs):
    #     super().__init__(*args, **kwargs)
    #     self.fields['discount'].widget.attrs = {'min': '0', 'max': self['total'].value(), 'step': '0.01', 'id': 'inv_discount'}
    #     self.fields['comment'].help_text = f'<span style="color: blue; font-size: large">هذه ليست عملية مالية مباشرة، بمعني ان التاجر لن يحصل علي نقدية، لكن ستؤثر فقط في حسابه</span><br><span style="color: green; font-size: large">اذا كان التاجر سيستلم نقدية بالفعل، فيجب عليك بعد حفظ الفاتورة ان تقوم ايضا بعملية تسليم مبلغ الي التاجر من صفحة التاجر</span>'

    def __init__(self, *args, **kwargs):

        self.user = kwargs.pop('user', None)

        super().__init__(*args, **kwargs)

        old_value = float(self['old_value'].value() or 0)
        total_value = float(self['total'].value() or 0)

        self.fields['discount'].widget.attrs = {
            'class': 'form-control',
            'min': '0',
            'max': total_value,
            'step': '0.01',
            'id': 'inv_discount',
            'data-has-discount': 0,
            'data-auto-discount': 0,
            'data-auto-percentage': 0,
        }

        discount_help_text = ''
        discount_value = 0

        settings = SystemSettings.objects.filter(id=1).first()

        if settings and self.instance and self.instance.seller:

            seller = self.instance.seller

            if seller.settings_discount_percentage:

                allow_discount = False

                if settings.invoice_discount_percentage_user == 'all':
                    allow_discount = True

                elif (
                        settings.invoice_discount_percentage_user == 'super'
                        and self.user
                        and self.user.is_superuser
                ):
                    allow_discount = True

                if allow_discount:

                    percentage = float(
                        settings.invoice_discount_percentage_amount or 0
                    )

                    if percentage > 0:

                        auto_discount = round(
                            (total_value * percentage) / 100,
                            2
                        )

                        self.fields['discount'].widget.attrs['data-has-discount'] = 1
                        self.fields['discount'].widget.attrs['data-auto-discount'] = auto_discount
                        self.fields['discount'].widget.attrs['data-auto-percentage'] = percentage

                        # القيمة الحالية
                        current_discount = float(
                            self.data.get(
                                'discount',
                                self.instance.discount or 0
                            ) or 0
                        )

                        # أول إضافة
                        if (
                                not self.instance.discount_manual
                                and current_discount == 0
                        ):
                            current_discount = auto_discount

                            self.initial['discount'] = auto_discount

                        discount_value = current_discount

                        # هل الخصم تلقائي أم يدوي
                        if round(current_discount, 2) == round(auto_discount, 2):

                            discount_help_text = f'''
                                <span id="discount_help_text" style="color: blue">
                                    تم تطبيق خصم تلقائي بنسبة {percentage}%
                                </span>
                            '''

                        else:

                            manual_percentage = 0

                            if total_value > 0:
                                manual_percentage = round(
                                    (current_discount / total_value) * 100,
                                    2
                                )

                            discount_help_text = f'''
                                <span id="discount_help_text" style="color: red">
                                    تم تطبيق خصم يدوي بنسبة {manual_percentage}%
                                </span>
                            '''

        if not discount_help_text:
            current_discount = float(
                self.data.get(
                    'discount',
                    self.instance.discount or 0
                ) or 0
            )

            discount_value = current_discount

            if current_discount > 0:

                manual_percentage = 0

                if total_value > 0:
                    manual_percentage = round(
                        (current_discount / total_value) * 100,
                        2
                    )

                discount_help_text = f'''
                    <span id="discount_help_text" style="color: red">
                        تم تطبيق خصم يدوي بنسبة {manual_percentage}%
                    </span>
                '''
            else:
                discount_help_text = f'''
                    <span id="discount_help_text" style="color: blue"></span>
                '''

        self.fields['discount'].help_text = discount_help_text
        self.fields['comment'].help_text = f'<span style="color: blue; font-size: large">هذه ليست عملية مالية مباشرة، بمعني ان التاجر لن يحصل علي نقدية، لكن ستؤثر فقط في حسابه</span><br><span style="color: green; font-size: large">اذا كان التاجر سيستلم نقدية بالفعل، فيجب عليك بعد حفظ الفاتورة ان تقوم ايضا بعملية تسليم مبلغ الي التاجر من صفحة التاجر</span>'


class InvoiceSaveForm3(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['total', 'discount', 'overall', 'treasury', 'comment']
        widgets = {
            'total': forms.NumberInput(attrs={'class': 'form-control', 'id': 'inv_total', 'readonly': 'readonly', 'min':0}),
            'overall': forms.HiddenInput(attrs={'class': 'form-control', 'id': 'inv_overall', 'readonly': 'readonly', 'min':0}),
            'treasury': forms.Select(attrs={'class': 'form-control', 'id': 'treasury_s2'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['discount'].widget.attrs = {'min': '0', 'max': self['total'].value(), 'step': '0.01', 'id': 'inv_discount'}
        self.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)


class InvoiceBackForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['saved']
        widgets = {
            'saved': forms.HiddenInput(),
        }


class InvoiceDeleteForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['deleted']
        widgets = {
            'deleted': forms.HiddenInput(),
        }


class InvoiceCloseForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['close']
        widgets = {
            'close': forms.HiddenInput(),
        }


class SackCountMixin:
    """Server-side rule for عدد الشكاير: a number, never negative."""
    def clean_sack_count(self):
        value = self.cleaned_data.get('sack_count')
        if value is not None and value < 0:
            raise forms.ValidationError('عدد الشكاير لا يمكن أن يكون سالبًا')
        return value


class StockMixin:
    """One line per product+colour, and no selling more than the stock."""

    def __init__(self, *args, **kwargs):
        self.invoice = kwargs.pop('invoice', None)
        super().__init__(*args, **kwargs)
        self.fields['color'].empty_label = 'بدون لون'

    def clean(self):
        data = super().clean()
        item = data.get('item')
        color = data.get('color')
        quantity = data.get('quantity')
        unit = data.get('unit')
        if not (self.invoice and item and quantity is not None and unit):
            return data
        if quantity <= 0:
            self.add_error('quantity', 'الكمية لازم تكون أكبر من صفر')
            return data

        same = InvoiceItem.all_years.filter(invoice=self.invoice, item=item, color=color)
        if same.exclude(pk=self.instance.pk).exists():
            self.add_error('color', 'الصنف بنفس اللون مضاف بالفعل في الفاتورة، عدّل كميته بدل إضافته مرة أخرى')
        elif self.invoice.invoice_type in stock.SALE_TYPES:
            wanted = quantity * unit
            have = stock.available(item, color.id if color else None, self.invoice, self.instance.pk)
            if wanted > have + 1e-6:
                message = stock.shortage_message(item, color, have, wanted)
                if not color:
                    message += ' — اختر اللون'
                self.add_error('quantity', message)
        return data


class InvoiceProductsForm(StockMixin, SackCountMixin, forms.ModelForm):
    class Meta:
        model = InvoiceItem
        fields = ['item', 'color', 'unit_price', 'quantity', 'sack_count', 'unit', 'total_price']
        widgets = {
            'item': forms.Select(attrs={'class': 'form-control', 'id': 'item'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'quantity'}),
            'sack_count': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': 'any', 'id': 'sack_count'}),
            'color': forms.Select(attrs={'class': 'form-control', 'id': 'color'}),
            'unit': forms.Select(attrs={'class': 'form-control', 'id': 'unit'}),
            'unit_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'unit_price'}),
            'total_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'total_price', 'readonly': 'readonly'}),
        }


# class InvoiceItemProductsForm(forms.ModelForm):
#     class Meta:
#         model = InvoiceItemDetails
#         fields = ['item', 'unit_price', 'quantity', 'unit', 'total_price']
#         widgets = {
#             'item': forms.Select(attrs={'class': 'form-control', 'id': 'item'}),
#             'quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'quantity'}),
#             'unit': forms.Select(attrs={'class': 'form-control', 'id': 'unit'}),
#             'unit_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'unit_price', 'readonly': 'readonly'}),
#             'total_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'total_price', 'readonly': 'readonly'}),
#         }


class InvoiceProductsFormUpdate(StockMixin, SackCountMixin, forms.ModelForm):
    class Meta:
        model = InvoiceItem
        fields = ['item', 'color', 'unit_price', 'quantity', 'sack_count', 'unit', 'total_price']
        widgets = {
            'item': forms.Select(attrs={'class': 'form-control', 'id': 'item', 'readonly': 'readonly'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'quantity'}),
            'sack_count': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': 'any', 'id': 'sack_count'}),
            'color': forms.Select(attrs={'class': 'form-control', 'id': 'color'}),
            'unit': forms.Select(attrs={'class': 'form-control', 'id': 'unit'}),
            'unit_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'unit_price'}),
            'total_price': forms.HiddenInput(attrs={'class': 'form-control', 'min': '1', 'id': 'total_price', 'readonly': 'readonly'}),
        }

    def __init__(self, *args, **kwargs):
        super(InvoiceProductsFormUpdate, self).__init__(*args, **kwargs)
        self.fields['item'].empty_label = None


class InvoiceProductsDeleteForm(forms.ModelForm):
    class Meta:
        model = InvoiceItem
        fields = ['deleted']
        widgets = {
            'deleted': forms.HiddenInput(),
        }