from django import forms
from Wool.models import WoolReturn, Wool
from .models import *
from Core.models import Color


class FactoryForm(forms.ModelForm):
    class Meta:
        model = Factory
        exclude = ['deleted']
        widgets = {
            'name' : forms.TextInput(attrs={'class':'form-control'}),
            'hour_price' : forms.NumberInput(attrs={'class':'form-control', 'min':0}),
            'machine_type' : forms.TextInput(attrs={'class':'form-control'}),
            'machine_count' : forms.NumberInput(attrs={'class':'form-control', 'min':0}),
            'phone' : forms.TextInput(attrs={'class':'form-control'}),
            'start_date' : forms.DateInput(attrs={'class':'form-control', 'type':'date'}),
            'active' : forms.CheckboxInput(attrs={'class':'form-control'}),
            
        }


class FactoryDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = Factory
        widgets = {
            'deleted' : forms.HiddenInput()
        }        
        
        
class FactoryPaymentForm(forms.ModelForm):
    class Meta:
        fields = ['date', 'price', 'treasury', 'recipient']
        model = Payment
        widgets = {
            'date' : forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'تاريخ السحب...', 'id':'date'}),
            'price' : forms.NumberInput(attrs={ 'class':'form-control', 'placeholder':'المبلغ...', 'min': '0.01', 'id':'price'}),
            'treasury' : forms.Select(attrs={'class':'form-control',  'placeholder':'الخزنة...', 'id':'treasury'}),
            'admin' : forms.Select(attrs={'class':'form-control', 'placeholder':'المسئول...', 'id':'admin'}),
            'recipient' : forms.TextInput(attrs={'class':'form-control',  'placeholder':'المستلم...', 'id':'recipient'}),
        }
        

# factory returned form 
class RefundForm(forms.ModelForm):
    class Meta:
        fields = ['date', 'product', 'color', 'item_count', 'item_price', 'total_price', 'returned_details']
        model = FactoryReturned
        widgets = {
            'date' : forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'تاريخ السحب...', 'id':'date'}),
            'item_count' : forms.NumberInput(attrs={ 'class':'form-control', 'placeholder':'عدد القطع...', 'min': '1', 'id':'item_count'}),
            'admin' : forms.Select(attrs={'class':'form-control',  'placeholder':'المسئول...', 'id':'admin'}),
            'returned_details' : forms.TextInput(attrs={'class':'form-control',  'placeholder':'التفاصيل...', 'id':'returned_details'}),
            'product' : forms.Select(attrs={'class':'form-control',  'placeholder':'الموديل...', 'id':'returned_product'}),
            'color' : forms.Select(attrs={'class':'form-control', 'id':'returned_color'}),
            'item_price' : forms.NumberInput(attrs={ 'class':'form-control', 'placeholder':'سعر القطعة...', 'min': '0', 'id':'item_price'}),
            'total_price' : forms.NumberInput(attrs={ 'class':'form-control', 'placeholder':'اجمالي السعر...', 'min': '0', 'id':'total_price', 'readonly':'readonly'}),

        }

    def __init__(self, *args, **kwargs):
        self.factory = kwargs.pop('factory', None)
        super().__init__(*args, **kwargs)
        if self.factory is None and self.instance.pk:
            self.factory = self.instance.factory
        # the stored line, read before the posted values are copied onto the instance
        self.stored = FactoryReturned.all_years.filter(pk=self.instance.pk).first() if self.instance.pk else None

        self.fields['product'].queryset = Product.objects.filter(deleted=False)
        self.fields['total_price'].required = False
        self.fields['color'].required = False
        self.fields['color'].empty_label = 'بدون لون'
        self.fields['color'].queryset = Color.objects.all()

    def clean(self):
        data = super().clean()
        product, color = data.get('product'), data.get('color')
        count, price = data.get('item_count'), data.get('item_price')
        if count is not None and (not count > 0 or count != int(count)):
            self.add_error('item_count', 'عدد القطع لازم يكون رقم صحيح أكبر من صفر')
        elif price is not None and not price >= 0:
            self.add_error('item_price', 'سعر القطعة لا يمكن أن يكون سالبًا')
        elif product and self.factory and count is not None and price is not None:
            data['total_price'] = round(count * price, 2)
            color_id = color.id if color else None
            old = self.stored
            # fixing the price or note of an old line never needs stock
            if old and old.product_id == product.id and old.color_id == color_id and count <= old.item_count:
                return data
            from Products import stock
            from .services import returnable
            in_stock, from_factory = returnable(self.factory, product, color_id, own=old)
            message = None
            if count > from_factory + 1e-6:
                name = 'لون %s' % color.color_name if color else 'بدون لون'
                message = 'المصنع «%s» مورّد من «%s» (%s) %s قطعة فقط لم تُرتجع، والمطلوب %s' % (
                    self.factory.name, product.name, name, stock.fmt(from_factory), stock.fmt(count))
            elif count > in_stock + 1e-6:
                message = stock.shortage_message(product, color, in_stock, count)
            if message:
                if not color:
                    message += ' — اختر اللون'
                self.add_error('item_count', message)
        return data


class FactoryPaymentReportForm(forms.Form):
    from_date = forms.DateField(required=False, widget=forms.DateInput(attrs={
        'type':'date',
        'name':'form_date',
        'id':'from_date',
        'class':'form-control',
        'placeholder':'من ...'}),                       
        label= 'من',
        )
         
    to_date = forms.DateField(required=False, widget=forms.DateInput(attrs={
        'type':'date',
        'name':'to_date',
        'id':'to_date',
        'class':'form-control',
        'placeholder':'الي ...'}),
        label= 'الي',
        )     


class FactoryOutSideForm(forms.ModelForm):
    class Meta:
        # fields = ['date', 'weight', 'color', 'percent_loss', 'weight_after_loss', 'wool_type' ]
        # model = FactoryOutSide
        # widgets = {
        #     'date' : forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'تاريخ الخروج...', 'id':'datee'}),
        #     'weight' : forms.NumberInput(attrs={'class':'form-control', 'min':'1', 'placeholder':'الوزن...', 'id':'weight'}),
        #     'color' : forms.TextInput(attrs={'class':'form-control', 'min':'1', 'placeholder':'اللون...', 'id':'color'}),
        #     'wool_type' : forms.Select(attrs={'class':'form-control',  'placeholder':'نوع الخامة...', 'id':'wool_type'}),
        fields = ['date', 'wool', 'color', 'wool_count_item', 'weight', 'percent_loss', 'weight_after_loss' ]
        model = FactoryOutSide
        widgets = {
            'date' : forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'تاريخ الخروج...', 'id':'datee'}),
            'wool' : forms.Select(attrs={'class':'form-control',  'placeholder':'الخامة...', 'id':'wool'}),
            'wool_count_item' : forms.NumberInput(attrs={'class':'form-control', 'min':'0', 'placeholder':'عددالشكاير...', 'id':'wool_count_item'}),
            'weight' : forms.NumberInput(attrs={'class':'form-control', 'min':'0.001', 'placeholder':'الوزن...', 'id':'weight'}),
            'color' : forms.Select(attrs={'class':'form-control', 'placeholder':'اللون...', 'id':'color'}),
            'percent_loss' : forms.NumberInput(attrs={'class':'form-control', 'min':'0', 'placeholder':'نسبة الهالك...', 'id':'percent_loss'}),
            'weight_after_loss' : forms.NumberInput(attrs={'class':'form-control', 'min':'0.001', 'placeholder':'الوزن بعدالهالك...', 'id':'weight_after_loss', 'readonly':'readonly'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['wool'].queryset = Wool.objects.filter(deleted=False)
        self.fields['color'].queryset = Color.objects.filter(deleted=False)

        
class FactoryInSideForm(forms.ModelForm):
    class Meta:
        fields = ['date', 'weight', 'color', 'wool_type', 'product', 'product_weight',
                  'product_count', 'product_time', 'hour_count', 'hour_price', 'total_account']
        model = FactoryInSide
        widgets = {
            'date' : forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'تاريخ الاستلام...', 'id':'date_inside'}),
            'weight' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'0.001', 'placeholder':'الوزن المستلم...', 'id':'weight_inside'}),
            # 'color' : forms.TextInput(attrs={ 'class':'form-control', 'placeholder':' اللون...', 'id':'color_inside'}),
            'color' : forms.Select(attrs={ 'class':'form-control', 'placeholder':' اللون...', 'id':'color_inside'}),
            'wool_type' : forms.Select(attrs={'class':'form-control',  'placeholder':'نوع الخامة...', 'id':'wool_type_inside'}),
            'product' : forms.Select(attrs={ 'class':'form-control', 'placeholder':' المنتج...', 'id':'product'}),
            'product_weight' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'0', 'placeholder':' وزن القطعة...', 'id':'product_weight'}),
            'product_time' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'0', 'placeholder':' وقت القطعة...', 'id':'product_time'}),
            'product_count' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'1', 'placeholder':'  عدد القطع...', 'id':'product_count'}),
            'hour_count' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'0', 'placeholder':'  عدد الساعات...', 'id':'hour_count'}),
            'hour_price' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'0', 'placeholder':'سعر الساعة...', 'id':'hour_price'}),
            'total_account' : forms.NumberInput(attrs={ 'class':'form-control', 'min':'0', 'placeholder':'اجمالي الحساب...', 'id':'total_account', 'readonly':'readonly'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['color'].queryset = Color.objects.filter(deleted=False)


###########################################################


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        exclude = ['deleted', 'type']
        widgets = {
            'name': forms.TextInput(attrs={'class':'form-control'}),
            'phone': forms.TextInput(attrs={'class':'form-control'}),
            'address': forms.TextInput(attrs={'class':'form-control'}),
        }


class SupplierDeleteForm(forms.ModelForm):
    class Meta:
        fields = ['deleted']
        model = Supplier
        widgets = {
            'deleted' : forms.HiddenInput()
        }


class SupplierQuantityForm(forms.ModelForm):
    """A مورد adds pieces to stock; a مستورد takes them, so he is limited to what is there."""

    class Meta:
        model = SupplierQuantity
        fields = ['date', 'product', 'color', 'product_count', 'product_price', 'total_account']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-control', 'id': 'date', 'type':'date'}),
            'product': forms.Select(attrs={'class': 'form-control', 'id': 'product'}),
            'color': forms.Select(attrs={'class': 'form-control', 'id': 'color'}),
            'product_count': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'id': 'product_count'}),
            'product_price': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': 'any', 'id': 'product_price'}),
            'total_account': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': 'any', 'id': 'total_account', 'readonly': 'readonly'}),
        }

    def __init__(self, *args, **kwargs):
        self.supplier = kwargs.pop('supplier', None)
        super().__init__(*args, **kwargs)
        if self.supplier is None and self.instance.pk:
            self.supplier = self.instance.supplier
        # the stored line, read before the posted values are copied onto the instance
        self.stored = SupplierQuantity.all_years.filter(pk=self.instance.pk).first() if self.instance.pk else None
        self.fields['product'].required = True
        self.fields['product'].queryset = Product.objects.filter(deleted=False).order_by('name')
        self.fields['total_account'].required = False
        self.fields['color'].required = False
        self.fields['color'].empty_label = 'بدون لون'
        self.fields['color'].queryset = Color.objects.all()

    def clean(self):
        data = super().clean()
        product, color = data.get('product'), data.get('color')
        count, price = data.get('product_count'), data.get('product_price')
        if count is not None and not count > 0:
            self.add_error('product_count', 'عدد القطع لازم يكون أكبر من صفر')
        elif price is not None and not price >= 0:
            self.add_error('product_price', 'سعر القطعة لا يمكن أن يكون سالبًا')
        elif product and count is not None and price is not None:
            data['total_account'] = round(count * price, 2)
            if self.supplier and self.supplier.type == 2:
                from Products import stock
                have = stock.available(product, color.id if color else None, own=self.stored)
                if count > have + 1e-6:
                    message = stock.shortage_message(product, color, have, count)
                    if not color:
                        message += ' — اختر اللون'
                    self.add_error('product_count', message)
        return data


class SupplierPaymentForm(forms.ModelForm):
    class Meta:
        model = SupplierPayment
        fields = ['date', 'value', 'treasury', 'reason']
        widgets = {
            'date': forms.DateInput(attrs={'class': 'form-control', 'id': 'date', 'type':'date'}),
            'value': forms.NumberInput(attrs={'class': 'form-control', 'min': '0.01', 'id': 'value'}),
            'treasury': forms.Select(attrs={'class': 'form-control', 'placeholder': 'الخزنة...', 'id': 'treasury'}),
            'reason': forms.TextInput(attrs={'class': 'form-control', 'id': 'reason'}),
        }


class ProductQuantityInsideForm(forms.ModelForm):
    class Meta:
        model = ProductQuantityInside
        fields = ['date', 'factory_item', 'product_count', 'product_color']
        widgets = {
            'date': forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'التاريخ...', 'id':'date'}),
            'factory_item': forms.Select(attrs={'class':'form-control', 'id':'factory_item'}),
            'product_count': forms.NumberInput(attrs={'class':'form-control', 'min': '1', 'id': 'product_count'}),
            'product_color': forms.Select(attrs={'class':'form-control', 'id': 'product_color'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['factory_item'].queryset = Factory.objects.filter(deleted=False)
        self.fields['product_color'].queryset = Color.objects.filter(deleted=False)


class FactoryReturnWool(forms.ModelForm):
    class Meta:
        fields = ['date', 'wool_name', 'wool_retuern_color', 'wool_return_count', 'wool_return_weight']
        model = WoolReturn
        widgets = {
            'date' : forms.TextInput(attrs={'type':'date', 'class':'form-control',  'placeholder':'تاريخ الخروج...', 'id':'wool_date'}),
            # 'wool_name' : forms.TextInput(attrs={'class':'form-control',  'placeholder':'الخامة...', 'id':'wool_name'}),
            'wool_name' : forms.Select(attrs={'class':'form-control',  'placeholder':'الخامة...', 'id':'wool_name'}),
            'wool_retuern_color' : forms.Select(attrs={'class':'form-control',  'placeholder':'اللون...', 'id':'wool_color'}),
            'wool_return_count' : forms.NumberInput(attrs={'class':'form-control', 'min':'0', 'placeholder':'عدد الشكاير...', 'id':'wool_count'}),
            'wool_return_weight' : forms.NumberInput(attrs={'class':'form-control', 'min':'0.001', 'placeholder':'الوزن...', 'id':'wool_weight'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['wool_name'].queryset = Wool.objects.filter(deleted=False)
        self.fields['wool_retuern_color'].queryset = Color.objects.filter(deleted=False)
