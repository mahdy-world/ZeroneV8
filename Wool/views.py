import datetime
import json
from django.db.models.aggregates import Sum, Count
from django.http import HttpResponse, JsonResponse, HttpResponseRedirect
from django.shortcuts import redirect, render, get_object_or_404
from django.urls import reverse, reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import *
from Core.models import SystemInformation
from .forms import *
from django.contrib import messages
import weasyprint
from django.template.loader import render_to_string
from datetime import datetime
import base64
import os
from django.conf import settings
from Factories.models import FactoryOutSide
from django.core.exceptions import ValidationError
from Treasury.models import Treasury
from django.db.models.deletion import ProtectedError
from django.utils.dateparse import parse_date
# Create your views here.


class WoolList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Wool
    paginate_by = 12
    template_name = 'Wool/wool_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=False).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class WoolTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Wool
    paginate_by = 12
    template_name = 'Wool/wool_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=True).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'trash'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class WoolCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = Wool
    form_class = WoolForm
    template_name = 'forms/form_template.html'
    success_url = reverse_lazy('Wool:WoolList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة خامة جديدة'
        context['message'] = 'create'
        context['action_url'] = reverse_lazy('Wool:WoolCreate')
        return context

    def get_success_url(self):
        messages.success(self.request, "تم اضافة خامة جديدة بنجاح", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class WoolUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Wool
    form_class = WoolForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات الخامة: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Wool:WoolUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self, **kwargs):
        messages.success(self.request, " تم تعديل بيانات الخامة: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return reverse('Wool:WoolList')


class WoolDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Wool
    form_class = WoolDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:WoolList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للخامة: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Wool:WoolDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Wool.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف الخامة: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class WoolRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Wool
    form_class = WoolDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:WoolTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع الخامة: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Wool:WoolRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Wool.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع الخامة: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class WoolSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Wool
    form_class = WoolDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:WoolTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للخامة: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Wool:WoolSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Wool.objects.get(id=self.kwargs['pk'])
            my_form.delete()
            messages.success(self.request, " تم حذف الخامة: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف الخامة: " + str(self.object) + " ، لأنها مرتبطة بعمليات مهمة في النظام ",
                extra_tags="danger"
            )

        return redirect(self.get_success_url())


def WoolDetails(request, pk):
    wool_object = Wool.objects.get(id=pk)
    wool_color_objects = WoolColor.objects.filter(wool__id=wool_object.id, weight__gt=0).values('color__color_name', 'color__color_hex_code', 'color__deleted').annotate(wcount=Sum('count'), qcount=Sum('weight'))
    has_deleted_color = wool_color_objects.filter(color__deleted=True).exists()
    quantity = WoolSupplierQuantity.objects.filter(wool=wool_object)

    # wool_color_filter = Color.objects.all()
    # wool_objects_supplier = WoolSupplier.objects.all()

    wool_invs = list(quantity.values_list('wool_invoice_number', flat=True).exclude(wool_invoice_number=None).distinct())
    wool_colors = quantity.values_list('wool_color__color_name', flat=True).distinct()
    wool_suppliers = quantity.values_list('supplier__name', flat=True).distinct()
    wool_types_ids = quantity.values_list('wool__wool_type', flat=True).distinct()
    wool_type_dict = dict(WOOL_TYPE)
    wool_types = [wool_type_dict.get(w) for w in wool_types_ids]

    quantity = quantity.order_by('-id')

    wool_outside = FactoryOutSide.objects.filter(wool=wool_object)
    wool_outside_factories = wool_outside.values_list('factory__name', flat=True).distinct()
    wool_outside_colors = wool_outside.values_list('color__color_name', flat=True).distinct()
    wool_outside = wool_outside.order_by('-date', '-id')

    wool_returned = WoolReturn.objects.filter(wool_name=wool_object)
    wool_returned_factories = wool_returned.values_list('factory_name__name', flat=True).distinct()
    wool_returned_colors = wool_returned.values_list('wool_retuern_color__color_name', flat=True).distinct()
    wool_returned = wool_returned.order_by('-date', '-id')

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

    inside_form = WoolQuantityForm()
    # action_url = reverse_lazy('Wool:AddWoolSupplierQuantity', kwargs={'pk': supplier.id})
    action_url = reverse_lazy('Wool:AddWoolQuantity', kwargs={'pk': wool_object.id})

    totals = {
        'stock_weight': sum(c['qcount'] or 0 for c in wool_color_objects),
        'stock_count': sum(c['wcount'] or 0 for c in wool_color_objects),
        'in_weight': quantity.aggregate(s=Sum('wool_weight'))['s'] or 0,
        'out_weight': wool_outside.aggregate(s=Sum('weight'))['s'] or 0,
        'return_weight': wool_returned.aggregate(s=Sum('wool_return_weight'))['s'] or 0,
    }

    context = {
        'totals': totals,
        'wool_color_objects':wool_color_objects, 
        'has_deleted_color':has_deleted_color,
        'system_info': system_info,
        'date': datetime.now().date(),
        'wool_object': wool_object,
        'inside_form': inside_form,
        'action_url': action_url,
        'quantity': quantity,
        'wool_invs': wool_invs,
        'wool_colors': wool_colors,
        'wool_suppliers': wool_suppliers,
        'wool_types': wool_types,
        'wool_outside': wool_outside,
        'wool_outside_factories': wool_outside_factories,
        'wool_outside_colors': wool_outside_colors,
        'wool_returned': wool_returned,
        'wool_returned_factories': wool_returned_factories,
        'wool_returned_colors': wool_returned_colors,
    }
    return render(request, 'Wool/wool_details.html', context)


def GetWoolSupplierInvoices(request):

    date_value = request.GET.get('date')
    supplier_id = request.GET.get('supplier')

    # لا يوجد تاريخ أو مورد
    if not date_value or not supplier_id:
        return JsonResponse({
            'invoices': []
        })

    # تحويل التاريخ
    selected_date = parse_date(date_value)

    if not selected_date:
        return JsonResponse({
            'invoices': []
        }, status=400)

    # جلب الفواتير الموجودة لنفس المورد ونفس التاريخ
    invoices = list(
        WoolSupplierQuantity.objects.filter(
            date=selected_date,
            supplier_id=supplier_id
        )
        .exclude(wool_invoice_number__isnull=True)
        .exclude(wool_invoice_number='')
        .values_list(
            'wool_invoice_number',
            flat=True
        )
        .distinct()
    )

    # ترتيب الفواتير من الأحدث إلى الأقدم
    def invoice_sequence(wool_invoice_number):

        try:
            return int(
                wool_invoice_number.rsplit('-', 1)[1]
            )

        except (ValueError, IndexError):
            return -1

    invoices.sort(
        key=invoice_sequence,
        reverse=True
    )

    return JsonResponse({
        'invoices': invoices
    })


def generate_wool_invoice_number(supplier_id, selected_date):

    prefix = (
        f"SUP{supplier_id}-"
        f"{selected_date.strftime('%Y%m%d')}-"
    )

    invoices = WoolSupplierQuantity.objects.filter(
        supplier_id=supplier_id,
        date=selected_date,
        wool_invoice_number__startswith=prefix
    ).values_list(
        'wool_invoice_number',
        flat=True
    )

    max_number = 0

    for wool_invoice_number in invoices:

        try:

            number = int(
                wool_invoice_number.rsplit('-', 1)[1]
            )

            if number > max_number:
                max_number = number

        except (ValueError, IndexError):
            continue

    next_number = max_number + 1

    return f"{prefix}{next_number:03d}"


def GetWoolInvoicesBySupplier(request, pk):

    supplier_name = request.GET.get('supplier')

    wool_object = Wool.objects.get(id=pk)

    quantity = WoolSupplierQuantity.objects.filter(
        wool=wool_object
    )

    # ==========================================
    # إذا كان المورد = عرض الكل
    # ==========================================

    if not supplier_name or supplier_name.strip() == '':

        invoices = (
            quantity
            .exclude(wool_invoice_number__isnull=True)
            .exclude(wool_invoice_number='')
            .values_list(
                'wool_invoice_number',
                flat=True
            )
            .distinct()
        )

    # ==========================================
    # مورد محدد
    # ==========================================

    else:

        invoices = (
            quantity
            .filter(
                supplier__name=supplier_name
            )
            .exclude(wool_invoice_number__isnull=True)
            .exclude(wool_invoice_number='')
            .values_list(
                'wool_invoice_number',
                flat=True
            )
            .distinct()
        )

    invoices = list(invoices)

    # ==========================================
    # ترتيب الفواتير من الأحدث إلى الأقدم
    # ==========================================

    def invoice_number_sort(value):

        try:
            parts = value.rsplit('-', 2)

            invoice_date = parts[1]
            invoice_number = int(parts[2])

            return (
                invoice_date,
                invoice_number
            )

        except (ValueError, IndexError):
            return ('', -1)

    invoices.sort(
        key=invoice_number_sort,
        reverse=True
    )

    return JsonResponse({
        'invoices': invoices
    })


def AddWoolQuantity(request, pk):
    wool_object = Wool.objects.get(id=pk)
    form = WoolQuantityForm(request.POST or None)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.wool = wool_object
        obj.admin = request.user

        # ==========================================
        # رقم الفاتورة
        # ==========================================

        wool_invoice_number = form.cleaned_data.get(
            'wool_invoice_number'
        )

        if not wool_invoice_number:
            messages.error(
                request,
                "من فضلك اختر الفاتورة",
                extra_tags="danger"
            )

            # return redirect(
            #     'Wool:WoolDetails',
            #     pk=wool_object.id
            # )

            return redirect(
                reverse(
                    'Wool:WoolDetails',
                    kwargs={'pk': wool_object.id}
                ) + '#inside_wool'
            )

        # ==========================================
        # فاتورة جديدة
        # ==========================================

        if wool_invoice_number == '__new__':

            obj.wool_invoice_number = generate_wool_invoice_number(
                supplier_id=obj.supplier_id,
                selected_date=obj.date
            )

        # ==========================================
        # فاتورة موجودة
        # ==========================================

        else:

            invoice_exists = WoolSupplierQuantity.objects.filter(
                date=obj.date,
                supplier_id=obj.supplier_id,
                wool_invoice_number=wool_invoice_number
            ).exists()

            if not invoice_exists:
                messages.error(
                    request,
                    "الفاتورة المختارة غير صحيحة لهذا المورد والتاريخ",
                    extra_tags="danger"
                )

                # return redirect(
                #     'Wool:WoolDetails',
                #     pk=wool_object.id
                # )

                return redirect(
                    reverse(
                        'Wool:WoolDetails',
                        kwargs={'pk': wool_object.id}
                    ) + '#inside_wool'
                )

            obj.wool_invoice_number = wool_invoice_number

        # filter woolcolor object based on data from user 
        wool_color_object = WoolColor.objects.filter(wool=wool_object, color=form.cleaned_data['wool_color'])
        # return just id's for woolcolor object using values_list method
        wool_color_object_id =  wool_color_object.values_list('id', flat=True)
        # check if found id's or not 
        if wool_color_object_id:
            # convert queryset to list 
            wool_color_object_id_list = list(wool_color_object_id)
            # get object using id 
            color_wool_id = WoolColor.objects.get(id=wool_color_object_id_list[0]) 
            # check if id not = none and update data for color 
            if color_wool_id != None:
                # print(wool_color_object_id)
                color_wool_id.count += form.cleaned_data['wool_item_count']
                color_wool_id.weight += form.cleaned_data['wool_weight']
                color_wool_id.save()
        else:
            wool_color_object = WoolColor()
            wool_color_object.wool = wool_object
            wool_color_object.color = form.cleaned_data['wool_color']
            wool_color_object.count = form.cleaned_data['wool_item_count']
            wool_color_object.weight = form.cleaned_data['wool_weight']
            wool_color_object.save()
        
        obj.save()

        messages.success(request, " تم اضافة كمية جديدة للخامة: " + str(obj.wool) + " ، من تاجر الخامات: " + str(obj.supplier) + ' ، بنجاح ', extra_tags="success")
    else:
        messages.error(request, " حدث خطأ أثناء اضافة الكمية، حاول مرة أخري ", extra_tags="danger")

    # return redirect('Wool:WoolDetails', pk=wool_object.id)

    return redirect(
        reverse(
            'Wool:WoolDetails',
            kwargs={'pk': wool_object.id}
        ) + '#inside_wool'
    )


class WoolQuantityUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplierQuantity
    form_class = WoolQuantityForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل كمية للخامة: ' + str(self.object.wool)
        context['action_url'] = reverse_lazy('Wool:WoolQuantityUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'WoolQuantityUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.wool.deleted:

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

        elif obj.supplier.deleted:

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
                        تاجر الخامات المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.wool_color.deleted:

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
        old_obj = WoolSupplierQuantity.objects.get(pk=self.object.pk)

        # ==========================================
        # رقم الفاتورة
        # ==========================================

        wool_invoice_number = form.cleaned_data.get(
            'wool_invoice_number'
        )

        if not wool_invoice_number:
            messages.error(
                self.request,
                "من فضلك اختر الفاتورة",
                extra_tags="danger"
            )

            return HttpResponseRedirect(
                reverse(
                    'Wool:WoolDetails',
                    kwargs={'pk': old_obj.wool.id}
                ) + '#inside_wool'
            )

        # ==========================================
        # فاتورة جديدة
        # ==========================================

        if wool_invoice_number == '__new__':

            new_invoice_number = generate_wool_invoice_number(
                supplier_id=form.cleaned_data['supplier'].id,
                selected_date=form.cleaned_data['date']
            )

            form.instance.wool_invoice_number = new_invoice_number

        # ==========================================
        # فاتورة موجودة
        # ==========================================

        else:

            invoice_exists = WoolSupplierQuantity.objects.filter(
                date=form.cleaned_data['date'],
                supplier_id=form.cleaned_data['supplier'].id,
                wool_invoice_number=wool_invoice_number
            ).exclude(
                pk=old_obj.pk
            ).exists()

            if not invoice_exists:
                messages.error(
                    self.request,
                    "الفاتورة المختارة غير صحيحة لهذا المورد والتاريخ",
                    extra_tags="danger"
                )

                return HttpResponseRedirect(
                    reverse(
                        'Wool:WoolDetails',
                        kwargs={'pk': old_obj.wool.id}
                    ) + '#inside_wool'
                )

            form.instance.wool_invoice_number = wool_invoice_number

        # ==========================================

        old_color_stock = WoolColor.objects.filter(
            wool=old_obj.wool,
            color=old_obj.wool_color
        ).first()

        new_color = form.cleaned_data['wool_color']
        new_count = form.cleaned_data['wool_item_count']
        new_weight = form.cleaned_data['wool_weight']

        # إذا لم يتغير اللون
        if old_obj.wool_color == new_color:

            count_diff = new_count - old_obj.wool_item_count
            weight_diff = new_weight - old_obj.wool_weight

            if old_color_stock:

                if old_color_stock.count + count_diff < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تعديل الكمية لأن جزءاً منها تم صرفه من المخزن",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Wool:WoolDetails',
                            kwargs={'pk': self.object.wool.id}
                        ) + '#inside_wool'
                    )

                if old_color_stock.weight + weight_diff < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تعديل الوزن لأن جزءاً منه تم صرفه من المخزن",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Wool:WoolDetails',
                            kwargs={'pk': self.object.wool.id}
                        ) + '#inside_wool'
                    )

                old_color_stock.count += count_diff
                old_color_stock.weight += weight_diff
                old_color_stock.save()

        # إذا تغير اللون
        else:

            # التحقق من إمكانية خصم الكمية القديمة من اللون القديم
            if old_color_stock:

                if old_color_stock.count - old_obj.wool_item_count < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تغيير اللون لأن جزءاً من الكمية القديمة تم صرفه",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Wool:WoolDetails',
                            kwargs={'pk': self.object.wool.id}
                        ) + '#inside_wool'
                    )

                if old_color_stock.weight - old_obj.wool_weight < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تغيير اللون لأن جزءاً من الوزن القديم تم صرفه",
                        extra_tags="danger"
                    )
                    return HttpResponseRedirect(
                        reverse(
                            'Wool:WoolDetails',
                            kwargs={'pk': self.object.wool.id}
                        ) + '#inside_wool'
                    )

                old_color_stock.count -= old_obj.wool_item_count
                old_color_stock.weight -= old_obj.wool_weight
                old_color_stock.save()

            # إضافة الكمية للون الجديد
            new_color_stock = WoolColor.objects.filter(
                wool=old_obj.wool,
                color=new_color
            ).first()

            if new_color_stock:

                new_color_stock.count += new_count
                new_color_stock.weight += new_weight
                new_color_stock.save()

            else:

                WoolColor.objects.create(
                    wool=old_obj.wool,
                    color=new_color,
                    count=new_count,
                    weight=new_weight
                )

        self.object = form.save(commit=False)
        self.object.admin = self.request.user
        self.object.save()

        messages.success(self.request, " تم تعديل كمية للخامة: " + str(self.object.wool) + " ، من تاجر الخامات: " + str(self.object.supplier) + ' ، بنجاح ', extra_tags="success")

        return HttpResponseRedirect(
            reverse(
                'Wool:WoolDetails',
                kwargs={'pk': self.object.wool.id}
            ) + '#inside_wool'
        )


def DelWoolQuantity(request, pk):
    quant = WoolSupplierQuantity.objects.get(id=pk)
    id = quant.wool.id
    # filter woolcolor object based on data from user 
    wool_color_object = WoolColor.objects.filter(wool=quant.wool, color=quant.wool_color)
    # return just id's for woolcolor object using values_list method
    wool_color_object_id =  wool_color_object.values_list('id', flat=True)
    # check if found id's or not 
    if wool_color_object_id:
        # convert queryset to list 
        wool_color_object_id_list = list(wool_color_object_id)
        # get object using id 
        color_wool_id = WoolColor.objects.get(id=wool_color_object_id_list[0]) 
        # check if id not = none and update data for color 
        if color_wool_id != None:
            # print(wool_color_object_id)
            if color_wool_id.count >= quant.wool_item_count:
                color_wool_id.count -= quant.wool_item_count
                color_wool_id.weight -= quant.wool_weight
                color_wool_id.save()
            else:
                color_wool_id.delete()

    messages.success(request, " تم حذف كمية للخامة: " + str(quant.wool) + " ، من تاجر الخامات: " + str(quant.supplier) + ' ، بنجاح ', extra_tags="success")
    quant.delete()

    return redirect('Wool:WoolDetails', pk=id)


############################################


class WoolSupplierList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = WoolSupplier
    paginate_by = 12
    template_name = 'WoolSupplier/supplier_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=False).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class WoolSupplierTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = WoolSupplier
    paginate_by = 12
    template_name = 'WoolSupplier/supplier_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=True).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'trash'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class WoolSupplierCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = WoolSupplier
    form_class = WoolSupplierForm
    template_name = 'forms/form_template.html'
    success_url = reverse_lazy('Wool:WoolSupplierList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة تاجر خامات جديد'
        context['message'] = 'create'
        context['action_url'] = reverse_lazy('Wool:WoolSupplierCreate')
        return context

    def get_success_url(self):
        messages.success(self.request, "تم اضافة تاجر خامات جديد بنجاح", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class WoolSupplierUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplier
    form_class = WoolSupplierForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات تاجر الخامات: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Wool:WoolSupplierUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self, **kwargs):
        messages.success(self.request, " تم تعديل بيانات تاجر الخامات: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return reverse('Wool:WoolSupplierList')


class WoolSupplierDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplier
    form_class = WoolSupplierDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:WoolSupplierList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت لتاجر الخامات: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Wool:WoolSupplierDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = WoolSupplier.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف تاجر الخامات: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class WoolSupplierRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplier
    form_class = WoolSupplierDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:WoolSupplierTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع تاجر الخامات: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Wool:WoolSupplierRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = WoolSupplier.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع تاجر الخامات: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class WoolSupplierSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplier
    form_class = WoolSupplierDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:WoolSupplierTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي لتاجر الخامات : ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Wool:WoolSupplierSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = WoolSupplier.objects.get(id=self.kwargs['pk'])
            my_form.delete()
            messages.success(self.request, " تم حذف تاجر الخامات: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف تاجر الخامات: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                extra_tags="danger"
            )

        return redirect(self.get_success_url())


def WoolSupplierQuantityDetail(request, pk):
    supplier = WoolSupplier.objects.get(id=pk)
    quantity = WoolSupplierQuantity.objects.filter(supplier=supplier)

    # wool_color = Color.objects.all()
    # wool_objects = Wool.objects.all()

    wool_invs = list(quantity.values_list('wool_invoice_number', flat=True).exclude(wool_invoice_number=None).distinct())
    wool_color = quantity.values_list('wool_color__color_name', flat=True).distinct()
    wool_objects = quantity.values_list('wool__wool_name', flat=True).distinct()

    form = WoolSupplierQuantityForm()

    action_url = reverse_lazy('Wool:AddWoolSupplierQuantity', kwargs={'pk': supplier.id})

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

    totals = quantity.aggregate(count=Sum('wool_item_count'), weight=Sum('wool_weight'), account=Sum('total_account'))

    context = {
        'totals': totals,
        'supplier': supplier,
        'quantity': quantity,
        'form': form,
        'action_url': action_url,
        'system_info': system_info,
        'date': datetime.now().date(),
        'wool_invs': wool_invs,
        'wool_color_objects': wool_color,
        'wool_name': wool_objects
    }
    return render(request, 'WoolSupplier/supplier_qunatity.html', context)


def AddWoolSupplierQuantity(request, pk):
    supplier = WoolSupplier.objects.get(id=pk)
    form = WoolSupplierQuantityForm(request.POST or None)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.supplier = supplier
        obj.admin = request.user

        # ==========================================
        # رقم الفاتورة
        # ==========================================

        wool_invoice_number = form.cleaned_data.get(
            'wool_invoice_number'
        )

        if not wool_invoice_number:
            messages.error(
                request,
                "من فضلك اختر الفاتورة",
                extra_tags="danger"
            )

            return redirect(
                'Wool:WoolSupplierQuantity',
                pk=supplier.id
            )

        # ==========================================
        # فاتورة جديدة
        # ==========================================

        if wool_invoice_number == '__new__':

            obj.wool_invoice_number = generate_wool_invoice_number(
                supplier_id=obj.supplier_id,
                selected_date=obj.date
            )

        # ==========================================
        # فاتورة موجودة
        # ==========================================

        else:

            invoice_exists = WoolSupplierQuantity.objects.filter(
                date=obj.date,
                supplier_id=obj.supplier_id,
                wool_invoice_number=wool_invoice_number
            ).exists()

            if not invoice_exists:
                messages.error(
                    request,
                    "الفاتورة المختارة غير صحيحة لهذا المورد والتاريخ",
                    extra_tags="danger"
                )

                return redirect(
                    'Wool:WoolSupplierQuantity',
                    pk=supplier.id
                )

            obj.wool_invoice_number = wool_invoice_number

        # filter woolcolor object based on data from user 
        wool_color_object = WoolColor.objects.filter(wool=form.cleaned_data['wool'], color=form.cleaned_data['wool_color'])
        # return just id's for woolcolor object using values_list method
        wool_color_object_id =  wool_color_object.values_list('id', flat=True)
        # check if found id's or not 
        if wool_color_object_id:
            # convert queryset to list 
            wool_color_object_id_list = list(wool_color_object_id)
            # get object using id 
            color_wool_id = WoolColor.objects.get(id=wool_color_object_id_list[0]) 
            # check if id not = none and update data for color 
            if color_wool_id != None:
                # print(wool_color_object_id)
                color_wool_id.count += form.cleaned_data['wool_item_count']
                color_wool_id.weight += form.cleaned_data['wool_weight']
                color_wool_id.save()
        else:
            wool_color_object = WoolColor()
            wool_color_object.wool = form.cleaned_data['wool']
            wool_color_object.color = form.cleaned_data['wool_color']
            wool_color_object.count = form.cleaned_data['wool_item_count']
            wool_color_object.weight = form.cleaned_data['wool_weight']
            wool_color_object.save()
        obj.save()

        messages.success(request, " تم اضافة كمية جديدة من تاجر الخامات: " + str(obj.supplier) + " ، للخامة: " + str(obj.wool) + ' ، بنجاح ', extra_tags="success")
    else:
        messages.error(request, " حدث خطأ أثناء اضافة الكمية، حاول مرة أخري ", extra_tags="danger")
    return redirect('Wool:WoolSupplierQuantity', pk=supplier.id)


class WoolSupplierQuantityUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplierQuantity
    form_class = WoolSupplierQuantityForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل كمية من تاجر الخامات: ' + str(self.object.supplier)
        context['action_url'] = reverse_lazy('Wool:WoolSupplierQuantityUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'WoolSupplierQuantityUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.supplier.deleted:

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
                        تاجر الخامات المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

        elif obj.wool_color.deleted:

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
        old_obj = WoolSupplierQuantity.objects.get(pk=self.object.pk)

        # ==========================================
        # رقم الفاتورة
        # ==========================================

        wool_invoice_number = form.cleaned_data.get(
            'wool_invoice_number'
        )

        if not wool_invoice_number:
            messages.error(
                self.request,
                "من فضلك اختر الفاتورة",
                extra_tags="danger"
            )

            return redirect(
                'Wool:WoolSupplierQuantity',
                pk=old_obj.supplier.id
            )

        # ==========================================
        # فاتورة جديدة
        # ==========================================

        if wool_invoice_number == '__new__':

            new_invoice_number = generate_wool_invoice_number(
                supplier_id=old_obj.supplier_id,
                selected_date=form.cleaned_data['date']
            )

            form.instance.wool_invoice_number = new_invoice_number

        # ==========================================
        # فاتورة موجودة
        # ==========================================

        else:

            invoice_exists = WoolSupplierQuantity.objects.filter(
                date=form.cleaned_data['date'],
                supplier_id=old_obj.supplier_id,
                wool_invoice_number=wool_invoice_number
            ).exclude(
                pk=old_obj.pk
            ).exists()

            if not invoice_exists:
                messages.error(
                    self.request,
                    "الفاتورة المختارة غير صحيحة لهذا المورد والتاريخ",
                    extra_tags="danger"
                )

                return redirect(
                    'Wool:WoolSupplierQuantity',
                    pk=old_obj.supplier.id
                )

            form.instance.wool_invoice_number = wool_invoice_number

        # ==========================================

        old_color_stock = WoolColor.objects.filter(
            wool=old_obj.wool,
            color=old_obj.wool_color
        ).first()

        new_wool = form.cleaned_data['wool']
        new_color = form.cleaned_data['wool_color']
        new_count = form.cleaned_data['wool_item_count']
        new_weight = form.cleaned_data['wool_weight']

        # نفس الخامة ونفس اللون
        if old_obj.wool == new_wool and old_obj.wool_color == new_color:

            count_diff = new_count - old_obj.wool_item_count
            weight_diff = new_weight - old_obj.wool_weight

            if old_color_stock:

                if old_color_stock.count + count_diff < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تقليل الكمية لأن جزءاً منها تم صرفه من المخزن",
                        extra_tags="danger"
                    )
                    return redirect(
                        'Wool:WoolSupplierQuantity',
                        pk=self.object.supplier.id
                    )

                if old_color_stock.weight + weight_diff < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تقليل الوزن لأن جزءاً منه تم صرفه من المخزن",
                        extra_tags="danger"
                    )
                    return redirect(
                        'Wool:WoolSupplierQuantity',
                        pk=self.object.supplier.id
                    )

                old_color_stock.count += count_diff
                old_color_stock.weight += weight_diff
                old_color_stock.save()

        # تم تغيير الخامة أو اللون
        else:

            if old_color_stock:

                if old_color_stock.count - old_obj.wool_item_count < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تعديل الخامة أو اللون لأن جزءاً من الكمية تم صرفه",
                        extra_tags="danger"
                    )
                    return redirect(
                        'Wool:WoolSupplierQuantity',
                        pk=self.object.supplier.id
                    )

                if old_color_stock.weight - old_obj.wool_weight < 0:
                    messages.error(
                        self.request,
                        "خطأ أثناء التعديل: لا يمكن تعديل الخامة أو اللون لأن جزءاً من الوزن تم صرفه",
                        extra_tags="danger"
                    )
                    return redirect(
                        'Wool:WoolSupplierQuantity',
                        pk=self.object.supplier.id
                    )

                old_color_stock.count -= old_obj.wool_item_count
                old_color_stock.weight -= old_obj.wool_weight
                old_color_stock.save()

            new_color_stock = WoolColor.objects.filter(
                wool=new_wool,
                color=new_color
            ).first()

            if new_color_stock:

                new_color_stock.count += new_count
                new_color_stock.weight += new_weight
                new_color_stock.save()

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

        messages.success(self.request, " تم تعديل كمية من تاجر الخامات: " + str(self.object.supplier) + " ، للخامة: " + str(self.object.wool) + ' ، بنجاح ', extra_tags="success")

        return redirect(
            'Wool:WoolSupplierQuantity',
            pk=self.object.supplier.id
        )


def DelWoolSupplierQuantity(request, pk):
    quant = WoolSupplierQuantity.objects.get(id=pk)
    id = quant.supplier.id

    # filter woolcolor object based on data from user 
    wool_color_object = WoolColor.objects.filter(wool=quant.wool, color=quant.wool_color)
    # return just id's for woolcolor object using values_list method
    wool_color_object_id =  wool_color_object.values_list('id', flat=True)
    # check if found id's or not 
    if wool_color_object_id:
        # convert queryset to list 
        wool_color_object_id_list = list(wool_color_object_id)
        # get object using id 
        color_wool_id = WoolColor.objects.get(id=wool_color_object_id_list[0]) 
        # check if id not = none and update data for color 
        if color_wool_id != None:
            # print(wool_color_object_id)
            if  color_wool_id.count >= quant.wool_item_count:
                color_wool_id.count -= quant.wool_item_count
                color_wool_id.weight -= quant.wool_weight
                color_wool_id.save()
            else:
                color_wool_id.delete()

    messages.success(request, " تم حذف كمية من تاجر الخامات: " + str(quant.supplier) + " ، للخامة: " + str(quant.wool) + ' ، بنجاح ', extra_tags="success")
    quant.delete()

    return redirect('Wool:WoolSupplierQuantity', pk=id)


def WoolSupplierPaymentDetail(request, pk):
    supplier = WoolSupplier.objects.get(id=pk)
    payment = WoolSupplierPayment.objects.filter(supplier=supplier)

    form = WoolSupplierPaymentForm()
    form.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
    action_url = reverse_lazy('Wool:AddWoolSupplierPayment', kwargs={'pk': supplier.id})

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

    context = {
        'supplier': supplier,
        'payment': payment,
        'form': form,
        'action_url': action_url,
        'system_info': system_info,
        'date': datetime.now().date(),
    }
    return render(request, 'WoolSupplier/supplier_payment.html', context)


def AddWoolSupplierPayment(request, pk):
    supplier = WoolSupplier.objects.get(id=pk)
    form = WoolSupplierPaymentForm(request.POST or None)
    if form.is_valid():
        try:
            obj = form.save(commit=False)
            obj.supplier = supplier
            obj.admin = request.user
            obj.save()
            messages.success(request, " تم اضافة دفعة جديدة لتاجر الخامات: " + str(supplier) + " ، بنجاح ", extra_tags="success")
        except ValidationError as e:
            messages.error(request, " حدث خطأ أثناء اضافة الدفعة، حاول مرة أخري | " + e.message, extra_tags="danger")
        except Exception as e:
            messages.error(request, " حدث خطأ أثناء اضافة الدفعة، حاول مرة أخري | " + str(e), extra_tags="danger")
    else:
        messages.error(request, " حدث خطأ أثناء اضافة الدفعة، حاول مرة أخري ", extra_tags="danger")
    return redirect('Wool:WoolSupplierPayment', pk=supplier.id)


class WoolSupplierPaymentUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = WoolSupplierPayment
    form_class = WoolSupplierPaymentForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل دفعة لتاجر الخامات: ' + str(self.object.supplier)
        context['action_url'] = reverse_lazy('Wool:WoolSupplierPaymentUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'WoolSupplierPaymentUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.supplier.deleted:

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
                        تاجر الخامات المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

            messages.success(
                self.request,
                "تم تعديل دفعة لتاجر الخامات: " + str(self.object.supplier) + " ، بنجاح",
                extra_tags="success"
            )

            return redirect(
                'Wool:WoolSupplierPayment',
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
            'Wool:WoolSupplierPayment',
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
            'Wool:WoolSupplierPayment',
            pk=self.object.supplier.id
        )


def DelWoolSupplierPayment(request, pk):
    pay = WoolSupplierPayment.objects.get(id=pk)
    id = pay.supplier.id

    messages.success(request, " تم حذف دفعة لتاجر الخامات: " + str(pay.supplier) + " ، بنجاح ", extra_tags="success")
    pay.delete()

    return redirect('Wool:WoolSupplierPayment', pk=id)


def PrintWoolSupplierAll(request, pk):
    sp_wool_report = request.GET.get('sp_wool_report')

    supplier = None
    if pk > 0:
        supplier = get_object_or_404(WoolSupplier, id=pk)

    system_info = SystemInformation.objects.all()
    if system_info.exists():
        system_info = system_info.last()
        # تحويل الصورة إلى base64
        if system_info.logo:
            logo_path = os.path.join(settings.MEDIA_ROOT, str(system_info.logo))
            try:
                with open(logo_path, 'rb') as image_file:
                    encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                    system_info.logo_base64 = f"data:image/{logo_path.split('.')[-1]};base64,{encoded_string}"
            except Exception:
                system_info.logo_base64 = None
        else:
            system_info.logo_base64 = None
    else:
        system_info = None

    # ==========================================================
    if supplier:
        all_quantity = WoolSupplierQuantity.objects.filter(
            supplier=supplier
        )
    else:
        all_quantity = WoolSupplierQuantity.objects.all()

    quantity = all_quantity.select_related(
        'wool'
    )

    selected_wool = None

    if sp_wool_report and sp_wool_report.strip():
        quantity = quantity.filter(
            wool_id=sp_wool_report.strip()
        )

        selected_wool = Wool.objects.filter(
            id=sp_wool_report.strip()
        ).first()

    wool_details = {}

    for obj in quantity:

        if selected_wool:

            color_id = obj.wool_color.id if obj.wool_color else 0

            if color_id not in wool_details:
                wool_details[color_id] = {
                    'wool': obj.wool.wool_name,
                    'color': (
                        obj.wool_color.color_name
                        if obj.wool_color
                        else 'بدون لون'
                    ),
                    'item_count': 0,
                    'weight': 0,
                    'account': 0,
                    'prices': [],
                }

            key = color_id

        else:

            wool_id = obj.wool.id

            if wool_id not in wool_details:
                wool_details[wool_id] = {
                    'wool': obj.wool.wool_name,
                    'color': None,
                    'item_count': 0,
                    'weight': 0,
                    'account': 0,
                    'prices': [],
                }

            key = wool_id

        # عدد الشكاير
        wool_details[key]['item_count'] += (
                obj.wool_item_count or 0
        )

        # الوزن
        wool_details[key]['weight'] += (
                obj.wool_weight or 0
        )

        # الحساب
        wool_details[key]['account'] += (
                obj.total_account or 0
        )

        # سعر الشراء
        price = obj.wool_price or 0

        if price not in wool_details[key]['prices']:
            wool_details[key]['prices'].append(price)

    wool_details = list(
        wool_details.values()
    )

    detail_item_count = sum(
        item['item_count']
        for item in wool_details
    )

    detail_weight = sum(
        item['weight']
        for item in wool_details
    )

    detail_account = sum(
        item['account']
        for item in wool_details
    )

    total_account = all_quantity.aggregate(
        total=Sum('total_account')
    ).get('total') or 0

    total_item_count = all_quantity.aggregate(
        total=Sum('wool_item_count')
    ).get('total') or 0

    total_weight = all_quantity.aggregate(
        total=Sum('wool_weight')
    ).get('total') or 0

    if supplier:
        payment = WoolSupplierPayment.objects.filter(
            supplier=supplier
        )
    else:
        payment = WoolSupplierPayment.objects.all()

    total_payment = payment.aggregate(
        total=Sum('value')
    ).get('total') or 0

    balance = total_account - total_payment
    # ==========================================================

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
    except Exception:
        pass

    context = {
        'wool_details': wool_details,
        'detail_item_count': detail_item_count,
        'detail_weight': detail_weight,
        'detail_account': detail_account,
        'total_item_count': total_item_count,
        'total_weight': total_weight,
        'total_account': total_account,
        'payment': payment,
        'total_payment': total_payment,
        'balance': balance,
        'selected_wool': selected_wool,
        'supplier': supplier,

        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'default_icon': default_icon,
    }

    html_string = render_to_string('WoolSupplier_Reports/print_supplier_details.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="treasury_report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def PrintWoolAllDetails(request, pk):
    wool = None
    if pk > 0:
        wool = get_object_or_404(Wool, id=pk)

    system_info = SystemInformation.objects.all()
    if system_info.exists():
        system_info = system_info.last()
        # تحويل الصورة إلى base64
        if system_info.logo:
            logo_path = os.path.join(settings.MEDIA_ROOT, str(system_info.logo))
            try:
                with open(logo_path, 'rb') as image_file:
                    encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                    system_info.logo_base64 = f"data:image/{logo_path.split('.')[-1]};base64,{encoded_string}"
            except Exception:
                system_info.logo_base64 = None
        else:
            system_info.logo_base64 = None
    else:
        system_info = None

    # ==========================================================
    incoming = WoolSupplierQuantity.objects.all()

    if wool:
        incoming = incoming.filter(
            wool=wool
        )

    incoming = incoming.values(
        'wool_id',
        'wool__wool_name',
        'wool_color_id',
        'wool_color__color_name'
    ).annotate(

        item_count=Sum(
            'wool_item_count'
        ),

        weight=Sum(
            'wool_weight'
        ),

    )

    outgoing = FactoryOutSide.objects.all()

    if wool:
        outgoing = outgoing.filter(
            wool=wool
        )

    outgoing = outgoing.values(
        'wool_id',
        'wool__wool_name',
        'color_id',
        'color__color_name'
    ).annotate(

        item_count=Sum(
            'wool_count_item'
        ),

        weight=Sum(
            'weight'
        ),

    )

    returned = WoolReturn.objects.all()

    if wool:
        returned = returned.filter(
            wool_name=wool
        )

    returned = returned.values(
        'wool_name_id',
        'wool_name__wool_name',
        'wool_retuern_color_id',
        'wool_retuern_color__color_name'
    ).annotate(

        item_count=Sum(
            'wool_return_count'
        ),

        weight=Sum(
            'wool_return_weight'
        ),

    )

    wool_details = {}

    def get_detail_key(
            wool_id,
            color_id
    ):

        if wool:
            return color_id or 0

        return wool_id

    def create_detail(
            wool_name,
            color_name=None
    ):

        return {

            'wool': wool_name,

            'color': color_name,

            'in_item_count': 0,
            'in_weight': 0,

            'out_item_count': 0,
            'out_weight': 0,

            'return_item_count': 0,
            'return_weight': 0,

        }

    for obj in incoming:

        wool_id = obj['wool_id']

        color_id = obj['wool_color_id']

        key = get_detail_key(
            wool_id,
            color_id
        )

        if key not in wool_details:
            wool_details[key] = create_detail(

                obj['wool__wool_name'],

                (
                        obj['wool_color__color_name']
                        or 'بدون لون'
                )
                if wool
                else None

            )

        wool_details[key]['in_item_count'] += (
                obj['item_count'] or 0
        )

        wool_details[key]['in_weight'] += (
                obj['weight'] or 0
        )

    for obj in outgoing:

        wool_id = obj['wool_id']

        color_id = obj['color_id']

        key = get_detail_key(
            wool_id,
            color_id
        )

        if key not in wool_details:
            wool_details[key] = create_detail(

                obj['wool__wool_name'],

                (
                        obj['color__color_name']
                        or 'بدون لون'
                )
                if wool
                else None

            )

        wool_details[key]['out_item_count'] += (
                obj['item_count'] or 0
        )

        wool_details[key]['out_weight'] += (
                obj['weight'] or 0
        )

    for obj in returned:

        wool_id = obj['wool_name_id']

        color_id = obj['wool_retuern_color_id']

        key = get_detail_key(
            wool_id,
            color_id
        )

        if key not in wool_details:
            wool_details[key] = create_detail(

                obj['wool_name__wool_name'],

                (
                        obj['wool_retuern_color__color_name']
                        or 'بدون لون'
                )
                if wool
                else None

            )

        wool_details[key]['return_item_count'] += (
                obj['item_count'] or 0
        )

        wool_details[key]['return_weight'] += (
                obj['weight'] or 0
        )

    for item in wool_details.values():
        item['available_item_count'] = (

                item['in_item_count']

                - item['out_item_count']

                + item['return_item_count']

        )

        item['available_weight'] = (

                item['in_weight']

                - item['out_weight']

                + item['return_weight']

        )

    wool_details = list(
        wool_details.values()
    )

    total_in_item_count = sum(
        item['in_item_count']
        for item in wool_details
    )

    total_in_weight = sum(
        item['in_weight']
        for item in wool_details
    )

    total_out_item_count = sum(
        item['out_item_count']
        for item in wool_details
    )

    total_out_weight = sum(
        item['out_weight']
        for item in wool_details
    )

    total_return_item_count = sum(
        item['return_item_count']
        for item in wool_details
    )

    total_return_weight = sum(
        item['return_weight']
        for item in wool_details
    )

    total_available_item_count = sum(
        item['available_item_count']
        for item in wool_details
    )

    total_available_weight = sum(
        item['available_weight']
        for item in wool_details
    )
    # ==========================================================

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
    except Exception:
        pass

    context = {
        'wool_details': wool_details,
        'total_in_item_count': total_in_item_count,
        'total_in_weight': total_in_weight,
        'total_out_item_count': total_out_item_count,
        'total_out_weight': total_out_weight,
        'total_return_item_count': total_return_item_count,
        'total_return_weight': total_return_weight,
        'total_available_item_count': total_available_item_count,
        'total_available_weight': total_available_weight,
        'wool': wool,

        'system_info': system_info,
        'date': datetime.now(),
        'user': request.user.username,
        'default_icon': default_icon,
    }

    html_string = render_to_string('WoolSupplier_Reports/print_wool_details.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="treasury_report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response