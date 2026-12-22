from Auth.year import get_year
from django.shortcuts import render
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import *
from .forms import *
from django.contrib import messages
import weasyprint
from django.template.loader import render_to_string
from .models import *
from Core.models import SystemInformation
from datetime import datetime
from django.http import HttpResponse
from django.db.models.aggregates import Sum
import base64
import os
from django.conf import settings
from django.db.models import Q
from django.utils.dateparse import parse_date
from django.db.models.deletion import ProtectedError
# Create your views here.


class TreasuryList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Treasury
    paginate_by = 12
    template_name = 'Treasury/treasury_list.html'
    
    def get_queryset(self):
        qureyset = self.model.objects.filter(deleted=False).order_by('-id')
        return qureyset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['title'] = 'قائمة الخزائن'
        context['icons'] = '<i class="fas fa-shapes"></i>'
        context['page'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class TreasuryTrachList(LoginRequiredMixin, ListView):
    login_url = '/auth/login'
    model = Treasury
    paginate_by = 12
    template_name = 'Treasury/treasury_list.html'
    
    def get_queryset(self):
        queyset = self.model.objects.filter(deleted=True).order_by('-id')
        return queyset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'trach'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class TreasuryCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = Treasury
    form_class = TreasuryForm
    template_name = 'forms/form_template.html'
    success_url = reverse_lazy('Treasury:TreasuryList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة خزنة جديدة'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Treasury:TreasuryCreate')
        return context
    
    # def post(self, request):
    #     if request.method == 'POST':
    #         form =self.form_class(request.POST or None)
    #         if form.is_valid():
    #             myform = form.save(commit=False)
    #             myform.treasury_user = request.user
    #             myform.save()
    #             return redirect(self.get_success_url())

    def get_success_url(self):
        messages.success(self.request, "تم اضافة خزنة جديدة بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url
    

class TreasuryUpdate(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Treasury
    form_class = TreasuryFormUpdate
    template_name = 'forms/form_template.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات الخزنة: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Treasury:TreasuryUpdate', kwargs={'pk': self.object.id})
        return context
    
    def get_success_url(self):
        messages.success(self.request,  "تم تعديل بيانات الخزنة: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url
                

class TreasuryDelete(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Treasury
    form_class = TreasuryDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Treasury:TreasuryList')
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للخزنة: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Treasury:TreasuryDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Treasury.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف الخزنة: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())        


class TreasuryRestore(LoginRequiredMixin ,UpdateView):
    login_url = '/auth/login/'
    model = Treasury
    form_class = TreasuryDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Treasury:TreasuryList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع الخزنة: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Treasury:TreasuryRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Treasury.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع الخزنة: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())
    

class TreasurySuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Treasury
    form_class = TreasuryDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Treasury:TreasuryTrachList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للخزنة: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Treasury:TreasurySuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Treasury.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, " تم حذف الخزنة: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف الخزنة: " + str(self.object) + " ، لأنها مرتبطة بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect(self.get_success_url())


class TreasuryDetails(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Treasury
    template_name = 'Treasury/treasury_details.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['treasury'] = self.object
        context['form'] = TreasuryOperationForm
        tr = TreasuryOperation.objects.filter(treasury=self.object)
        context['treasury_operation_obj'] = tr.order_by('-operation_date', '-id')
        context['last_op'] = tr.last()
        context['total_deposit'] = tr.filter(operation_type=1).aggregate(sum=Sum('operation_value')).get('sum')
        context['total_withdrawals'] = tr.filter(operation_type=2).aggregate(sum=Sum('operation_value')).get('sum')
        return context


class TreasuryOperationDiv(LoginRequiredMixin, DetailView):
    login_url = '/auth/login/'
    model = Treasury
    template_name = 'Treasury/treasury_operation_div.html'

    def get_context_data(self, **kwargs):
        query_set = TreasuryOperation.objects.filter(treasury=self.object).order_by('-operation_date', '-id')
        date_val = self.request.GET.get('date_val')
        type_val = self.request.GET.get('type_val')

        if date_val:
            query_set = query_set.filter(operation_date=date_val)

        if type_val:
            query_set = query_set.filter(operation_type=int(type_val))

        context = super().get_context_data(**kwargs)
        context['type'] = 'list'
        context['treasury'] = self.object
        context['form'] = TreasuryOperationForm
        context['treasury_operation_obj'] = query_set
        context['last_op'] = TreasuryOperation.objects.filter(treasury=self.object).last()
        return context


class OperationInCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = TreasuryOperation
    form_class = TreasuryOperationForm
    template_name = 'forms/form_template.html'

    def get_form_kwargs(self):
        kwargs = super(OperationInCreate, self).get_form_kwargs()
        kwargs['treasury_id'] = self.kwargs['pk']
        kwargs['show_operation_type'] = False
        return kwargs

    def get_success_url(self):
        messages.success(self.request, "إيداع: تم اضافة رصيد بنجاح", extra_tags="success")
        return reverse_lazy('Treasury:TreasuryDetails', kwargs={'pk': self.kwargs['pk']})
          
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'إيداع: اضافة رصيد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Treasury:OperationInCreate',  kwargs={'pk': self.kwargs['pk']})
        return context
    
    def form_valid(self, form):
        form.save()
        obj = form.save(commit=False)
        myform = TreasuryOperation.objects.get(id=obj.id)
        myform.operation_user = self.request.user
        myform.treasury = Treasury.objects.get(id=self.kwargs['pk'])
        myform.operation_type = 1
        myform.save()

        myform2 = myform.treasury
        myform2.balance += myform.operation_value
        myform2.save(update_fields=['balance'])
        
        return redirect(self.get_success_url())


class OperationOutCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = TreasuryOperation
    form_class = TreasuryOperationForm
    template_name = 'forms/form_template.html'

    def get_form_kwargs(self):
        kwargs = super(OperationOutCreate, self).get_form_kwargs()
        kwargs['treasury_id'] = self.kwargs['pk']
        kwargs['show_operation_type'] = False
        return kwargs

    def get_success_url(self):
        messages.success(self.request, "سحب: تم خصم رصيد بنجاح", extra_tags="success")
        return reverse_lazy('Treasury:TreasuryDetails', kwargs={'pk': self.kwargs['pk']})
          
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'سحب: خصم رصيد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Treasury:OperationOutCreate', kwargs={'pk': self.kwargs['pk']})
        return context
    
    def form_valid(self, form):
        treasury = Treasury.objects.get(id=self.kwargs['pk'])
        operation_value = form.cleaned_data.get("operation_value")
        if operation_value > treasury.balance:
            messages.error(self.request, "خطأ! القيمة التي تريد سحبها أكبر من رصيد الخزنة", extra_tags="danger")
            return redirect('Treasury:TreasuryDetails', pk=self.kwargs['pk'])
        else:
            form.save()
            obj = form.save(commit=False)
            myform = TreasuryOperation.objects.get(id=obj.id)
            myform.operation_user = self.request.user
            myform.treasury = treasury
            myform.operation_type = 2
            myform.save()

            myform2 = myform.treasury
            myform2.balance -= myform.operation_value
            myform2.save(update_fields=['balance'])

            return redirect(self.get_success_url())
    

class OperationUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = TreasuryOperation
    form_class = TreasuryOperationForm
    template_name = 'forms/update_form.html'

    def get_form_kwargs(self):
        kwargs = super(OperationUpdate, self).get_form_kwargs()
        kwargs['treasury_id'] = self.object.treasury.id
        kwargs['show_operation_type'] = True
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل عملية إيداع للخزنة: ' + str(self.object.treasury)
        context['action_url'] = reverse_lazy('Treasury:OperationUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'OperationUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.treasury.deleted:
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
                        الخزنة المرتبطة بهذه العملية تم حذفها بشكل مؤقت وموجودة حاليا في سلة المهملات.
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

        operation = self.get_object()

        if operation.is_system_generated:
            messages.error(
                self.request,
                "خطأ! لا يمكن تعديل هذه العملية لأنها مرتبطة بعملية مالية خارج الخزنة",
                extra_tags="danger"
            )

            return redirect(
                'Treasury:TreasuryDetails',
                pk=operation.treasury.id
            )

        treasury = operation.treasury

        old_value = operation.operation_value
        old_type = operation.operation_type

        new_value = form.cleaned_data['operation_value']
        new_type = form.cleaned_data['operation_type']

        # الرصيد بعد إلغاء العملية القديمة
        if old_type == 1:
            new_balance = treasury.balance - old_value
        else:
            new_balance = treasury.balance + old_value

        # تطبيق العملية الجديدة
        if new_type == 1:
            new_balance += new_value
        else:
            new_balance -= new_value

        if new_balance < 0:
            messages.error(
                self.request,
                "خطأ! لا يمكن تعديل العملية لأن الرصيد الناتج سيكون أقل من صفر",
                extra_tags="danger"
            )

            return redirect(
                'Treasury:TreasuryDetails',
                pk=treasury.id
            )

        treasury.balance = new_balance
        treasury.save(update_fields=['balance'])

        obj = form.save(commit=False)
        obj.operation_user = self.request.user
        obj.save()

        messages.success(
            self.request,
            "تم تعديل العملية بنجاح",
            extra_tags="success"
        )

        return redirect(
            'Treasury:TreasuryDetails',
            pk=treasury.id
        )

    def form_invalid(self, form):
        messages.error(
            self.request,
            "حدث خطأ أثناء تعديل العملية، حاول مرة أخري",
            extra_tags="danger"
        )
        # return super().form_invalid(form)
        return redirect(
            'Treasury:TreasuryDetails',
            pk=self.object.treasury.id
        )


class OperationSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = TreasuryOperation
    form_class = TreasuryOperationDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse_lazy('Treasury:TreasuryDetails', kwargs={'pk': self.object.treasury.id})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف العملية: ' + str(self.object.get_operation_type_display()) + ' ' + str(self.object.operation_date.date())
        context['message'] = 'super_deletee'
        context['action_url'] = reverse_lazy('Treasury:OperationSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        my_form = TreasuryOperation.objects.get(id=self.kwargs['pk'])
        treasury = Treasury.objects.get(id=my_form.treasury.id)

        if my_form.is_system_generated:
            messages.error(
                self.request,
                "خطأ! لا يمكن حذف هذه العملية لأنها مرتبطة بعملية مالية خارج الخزنة",
                extra_tags="danger"
            )

            return redirect(
                'Treasury:TreasuryDetails',
                pk=treasury.id
            )

        if my_form.operation_type == 1:
            if my_form.operation_value > treasury.balance:
                messages.error(self.request, "خطأ! القيمة التي تريد خصمها أكبر من رصيد الخزنة", extra_tags="danger")
                return redirect('Treasury:TreasuryDetails', pk=treasury.id)
            else:
                treasury.balance -= my_form.operation_value
                messages.success(self.request, "تم حذف العملية وخصم قيمة العملية من رصيد الخزنة بنجاح", extra_tags="success")
        if my_form.operation_type == 2:
            treasury.balance += my_form.operation_value
            messages.success(self.request, "تم حذف العملية وارجاع قيمة العملية الي رصيد الخزنة بنجاح", extra_tags="success")
        treasury.save(update_fields=['balance'])

        my_form.delete()
        return redirect(self.get_success_url())


def TreasuryReport(request, pk):
    from_date = parse_date(request.GET.get('from_date'))
    to_date = parse_date(request.GET.get('to_date'))
    in_op = request.GET.get('in_op')
    out_op = request.GET.get('out_op')

    treasury = Treasury.objects.get(id=pk)

    treasury_operations = TreasuryOperation.objects.filter(
        treasury=treasury,
        deleted_operation=False
    ).order_by('operation_date', 'id')

    # =========================
    # رصيد بداية المدة
    # =========================

    opening_balance = 0

    # period start: the chosen from-date, otherwise 1 Jan of the selected year
    year = get_year()
    start = from_date or (datetime(year, 1, 1).date() if year else None)

    if start:
        # all_years: the opening balance must include previous years
        previous_operations = TreasuryOperation.all_years.filter(
            treasury=treasury,
            deleted_operation=False,
            operation_date__date__lt=start
        )

        previous_in = previous_operations.filter(
            operation_type=1
        ).aggregate(
            total=Sum('operation_value')
        )['total'] or 0

        previous_out = previous_operations.filter(
            operation_type=2
        ).aggregate(
            total=Sum('operation_value')
        )['total'] or 0

        opening_balance = previous_in - previous_out

    # =========================
    # فلترة التاريخ
    # =========================

    if from_date:
        treasury_operations = treasury_operations.filter(
            operation_date__date__gte=from_date
        )

    if to_date:
        treasury_operations = treasury_operations.filter(
            operation_date__date__lte=to_date
        )

    # =========================
    # فلترة النوع
    # =========================

    if in_op and not out_op:
        treasury_operations = treasury_operations.filter(
            operation_type=1
        )

    elif out_op and not in_op:
        treasury_operations = treasury_operations.filter(
            operation_type=2
        )

    # =========================
    # بناء صفوف التقرير
    # =========================

    report_rows = []

    current_balance = opening_balance

    # صف افتتاحي
    report_rows.append({
        'is_opening': True,
        'date': '',
        'type': '',
        'description': 'رصيد بداية المدة',
        'deposit': '',
        'withdraw': '',
        'balance': round(current_balance, 2)
    })

    total_in = 0
    total_out = 0

    counter = 1

    for operation in treasury_operations:

        deposit = 0
        withdraw = 0

        if operation.operation_type == 1:

            deposit = operation.operation_value
            total_in += deposit
            current_balance += deposit

        else:

            withdraw = operation.operation_value
            total_out += withdraw
            current_balance -= withdraw

        report_rows.append({
            'counter': counter,
            'date': operation.operation_date,
            'type': operation.get_operation_type_display(),
            'description': operation.operation_description,
            'deposit': round(deposit, 2),
            'withdraw': round(withdraw, 2),
            'balance': round(current_balance, 2)
        })

        counter += 1

    # =========================
    # الإجماليات
    # =========================

    report_summary = {
        'total_in': round(total_in, 2),
        'total_out': round(total_out, 2),
        'final_balance': round(current_balance, 2),
        'real_balance': round(treasury.balance, 2)
    }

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
        'default_icon': default_icon,
        'date': datetime.now(),
        'user': request.user.username,
        'treasury': treasury,
        'report_rows': report_rows,
        'report_summary': report_summary,
        'from_date': from_date,
        'to_date': to_date,
        'in_op': in_op,
        'out_op': out_op,
    }
    html_string = render_to_string('Treasury/treasury_report.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="treasury_report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response