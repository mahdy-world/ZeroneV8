import json
from django.db.models import Sum, Case, When, F, Value, FloatField, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse, reverse_lazy
from django.views.generic import *
import weasyprint
from .forms import *
from Products import stock
from django.contrib import messages
from datetime import datetime
from django.template.loader import render_to_string
from django.http import HttpResponse, JsonResponse
from Core.models import *
from Products.templatetags.products_tags import sellers_debit as SellerDebit
import os
import base64
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db.models.deletion import ProtectedError
# Create your views here.


class InvoiceList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Invoice
    paginate_by = 12

    # def get_queryset(self):
    #     queryset = self.model.objects.filter(deleted=False, invoice_type=int(self.kwargs['type'])).order_by('-id')
    #     return queryset

    def get_queryset(self):
        queryset = self.model.objects.filter(
            deleted=False,
            invoice_type=int(self.kwargs['type'])
        ).annotate(
            total_pieces=Sum(
                Case(
                    When(
                        invoiceitem__unit=1,
                        then=F('invoiceitem__quantity')
                    ),
                    When(
                        invoiceitem__unit=12,
                        then=F('invoiceitem__quantity') * Value(12)
                    ),
                    default=Value(0),
                    output_field=FloatField()
                )
            )
        ).order_by('-id')

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['type'] = self.kwargs['type']
        context['count'] = self.model.objects.filter(deleted=False, invoice_type=int(self.kwargs['type'])).count()
        shop_setting = SystemInformation.objects.all()
        if shop_setting.count() > 0:
            shop_setting = shop_setting.last()
        else:
            shop_setting = None
        context['shop_setting'] = shop_setting
        return context


class InvoiceTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Invoice
    paginate_by = 12

    # def get_queryset(self):
    #     queryset = self.model.objects.filter(deleted=True, invoice_type=int(self.kwargs['type'])).order_by('-id')
    #     return queryset

    def get_queryset(self):
        queryset = self.model.objects.filter(
            deleted=True,
            invoice_type=int(self.kwargs['type'])
        ).annotate(
            total_pieces=Sum(
                Case(
                    When(
                        invoiceitem__unit=1,
                        then=F('invoiceitem__quantity')
                    ),
                    When(
                        invoiceitem__unit=12,
                        then=F('invoiceitem__quantity') * Value(12)
                    ),
                    default=Value(0),
                    output_field=FloatField()
                )
            )
        ).order_by('-id')

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'trash'
        context['type'] = self.kwargs['type']
        context['count'] = self.model.objects.filter(deleted=True, invoice_type=int(self.kwargs['type'])).count()
        shop_setting = SystemInformation.objects.all()
        if shop_setting.count() > 0:
            shop_setting = shop_setting.last()
        else:
            shop_setting = None
        context['shop_setting'] = shop_setting
        return context


class InvoiceCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = Invoice
    # form_class = InvoiceForm
    def get_form_class(self, **kwargs):
        if int(self.kwargs['type']) == 1 or int(self.kwargs['type']) == 2:
            form_class_name = InvoiceForm
        else:
            form_class_name = InvoiceForm2
        return form_class_name
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if int(self.kwargs['type']) == 1:
            context['title'] = 'فاتورة مبيعات'
        elif int(self.kwargs['type']) == 2:
            context['title'] = 'فاتورة مرتجع مبيعات'
        else:
            context['title'] = 'فاتورة قطاعي'
        context['message'] = 'create'
        context['action_url'] = reverse_lazy('Invoices:InvoiceCreate', kwargs={'type': self.kwargs['type']})
        return context

    def get_form(self, form_class=None):
        form = super().get_form(form_class=self.form_class)
        if int(self.kwargs['type']) == 1 or int(self.kwargs['type']) == 2:
            form.fields['seller'].queryset = ProductSellers.objects.filter(deleted=False)
        return form

    def form_valid(self, form):
        obj = form.save(commit=False)
        obj.creator = self.request.user
        obj.invoice_type = int(self.kwargs['type'])
        obj.save()
        return redirect('Invoices:InvoiceDetail', pk=obj.id)

    def get_success_url(self, **kwargs):
        if self.object.invoice_type == 1:
            messages.success(self.request, "تم اضافة فاتورة مبيعات للتاجر: " + str(self.object.seller) + " ، بنجاح", extra_tags="success")
        elif self.object.invoice_type == 2:
            messages.success(self.request, "تم اضافة فاتورة مرتجع مبيعات للتاجر: " + str(self.object.seller) + " ، بنجاح", extra_tags="success")
        else:
            messages.success(self.request, "تم اضافة فاتورة قطاعي للعميل: " + str(self.object.customer) + " ، بنجاح", extra_tags="success")
        return reverse('Invoices:InvoiceDetail', kwargs={'pk': self.object.id})


class InvoiceUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    # form_class = InvoiceForm
    def get_form_class(self, **kwargs):
        if int(self.object.invoice_type) == 1 or int(self.object.invoice_type) == 2:
            form_class_name = InvoiceForm
        else:
            form_class_name = InvoiceForm2
        return form_class_name
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if int(self.object.invoice_type) == 1:
            context['title'] = 'تعديل فاتورة مبيعات رقم: ' + str(self.object) + ' ، تابعة للتاجر: ' + str(self.object.seller)
        elif int(self.object.invoice_type) == 2:
            context['title'] = 'تعديل فاتورة مرتجع مبيعات رقم: ' + str(self.object) + ' ، تابعة للتاجر: ' + str(self.object.seller)
        else:
            context['title'] = 'تعديل فاتورة قطاعي رقم: ' + str(self.object) + ' ، تابعة للعميل: ' + str(self.object.customer)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Invoices:InvoiceUpdate', kwargs={'pk': self.object.id})
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.invoice_type in [1, 2] and obj.seller.deleted:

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

    def get_form(self, form_class=None):
        form = super().get_form(form_class=self.form_class)
        if int(self.object.invoice_type) == 1 or int(self.object.invoice_type) == 2:
            form.fields['seller'].queryset = ProductSellers.objects.filter(deleted=False)
        return form

    def form_valid(self, form):
        response = super().form_valid(form)
        # Lines follow the invoice date, so they stay in the same year.
        InvoiceItem.all_years.filter(invoice=self.object).update(date=self.object.date)
        return response

    def get_success_url(self, **kwargs):
        if self.object.invoice_type == 1:
            messages.success(self.request, 'تم تعديل فاتورة مبيعات رقم: ' + str(self.object) + ' ، تابعة للتاجر: ' + str(self.object.seller) + ' ، بنجاح', extra_tags="success")
        elif self.object.invoice_type == 2:
            messages.success(self.request, 'تم تعديل فاتورة مرتجع مبيعات رقم: ' + str(self.object) + ' ، تابعة للتاجر: ' + str(self.object.seller) + ' ، بنجاح', extra_tags="success")
        else:
            messages.success(self.request, 'تم تعديل فاتورة قطاعي رقم: ' + str(self.object) + ' ، تابعة للعميل: ' + str(self.object.customer) + ' ، بنجاح', extra_tags="success")
        return reverse('Invoices:InvoiceList', kwargs={'type': self.object.invoice_type})


class InvoiceSave(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    # form_class = InvoiceSaveForm
    def get_form_class(self, **kwargs):
        if int(self.object.invoice_type) == 1:
            form_class_name = InvoiceSaveForm
        elif int(self.object.invoice_type) == 2:
            form_class_name = InvoiceSaveForm2
        else:
            form_class_name = InvoiceSaveForm3

        if int(self.object.invoice_type) == 1 or int(self.object.invoice_type) == 2:
            obj = self.object
            seller_debit = SellerDebit(self.object.seller.id)
            if seller_debit != 0:
                obj.old_value = seller_debit * -1
            else:
                obj.old_value = 0
            obj.save(update_fields=['old_value'])

        return form_class_name
    template_name = 'forms/form_template.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if int(self.object.invoice_type) in [1, 2]:
            kwargs['user'] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حفظ مؤقت للفاتورة رقم: ' + str(self.object)
        context['message'] = 'inv_save'
        context['action_url'] = reverse_lazy('Invoices:InvoiceSave', kwargs={'pk': self.object.id})

        settings = SystemSettings.objects.first()
        allow_discount = False
        if settings and self.object.seller:
            seller = self.object.seller
            if seller.settings_discount_percentage:
                if settings.invoice_discount_percentage_user == 'all':
                    allow_discount = True
                elif (
                        settings.invoice_discount_percentage_user == 'super'
                        and self.request.user.is_superuser
                ):
                    allow_discount = True
        context['discount_percentage'] = (
            settings.invoice_discount_percentage_amount
            if settings and self.object.invoice_type in [1, 2] and allow_discount else 0
        )
        if self.object.invoice_type in [1, 2]:
            context['show_discount_percentage'] = True

        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.invoice_type in [1, 2] and obj.seller.deleted:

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

    def get_success_url(self, **kwargs):
        messages.success(self.request, "تم حفظ الفاتورة رقم: " + str(self.object) + " ، بشكل مؤقت بنجاح", extra_tags="success")
        messages.warning(self.request, "الفاتورة لم تؤثر بعد علي حساب التاجر، لاتنسي ان تحفظ الفاتورة بشكل نهائي حتي يتم تأثير القيمة المدفوعة علي الحساب الفعلي للتاجر", extra_tags="warning")
        return reverse('Invoices:InvoiceDetail', kwargs={'pk': self.object.id})

    def form_valid(self, form):
        shortages = stock.invoice_shortages(Invoice.objects.get(id=self.kwargs['pk']))
        if shortages:
            for message in shortages:
                messages.error(self.request, message, extra_tags="danger")
            return redirect('Invoices:InvoiceDetail', pk=self.object.id)

        total = form.cleaned_data.get("total")
        discount = form.cleaned_data.get("discount")
        # return_value = form.cleaned_data.get("return_value")
        paid_value = form.cleaned_data.get("paid_value")
        old_value = form.cleaned_data.get("old_value")
        inv = form.save(commit=False)
        if int(self.object.invoice_type) == 1:
            # inv.overall = float(total) - float(discount) - float(return_value) - float(paid_value) + float(old_value)
            inv.overall = float(total) - float(discount) - float(paid_value) + float(old_value)
        elif int(self.object.invoice_type) == 2:
            inv.overall = float(old_value) - (float(total) - float(discount))
        else:
            inv.overall = float(total) - float(discount)

        #####################
        settings = SystemSettings.objects.filter(id=1).first()
        auto_discount = 0
        if settings and inv.seller:
            seller = inv.seller
            if seller.settings_discount_percentage:
                allow_discount = False
                if settings.invoice_discount_percentage_user == 'all':
                    allow_discount = True
                elif (
                        settings.invoice_discount_percentage_user == 'super'
                        and self.request.user.is_superuser
                ):
                    allow_discount = True
                if allow_discount:
                    percentage = float(
                        settings.invoice_discount_percentage_amount or 0
                    )
                    if percentage > 0:
                        auto_discount = round(
                            (float(total) * percentage) / 100,
                            2
                        )
        if round(float(discount), 2) == round(auto_discount, 2):
            inv.discount_manual = False
        else:
            inv.discount_manual = True
        #####################

        form.save()

        myform = Invoice.objects.get(id=self.kwargs['pk'])
        myform.saved = 1
        myform.save()

        return redirect(self.get_success_url())


class InvoiceClose(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    form_class = InvoiceCloseForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حفظ نهائي للفاتورة رقم: ' + str(self.object)
        context['message'] = 'close'
        context['action_url'] = reverse_lazy('Invoices:InvoiceClose', kwargs={'pk': self.object.id})
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.invoice_type in [1, 2] and obj.seller.deleted:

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

    def get_success_url(self, **kwargs):
        messages.success(self.request, "تم حفظ الفاتورة رقم: " + str(self.object) + " ، بشكل نهائي بنجاح", extra_tags="success")
        return reverse('Invoices:InvoiceDetail', kwargs={'pk': self.object.id})

    def form_valid(self, form):
        myform = Invoice.objects.get(id=self.kwargs['pk'])
        myform.close = 1
        myform.save()

        if myform.paid_value and myform.paid_value > 0:
            seller_pay = SellerPayments()
            seller_pay.seller = myform.seller
            seller_pay.paid_value = myform.paid_value
            seller_pay.paid_reason = ' دفعة فاتورة ' + str(self.kwargs['pk'])
            seller_pay.paid_type = 1
            seller_pay.admin = self.request.user
            seller_pay.treasury = myform.treasury
            seller_pay.save()

        if int(self.object.invoice_type) == 3:
            tr = myform.treasury

            if tr and myform.overall > 0:
                tr_op = TreasuryOperation.objects.create(
                    treasury=tr,
                    operation_type=1,
                    operation_value=myform.overall,
                    operation_description=' فاتورة قطاعي ' + str(self.kwargs['pk']),
                    operation_user=self.request.user,
                    is_system_generated=True,
                    source_content_type=ContentType.objects.get_for_model(self.model),
                    source_object_id=self.kwargs['pk']
                )

                if tr_op:
                    tr.balance += myform.overall
                    tr.save(update_fields=['balance'])

                    myform.treasury_op = tr_op
                    myform.save(update_fields=['treasury_op'])

        return redirect(self.get_success_url())


class InvoiceBack(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    form_class = InvoiceBackForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'الغاء الحفظ المؤقت للفاتورة رقم: ' + str(self.object)
        context['message'] = 'inv_back'
        context['action_url'] = reverse_lazy('Invoices:InvoiceBack', kwargs={'pk': self.object.id})
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.invoice_type in [1, 2] and obj.seller.deleted:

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
        form.save()
        myform = Invoice.objects.get(id=self.kwargs['pk'])
        myform.saved = 0
        # myform.discount = 0.0
        myform.overall = 0.0
        myform.save()
        return redirect(self.get_success_url())

    def get_success_url(self, **kwargs):
        messages.success(self.request, "تم الغاء الحفظ المؤقت للفاتورة رقم: " + str(self.object) + " ، بنجاح", extra_tags="success")
        return reverse('Invoices:InvoiceDetail', kwargs={'pk': self.object.id})


class InvoiceDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    form_class = InvoiceDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Invoices:InvoiceList', kwargs={'type': self.object.invoice_type})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للفاتورة رقم: ' + str(self.object)
        context['message'] = 'deletee'
        context['action_url'] = reverse_lazy('Invoices:InvoiceDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Invoice.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, "تم حذف الفاتورة رقم: " + str(self.object) + " ، بشكل مؤقت بنجاح", extra_tags="success")
        return redirect(self.get_success_url())


def AllInvoiceDelete(request):
    invs3 = Invoice.objects.filter(invoice_type=3)
    invs3.delete()
    messages.success(request, "تم حذف جميع فواتير القطاعي بنجاح", extra_tags="success")
    return redirect('Invoices:InvoiceList', type=3)


class InvoiceRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    form_class = InvoiceDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Invoices:InvoiceTrashList', kwargs={'type': self.object.invoice_type})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع الفاتورة رقم: ' + str(self.object)
        context['message'] = 'restoree'
        context['message_inv'] = 'restoree_inv'
        context['action_url'] = reverse_lazy('Invoices:InvoiceRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Invoice.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, "تم استرجاع الفاتورة رقم: " + str(self.object) + " ، بنجاح", extra_tags="success")
        return redirect(self.get_success_url())


class InvoiceSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Invoice
    form_class = InvoiceDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Invoices:InvoiceTrashList', kwargs={'type': self.object.invoice_type})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للفاتورة رقم: ' + str(self.object)
        context['message'] = 'super_deletee'
        context['message_inv'] = 'super_deletee_inv'
        context['action_url'] = reverse_lazy('Invoices:InvoiceSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Invoice.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, "تم حذف الفاتورة رقم: " + str(self.object) + " ، بشكل نهائي بنجاح", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف الفاتورة: " + str(self.object.id) + " ، لأنها مرتبطة بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect(self.get_success_url())


def InvoiceDetail(request, pk):
    invoice = get_object_or_404(Invoice, id=pk)
    # if invoice.saved == 0:
    #     invoice.old_value = SellerDebit(invoice.seller.id) * -1
    #     invoice.save()
    product = InvoiceItem.objects.filter(invoice=invoice).order_by('id')
    count_product = product.count()
    total_sacks = float(product.aggregate(s=Sum('sack_count')).get('s') or 0.0)

    total = product.aggregate(total=Sum('total_price')).get('total')
    quantity1 = product.filter(unit=1).aggregate(quantity=Sum('quantity')).get('quantity')
    if quantity1:
        quantity1 = quantity1
    else:
        quantity1 = 0.0
    quantity2 = product.filter(unit=12).aggregate(quantity=Sum('quantity')).get('quantity')
    if quantity2:
        quantity2 = quantity2
    else:
        quantity2 = 0.0
    quantity = quantity1 + (quantity2 * 12)

    if total:
        invoice.total = total
        invoice.save()

    form = InvoiceProductsForm()
    # A product may appear once per colour, so it stays in the list.
    form.fields['item'].queryset = Product.objects.filter(deleted=False).order_by('name')

    type_page = "list"
    page = "active"
    action_url = reverse_lazy('Invoices:AddProductInvoice', kwargs={'pk': invoice.id})

    # if int(invoice.invoice_type) == 1 or int(invoice.invoice_type) == 2:
    #     if invoice.seller.agreement:
    #         messages.warning(request, "اتفاق مسبق مع التاجر: " + str(invoice.seller.agreement), extra_tags="warning")

    shop_setting = SystemInformation.objects.all()
    if shop_setting.count() > 0:
        shop_setting = shop_setting.last()
    else:
        shop_setting = None

    context = {
        'invoice': invoice,
        'type': type_page,
        'page': page,
        'form': form,
        'action_url': action_url,
        'product': product,
        'count_product': count_product,
        'total_sacks': total_sacks,
        'total': total,
        'qu': quantity,
        'date': datetime.now().date(),
        'shop_setting': shop_setting,

    }
    return render(request, 'Invoices/invoice_detail.html', context)


def AddProductInvoice(request, pk):
    invoice = get_object_or_404(Invoice, id=pk)

    if request.method == "POST":
        form = InvoiceProductsForm(request.POST, invoice=invoice)
        if form.is_valid():
            qty = form.cleaned_data.get("quantity") or 0
            unit = form.cleaned_data.get("unit") or 1
            unit_price = form.cleaned_data.get("unit_price") or 0.0
            item = form.cleaned_data.get("item")

            # حساب المجموع للصنف وحفظه
            total_price = float(qty) * float(unit) * float(unit_price)
            obj = form.save(commit=False)
            obj.invoice = invoice
            obj.date = invoice.date
            obj.total_price = total_price
            obj.save()

            # إعادة حساب المجاميع (مضمون مطابق لحسابات الـ template الأصلي)
            items = InvoiceItem.objects.filter(invoice=invoice)
            total = items.aggregate(total=Sum('total_price'))['total'] or 0.0
            quantity1 = items.filter(unit=1).aggregate(quantity=Sum('quantity'))['quantity'] or 0.0
            quantity2 = items.filter(unit=12).aggregate(quantity=Sum('quantity'))['quantity'] or 0.0
            total_quantity = float(quantity1) + float(quantity2) * 12.0

            # حفظ الاجمالي بالفاتورة (اختياري لكن مطابق للمنطق السابق)
            invoice.total = total
            invoice.save(update_fields=['total'])

            count_product = items.count()
            total_sacks = float(items.aggregate(s=Sum('sack_count'))['s'] or 0.0)

            data = {
                "success": True,
                "id": obj.id,
                "item_id": item.id,
                "item_name": str(item),
                "color_name": obj.color.color_name if obj.color else "",
                "color_hex": obj.color.color_hex_code if obj.color else "",
                "unit_price": float(unit_price),
                "quantity": float(qty),
                "unit_value": unit,
                "unit_label": obj.get_unit_display(),
                "sack_count": float(obj.sack_count),
                "total_price": float(total_price),
                "count_product": count_product,
                "total_amount": float(total),
                "total_quantity": float(total_quantity),
                "total_sacks": total_sacks,
            }
            return JsonResponse(data)

        # إعادة أخطاء الفورم كـ JSON
        return JsonResponse({"success": False, "errors": form.errors}, status=400)

    return JsonResponse({"success": False, "error": "Invalid request"}, status=400)


class InvoiceProductsUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = InvoiceItem
    form_class = InvoiceProductsFormUpdate
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل المنتج: ' + str(self.object.item)
        context['message'] = 'updatee'
        context['inv_update'] = 'update'
        context['action_url'] = reverse_lazy(
            'Invoices:InvoiceProductsUpdate',
            kwargs={'pk': self.object.id, 'id': self.object.invoice.id}
        )
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.invoice.deleted:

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
                        الفاتورة المرتبطة بهذه العملية تم حذفها بشكل مؤقت وموجودة حاليا في سلة المهملات.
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

        elif obj.invoice.invoice_type in [1, 2] and obj.invoice.seller.deleted:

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

        elif obj.item.deleted:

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
                        المنتج المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

    def get_form(self, form_class=None):
        form = self.form_class(invoice=self.object.invoice, **self.get_form_kwargs())
        form.fields['item'].queryset = Product.objects.filter(id=self.object.item.id)
        # self.object may already carry the posted values, so read the stored line
        saved_color = InvoiceItem.all_years.filter(pk=self.object.pk).values_list('color', flat=True).first()
        options = stock.stock_options(self.object.item, self.object.invoice, self.object.pk, saved_color)
        form.fields['color'].widget.choices = options
        return form

    def form_valid(self, form):
        invoice = self.object.invoice
        qty = form.cleaned_data.get("quantity") or 0
        unit = form.cleaned_data.get("unit") or 1
        unit_price = form.cleaned_data.get("unit_price") or 0.0
        item = form.cleaned_data.get("item")

        total_price = float(qty) * float(unit) * float(unit_price)

        obj = form.save(commit=False)
        obj.total_price = total_price
        obj.save()

        # إعادة حساب الإجماليات
        items = InvoiceItem.objects.filter(invoice=invoice)
        total = items.aggregate(total=Sum('total_price'))['total'] or 0.0
        quantity1 = items.filter(unit=1).aggregate(quantity=Sum('quantity'))['quantity'] or 0.0
        quantity2 = items.filter(unit=12).aggregate(quantity=Sum('quantity'))['quantity'] or 0.0
        total_quantity = float(quantity1) + float(quantity2) * 12.0
        count_product = items.count()
        total_sacks = float(items.aggregate(s=Sum('sack_count'))['s'] or 0.0)

        invoice.total = total
        invoice.save(update_fields=['total'])

        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            data = {
                "success": True,
                "id": obj.id,
                "item_name": str(item),
                "color_name": obj.color.color_name if obj.color else "",
                "color_hex": obj.color.color_hex_code if obj.color else "",
                "unit_price": float(unit_price),
                "quantity": float(qty),
                "unit_label": obj.get_unit_display(),
                "sack_count": float(obj.sack_count),
                "total_price": float(total_price),
                "count_product": count_product,
                "total_amount": float(total),
                "total_quantity": float(total_quantity),
                "total_sacks": total_sacks,
            }
            return JsonResponse(data)

        messages.success(self.request, "تم تعديل منتج: " + str(item) + " ، بنجاح ", extra_tags="success")
        return redirect(self.get_success_url())

    def form_invalid(self, form):
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({"success": False, "errors": form.errors}, status=400)
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse('Invoices:InvoiceDetail', kwargs={'pk': self.kwargs['id']})


@login_required(login_url='/auth/login/')
def get_item_stock(request, pk):
    """Colours of one product that can go on this invoice."""
    invoice = get_object_or_404(Invoice, id=pk)
    item = request.GET.get('item', '')
    if not item.isdigit():
        return JsonResponse({'options': []})
    product = get_object_or_404(Product, id=item)
    options = stock.stock_options(product, invoice)
    return JsonResponse({'options': [{'id': i, 'label': label} for i, label in options]})


def get_item_price(request):
    e = request.GET.get('e')
    price = 0.0

    if e:
        product = Product.objects.get(id=int(e))
        if product.price:
            price = product.price

    data = json.dumps({
        'product_price': float(price),
    })
    return HttpResponse(data, content_type='application/json')


class InvoiceProductsDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = InvoiceItem
    form_class = InvoiceProductsDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Invoices:InvoiceDetail', kwargs={'pk': self.kwargs['id']})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف المنتج: ' + str(self.object.item)
        context['message'] = 'super_delete'   # 🟢 مفتاح يميز إنه حذف
        context['delete_mode'] = True         # 🟢 فلاغ يوضح إنه مودال حذف
        context['action_url'] = reverse_lazy(
            'Invoices:InvoiceProductsDelete',
            kwargs={'pk': self.object.id, 'id': self.object.invoice.id}
        )
        return context

    def form_valid(self, form):
        invoice = self.object.invoice
        item_id = None
        item_name = None
        if not self.object.item.deleted:
            item_id = self.object.item.id
            item_name = self.object.item.name
        self.object.delete()

        items = InvoiceItem.objects.filter(invoice=invoice)
        total = items.aggregate(total=Sum('total_price'))['total'] or 0.0
        q1 = items.filter(unit=1).aggregate(quantity=Sum('quantity'))['quantity'] or 0.0
        q2 = items.filter(unit=12).aggregate(quantity=Sum('quantity'))['quantity'] or 0.0
        total_quantity = q1 + (q2 * 12)
        count_product = items.count()
        total_sacks = float(items.aggregate(s=Sum('sack_count'))['s'] or 0.0)

        if self.request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({
                "success": True,
                "deleted": True,   # 🟢 علشان الجافاسكريبت يعرف دي عملية حذف
                "id": self.kwargs['pk'],
                "count_product": count_product,
                "total_quantity": float(total_quantity),
                "total_sacks": total_sacks,
                "total_amount": float(total),
                "item_id": item_id,
                "item_name": item_name,
            })

        return redirect(self.get_success_url())


def PrintInvoice(request, id):
    date = datetime.now()
    invoice = Invoice.objects.get(id=id)
    invoice_items = InvoiceItem.objects.filter(invoice=invoice, deleted=0)
    shop_setting = SystemInformation.objects.all()
    if shop_setting.count() > 0:
        shop_setting = shop_setting.last()
    else:
        shop_setting = None

    product = InvoiceItem.objects.filter(invoice=invoice).order_by('id')
    count_product = product.count()
    total_sacks = float(product.aggregate(s=Sum('sack_count')).get('s') or 0.0)

    quantity1 = product.filter(unit=1).aggregate(quantity=Sum('quantity')).get('quantity')
    if quantity1:
        quantity1 = quantity1
    else:
        quantity1 = 0.0
    quantity2 = product.filter(unit=12).aggregate(quantity=Sum('quantity')).get('quantity')
    if quantity2:
        quantity2 = quantity2
    else:
        quantity2 = 0.0
    quantity = quantity1 + (quantity2 * 12)

    telephone_icon = None
    gps_icon = None
    default_icon = None

    telephone_icon_path = os.path.join(
        settings.BASE_DIR,
        'static',
        'assets',
        'images',
        'telephone-call.png'
    )

    gps_icon_path = os.path.join(
        settings.BASE_DIR,
        'static',
        'assets',
        'images',
        'gps.png'
    )

    default_icon_path = os.path.join(
        settings.BASE_DIR,
        'static',
        'assets',
        'images',
        'new.png'
    )

    try:
        with open(telephone_icon_path, 'rb') as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            telephone_icon = f"data:image/png;base64,{encoded_string}"
    except:
        pass

    try:
        with open(gps_icon_path, 'rb') as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            gps_icon = f"data:image/png;base64,{encoded_string}"
    except:
        pass

    try:
        with open(default_icon_path, 'rb') as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            default_icon = f"data:image/png;base64,{encoded_string}"
    except:
        pass

    settings_info = SystemSettings.objects.all()
    if settings_info.count() > 0:
        settings_info = settings_info.last()
    else:
        settings_info = None

    if (invoice.invoice_type == 1 or invoice.invoice_type == 2) and invoice.total > 0:
        inv_desc = (invoice.discount / invoice.total) * 100
    else:
        inv_desc = 0

    context = {
        'date': date,
        'user': request.user.username,
        'invoice': invoice,
        'invoice_items': invoice_items,
        'shop_setting': shop_setting,
        'count_product': count_product,
        'total_sacks': total_sacks,
        'quantity': quantity,
        'telephone_icon': telephone_icon,
        'gps_icon': gps_icon,
        'default_icon': default_icon,
        'settings_info': settings_info,
        'inv_desc': inv_desc,
    }
    html_string = render_to_string('Invoices/print_main_invoice.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/main_invoice_pdf.css')], presentational_hints=True)
    pdf = html.write_pdf(presentational_hints=True)    # the template carries its own styles
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="treasury_report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def ShareInvoice(request, token):

    invoice = get_object_or_404(
        Invoice,
        share_token=token,
        saved=True
    )

    return PrintInvoice(
        request,
        invoice.id
    )


# def InvoiceReturn(request):
#     invoices = Invoice.objects.filter(deleted=0, saved=1, close=1)
#     context = {
#         'invoices': invoices,
#     }
#     return render(request, 'Invoices/invoice_return.html', context)
#
#
# def InvoiceReturnProduct(request):
#     invoices = Invoice.objects.filter(deleted=0, saved=1, close=1)
#     invoice_id = int(request.POST.get('invoice_id'))
#     invoice = Invoice.objects.get(id=invoice_id)
#     product = InvoiceItem.objects.filter(invoice__id=invoice_id)
#     r_product = InvoiceItemDetails.objects.filter(invoice__id=invoice_id)
#
#     total = product.aggregate(total=Sum('total_price')).get('total')
#     quantity1 = product.filter(unit=1).aggregate(quantity=Sum('quantity')).get('quantity')
#     if quantity1:
#         quantity1 = quantity1
#     else:
#         quantity1 = 0.0
#     quantity2 = product.filter(unit=12).aggregate(quantity=Sum('quantity')).get('quantity')
#     if quantity2:
#         quantity2 = quantity2
#     else:
#         quantity2 = 0.0
#     quantity = quantity1 + (quantity2 * 12)
#
#     form = InvoiceItemProductsForm()
#     products = []
#     for prod in product:
#         products.append(prod.item.id)
#
#     r_products = []
#     for prod in r_product:
#         r_products.append(prod.item.id)
#     form.fields['item'].queryset = Product.objects.filter(deleted=False, id__in=products).exclude(id__in=r_products)
#     context = {
#         'invoices': invoices,
#         'product': product,
#         'r_product': r_product,
#         'invoice_id': invoice_id,
#         'invoice': invoice,
#         'count_product': product.count(),
#         'total': total,
#         'qu': quantity,
#         'form': form,
#     }
#     return render(request, 'Invoices/invoice_return.html', context)
#
#
# def get_item_return_price(request):
#     l = request.GET.get('l').split(',')
#     item = InvoiceItem.objects.get(invoice__id=int(l[1]), item__id=int(l[0]))
#     if item.unit_price:
#         price = item.unit_price
#     else:
#         price = 0.0
#
#     if item.quantity:
#         quantity = item.quantity
#     else:
#         quantity = 0.0
#
#     if item.unit:
#         unit = item.unit
#     else:
#         unit = 1
#
#     data = json.dumps({
#         'product_price': float(price),
#         'product_quantity': float(quantity),
#         'product_unit': float(unit),
#     })
#     return HttpResponse(data, content_type='application/json')
#
#
# def ReturnProductInvoice(request, pk):
#     invoice = get_object_or_404(Invoice, id=pk)
#     form = InvoiceItemProductsForm(request.POST or None)
#     formm = InvoiceItemProductsForm()
#
#     invoices = Invoice.objects.filter(deleted=0, saved=1, close=1)
#     invoice_id = int(invoice.id)
#     product = InvoiceItem.objects.filter(invoice__id=invoice_id)
#     r_product = InvoiceItemDetails.objects.filter(invoice__id=invoice_id)
#
#     total = product.aggregate(total=Sum('total_price')).get('total')
#     quantity1 = product.filter(unit=1).aggregate(quantity=Sum('quantity')).get('quantity')
#     if quantity1:
#         quantity1 = quantity1
#     else:
#         quantity1 = 0.0
#     quantity2 = product.filter(unit=12).aggregate(quantity=Sum('quantity')).get('quantity')
#     if quantity2:
#         quantity2 = quantity2
#     else:
#         quantity2 = 0.0
#     quantity = quantity1 + (quantity2 * 12)
#
#     products = []
#     for prod in product:
#         products.append(prod.item.id)
#
#     r_products = []
#     for prod in r_product:
#         r_products.append(prod.item.id)
#     formm.fields['item'].queryset = Product.objects.filter(deleted=False, id__in=products).exclude(id__in=r_products)
#     context = {
#         'invoices': invoices,
#         'product': product,
#         'r_product': r_product,
#         'invoice_id': invoice_id,
#         'invoice': invoice,
#         'count_product': product.count(),
#         'total': total,
#         'qu': quantity,
#         'form': formm,
#     }
#
#     if form.is_valid():
#         item = form.cleaned_data.get("item")
#         invoice_item = InvoiceItem.objects.get(invoice=invoice, item=item)
#         # invoice_return_item = InvoiceItemDetails.objects.get(invoice=invoice, item=item)
#         # trans = (invoice_item.quantity * invoice_item.unit) - (invoice_return_item.quantity * invoice_return_item.unit)
#         trans = invoice_item.quantity * invoice_item.unit
#         quantity = form.cleaned_data.get("quantity") * form.cleaned_data.get("unit")
#
#         if trans >= quantity:
#             obj = form.save(commit=False)
#             obj.invoice = invoice
#             obj.invoice_item = invoice_item
#             obj.save()
#             messages.success(request, " تم ارجاع كمية منتج من الفاتورة بنجاح ", extra_tags="success")
#         else:
#             messages.success(request, " لاتوجد كمية كافية من المنتج داخل الفاتورة المختارة ", extra_tags="danger")
#         return render(request, 'Invoices/invoice_return.html', context)
#
#     return render(request, 'Invoices/invoice_return.html', context)