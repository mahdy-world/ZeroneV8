from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from Auth.year import cumulative
import datetime
from django.db.models.aggregates import Sum
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import *
from Core.models import SystemInformation
from .forms import *
from django.contrib import messages
import weasyprint
from django.template.loader import render_to_string
from Invoices.models import *
from Factories.models import *
from django.db.models import F
import base64
import os
from django.conf import settings
from Factories.forms import ProductQuantityInsideForm
from Treasury.models import Treasury
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
# Create your views here.


class ProductList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Product
    paginate_by = 12

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=False).order_by('-id')
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['title'] = 'قائمة '
        context['page'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context
    

class ProductTrachList(LoginRequiredMixin, ListView):
    login_url = '/auth/login'
    model = Product
    paginate_by = 12
    
    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=True).order_by('-id')
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'trach'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class ProductCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductForm
    template_name = 'forms/product_form.html'
    success_url = reverse_lazy('Products:ProductList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة منتج جديد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:ProductCreate')
        return context
    
    def get_success_url(self):
        messages.success(self.request, "تم اضافة منتج جديد بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class ProductUpdate(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductFormUpdate
    template_name = 'forms/product_form.html'
    success_url = reverse_lazy('Products:ProductList')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات المنتج: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Products:ProductUpdate', kwargs={'pk': self.object.id})
        return context
    
    def get_success_url(self):
        messages.success(self.request,  "تم تعديل بيانات المنتج: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url

    def form_valid(self, form):
        form.save()
        change_time = self.request.POST.get('change_time')
        if change_time:
            insides = FactoryInSide.objects.filter(product=self.object)
            if insides.exists():
                for i in insides:
                    new_time = self.object.time
                    i.product_time = new_time
                    hour_count = (new_time * i.product_count) / 60
                    i.hour_count = hour_count
                    i.total_account = hour_count * i.hour_price
                    i.save(update_fields=['product_time', 'hour_count', 'total_account'])
        return redirect(self.get_success_url())


class AddProductQuantity(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductQuantityForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة كمية للمنتج: ' + str(self.object)
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:AddProductQuantity', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Product.objects.get(id=self.kwargs['pk'])
        myform.quantity += int(form.cleaned_data.get("add_quant"))
        myform.save()
        return redirect(self.get_success_url())

    def get_success_url(self):
        messages.success(self.request,  "تم اضافة كمية للمنتج: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class MinusProductQuantity(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductQuantityMinusForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'خصم كمية من المنتج: ' + str(self.object)
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:MinusProductQuantity', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Product.objects.get(id=self.kwargs['pk'])
        if myform.quantity >= int(form.cleaned_data.get("add_quant")):
            myform.quantity -= int(form.cleaned_data.get("add_quant"))
            myform.save()
            messages.success(self.request, "تم خصم كمية من المنتج: " + str(self.object) + " ، بنجاح ",
                             extra_tags="success")
        else:
            messages.error(self.request, "خطأ! لم يتم خصم الكمية من المنتج: " + str(self.object) + " ، تأكد من توفر الكمية ",
                             extra_tags="danger")

        return redirect(self.get_success_url())

    def get_success_url(self):
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class ProductDelete(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductDeleteForm
    template_name = 'forms/product_form.html'
    

    def get_success_url(self):
        return reverse('Products:ProductList')
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للمنتج: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Products:ProductDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Product.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف المنتج: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())                


class ProductRestore(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductDeleteForm
    template_name = 'forms/product_form.html'
    

    def get_success_url(self):
        return reverse('Products:ProductList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع المنتج: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Products:ProductRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Product.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع المنتج: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())
    

class ProductSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductDeleteForm
    template_name = 'forms/product_form.html'

    def get_success_url(self):
        return reverse('Products:ProductTrachList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للمنتج: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Products:ProductSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Product.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, " تم حذف المنتج: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف المنتج: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect(self.get_success_url())


class ProductDetails(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Product
    template_name = 'Products/product_detail.html'

    def get_context_data(self, **kwargs):
        product = Product.objects.get(id=int(self.kwargs['pk']))
        context = super().get_context_data(**kwargs)

        context['action_url'] = reverse_lazy('Factories:ProductQuantityInsideCreate', kwargs={'pk': product.id})
        context['ProductQuantityInsideForm'] = ProductQuantityInsideForm
        context['title'] = 'إنتاج ومبيعات الموديل: ' + str(product.name)
        context['type'] = 'list'

        context['sp_factory_in'] = ProductQuantityInside.objects.filter(product_item=product).order_by('-date', '-id')
        context['sp_factory_in_sum'] = ProductQuantityInside.objects.filter(product_item=product).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
        context['factory_object'] = ProductQuantityInside.objects.filter(product_item=product).values_list('factory_item__name', flat=True).distinct()
        context['color_object'] = ProductQuantityInside.objects.filter(product_item=product, product_color__isnull=False).values_list('product_color__color_name', flat=True).distinct()

        context['factory_in'] = FactoryInSide.objects.filter(product=product).order_by('-date', '-id')
        context['factory_in_sum'] = FactoryInSide.objects.filter(product=product).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')

        context['re_factory_in'] = FactoryReturned.objects.filter(product=product).order_by('-date', '-id')
        context['re_factory_in_sum'] = FactoryReturned.objects.filter(product=product).order_by('-date', '-id').aggregate(sum=Sum('item_count')).get('sum')

        context['invoices'] = InvoiceItem.objects.filter(item=product, invoice__invoice_type__in=[1, 3], invoice__saved=True).order_by('-date', '-id')
        context['invoices_sum'] = InvoiceItem.objects.filter(item=product, invoice__invoice_type__in=[1, 3], invoice__saved=True).order_by('-date', '-id').aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')
        context['r_invoices'] = InvoiceItem.objects.filter(item=product, invoice__invoice_type=2, invoice__saved=True).order_by('-date', '-id')
        context['r_invoices_sum'] = InvoiceItem.objects.filter(item=product, invoice__invoice_type=2, invoice__saved=True).order_by('-date', '-id').aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')

        context['supplier'] = SupplierQuantity.objects.filter(product=product, supplier__type=1).order_by('-date', '-id')
        context['supplier_sum'] = SupplierQuantity.objects.filter(product=product, supplier__type=1).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')
        context['importer'] = SupplierQuantity.objects.filter(product=product, supplier__type=2).order_by('-date', '-id')
        context['importer_sum'] = SupplierQuantity.objects.filter(product=product, supplier__type=2).order_by('-date', '-id').aggregate(sum=Sum('product_count')).get('sum')

        if context['sp_factory_in_sum']:
            context['sp_factory_in_sum'] = context['sp_factory_in_sum']
        else:
            context['sp_factory_in_sum'] = 0

        if context['factory_in_sum']:
            context['factory_in_sum'] = context['factory_in_sum']
        else:
            context['factory_in_sum'] = 0

        if context['re_factory_in_sum']:
            context['re_factory_in_sum'] = context['re_factory_in_sum']
        else:
            context['re_factory_in_sum'] = 0

        if context['invoices_sum']:
            context['invoices_sum'] = context['invoices_sum']
        else:
            context['invoices_sum'] = 0

        if context['r_invoices_sum']:
            context['r_invoices_sum'] = context['r_invoices_sum']
        else:
            context['r_invoices_sum'] = 0

        if context['supplier_sum']:
            context['supplier_sum'] = context['supplier_sum']
        else:
            context['supplier_sum'] = 0

        if context['importer_sum']:
            context['importer_sum'] = context['importer_sum']
        else:
            context['importer_sum'] = 0

        if product.quantity:
            product_quantity = product.quantity
        else:
            product_quantity = 0

        context['product_quantity'] = product_quantity

        context['total'] = context['sp_factory_in_sum'] + (context['factory_in_sum'] - context['re_factory_in_sum']) + product_quantity - (context['invoices_sum'] - context['r_invoices_sum']) - (context['importer_sum'] - context['supplier_sum'])

        system_info = SystemInformation.objects.all()
        if system_info.count() > 0:
            system_info = system_info.last()
            # تحويل الصورة إلى base64
            if system_info.logo:
                logo_path = os.path.join(settings.MEDIA_ROOT, str(system_info.logo))
                try:
                    with open(logo_path, 'rb') as image_file:
                        encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                        system_info.logo_base64 = f"data:image/{logo_path.split('.')[-1]};base64,{encoded_string}"
                except:
                    system_info.logo_base64 = None
            else:
                system_info.logo_base64 = None
        else:
            system_info = None
            
        context['system_info'] = system_info
        context['date'] = datetime.now()
        context['user'] = self.request.user
        context['product'] = product
        return context


###################################################################


class SellerList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = ProductSellers
    paginate_by = 12

    def get_queryset(self):
        qureyset = self.model.objects.filter(deleted=False).order_by('-id')
        return qureyset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['title'] = 'قائمة التجار'
        context['page'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class SellerTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login'
    model = ProductSellers
    paginate_by = 12

    def get_queryset(self):
        queyset = self.model.objects.filter(deleted=True).order_by('-id')
        return queyset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'trach'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class SellerCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = ProductSellers
    form_class = ProductSellerForm
    template_name = 'forms/seller_product_form.html'
    success_url = reverse_lazy('Products:SellerList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة تاجر جديد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:SellerCreate')
        return context

    def get_success_url(self):
        messages.success(self.request, "تم اضافة تاجر جديد بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class SellerUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ProductSellers
    form_class = ProductSellerFormUpdate
    template_name = 'forms/seller_product_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات التاجر: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Products:SellerUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self):
        messages.success(self.request, "تم تعديل بيانات التاجر: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class PaidSellerValue(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = SellerPayments
    form_class = ProductSellerPaymentForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استلام مبلغ من التاجر: ' + str(ProductSellers.objects.get(id=self.kwargs['pk']).name)
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:PaidSellerValue', kwargs={'pk': self.kwargs['pk']})
        return context

    def form_valid(self, form):
        try:
            seller = ProductSellers.objects.get(id=self.kwargs['pk'])
            myform = SellerPayments()
            myform.seller = seller
            myform.paid_value = form.cleaned_data.get("paid_value")
            myform.paid_reason = form.cleaned_data.get("paid_reason")
            myform.date = form.cleaned_data.get("date")
            myform.paid_type = 1
            myform.op = True
            myform.admin = self.request.user
            if form.cleaned_data.get("treasury"):
                myform.treasury = form.cleaned_data.get("treasury")
            myform.save()
            messages.success(self.request, "تم استلام مبلغ من التاجر: " + str(ProductSellers.objects.get(id=self.kwargs['pk']).name) + " ، بنجاح ", extra_tags="success")
        except ValidationError as e:
            messages.error(self.request, " حدث خطأ أثناء العملية، حاول مرة أخري| " + e.message, extra_tags="danger")
        except Exception as e:
            messages.error(self.request, " حدث خطأ أثناء العملية، حاول مرة أخري| " + str(e), extra_tags="danger")

        return redirect(self.get_success_url())

    def get_success_url(self):
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class PaidSellerValue2(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = SellerPayments
    form_class = ProductSellerPaymentForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تسليم مبلغ الي التاجر: ' + str(ProductSellers.objects.get(id=self.kwargs['pk']).name)
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:PaidSellerValue2', kwargs={'pk': self.kwargs['pk']})
        return context

    def form_valid(self, form):
        try:
            seller = ProductSellers.objects.get(id=self.kwargs['pk'])
            myform = SellerPayments()
            myform.seller = seller
            myform.paid_value = form.cleaned_data.get("paid_value")
            myform.paid_reason = form.cleaned_data.get("paid_reason")
            myform.date = form.cleaned_data.get("date")
            myform.paid_type = 2
            myform.op = True
            myform.admin = self.request.user
            if form.cleaned_data.get("treasury"):
                myform.treasury = form.cleaned_data.get("treasury")
            myform.save()
            messages.success(self.request, "تم تسليم مبلغ الي التاجر: " + str(ProductSellers.objects.get(id=self.kwargs['pk']).name) + " ، بنجاح ", extra_tags="success")
        except ValidationError as e:
            messages.error(self.request, " حدث خطأ أثناء العملية، حاول مرة أخري| " + e.message, extra_tags="danger")
        except Exception as e:
            messages.error(self.request, " حدث خطأ أثناء العملية، حاول مرة أخري| " + str(e), extra_tags="danger")

        return redirect(self.get_success_url())

    def get_success_url(self):
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class SellerDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ProductSellers
    form_class = ProductSellerDeleteForm
    template_name = 'forms/seller_product_form.html'

    def get_success_url(self):
        return reverse('Products:SellerList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للتاجر: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Products:SellerDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = ProductSellers.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف التاجر: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class SellerRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ProductSellers
    form_class = ProductSellerDeleteForm
    template_name = 'forms/seller_product_form.html'

    def get_success_url(self):
        return reverse('Products:SellerList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع التاجر: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Products:SellerRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = ProductSellers.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع التاجر: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class SellerSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ProductSellers
    form_class = ProductSellerDeleteForm
    template_name = 'forms/seller_product_form.html'

    def get_success_url(self):
        return reverse('Products:SellerTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للتاجر: ' + str(self.object)
        context['message'] = 'super_delete'
        context['seller_del'] = True
        context['action_url'] = reverse_lazy('Products:SellerSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = ProductSellers.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, " تم حذف التاجر: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف التاجر: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect(self.get_success_url())


class SellerDetails(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = SellerPayments
    template_name = 'Products/productsellers_detail.html'
    # paginate_by = 5

    def get_queryset(self):
        queryset = SellerPayments.objects.filter(seller=self.kwargs['pk'], paid_value__gt=0).order_by('-date', '-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'عمليات استلام/تسليم مبالغ من/الي التاجر: ' + str(ProductSellers.objects.get(id=self.kwargs['pk']).name)
        context['type'] = 'list'
        seller = ProductSellers.objects.get(id=int(self.kwargs['pk']))
        context['seller'] = seller
        context['from'] = SellerPayments.objects.filter(seller=seller, paid_value__gt=0, paid_type=1).aggregate(sum=Sum('paid_value'))
        context['to'] = SellerPayments.objects.filter(seller=seller, paid_value__gt=0, paid_type=2).aggregate(sum=Sum('paid_value'))
        context['count'] = SellerPayments.objects.filter(seller=seller, paid_value__gt=0).order_by('date', 'id').count()

        context['invoices'] = Invoice.objects.filter(seller=seller, invoice_type=1).order_by('-date', '-id')
        context['invoices_pill'] = Invoice.objects.filter(seller=seller, invoice_type=1, close=False).exists()
        context['invoices_sum'] = Invoice.objects.filter(seller=seller, invoice_type=1).order_by('-date', '-id').aggregate(sum=Sum(F('total') - F('discount'))).get('sum')
        # context['invoices_r_sum'] = Invoice.objects.filter(seller=seller, invoice_type=1).order_by('-date', '-id').aggregate(sum=Sum('return_value')).get('sum')
        context['r_invoices'] = Invoice.objects.filter(seller=seller, invoice_type=2).order_by('-date', '-id')
        context['r_invoices_pill'] = Invoice.objects.filter(seller=seller, invoice_type=2, close=False).exists()
        context['r_invoices_sum'] = Invoice.objects.filter(seller=seller, invoice_type=2).order_by('-date', '-id').aggregate(sum=Sum(F('total') - F('discount'))).get('sum')

        if context['invoices_sum']:
            context['invoices_sum'] = context['invoices_sum']
        else:
            context['invoices_sum'] = 0.0

        # if context['invoices_r_sum']:
        #     context['invoices_r_sum'] = context['invoices_r_sum']
        # else:
        #     context['invoices_r_sum'] = 0.0

        if context['r_invoices_sum']:
            context['r_invoices_sum'] = context['r_invoices_sum']
        else:
            context['r_invoices_sum'] = 0.0

        if SellerPayments.objects.filter(seller=seller, paid_value__gt=0):
            context['last_pay_id'] = SellerPayments.objects.filter(seller=seller, paid_value__gt=0).last().id
        else:
            context['last_pay_id'] = None

        return context


class SellerPaymentUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = SellerPayments
    form_class = ProductSellerPaymentForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.paid_type == 1:
            context['title'] = 'تعديل مبلغ مستلم من التاجر: ' + str(self.object.seller)
        else:
            context['title'] = 'تعديل مبلغ تم تسليمه الي التاجر: ' + str(self.object.seller)
        context['action_url'] = reverse_lazy('Products:SellerPaymentUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'SellerPaymentUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.seller.deleted:
            return HttpResponse("""
            <div class="modal-header">
                <h5 class="modal-title text-danger">
                    <i class="bx bx-block"></i>
                    تعديل غير مسموح
                </h5>
                <button type="button" class="close" data-dismiss="modal">
                    <span>&times;</span>
                </button>
            </div>

            <div class="modal-body">
                <div class="alert alert-danger text-center mb-0">
                    <h5>
                        <i class="bx bx-error-circle"></i>
                        لا يمكن تعديل العملية
                    </h5>

                    <hr>

                    <p class="mb-0">
                        التاجر المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
                    </p>
                </div>
            </div>

            <div class="modal-footer">
                <button type="button"
                        class="btn btn-outline-secondary"
                        data-dismiss="modal">
                    إغلاق
                </button>
            </div>
            """)

        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            self.object = form.save(commit=False)
            self.object.admin = self.request.user
            self.object.save()

            if self.object.paid_type == 1:
                messages.success(
                    self.request,
                    "تم تعديل مبلغ مستلم من التاجر: " + str(self.object.seller) + " ، بنجاح",
                    extra_tags="success"
                )
            else:
                messages.success(
                    self.request,
                    "تم تعديل مبلغ تم تسليمه الي التاجر: " + str(self.object.seller) + " ، بنجاح",
                    extra_tags="success"
                )

            return redirect(
                'Products:SellerDetails',
                pk=self.object.seller.id
            )

        except ValidationError as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل المبلغ، حاول مرة أخري | " + e.message,
                extra_tags="danger"
            )

        except Exception as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل المبلغ، حاول مرة أخري | " + str(e),
                extra_tags="danger"
            )

        return redirect(
            'Products:SellerDetails',
            pk=self.object.seller.id
        )

    def form_invalid(self, form):
        messages.error(
            self.request,
            "حدث خطأ أثناء تعديل المبلغ، حاول مرة أخري",
            extra_tags="danger"
        )
        # return super().form_invalid(form)
        return redirect(
            'Products:SellerDetails',
            pk=self.object.seller.id
        )


def SellerPaymentDelete(request, id):
    pay = SellerPayments.objects.get(id=id)
    pk = pay.seller.id
    try:
        if pay.paid_type == 1:
            messages.success(
                request,
                "تم حذف مبلغ مستلم من التاجر: " + str(pay.seller) + " ، بنجاح",
                extra_tags="success"
            )
        else:
            messages.success(
                request,
                "تم حذف مبلغ تم تسليمه الي التاجر: " + str(pay.seller) + " ، بنجاح",
                extra_tags="success"
            )

        pay.delete()
    except ValidationError as e:
        messages.error(request, " حدث خطأ أثناء حذف المبلغ، حاول مرة أخري | " + e.message, extra_tags="danger")
    except Exception as e:
        messages.error(request, " حدث خطأ أثناء حذف المبلغ، حاول مرة أخري | " + str(e), extra_tags="danger")
    return redirect('Products:SellerDetails', pk=pk)


def PrintSellerInvoicesDetails(request, pk):
    # check0 = request.POST.get('check0')
    # check1 = request.POST.get('check1')
    # check2 = request.POST.get('check2')
    # check3 = request.POST.get('check3')
    # check4 = request.POST.get('check4')
    check0 = request.GET.get('check0')
    check1 = request.GET.get('check1')
    check2 = request.GET.get('check2')
    check3 = request.GET.get('check3')
    check4 = request.GET.get('check4')
    seller = ProductSellers.objects.get(id=pk)
    system_info = SystemInformation.objects.all()
    if system_info.count() > 0:
        system_info = system_info.last()
        # تحويل الصورة إلى base64
        if system_info.logo:
            logo_path = os.path.join(settings.MEDIA_ROOT, str(system_info.logo))
            try:
                with open(logo_path, 'rb') as image_file:
                    encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                    system_info.logo_base64 = f"data:image/{logo_path.split('.')[-1]};base64,{encoded_string}"
            except:
                system_info.logo_base64 = None
        else:
            system_info.logo_base64 = None
    else:
        system_info = None

    if seller:
        initial_debit = seller.initial_balance_debit
    else:
        initial_debit = 0

    invoices = Invoice.objects.filter(seller=seller, invoice_type=1).order_by('-date', '-id')
    invoices_sum = invoices.aggregate(sum=Sum(F('total') - F('discount'))).get('sum')
    # invoices_r_sum = invoices.aggregate(sum=Sum('return_value')).get('sum')
    r_invoices = Invoice.objects.filter(seller=seller, invoice_type=2).order_by('-date', '-id')
    r_invoices_sum = r_invoices.aggregate(sum=Sum(F('total') - F('discount'))).get('sum')

    if invoices_sum:
        invoices_sum = invoices_sum
    else:
        invoices_sum = 0

    # if invoices_r_sum:
    #     invoices_r_sum = invoices_r_sum
    # else:
    #     invoices_r_sum = 0

    if r_invoices_sum:
        r_invoices_sum = r_invoices_sum
    else:
        r_invoices_sum = 0

    # invoices_overall = float(invoices_sum) - float(invoices_r_sum) - float(r_invoices_sum)
    invoices_overall = float(invoices_sum) - float(r_invoices_sum)

    seller_payments_from = SellerPayments.objects.filter(seller=seller, paid_type=1, paid_value__gt=0)
    payments_from = seller_payments_from.aggregate(sum=Sum('paid_value')).get('sum')
    seller_payments_to = SellerPayments.objects.filter(seller=seller, paid_type=2, paid_value__gt=0)
    payments_to = seller_payments_to.aggregate(sum=Sum('paid_value')).get('sum')

    if payments_from:
        payments_from = payments_from
    else:
        payments_from = 0

    if payments_to:
        payments_to = payments_to
    else:
        payments_to = 0

    payment_s = float(payments_from) - float(payments_to)

    # if seller.initial_balance_type == 1:
    #     payment_sum = (float(payments_from) - float(payments_to)) + float(initial_debit)
    # else:
    #     payment_sum = (float(payments_from) - float(payments_to)) - float(initial_debit)

    # closing balance = opening balance + everything up to the end of the selected year
    with cumulative():
        c_inv = Invoice.objects.filter(seller=seller, invoice_type=1).aggregate(sum=Sum(F('total') - F('discount'))).get('sum') or 0
        c_rinv = Invoice.objects.filter(seller=seller, invoice_type=2).aggregate(sum=Sum(F('total') - F('discount'))).get('sum') or 0
        c_from = SellerPayments.objects.filter(seller=seller, paid_type=1, paid_value__gt=0).aggregate(sum=Sum('paid_value')).get('sum') or 0
        c_to = SellerPayments.objects.filter(seller=seller, paid_type=2, paid_value__gt=0).aggregate(sum=Sum('paid_value')).get('sum') or 0
    c_overall = float(c_inv) - float(c_rinv)

    if seller.initial_balance_type == 1:
        payment_sum = (c_overall - float(c_from) + float(c_to)) - float(initial_debit)
    else:
        payment_sum = (c_overall - float(c_from) + float(c_to)) + float(initial_debit)

    invoices_items = InvoiceItem.objects.filter(invoice__seller=seller, invoice__invoice_type=1).order_by('-date', '-id')
    invoices_items_sum = invoices_items.aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')
    r_invoices_items = InvoiceItem.objects.filter(invoice__seller=seller, invoice__invoice_type=2).order_by('-date', '-id')
    r_invoices_items_sum = r_invoices_items.aggregate(sum=Sum(F('quantity') * F('unit'))).get('sum')

    if invoices_items_sum:
        invoices_items_sum = int(invoices_items_sum)
    else:
        invoices_items_sum = 0

    if r_invoices_items_sum:
        r_invoices_items_sum = int(r_invoices_items_sum)
    else:
        r_invoices_items_sum = 0

    all_invoices_items = invoices_items_sum - r_invoices_items_sum

    default_icon = None

    default_icon_path = os.path.join(
        settings.BASE_DIR,
        'static',
        'assets',
        'images',
        'new.png'
    )

    try:
        with open(default_icon_path, 'rb') as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            default_icon = f"data:image/png;base64,{encoded_string}"
    except:
        pass

    context = {
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'seller': seller,
        'invoices': invoices,
        'invoices_sum': invoices_sum,
        'r_invoices': r_invoices,
        'r_invoices_sum': r_invoices_sum,
        'payment_sum': payment_sum,
        # 'invoices_r_sum': invoices_r_sum,
        'seller_payments_from': seller_payments_from,
        'seller_payments_to': seller_payments_to,
        'payments_from': payments_from,
        'payments_to': payments_to,
        'payment_s': payment_s,
        'invoices_overall': invoices_overall,
        'initial_debit': initial_debit,
        'invoices_items_sum': invoices_items_sum,
        'r_invoices_items_sum': r_invoices_items_sum,
        'all_invoices_items': all_invoices_items,
        'check0': check0,
        'check1': check1,
        'check2': check2,
        'check3': check3,
        'check4': check4,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Products/print_seller_invoices_details.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="treasury_report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response

# imports used by the colour stock page
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from Core.models import Color
from Products import stock
from Products.models import ProductColorEntry


@login_required(login_url='/auth/login/')
def product_colors(request, pk):
    """Stock of one product per colour, with a stocktake form for admins."""
    product = get_object_or_404(Product, pk=pk)
    total, colors, unassigned = stock.current_levels(product)
    rows = [
        {'color': color, 'quantity': colors.get(color.id, 0), 'value': ''}
        for color in Color.objects.filter(Q(deleted=False) | Q(id__in=colors)).order_by('color_name')
    ]
    error = None

    if request.method == 'POST':
        if not request.user.is_superuser:
            raise PermissionDenied
        changes, after = [], 0
        for row in rows:
            raw = request.POST.get('count_%s' % row['color'].id, '').strip()
            row['value'] = raw
            new = row['quantity']
            if raw:
                try:
                    new = float(raw)
                except ValueError:
                    new = -1
                if not 0 <= new < 1e9:
                    error = 'اكتب كمية صحيحة (صفر أو أكثر) للون %s' % row['color'].color_name
                    break
                if round(new - row['quantity'], 2):
                    changes.append((row['color'], new - row['quantity']))
            after += new
        if not error and changes and round(after - max(total, 0), 2) > 0:
            error = ('مجموع الألوان %s قطعة أكبر من رصيد المنتج %s قطعة. '
                     'سجّل الإنتاج أو عدّل كمية المنتج أولاً.') % (stock.fmt(after), stock.fmt(total))
        if not error:
            with transaction.atomic():
                for color, difference in changes:
                    ProductColorEntry.all_years.create(
                        product=product, color=color, quantity=difference, admin=request.user)
            messages.success(request, 'تم حفظ جرد الألوان للمنتج %s' % product.name, extra_tags='success')
            return redirect('Products:ProductColors', pk=product.pk)

    for row in rows:
        row['shown'] = stock.fmt(row['quantity'])
    return render(request, 'Products/product_colors.html', {
        'product': product,
        'rows': rows,
        'total': stock.fmt(total),
        'unassigned': stock.fmt(unassigned),
        'negative': unassigned < -0.005,
        'error': error,
    })

