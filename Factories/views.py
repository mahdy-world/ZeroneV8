import datetime
import json
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.db.models.aggregates import Sum, Count
from django.http import HttpResponse, JsonResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import redirect, render, get_object_or_404
from django.urls import reverse, reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.views.generic import *
from Core.models import SystemInformation, Color
from Treasury.models import Treasury
from .forms import *
from .services import return_options, supplier_account
from ExternalPurchases.services import cheques_for_payments
from Products import stock
from django.contrib import messages
import weasyprint
from django.template.loader import render_to_string
from datetime import datetime, timedelta
import base64
import os
from django.conf import settings
from Wool.models import Wool, WoolColor, WoolReturn, WoolSupplierQuantity
from django.db.models.deletion import ProtectedError
from django.utils import timezone

# Create your views here.


class FactoryList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Factory
    paginate_by = 12
    template_name = 'Factory/factory_list.html'
    
    def get_queryset(self):
        last_30_days = timezone.now() - timedelta(days=30)
        queryset = self.model.objects.filter(
            deleted=False
        ).annotate(
            recent_views=Count(
                'visits',
                filter=Q(visits__viewed_at__gte=last_30_days)
            )
        ).order_by('-recent_views', '-id')

        # queryset = self.model.objects.filter(deleted=False).order_by('-id')
        # print(self.model.objects.filter(id=3))
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['title'] = 'قائمة المصانع'
        context['icons'] = '<i class="fas fa-shapes"></i>'
        context['page'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class FactoryDetails(LoginRequiredMixin, DetailView):
    login_url = '/auth/login'
    model = Factory
    template_name = 'Factory/factory_details.html'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        FactoryVisit.objects.create(factory=obj)
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['factory'] = self.object

        # factory outside
        queryset_outside = FactoryOutSide.objects.filter(factory=self.object)
        context['outSide'] = queryset_outside.order_by('-date', '-id')
        context['sum_weight'] = 0
        context['sum_weight_after'] = 0
        if queryset_outside:
            context['last_outside_id'] = queryset_outside.last().id
            context['sum_weight'] = queryset_outside.aggregate(weight=Sum('weight')).get('weight')
            context['sum_weight_after'] = queryset_outside.aggregate(after=Sum('weight_after_loss')).get('after')
        outside_form = FactoryOutSideForm(self.request.POST or None)
        outside_form.fields['percent_loss'].initial = 0
        context['outside_form'] = outside_form

        # factory retunrned wool
        queryset_returned_wool = WoolReturn.objects.filter(factory_name=self.object)
        context['queryset_returned_wool'] = queryset_returned_wool.order_by('-date', '-id')
        context['sum_weight_return'] = 0
        if queryset_returned_wool:
            context['last_returned_wool_id'] = queryset_returned_wool.last().id
            context['sum_weight_return'] = queryset_returned_wool.aggregate(weight=Sum('wool_return_weight')).get('weight')
        returned_wool_form = FactoryReturnWool(self.request.POST or None)
        context['returned_wool_form'] = returned_wool_form

        # factory inside
        queryset_inside = FactoryInSide.objects.filter(factory=self.object)
        context['inSide'] = queryset_inside.order_by('-date', '-id')
        context['products'] = Product.objects.all()
        context['sum_weightt'] = 0
        context['sum_weightt_total_account'] = 0
        context['products_count'] = 0
        context['models_count'] = 0
        context['hours_count'] = 0
        context['minutes_count'] = 0
        if queryset_inside:
            context['last_inside_id'] = queryset_inside.last().id
            context['sum_weightt'] = queryset_inside.aggregate(weight=Sum('weight')).get('weight')
            context['sum_weightt_total_account'] = queryset_inside.aggregate(after=Sum('total_account')).get('after')
            context['products_count'] = queryset_inside.aggregate(product_count=Sum('product_count')).get('product_count')
            context['models_count'] = queryset_inside.aggregate(model_count=Count('product', distinct=True)).get('model_count')
            hours_count = queryset_inside.aggregate(hour_count=Sum('hour_count')).get('hour_count')
            if hours_count:
                hours_count = "{:.2f}".format(hours_count).split('.')
                only_hours = int(hours_count[0])
                only_minutes = int(hours_count[1])
                if int(only_minutes) > 0:
                    hours = int(only_minutes) // 60
                    minutes = int(only_minutes) % 60
                else:
                    hours = 0
                    minutes = 0
                context['hours_count'] = only_hours + hours
                context['minutes_count'] = minutes
        form_inside = FactoryInSideForm(self.request.POST or None)
        form_inside.fields['hour_price'].initial = self.object.hour_price
        form_inside.fields['product'].queryset = Product.objects.filter(deleted=0)
        context['form_inside'] = form_inside

        # factory returned
        queryset_returned = FactoryReturned.objects.filter(factory=self.object)
        context['queryset_returned'] = queryset_returned.order_by('-date', '-id')
        context['returned_sum_total'] = 0
        context['returned_count'] = 0
        if queryset_returned:
            context['last_returned_id'] = queryset_returned.last().id
            context['returned_sum_total'] = queryset_returned.aggregate(price=Sum('total_price')).get('price')
            context['returned_count'] = queryset_returned.aggregate(count=Sum('item_count')).get('count')
        returned_form = RefundForm(self.request.POST or None)
        context['returned_form'] = returned_form

        # factory payment
        queryset_payment = Payment.objects.filter(factory=self.object)
        context['payment'] = queryset_payment.order_by('-date', '-id')
        context['payment_sum'] = 0
        if queryset_payment:
            context['last_payment_id'] = queryset_payment.last().id
            context['payment_sum'] = queryset_payment.aggregate(price=Sum('price')).get('price')
        payment_form = FactoryPaymentForm(self.request.POST or None)
        payment_form.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
        context['payment_form'] = payment_form

        # reports
        context['form'] = FactoryPaymentReportForm()

        return context


class FactoryTrachList(LoginRequiredMixin, ListView):
    login_url = '/auth/login'
    model = Factory
    paginate_by = 12
    template_name = 'Factory/factory_list.html'
    
    def get_queryset(self):
        last_30_days = timezone.now() - timedelta(days=30)
        queryset = self.model.objects.filter(
            deleted=True
        ).annotate(
            recent_views=Count(
                'visits',
                filter=Q(visits__viewed_at__gte=last_30_days)
            )
        ).order_by('-recent_views', '-id')

        # queryset = self.model.objects.filter(deleted=True).order_by('-id')
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'trach'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class FactoryCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = Factory
    form_class = FactoryForm
    template_name = 'forms/factory_form.html'
    success_url = reverse_lazy('Factories:FactoryList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة مصنع جديد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Factories:FactoryCreate')
        return context
    
    def get_success_url(self):
        messages.success(self.request, "تم اضافة مصنع جديد بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url
        

class FactoryUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Factory
    form_class = FactoryForm
    template_name = 'forms/factory_form.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات المصنع: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Factories:FactoryUpdate', kwargs={'pk': self.object.id})
        return context
    
    def get_success_url(self):
        messages.success(self.request,  "تم تعديل بيانات المصنع: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url
                

class FactoryDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Factory
    form_class = FactoryDeleteForm
    template_name = 'forms/factory_form.html'
    

    def get_success_url(self):
        return reverse('Factories:FactoryList')
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للمصنع: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Factories:FactoryDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Factory.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف المصنع: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())        


class FactoryRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Factory
    form_class = FactoryDeleteForm
    template_name = 'forms/factory_form.html'
    

    def get_success_url(self):
        return reverse('Factories:FactoryList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع المصنع: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Factories:FactoryRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Factory.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع المصنع: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())
    

class FactorySuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Factory
    form_class = FactoryDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Factories:FactoryTrachList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للمصنع: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Factories:FactorySuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Factory.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, " تم حذف المصنع: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف المصنع: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect(self.get_success_url())


class FactoryOutSide_div(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Factory
    template_name = 'Factory/outside_div.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['factory'] = self.object

        queryset_outside = FactoryOutSide.objects.filter(factory=self.object)
        if queryset_outside:
            context['last_outside_id'] = queryset_outside.last().id

        wool_val = self.request.GET.get('wool_val')
        date_val = self.request.GET.get('date_val')

        if wool_val:
            queryset_outside = queryset_outside.filter(wool__wool_type=int(wool_val))
        if date_val:
            queryset_outside = queryset_outside.filter(date=date_val)

        context['outSide'] = queryset_outside.order_by('-date', '-id')

        context['sum_weight'] = 0
        context['sum_weight_after'] = 0
        if queryset_outside:
            context['sum_weight'] = queryset_outside.aggregate(weight=Sum('weight')).get('weight')
            context['sum_weight_after'] = queryset_outside.aggregate(after=Sum('weight_after_loss')).get('after')

        return context


class FactoryReturnedWool_div(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Factory
    template_name = 'Factory/returned_wool_div.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['factory'] = self.object

        queryset_returned_wool = WoolReturn.objects.filter(factory_name=self.object)
        if queryset_returned_wool:
            context['last_returned_wool_id'] = queryset_returned_wool.last().id

        date_val = self.request.GET.get('date_val')

        if date_val:
            queryset_returned_wool = queryset_returned_wool.filter(date=date_val)

        context['queryset_returned_wool'] = queryset_returned_wool.order_by('-date', '-id')

        context['sum_weight_return'] = 0
        if queryset_returned_wool:
            context['sum_weight_return'] = queryset_returned_wool.aggregate(weight=Sum('wool_return_weight')).get('weight')

        queryset_outside = FactoryOutSide.objects.filter(factory=self.object)
        context['sum_weight_after'] = 0
        if queryset_outside:
            context['sum_weight_after'] = queryset_outside.aggregate(after=Sum('weight_after_loss')).get('after')

        return context


class FactoryInSide_div(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Factory
    template_name = 'Factory/inside_div.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['factory'] = self.object

        queryset_inside = FactoryInSide.objects.filter(factory=self.object)
        if queryset_inside:
            context['last_inside_id'] = queryset_inside.last().id

        product_id = self.request.GET.get('product_id')
        date_val = self.request.GET.get('date_val')
        wool_val = self.request.GET.get('wool_val')

        if product_id:
            queryset_inside = queryset_inside.filter(product__id=int(product_id))
        if date_val:
            queryset_inside = queryset_inside.filter(date=date_val)
        if wool_val:
            queryset_inside = queryset_inside.filter(wool_type=int(wool_val))

        context['inSide'] = queryset_inside.order_by('-date', '-id')

        context['products'] = Product.objects.all()
        context['sum_weightt'] = 0
        context['sum_weightt_total_account'] = 0
        context['products_count'] = 0
        context['models_count'] = 0
        context['hours_count'] = 0
        context['minutes_count'] = 0
        if queryset_inside:
            context['sum_weightt'] = queryset_inside.aggregate(weight=Sum('weight')).get('weight')
            context['sum_weightt_total_account'] = queryset_inside.aggregate(after=Sum('total_account')).get('after')
            context['products_count'] = queryset_inside.aggregate(product_count=Sum('product_count')).get('product_count')
            context['models_count'] = queryset_inside.aggregate(model_count=Count('product', distinct=True)).get('model_count')
            hours_count = queryset_inside.aggregate(hour_count=Sum('hour_count')).get('hour_count')
            if hours_count:
                hours_count = "{:.2f}".format(hours_count).split('.')
                only_hours = int(hours_count[0])
                only_minutes = int(hours_count[1])
                if int(only_minutes) > 0:
                    hours = int(only_minutes) // 60
                    minutes = int(only_minutes) % 60
                else:
                    hours = 0
                    minutes = 0
                context['hours_count'] = only_hours + hours
                context['minutes_count'] = minutes

        queryset_outside = FactoryOutSide.objects.filter(factory=self.object)
        context['sum_weight_after'] = 0
        if queryset_outside:
            context['sum_weight_after'] = queryset_outside.aggregate(after=Sum('weight_after_loss')).get('after')

        queryset_returned_wool = WoolReturn.objects.filter(factory_name=self.object)
        context['sum_weight_return'] = 0
        if queryset_returned_wool:
            context['sum_weight_return'] = queryset_returned_wool.aggregate(weight=Sum('wool_return_weight')).get('weight')

        return context


class FactoryReturned_div(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Factory
    template_name = 'Factory/returned_div.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['factory'] = self.object

        queryset_returned = FactoryReturned.objects.filter(factory=self.object)
        if queryset_returned:
            context['last_returned_id'] = queryset_returned.last().id

        date_val = self.request.GET.get('date_val')

        if date_val:
            queryset_returned = queryset_returned.filter(date=date_val)

        context['queryset_returned'] = queryset_returned.order_by('-date', '-id')

        context['returned_sum_total'] = 0
        context['returned_count'] = 0
        if queryset_returned:
            context['returned_sum_total'] = queryset_returned.aggregate(price=Sum('total_price')).get('price')
            context['returned_count'] = queryset_returned.aggregate(count=Sum('item_count')).get('count')

        queryset_inside = FactoryInSide.objects.filter(factory=self.object)
        context['sum_weightt_total_account'] = 0
        if queryset_inside:
            context['sum_weightt_total_account'] = queryset_inside.aggregate(after=Sum('total_account')).get('after')

        return context


class FactoryPayment_div(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Factory
    template_name = 'Factory/payment_div.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['factory'] = self.object

        queryset_payment = Payment.objects.filter(factory=self.object)
        if queryset_payment:
            context['last_payment_id'] = queryset_payment.last().id

        date_val = self.request.GET.get('date_val')

        if date_val:
            queryset_payment = queryset_payment.filter(date=date_val)

        context['payment'] = queryset_payment.order_by('-date', '-id')

        context['payment_sum'] = 0
        if queryset_payment:
            context['payment_sum'] = queryset_payment.aggregate(price=Sum('price')).get('price')

        queryset_returned = FactoryReturned.objects.filter(factory=self.object)
        context['returned_sum_total'] = 0
        if queryset_returned:
            context['returned_sum_total'] = queryset_returned.aggregate(price=Sum('total_price')).get('price')

        queryset_inside = FactoryInSide.objects.filter(factory=self.object)
        context['sum_weightt_total_account'] = 0
        if queryset_inside:
            context['sum_weightt_total_account'] = queryset_inside.aggregate(after=Sum('total_account')).get('after')

        return context


def FactoryOutSideCreate(request):
    if request.is_ajax():
        factory_id = request.POST.get('id')
        factory = Factory.objects.get(id=factory_id)

        date = request.POST.get('date')

        # weight = request.POST.get('weight')
        # color = request.POST.get('color')
        # wool_type = request.POST.get('wool_type')
        # percent_loss = request.POST.get('percent_loss')
        # weight_after_loss = request.POST.get('weight_after_loss')

        wool_count_item = request.POST.get('wool_count_item')
        wool = request.POST.get('wool')
        weight = request.POST.get('weight')
        wool_type = request.POST.get('wool_type')
        percent_loss = request.POST.get('percent_loss')
        weight_after_loss = request.POST.get('weight_after_loss')
        color = request.POST.get('color')
        color_object = None
        wool_object = None
        if color:
            color_object = Color.objects.get(id=color)
        if wool:
            wool_object = Wool.objects.get(id=wool)

        if factory_id and date and weight and percent_loss and weight_after_loss and wool_count_item and wool and color:
            if float(weight) > 0 and float(weight_after_loss) > 0:
                obj = FactoryOutSide()
                obj.factory = factory
                obj.date = date
                obj.admin = request.user
                obj.weight = weight
                # obj.color = color
                obj.color = color_object
                obj.wool = wool_object
                if wool_type:
                    obj.wool_type = wool_type
                else:
                    obj.wool_type = None
                obj.percent_loss = percent_loss
                obj.weight_after_loss = weight_after_loss

                # obj.save()

                # filter woolcolor object based on data from user
                wool_color_object = WoolColor.objects.filter(wool=wool_object, color=color_object)
                # return just id's for woolcolor object using values_list method
                wool_color_object_id = wool_color_object.values_list('id', flat=True)
                # check if found id's or not
                if wool_color_object_id:
                    # convert queryset to list
                    wool_color_object_id_list = list(wool_color_object_id)
                    # get object using id
                    color_wool_id = WoolColor.objects.get(id=wool_color_object_id_list[0])
                    # check if id not = none and update data for color
                    if color_wool_id != None:
                        if float(wool_count_item) <= color_wool_id.count:
                            obj.wool_count_item = wool_count_item
                            obj.weight = weight
                            obj.weight_after_loss = weight_after_loss
                        else:
                            obj.wool_count_item = color_wool_id.count
                            obj.weight = color_wool_id.weight
                            obj.weight_after_loss = weight_after_loss
                        # print(wool_color_object_id)
                        if color_wool_id.count >= float(wool_count_item) and color_wool_id.weight >= float(weight):
                            color_wool_id.count -= float(wool_count_item)
                            color_wool_id.weight -= float(weight)
                            color_wool_id.save()
                            obj.save()
                        else:
                            obj.save()
                            color_wool_id.delete()

                if obj:
                    response = {
                        'msg': 1
                    }
            else:
                response = {
                    'msg': 0
                }
        else:
            response = {
                'msg': 0
            }
        return JsonResponse(response)


class FactoryOutSideUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = FactoryOutSide
    form_class = FactoryOutSideForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل خارج للمصنع: ' + str(self.object.factory)
        context['action_url'] = reverse_lazy('Factories:FactoryOutSideUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'FactoryOutSideUpdate'
        context['object'] = self.object
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.factory.deleted:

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
                        المصنع المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.wool.deleted:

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
                        الخامة المرتبطة بهذه العملية تم حذفها بشكل مؤقت وموجودة حاليا في سلة المهملات.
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

        elif obj.color.deleted:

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
                        اللون المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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
        old_obj = FactoryOutSide._base_manager.get(pk=self.object.pk)

        old_stock = WoolColor.objects.filter(
            wool=old_obj.wool,
            color=old_obj.color
        ).first()

        new_wool = form.cleaned_data['wool']
        new_color = form.cleaned_data['color']
        new_count = form.cleaned_data['wool_count_item']
        new_weight = form.cleaned_data['weight']

        # إعادة الكمية القديمة للمخزون
        if old_stock:
            old_stock.count += old_obj.wool_count_item
            old_stock.weight += old_obj.weight
            old_stock.save()

        # البحث عن المخزون الجديد
        new_stock = WoolColor.objects.filter(
            wool=new_wool,
            color=new_color
        ).first()

        if not new_stock:

            messages.error(
                self.request,
                "خطأ أثناء التعديل! الخامة أو اللون غير موجود بالمخزون",
                extra_tags="danger"
            )

            # إلغاء ما فعلناه وإعادة الخصم القديم
            if old_stock:
                old_stock.count -= old_obj.wool_count_item
                old_stock.weight -= old_obj.weight
                old_stock.save()

            return HttpResponseRedirect(
                reverse(
                    'Factories:FactoryDetails',
                    kwargs={'pk': self.object.factory.id}
                ) + '#Outside_factory'
            )

        # التحقق من الرصيد بعد إعادة الكمية القديمة
        if new_stock.count < new_count:
            messages.error(
                self.request,
                "خطأ أثناء التعديل! الكمية المطلوبة أكبر من الرصيد المتاح",
                extra_tags="danger"
            )

            if old_stock:
                old_stock.count -= old_obj.wool_count_item
                old_stock.weight -= old_obj.weight
                old_stock.save()

            return HttpResponseRedirect(
                reverse(
                    'Factories:FactoryDetails',
                    kwargs={'pk': self.object.factory.id}
                ) + '#Outside_factory'
            )

        if new_stock.weight < new_weight:
            messages.error(
                self.request,
                "خطأ أثناء التعديل! الوزن المطلوب أكبر من الرصيد المتاح",
                extra_tags="danger"
            )

            if old_stock:
                old_stock.weight -= old_obj.weight
                old_stock.count -= old_obj.wool_count_item
                old_stock.save()

            return HttpResponseRedirect(
                reverse(
                    'Factories:FactoryDetails',
                    kwargs={'pk': self.object.factory.id}
                ) + '#Outside_factory'
            )

        # خصم الكمية الجديدة
        new_stock.count -= new_count
        new_stock.weight -= new_weight
        new_stock.save()

        self.object = form.save(commit=False)
        self.object.admin = self.request.user
        self.object.save()

        messages.success(
            self.request,
            "تم تعديل خارج يوم: " + str(self.object.date) +
            " للمصنع: " + str(self.object.factory) + " ، بنجاح",
            extra_tags="success"
        )

        return HttpResponseRedirect(
            reverse(
                'Factories:FactoryDetails',
                kwargs={'pk': self.object.factory.id}
            ) + '#Outside_factory'
        )


def FactoryOutsideDelete(request):
    if request.is_ajax():
        outside_id = request.POST.get('outside_id')

        # obj = FactoryOutSide.objects.get(id=outside_id)
        # obj.delete()
        #
        # if obj:
        #     response = {
        #         'msg': 'Send Successfully'
        #     }
        #
        # return JsonResponse(response)

        if not outside_id:
            return HttpResponseBadRequest("outside_id not provided")

        obj = get_object_or_404(FactoryOutSide, id=outside_id)
        # print(obj)
        color_quantity = WoolColor.objects.filter(wool=obj.wool, color=obj.color)
        # print(color_quantity)
        wool_color_object_id = color_quantity.values_list('id', flat=True)
        # print(wool_color_object_id)
        if wool_color_object_id:
            wool_color_object_id_list = list(wool_color_object_id)
            color_wool_id = WoolColor.objects.get(id=wool_color_object_id_list[0])
            if color_wool_id:
                color_wool_id.count += float(obj.wool_count_item)
                color_wool_id.weight += float(obj.weight)
                color_wool_id.save()
                obj.delete()
                response = {'msg': 1}
            else:
                response = {'msg': 0}
        else:
            wool_color_object = WoolColor(
                wool=obj.wool,
                color=obj.color,
                count=float(obj.wool_count_item),
                weight=float(obj.weight)
            )
            wool_color_object.save()
            obj.delete()
            response = {'msg': 1}

        return JsonResponse(response)

    # Handle non-AJAX requests
    return HttpResponseBadRequest("This view only handles AJAX requests.")


def ReturnWoolCreate(request):
    if request.is_ajax():
        factory_id = request.POST.get('id')
        factory = Factory.objects.get(id=factory_id)

        date = request.POST.get('date')
        wool_name = request.POST.get('wool_name')
        wool_return_color = request.POST.get('wool_return_color')
        wool_return_count = request.POST.get('wool_return_count')
        wool_return_weight = request.POST.get('wool_return_weight')

        wool_object = None
        if wool_name:
            wool_object = Wool.objects.get(id=wool_name)

        color_object = None
        if wool_return_color:
            color_object = Color.objects.get(id=wool_return_color)

        # print(factory_id, date, wool_name, wool_return_color, wool_return_weight)

        if factory_id and date and wool_name and wool_return_color and wool_return_count and wool_return_weight:
            if float(wool_return_weight) > 0:
                obj = WoolReturn()
                obj.factory_name = factory
                obj.date = date
                obj.admin = request.user
                obj.wool_retuern_color = color_object
                obj.wool_name = wool_object
                obj.wool_return_count = wool_return_count
                obj.wool_return_weight = wool_return_weight
                obj.save()

                if obj:
                    if WoolColor.objects.filter(wool=obj.wool_name, color=obj.wool_retuern_color):
                        obj2 = WoolColor.objects.get(wool=obj.wool_name, color=obj.wool_retuern_color)
                        obj2.count += float(obj.wool_return_count)
                        obj2.weight += float(obj.wool_return_weight)
                        obj2.save(update_fields=['count', 'weight'])
                    else:
                        obj2 = WoolColor()
                        obj2.wool = obj.wool_name
                        obj2.color = obj.wool_retuern_color
                        obj2.count = obj.wool_return_count
                        obj2.weight = obj.wool_return_weight
                        obj2.save()

                    # print("object created")
                    response = {
                        'msg': 1
                    }
            else:
                response = {
                    'msg': 0
                }
        else:
            response = {
                'msg': 0
            }
        return JsonResponse(response)


class ReturnWoolUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolReturn
    form_class = FactoryReturnWool
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل مرتجع غزل للمصنع: ' + str(self.object.factory_name)
        context['action_url'] = reverse_lazy('Factories:ReturnWoolUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'ReturnWoolUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.factory_name.deleted:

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
                        المصنع المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.wool_name.deleted:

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
                        الخامة المرتبطة بهذه العملية تم حذفها بشكل مؤقت وموجودة حاليا في سلة المهملات.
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

        elif obj.wool_retuern_color.deleted:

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
                        اللون المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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
        old_obj = WoolReturn._base_manager.get(pk=self.object.pk)

        old_stock = WoolColor.objects.filter(
            wool=old_obj.wool_name,
            color=old_obj.wool_retuern_color
        ).first()

        new_wool = form.cleaned_data['wool_name']
        new_color = form.cleaned_data['wool_retuern_color']
        new_count = form.cleaned_data['wool_return_count']
        new_weight = form.cleaned_data['wool_return_weight']

        # نفس الخامة ونفس اللون
        if (
                old_obj.wool_name == new_wool and
                old_obj.wool_retuern_color == new_color
        ):

            count_diff = new_count - old_obj.wool_return_count
            weight_diff = new_weight - old_obj.wool_return_weight

            if old_stock:

                if old_stock.count + count_diff < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل! لا يمكن تعديل المرتجع لأن الكمية الحالية بالمخزن لا تسمح بذلك",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Factories:FactoryDetails',
                            kwargs={'pk': self.object.factory_name.id}
                        ) + '#Returned_factory_wool'
                    )

                if old_stock.weight + weight_diff < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل! لا يمكن تعديل المرتجع لأن الوزن الحالي بالمخزن لا يسمح بذلك",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Factories:FactoryDetails',
                            kwargs={'pk': self.object.factory_name.id}
                        ) + '#Returned_factory_wool'
                    )

                old_stock.count += count_diff
                old_stock.weight += weight_diff
                old_stock.save()

        else:

            # إلغاء تأثير المرتجع القديم
            if old_stock:

                if old_stock.count - old_obj.wool_return_count < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل! لا يمكن تغيير الخامة أو اللون لأن جزءاً من المرتجع تم استخدامه لاحقاً",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Factories:FactoryDetails',
                            kwargs={'pk': self.object.factory_name.id}
                        ) + '#Returned_factory_wool'
                    )

                if old_stock.weight - old_obj.wool_return_weight < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل! لا يمكن تغيير الخامة أو اللون لأن جزءاً من الوزن تم استخدامه لاحقاً",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Factories:FactoryDetails',
                            kwargs={'pk': self.object.factory_name.id}
                        ) + '#Returned_factory_wool'
                    )

                old_stock.count -= old_obj.wool_return_count
                old_stock.weight -= old_obj.wool_return_weight
                old_stock.save()

            # إضافة التأثير الجديد
            new_stock = WoolColor.objects.filter(
                wool=new_wool,
                color=new_color
            ).first()

            if new_stock:

                new_stock.count += new_count
                new_stock.weight += new_weight
                new_stock.save()

            else:

                WoolColor.objects.create(
                    wool=new_wool,
                    color=new_color,
                    count=new_count,
                    weight=new_weight
                )

        self.object = form.save(commit=False)
        self.object.admin = self.request.user
        self.object.save()

        messages.success(
            self.request,
            "تم تعديل مرتجع غزل يوم: " +
            str(self.object.date) +
            " للمصنع: " +
            str(self.object.factory_name) +
            " ، بنجاح",
            extra_tags="success"
        )

        return HttpResponseRedirect(
            reverse(
                'Factories:FactoryDetails',
                kwargs={'pk': self.object.factory_name.id}
            ) + '#Returned_factory_wool'
        )


def ReturnWoolDelete(request):
    if request.is_ajax():
        returned_id = request.POST.get('return_id')
        obj = WoolReturn.objects.get(id=returned_id)
        wool_name = obj.wool_name
        wool_retuern_color = obj.wool_retuern_color
        wool_return_count = obj.wool_return_count
        wool_return_weight = obj.wool_return_weight
        obj.delete()

        obj2 = WoolColor.objects.get(wool=wool_name, color=wool_retuern_color)
        if obj2.count == wool_return_count and obj2.weight == wool_return_weight and FactoryOutSide.objects.filter(wool=wool_name, color=wool_retuern_color).exists() == False and WoolSupplierQuantity.objects.filter(wool=wool_name, wool_color=wool_retuern_color).exists() == False:
            obj2.delete()
        else:
            obj2.count -= float(obj.wool_return_count)
            obj2.weight -= float(obj.wool_return_weight)
            obj2.save(update_fields=['count', 'weight'])

        response = {
            'msg': 'Send Successfully'
        }

        return JsonResponse(response)


def FactoryInSideCreate(request):
    if request.is_ajax():
        factory_id = request.POST.get('id')
        factory = Factory.objects.get(id=factory_id)
        date = request.POST.get('date')
        weight = request.POST.get('weight')
        color = request.POST.get('color')
        color_object = None
        if color:
            color_object = Color.objects.get(id=color)
        wool_type = request.POST.get('wool_type')
        product = request.POST.get('product')
        product_weight = request.POST.get('product_weight')
        product_time = request.POST.get('product_time')
        product_count = request.POST.get('product_count')
        hour_count = request.POST.get('hour_count')
        hour_price = request.POST.get('hour_price')
        total_account = request.POST.get('total_account')

        if factory_id and date and product and weight and product_weight and product_count and product_time and hour_count and hour_price and total_account and color:
            if float(weight) > 0 and int(product_count) > 0:
                obj = FactoryInSide()
                obj.factory = factory
                obj.date = date
                if weight:
                    obj.weight = weight
                else:
                    obj.weight = 0

                # obj.color = color
                obj.color = color_object

                if wool_type:
                    obj.wool_type = wool_type
                else:
                    obj.wool_type = None
                obj.product = Product.objects.get(id=product)
                obj.product_weight = product_weight
                obj.product_time = product_time
                obj.product_count = product_count
                obj.hour_count = hour_count
                obj.hour_price = hour_price
                obj.total_account = total_account
                obj.admin = request.user
                obj.save()

                if obj:
                    response = {
                        'msg': 1
                    }

                # To add quantity from inside to product
                # prod = obj.product
                # if prod.quantity:
                #     prod.quantity += int(obj.product_count)
                # else:
                #     prod.quantity = int(obj.product_count)
                # prod.save(update_fields=['quantity'])
            else:
                response = {
                    'msg': 0
                }
        else:
            response = {
                'msg': 0
            }
        return JsonResponse(response)


class FactoryInSideUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = FactoryInSide
    form_class = FactoryInSideForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل داخل للمصنع: ' + str(self.object.factory)
        context['action_url'] = reverse_lazy('Factories:FactoryInSideUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'FactoryInSideUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.factory.deleted:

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
                        المصنع المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.product.deleted:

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

        elif obj.color.deleted:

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
                        اللون المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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
        self.object = form.save(commit=False)
        self.object.admin = self.request.user
        self.object.save()

        messages.success(self.request, "تم تعديل داخل يوم: " + str(self.object.date) + " للمصنع: " + str(self.object.factory) + " ، بنجاح", extra_tags="success")

        return HttpResponseRedirect(
            reverse(
                'Factories:FactoryDetails',
                kwargs={'pk': self.object.factory.id}
            ) + '#Inside_factory'
        )


def FactoryInsideDelete(request):
    if request.is_ajax():
        inside_id = request.POST.get('inside_id')
        obj = FactoryInSide.objects.get(id=inside_id)
        obj.delete()

        response = {
            'msg': 'Send Successfully'
        }

        return JsonResponse(response)


@login_required(login_url='/auth/login/')
def FactoryReturnedCreate(request):
    if not request.is_ajax() or request.method != 'POST':
        return HttpResponseBadRequest()
    factory = get_object_or_404(Factory, id=request.POST.get('id'))
    if factory.deleted:
        return JsonResponse({'msg': 0, 'error': 'المصنع موجود في سلة المهملات'})

    form = RefundForm({
        'date': request.POST.get('date'),
        'product': request.POST.get('returned_product'),
        'color': request.POST.get('returned_color'),
        'item_count': request.POST.get('item_count'),
        'item_price': request.POST.get('item_price'),
        'returned_details': request.POST.get('returned_details'),
    }, factory=factory)
    if not form.is_valid() or not form.cleaned_data.get('date'):
        errors = [e for field in form.errors.values() for e in field]
        return JsonResponse({'msg': 0, 'error': ' - '.join(errors) or 'اكتب التاريخ'})

    obj = form.save(commit=False)
    obj.factory = factory
    obj.admin = request.user
    obj.total_price = form.cleaned_data['total_price']
    obj.save()
    return JsonResponse({'msg': 1})


@login_required(login_url='/auth/login/')
def factory_return_colors(request, pk):
    factory = get_object_or_404(Factory, id=pk)
    item = request.GET.get('item', '')
    if not item.isdigit():
        return JsonResponse({'options': []})
    product = get_object_or_404(Product, id=item)
    options = return_options(factory, product)
    return JsonResponse({'options': [{'id': i, 'label': label} for i, label in options]})


class FactoryReturnedUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = FactoryReturned
    form_class = RefundForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل مرتجع منتجات للمصنع: ' + str(self.object.factory)
        context['action_url'] = reverse_lazy('Factories:FactoryReturnedUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'FactoryReturnedUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_superuser:
            raise PermissionDenied
        obj = self.get_object()

        if obj.factory.deleted:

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
                        المصنع المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.product.deleted:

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
        form = super().get_form(form_class)
        line = form.stored
        # the model of a stored return doesn't change - delete it and add another
        form.fields['product'].disabled = True
        options = return_options(line.factory, line.product, keep=line.color_id, own=line)
        if line.color_id is None and not any(i == '' for i, _ in options):
            options.insert(0, ('', 'بدون لون'))
        form.fields['color'].widget.choices = options
        return form

    def form_invalid(self, form):
        for errors in form.errors.values():
            for error in errors:
                messages.error(self.request, error, extra_tags="danger")
        return HttpResponseRedirect(
            reverse('Factories:FactoryDetails', kwargs={'pk': form.stored.factory_id}) + '#Returned_factory')

    def form_valid(self, form):
        self.object = form.save(commit=False)
        self.object.admin = self.request.user
        self.object.total_price = form.cleaned_data['total_price']
        self.object.save()

        messages.success(self.request, "تم تعديل مرتجع منتجات يوم: " + str(self.object.date) + " للمصنع: " + str(self.object.factory) + " ، بنجاح", extra_tags="success")

        return HttpResponseRedirect(
            reverse(
                'Factories:FactoryDetails',
                kwargs={'pk': self.object.factory.id}
            ) + '#Returned_factory'
        )


@login_required(login_url='/auth/login/')
def ReturnedDelete(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.is_ajax() and request.method == 'POST':
        returned_id = request.POST.get('returned_id')
        obj = FactoryReturned.objects.get(id=returned_id)
        obj.delete()

        response = {
            'msg': 'Send Successfully'
        }

        return JsonResponse(response)


def FactoryPaymentCreate(request):
    if request.is_ajax():
        factory_id = request.POST.get('id')
        factory = Factory.objects.get(id=factory_id)
        
        date = request.POST.get('date')
        recipient = request.POST.get('recipient')
        price = request.POST.get('price')
        treasury = request.POST.get('treasury')

        if factory_id and date and price:
            if float(price) > 0:
                try:
                    obj = Payment()
                    obj.factory = factory
                    obj.date = date
                    obj.admin = request.user
                    obj.recipient = recipient
                    obj.price = price
                    if treasury:
                        obj.treasury = Treasury.objects.get(id=int(treasury))
                    obj.save()

                    if obj:
                        response = {
                            'msg': 1
                        }

                except ValidationError as e:

                    return JsonResponse({
                        'msg': -1,
                        'message': e.message
                    })

                except Exception as e:

                    return JsonResponse({
                        'msg': 0,
                        'message': str(e)
                    })
            else:
                response = {
                    'msg': 0
                }
        else:
            response = {
                'msg': 0
            }
        return JsonResponse(response)


class FactoryPaymentUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Payment
    form_class = FactoryPaymentForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل مسحوب للمصنع: ' + str(self.object.factory)
        context['action_url'] = reverse_lazy('Factories:FactoryPaymentUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'FactoryPaymentUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.factory.deleted:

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
                        المصنع المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

            messages.success(self.request, "تم تعديل مسحوب يوم: " + str(self.object.date) + " للمصنع: " + str(self.object.factory) + " ، بنجاح", extra_tags="success")

            return HttpResponseRedirect(
                reverse(
                    'Factories:FactoryDetails',
                    kwargs={'pk': self.object.factory.id}
                ) + '#FactoryPayment'
            )

        except ValidationError as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل المسحوب، حاول مرة أخري " + e.message,
                extra_tags="danger"
            )

        except Exception as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل المسحوب، حاول مرة أخري " + str(e),
                extra_tags="danger"
            )

        return HttpResponseRedirect(
            reverse(
                'Factories:FactoryDetails',
                kwargs={'pk': self.object.factory.id}
            ) + '#FactoryPayment'
        )

    def form_invalid(self, form):
        messages.error(
            self.request,
            "حدث خطأ أثناء تعديل المسحوب، حاول مرة أخري",
            extra_tags="danger"
        )
        # return super().form_invalid(form)
        return HttpResponseRedirect(
            reverse(
                'Factories:FactoryDetails',
                kwargs={'pk': self.object.factory.id}
            ) + '#FactoryPayment'
        )

    
def FactoryPaymentDelete(request):
    if request.is_ajax():
        payment_id = request.POST.get('payment_id')
        obj = Payment.objects.get(id=payment_id)
        obj.delete()
        
        if obj:
            response = {
                'msg' : 'Send Successfully'
            }

        return JsonResponse(response)


def PrintOutside(request, pk):
    factory = Factory.objects.get(id=pk)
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

    queryset = FactoryOutSide.objects.filter(factory=pk).order_by('-date', '-id')
    if request.GET.get('from_date'):
        queryset = queryset.filter(date__gte=request.GET.get('from_date'))
    if request.GET.get('to_date'):
        queryset = queryset.filter(date__lte=request.GET.get('to_date'))

    if queryset:
        sum_all_weight = queryset.aggregate(all=Sum('weight')).get('all')
        sum_all_wool_items = queryset.aggregate(all_item=Sum('wool_count_item')).get('all_item')
        sum_weight = queryset.aggregate(out=Sum('weight_after_loss')).get('out')
    else:
        sum_all_weight = 0
        sum_weight = 0
        sum_all_wool_items = 0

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
        'queryset': queryset,
        'sum_all_weight': sum_all_weight,
        'sum_weight': sum_weight,
        'sum_all_wool_items': sum_all_wool_items,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'from_date': request.GET.get('from_date'),
        'to_date': request.GET.get('to_date'),
        'factory': factory,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Factory_Reports/print_outside.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def PrintWoolReturned(request, pk):
    factory = Factory.objects.get(id=pk)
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

    queryset = WoolReturn.objects.filter(factory_name=pk).order_by('-date', '-id')
    if request.GET.get('from_date'):
        queryset = queryset.filter(date__gte=request.GET.get('from_date'))
    if request.GET.get('to_date'):
        queryset = queryset.filter(date__lte=request.GET.get('to_date'))

    if queryset:
        total_weight = queryset.aggregate(wool_return_weight=Sum('wool_return_weight')).get('wool_return_weight')
    else:
        total_weight = 0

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
        'queryset_returned_wool': queryset,
        'total_weight': total_weight,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'from_date': request.GET.get('from_date'),
        'to_date': request.GET.get('to_date'),
        'factory': factory,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Factory_Reports/print_wool_returned.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def PrintInside(request, pk):
    factory = Factory.objects.get(id=pk)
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

    queryset = FactoryInSide.objects.filter(factory=pk).order_by('-date', '-id')
    if request.GET.get('from_date'):
        queryset = queryset.filter(date__gte=request.GET.get('from_date'))
    if request.GET.get('to_date'):
        queryset = queryset.filter(date__lte=request.GET.get('to_date'))

    if queryset:
        prods = queryset.aggregate(product=Count('product', distinct=True)).get('product')
        weight = queryset.aggregate(weight=Sum('weight')).get('weight')
        sum_weight = queryset.aggregate(out=Sum('total_account')).get('out')
        sum_count = queryset.aggregate(count=Sum('product_count')).get('count')
        sum_hours = queryset.aggregate(hour=Sum('hour_count')).get('hour')
    else:
        prods = 0
        weight = 0
        sum_weight = 0
        sum_count = 0
        sum_hours = 0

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
        'queryset': queryset,
        'sum_weight': sum_weight,
        'sum_count': sum_count,
        'sum_hours': sum_hours,
        'prods': prods,
        'weight': weight,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'from_date': request.GET.get('from_date'),
        'to_date': request.GET.get('to_date'),
        'factory': factory,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Factory_Reports/print_inside.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def PrintReturned(request, pk):
    factory = Factory.objects.get(id=pk)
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

    queryset = FactoryReturned.objects.filter(factory=pk).order_by('-date', '-id')
    if request.GET.get('from_date'):
        queryset = queryset.filter(date__gte=request.GET.get('from_date'))
    if request.GET.get('to_date'):
        queryset = queryset.filter(date__lte=request.GET.get('to_date'))

    if queryset:
        item_count = queryset.aggregate(item=Sum('item_count')).get('item')
        count_returned = queryset.aggregate(price=Sum('total_price')).get('price')
        model_item = queryset.aggregate(product=Count('product', distinct=True)).get('product')
    else:
        item_count = 0
        count_returned = 0
        model_item = 0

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
        'queryset': queryset,
        'count_returned': count_returned,
        'item_count': item_count,
        'model_item': model_item,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'from_date': request.GET.get('from_date'),
        'to_date': request.GET.get('to_date'),
        'factory': factory,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Factory_Reports/print_returned.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def PrintPayment(request,pk):
    factory = Factory.objects.get(id=pk)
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

    # print(request.GET.get('from_date'))
    # print(request.GET.get('to_date'))

    queryset = Payment.objects.filter(factory=pk).order_by('-date', '-id')
    if request.GET.get('from_date'):
        queryset = queryset.filter(date__gte=request.GET.get('from_date'))
    if request.GET.get('to_date'):
        queryset = queryset.filter(date__lte=request.GET.get('to_date'))

    if queryset:
        count_price = queryset.aggregate(price=Sum('price')).get('price')
    else:
        count_price = 0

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
        'queryset':queryset,
        'count_price': count_price,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'from_date': request.GET.get('from_date'),
        'to_date': request.GET.get('to_date'),
        'factory':factory,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Factory_Reports/print_payment.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def PrintAll(request, pk):
    factory = Factory.objects.get(id=pk)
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

    inside = FactoryInSide.objects.filter(factory=pk)
    returned = FactoryReturned.objects.filter(factory=pk)
    if returned:
        sum_returned_total = returned.aggregate(returned=Sum('total_price')).get('returned')
        sum_returned_count = returned.aggregate(returned=Sum('item_count')).get('returned')
    else:
        sum_returned_total = 0
        sum_returned_count = 0
    if inside:
        sum_in_weight = inside.aggregate(weight=Sum('weight')).get('weight')
        sum_in_total = inside.aggregate(total=Sum('total_account')).get('total')
        # sum_in_total = sum_in_total - sum_returned_total
        sum_product_count = inside.aggregate(count=Sum('product_count')).get('count')
        sum_hours = inside.aggregate(hour=Sum('hour_count')).get('hour')
        count_models = inside.aggregate(models=Count('product', distinct=True)).get('models')

        sum_hours = "{:.2f}".format(sum_hours).split('.')
        only_hours = int(sum_hours[0])
        only_minutes = int(sum_hours[1])
        if int(only_minutes) > 0:
            hours = int(only_minutes) // 60
            minutes = int(only_minutes) % 60
        else:
            hours = 0
            minutes = 0
        sum_hours = only_hours + hours
        sum_minutes = minutes
    else:
        sum_in_weight = 0
        sum_in_total = 0
        sum_product_count = 0
        sum_hours = 0
        sum_minutes = 0
        count_models = 0

    outside = FactoryOutSide.objects.filter(factory=pk)
    if outside:
        sum_out_weight = outside.aggregate(out=Sum('weight_after_loss')).get('out')
    else:
        sum_out_weight = 0

    payment = Payment.objects.filter(factory=pk)
    if payment:
        sum_out_total = payment.aggregate(price=Sum('price')).get('price')
    else:
        sum_out_total = 0

    queryset_returned_wool = WoolReturn.objects.filter(factory_name=pk)
    if queryset_returned_wool:
        sum_weight_return = queryset_returned_wool.aggregate(weight=Sum('wool_return_weight')).get('weight')
    else:
        sum_weight_return = 0

    sum_weight_return_after = sum_out_weight - sum_weight_return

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
        'sum_weight_return':sum_weight_return,
        'sum_weight_return_after':sum_weight_return_after,
        'sum_in_weight': sum_in_weight,
        'sum_in_total': sum_in_total,
        'sum_returned_total': sum_returned_total,
        'sum_returned_count': sum_returned_count,
        'sum_product_count': sum_product_count,
        'sum_hours': sum_hours,
        'sum_minutes': sum_minutes,
        'count_models': count_models,
        'sum_out_weight': sum_out_weight,
        'sum_out_total': sum_out_total,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'factory': factory,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Factory_Reports/print_factory_details.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def FactoryOutSide_color_filter(request):
    # old color / quantities op
    # e = request.GET.get('e')
    # wool_color_objects_var = 0
    # if e:
    #     wool_object = Wool.objects.get(id=int(e))
    #     wool_color_objects = WoolColor.objects.filter(wool__id=wool_object.id).values('color__id', 'color__color_name').annotate(wcount=Sum('count'), qcount=Sum('weight'))
    #     if wool_color_objects:
    #         wool_color_objects_var = list(wool_color_objects)
    # data = json.dumps({
    #     'wool_color_objects': wool_color_objects_var,
    # })
    # return HttpResponse(data, content_type='application/json')

    if request.is_ajax():
        colors = '-1'
        wool_id = request.GET.get('wool_id')
        if wool_id:
            wool_id = int(request.GET.get('wool_id'))

            qs = WoolColor.objects.filter(wool__id=wool_id) \
                .values('color__id', 'color__color_name') \
                .annotate(
                wcount=Sum('count'),
                qcount=Sum('weight')
            )

            exclude_color = request.GET.get('exclude_color')

            if exclude_color:
                exclude_color = int(exclude_color)

                qs = qs.filter(
                    Q(qcount__gt=0) |
                    Q(color__id=exclude_color)
                )
            else:
                qs = qs.exclude(qcount=0)

            deleted_colors = Color.objects.filter(deleted=True).values_list('id', flat=True)
            qs = qs.exclude(color__id__in=deleted_colors)

            colors = list(qs)

            if not colors:
                colors = '0'

        data = {
            'colors': colors,
        }
        return JsonResponse(data)


def get_product_weight_time(request):
    e = request.GET.get('e')
    if e:
        product = Product.objects.get(id=int(e))
    else:
        product = None
    if product and product.weight:
        weight = product.weight
    else:
        weight = 0.0
    if product and product.time:
        time = product.time
    else:
        time = 0.0
    data = json.dumps({
        'prod_weight': weight,
        'prod_time': time,
    })
    return HttpResponse(data, content_type='application/json')


def UpdateFactoryOutsideLoss(request, pk):
    new_percent_loss = request.POST.get('new_percent_loss')
    outsides = FactoryOutSide.objects.filter(factory__id=pk)
    for outside in outsides:
        outside.percent_loss = new_percent_loss
        outside.weight_after_loss = (float(outside.weight) - (float(outside.weight) * float(outside.percent_loss)) / 100)
        outside.save(update_fields=['percent_loss', 'weight_after_loss'])
    messages.success(request, "تم تحديث نسبة الهالك بنجاح", extra_tags="success")
    return redirect('Factories:FactoryDetails', pk=pk)


def UpdateFactoryHourPrice(request, pk):
    new_hour_price = request.POST.get('new_hour_price_input')
    factory_inside_objects = FactoryInSide.objects.filter(factory__id=pk)
    for inside_object in factory_inside_objects:
        hour_count = inside_object.product_count * inside_object.product_time / 60
        inside_object.hour_price = new_hour_price
        total = "{:.2f}".format(float(new_hour_price) * float(hour_count))
        inside_object.total_account = total
        inside_object.save(update_fields=['hour_price', 'total_account'])
    messages.success(request, "تم تحديث سعر الساعه بنجاح", extra_tags="success")
    return redirect('Factories:FactoryDetails', pk=pk)


############################################################


CHEQUE_PAYMENT_MESSAGE = "هذه الدفعة مسجلة من شيك، عدّلها من صفحة الشيك"


class SupplierList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Supplier
    paginate_by = 12
    template_name = 'Supplier/supplier_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=False, type=int(self.kwargs['type'])).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['type'] = self.kwargs['type']
        context['count'] = self.model.objects.filter(deleted=False, type=int(self.kwargs['type'])).count()
        return context


class SupplierTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Supplier
    paginate_by = 12
    template_name = 'Supplier/supplier_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=True, type=int(self.kwargs['type'])).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'trash'
        context['type'] = self.kwargs['type']
        context['count'] = self.model.objects.filter(deleted=True, type=int(self.kwargs['type'])).count()
        return context


class SupplierCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = Supplier
    form_class = SupplierForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.kwargs['type'] == 1:
            context['title'] = 'اضافة مورد جديد'
        else:
            context['title'] = 'اضافة مستورد جديد'
        context['message'] = 'create'
        context['action_url'] = reverse_lazy('Factories:SupplierCreate', kwargs={'type': self.kwargs['type']})
        return context

    def form_valid(self, form):
        form.save()
        obj = form.save(commit=False)
        myform = Supplier.objects.get(id=obj.id)
        myform.type = int(self.kwargs['type'])
        myform.save()
        return redirect(self.get_success_url())

    def get_success_url(self):
        if self.kwargs['type'] == 1:
            messages.success(self.request, "تم اضافة مورد جديد بنجاح", extra_tags="success")
        else:
            messages.success(self.request, "تم اضافة مستورد جديد بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class SupplierUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Supplier
    form_class = SupplierForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.type == 1:
            context['title'] = 'تعديل بيانات المورد: ' + str(self.object)
        else:
            context['title'] = 'تعديل بيانات المستورد: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Factories:SupplierUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self, **kwargs):
        if self.object.type == 1:
            messages.success(self.request, "تم تعديل بيانات المورد: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        else:
            messages.success(self.request, "تم تعديل بيانات المستورد: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        return reverse('Factories:SupplierList', kwargs={'type': self.object.type})


class SupplierDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Supplier
    form_class = SupplierDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Factories:SupplierList', kwargs={'type': self.object.type})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.type == 1:
            context['title'] = 'حذف مؤقت للمورد: ' + str(self.object)
        else:
            context['title'] = 'حذف مؤقت للمستورد: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Factories:SupplierDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        if supplier_account(self.object)[2]:
            messages.error(self.request, "لا يمكن حذف «%s» وله رصيد غير مسدد" % self.object, extra_tags="danger")
            return redirect(self.get_success_url())
        if self.object.type == 1:
            messages.success(self.request, " تم حذف المورد: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        else:
            messages.success(self.request, " تم حذف المستورد: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        myform = Supplier.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        return redirect(self.get_success_url())


class SupplierRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Supplier
    form_class = SupplierDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Factories:SupplierTrashList', kwargs={'type': self.object.type})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.type == 1:
            context['title'] = 'استرجاع المورد: ' + str(self.object)
        else:
            context['title'] = 'استرجاع المستورد: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Factories:SupplierRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        if self.object.type == 1:
            messages.success(self.request, " تم استرجاع المورد: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        else:
            messages.success(self.request, " تم استرجاع المستورد: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        myform = Supplier.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        return redirect(self.get_success_url())


class SupplierSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Supplier
    form_class = SupplierDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Factories:SupplierTrashList', kwargs={'type': self.object.type})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.type == 1:
            context['title'] = 'حذف نهائي للمورد: ' + str(self.object)
        else:
            context['title'] = 'حذف نهائي للمستورد: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Factories:SupplierSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Supplier.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            if self.object.type == 1:
                messages.success(self.request, " تم حذف المورد: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")
            else:
                messages.success(self.request, " تم حذف المستورد: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            if self.object.type == 1:
                messages.error(
                    self.request,
                    "خطأ أثناء الحذف: لا يمكن حذف المورد: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                    extra_tags="danger"
                )
            else:
                messages.error(
                    self.request,
                    "خطأ أثناء الحذف: لا يمكن حذف المستورد: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                    extra_tags="danger"
                )
        return redirect(self.get_success_url())


@login_required(login_url='/auth/login/')
def SupplierQuantityDetail(request, pk):
    supplier = Supplier.objects.get(id=pk)
    quantity = SupplierQuantity.objects.filter(supplier=supplier)
    quantity_prods = quantity.values_list('product__name', flat=True).distinct()

    form = SupplierQuantityForm(supplier=supplier)

    action_url = reverse_lazy('Factories:AddSupplierQuantity', kwargs={'pk': supplier.id})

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

    goods, paid, remaining = supplier_account(supplier)
    context = {
        'supplier': supplier,
        'goods': goods, 'paid': paid, 'remaining': remaining,
        'quantity': quantity,
        'quantity_prods': quantity_prods,
        'form': form,
        'action_url': action_url,
        'system_info': system_info,
        'date': datetime.now().date(),
    }
    return render(request, 'Supplier/supplier_qunatity.html', context)


@login_required(login_url='/auth/login/')
def AddSupplierQuantity(request, pk):
    supplier = Supplier.objects.get(id=pk)
    form = SupplierQuantityForm(request.POST or None, supplier=supplier)

    if supplier.deleted:
        messages.error(request, "لا يمكن الإضافة: الحساب موجود في سلة المهملات", extra_tags="danger")
    elif form.is_valid():
        obj = form.save(commit=False)
        obj.supplier = supplier
        obj.admin = request.user
        obj.save()
        messages.success(request, " تم اضافة كمية جديدة بنجاح ", extra_tags="success")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error, extra_tags="danger")

    return redirect('Factories:SupplierQuantity', pk=supplier.id)


@login_required(login_url='/auth/login/')
def supplier_stock(request, pk):
    """Colours that can be chosen for one product on this supplier's page."""
    supplier = get_object_or_404(Supplier, id=pk)
    item = request.GET.get('item', '')
    if not item.isdigit():
        return JsonResponse({'options': []})
    product = get_object_or_404(Product, id=item)
    if supplier.type == 2:
        options = stock.stock_options(product)
    else:
        options = [('', 'بدون لون')] + list(
            Color.objects.filter(deleted=False).order_by('color_name').values_list('id', 'color_name'))
    return JsonResponse({'options': [{'id': i, 'label': label} for i, label in options]})


class SupplierQuantityUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = SupplierQuantity
    form_class = SupplierQuantityForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل كمية: ' + str(self.object.supplier.get_type_display()) + ': ' + str(self.object.supplier)
        context['action_url'] = reverse_lazy('Factories:SupplierQuantityUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'SupplierQuantityUpdate'
        return context

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        line = form.stored
        if form.supplier.type == 2 and line.product:
            form.fields['product'].queryset = Product.objects.filter(id=line.product_id)
            form.fields['color'].widget.choices = stock.stock_options(line.product, keep=line.color_id, own=line)
        return form

    def form_invalid(self, form):
        for errors in form.errors.values():
            for error in errors:
                messages.error(self.request, error, extra_tags="danger")
        return redirect('Factories:SupplierQuantity', pk=form.supplier.id)

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.supplier.deleted:
            if obj.supplier.type == 1:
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
                            المورد المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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
            else:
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
                            المستورد المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.product.deleted:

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

    def form_valid(self, form):
        self.object = form.save(commit=False)
        self.object.admin = self.request.user
        self.object.save()

        messages.success(self.request, "تم تعديل كمية: " + str(self.object.supplier.get_type_display()) + ': ' + str(self.object.supplier) + " ، بنجاح", extra_tags="success")

        return redirect(
            'Factories:SupplierQuantity',
            pk=self.object.supplier.id
        )


@login_required(login_url='/auth/login/')
def DelSupplierQuantity(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    quant = SupplierQuantity.objects.get(id=pk)
    id = quant.supplier.id
    messages.success(request, "تم حذف كمية: " + str(quant.supplier.get_type_display()) + ': ' + str(quant.supplier) + " ، بنجاح", extra_tags="success")
    quant.delete()
    return redirect('Factories:SupplierQuantity', pk=id)


@login_required(login_url='/auth/login/')
def SupplierPaymentDetail(request, pk):
    supplier = Supplier.objects.get(id=pk)
    payment = SupplierPayment.objects.filter(supplier=supplier)

    form = SupplierPaymentForm()
    form.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
    action_url = reverse_lazy('Factories:AddSupplierPayment', kwargs={'pk': supplier.id})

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

    by_cheque = cheques_for_payments([p.pk for p in payment], SupplierPayment)
    for row in payment:
        row.cheque = by_cheque.get(row.pk)

    goods, paid, remaining = supplier_account(supplier)
    context = {
        'supplier': supplier,
        'payment': payment,
        'goods': goods, 'paid': paid, 'remaining': remaining,
        'form': form,
        'action_url': action_url,
        'system_info': system_info,
        'date': datetime.now().date(),
    }
    return render(request, 'Supplier/supplier_payment.html', context)


@login_required(login_url='/auth/login/')
def AddSupplierPayment(request, pk):
    supplier = Supplier.objects.get(id=pk)
    form = SupplierPaymentForm(request.POST or None)
    if form.is_valid():
        try:
            obj = form.save(commit=False)
            obj.supplier = supplier
            obj.admin = request.user
            obj.save()
            messages.success(request, " تم اضافة دفعة جديدة بنجاح ", extra_tags="success")
        except ValidationError as e:
            messages.error(request, " حدث خطأ أثناء اضافة الدفعة، حاول مرة أخري| " + e.message, extra_tags="danger")
        except Exception as e:
            messages.error(request, " حدث خطأ أثناء اضافة الدفعة، حاول مرة أخري| " + str(e), extra_tags="danger")
    else:
        messages.error(request, " حدث خطأ أثناء اضافة الدفعة، حاول مرة أخري ", extra_tags="danger")
    return redirect('Factories:SupplierPayment', pk=supplier.id)


class SupplierPaymentUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = SupplierPayment
    form_class = SupplierPaymentForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل دفعة: ' + str(self.object.supplier.get_type_display()) + ': ' + str(self.object.supplier)
        context['action_url'] = reverse_lazy('Factories:SupplierPaymentUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'SupplierPaymentUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.supplier.deleted:
            if obj.supplier.type == 1:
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
                            المورد المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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
            else:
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
                            المستورد المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif cheques_for_payments([obj.pk], SupplierPayment):
            messages.error(request, CHEQUE_PAYMENT_MESSAGE, extra_tags="danger")
            return redirect('Factories:SupplierPayment', pk=obj.supplier_id)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            self.object = form.save(commit=False)
            self.object.admin = self.request.user
            self.object.save()

            messages.success(
                self.request,
                "تم تعديل دفعة: " + str(self.object.supplier.get_type_display()) + ': ' + str(self.object.supplier) + " ، بنجاح",
                extra_tags="success"
            )

            return redirect(
                'Factories:SupplierPayment',
                pk=self.object.supplier.id
            )

        except ValidationError as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل الدفعة، حاول مرة أخري | " + e.message,
                extra_tags="danger"
            )

        except Exception as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل الدفعة، حاول مرة أخري | " + str(e),
                extra_tags="danger"
            )

        return redirect(
            'Factories:SupplierPayment',
            pk=self.object.supplier.id
        )

    def form_invalid(self, form):
        messages.error(
            self.request,
            "حدث خطأ أثناء تعديل الدفعة، حاول مرة أخري",
            extra_tags="danger"
        )
        # return super().form_invalid(form)
        return redirect(
            'Factories:SupplierPayment',
            pk=self.object.supplier.id
        )


@login_required(login_url='/auth/login/')
def DelSupplierPayment(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    pay = SupplierPayment.objects.get(id=pk)
    id = pay.supplier.id
    if cheques_for_payments([pay.pk], SupplierPayment):
        messages.error(request, CHEQUE_PAYMENT_MESSAGE, extra_tags="danger")
        return redirect('Factories:SupplierPayment', pk=id)
    try:
        messages.success(
            request, "تم حذف دفعة: " + str(pay.supplier.get_type_display()) + ': ' + str(pay.supplier) + " ، بنجاح",
            extra_tags="success"
        )
        pay.delete()
    except ValidationError as e:
        messages.error(request, " حدث خطأ أثناء حذف الدفعة، حاول مرة أخري | " + e.message, extra_tags="danger")
    except Exception as e:
        messages.error(request, " حدث خطأ أثناء حذف الدفعة، حاول مرة أخري | " + str(e), extra_tags="danger")
    return redirect('Factories:SupplierPayment', pk=id)


@login_required(login_url='/auth/login/')
def PrintSupplierAll(request, pk):
    supplier = Supplier.objects.get(id=pk)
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

    quantity = SupplierQuantity.objects.filter(supplier=supplier)
    if quantity:
        count = quantity.aggregate(count=Sum('product_count')).get('count')
        account = quantity.aggregate(account=Sum('total_account')).get('account')
    else:
        count = 0
        account = 0

    payment = SupplierPayment.objects.filter(supplier=supplier)
    if payment:
        total = payment.aggregate(total=Sum('value')).get('total')
    else:
        total = 0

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
        'quantity': quantity,
        'count': count,
        'account': account,
        'payment': payment,
        'total': total,
        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'supplier': supplier,
        'default_icon': default_icon,
    }
    html_string = render_to_string('Supplier_Reports/print_supplier_details.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="treasury_report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


'''
class ProductQuantityInsideCreate(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Product
    form_class = ProductQuantityInsideForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة كمية للمنتج: ' + str(self.object)
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Products:ProductQuantityInsideCreate', kwargs={'pk': self.kwargs['pk']})
        return context

    def form_valid(self, form):
        myform = Product.objects.get(id=self.kwargs['pk'])
        myform.quantity += int(form.cleaned_data.get("product_count"))
        myform.save()
        
        obj = ProductQuantityInside()
        obj.date = form.cleaned_data.get("date")
        obj.product_item = myform
        obj.factory_item = form.cleaned_data.get("factory_item")
        obj.product_count = form.cleaned_data.get("product_count")
        obj.product_color = form.cleaned_data.get("product_color")
        obj.created_user = self.request.user
        obj.save()
        return redirect(self.get_success_url())

    def get_success_url(self):
        messages.success(self.request,  "تم اضافة كمية للمنتج " + str(Product.objects.get(id=self.kwargs['pk']).name) + " بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url
'''

        
def ProductQuantityInsideCreate(request, pk):
    product = Product.objects.get(id=pk)
    form = ProductQuantityInsideForm(request.POST or None)    
    if form.is_valid():
        obj = form.save(commit=False)
        obj.product_item = product
        obj.date = form.cleaned_data.get("date")
        obj.factory_item = form.cleaned_data.get("factory_item")
        obj.product_count = form.cleaned_data.get("product_count")
        obj.product_color = form.cleaned_data.get("product_color")
        obj.created_user = request.user
        obj.save()
        messages.success(request, " تم اضافة كمية جديدة بنجاح ", extra_tags="success")
    else:
        messages.error(request, " حدث خطأ أثناء اضافة الكمية ", extra_tags="danger")
    return redirect('Products:ProductDetails', pk=product.id)        


class ProductQuantityInsideUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ProductQuantityInside
    form_class = ProductQuantityInsideForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل كمية للمنتج: ' + str(self.object.product_item)
        context['action_url'] = reverse_lazy('Factories:ProductQuantityInsideUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'ProductQuantityInsideUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.factory_item.deleted:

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
                        المصنع المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.product_item.deleted:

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

        elif obj.product_color.deleted:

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
                        اللون المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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
        self.object = form.save(commit=False)
        self.object.created_user = self.request.user
        self.object.save()

        messages.success(self.request, "تم تعديل كمية للمنتج: " + str(self.object.product_item) + " ، بنجاح", extra_tags="success")

        return HttpResponseRedirect(
            reverse(
                'Products:ProductDetails',
                kwargs={'pk': self.object.product_item.id}
            ) + '#SpProductFactories'
        )


def DelProductQuantity(request, pk):
    qn = ProductQuantityInside.objects.get(id=pk)
    product_id = qn.product_item.id
    messages.success(request, "تم حذف كمية للمنتج: " + str(qn.product_item) + " ، بنجاح", extra_tags="success")
    qn.delete()
    return redirect('Products:ProductDetails', pk=product_id)


