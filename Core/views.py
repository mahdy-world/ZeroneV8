from datetime import timedelta, date
from dateutil.relativedelta import relativedelta
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, F, Q, Count
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import *
from django.contrib import messages
from Core.forms import ColorForm, ColorDeleteForm, ExpensessTypeForm, ExpensessTypeDeleteForm, SystemInfoForm, ExpensessForm, SystemSettingsForm
from Core.models import SystemInformation
from Products.models import *
from Factories.models import Factory, Supplier
from Treasury.models import Treasury, TreasuryOperation
from django.contrib.admin.views.decorators import staff_member_required
import subprocess
import os
from Wool.models import Wool, WoolSupplier
from Workers.models import Worker
from Invoices.models import Invoice, InvoiceItem
from Core.models import *
from PIL import Image
from io import BytesIO
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.conf import settings
import weasyprint
from django.template.loader import render_to_string
from django.http import HttpResponse
import base64
from Products.utils import get_product_balance
from Wool.utils import get_wool_balance
from Treasury.utils import get_treasury_balance
from utils.backup_utils import create_backup
from django.db.models.deletion import ProtectedError
from django.utils import timezone
# Create your views here.


# @staff_member_required
@login_required(login_url='Auth:login')
def manual_backup_to_drive(request):
    try:

        create_backup()

        backups = Backup.objects.all()
        if backups.count() > 0:
            backup = backups.last()
        else:
            backup = Backup()
        backup.backup_date = date.today()
        backup.save()
        messages.success(request, "تم إنشاء النسخة الاحتياطية بنجاح", extra_tags="success")

    except Exception as e:

        messages.error(
            request,
            "حدث خطأ، حاول مرة أخري | " + str(e)
        )

    return redirect(request.META.get('HTTP_REFERER', '/'))


@login_required(login_url='Auth:login')
def Index(request):
    modules = Modules.objects.all().last()
    today = datetime.now().date()

    backups = Backup.objects.all()
    if backups.count() > 0:
        backup = backups.last()
        if backup.backup_date != date.today():
            manual_backup_to_drive(request)
    else:
        manual_backup_to_drive(request)

    return render(request, 'core/index.html', {'modules':modules, 'today': today})


class ColorList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Color
    paginate_by = 24
    template_name = 'core/color_list.html'

    def get_queryset(self):
        qureyset = self.model.objects.filter(deleted=False).order_by('-id')
        q = self.request.GET.get('q', '').strip()
        if q:
            qureyset = qureyset.filter(color_name__icontains=q)
        return qureyset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['q'] = self.request.GET.get('q', '').strip()
        context['message'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class ColorTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Color
    paginate_by = 24
    template_name = 'core/color_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=True).order_by('-id')
        q = self.request.GET.get('q', '').strip()
        if q:
            queryset = queryset.filter(color_name__icontains=q)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['q'] = self.request.GET.get('q', '').strip()
        context['message'] = 'trash'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class ColorCreate(LoginRequiredMixin, CreateView):
    login_url = ' /auth/login/'
    model = Color
    template_name = 'forms/form_template.html'
    form_class = ColorForm
    success_url = reverse_lazy('Core:ColorList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة لون جديد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Core:ColorCreate')
        context['color_form'] = True
        return context

    def get_success_url(self):
        messages.success(self.request, "تم اضافة لون جديد بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class ColorUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Color
    form_class = ColorForm
    template_name = 'forms/form_template.html'
    success_url = reverse_lazy('Core:ColorList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات اللون: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Core:ColorUpdate', kwargs={'pk': self.object.id})
        context['color_form'] = True
        return context

    def get_success_url(self):
        messages.success(self.request, "تم تعديل بيانات اللون: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class ColorDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Color
    form_class = ColorDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Core:ColorList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت للون: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Core:ColorDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Color.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف اللون: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class ColorRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Color
    form_class = ColorDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Core:ColorTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع اللون: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Core:ColorRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = Color.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع اللون: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class ColorSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Color
    form_class = ColorDeleteForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف نهائي للون: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Core:ColorSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Color.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, " تم حذف اللون: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف اللون: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect('Core:ColorTrashList')


#######################################


class ExpensessTypeList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = ExpnsessType
    paginate_by = 24
    template_name = 'core/expensses_type_list.html'
    
    def get_queryset(self):
        qureyset = self.model.objects.filter(deleted=False).order_by('-id')
        return qureyset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['count'] = self.model.objects.filter(deleted=False).count()
        return context


class ExpensessTypeTrashList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = ExpnsessType
    paginate_by = 24
    template_name = 'core/expensses_type_list.html'

    def get_queryset(self):
        queryset = self.model.objects.filter(deleted=True).order_by('-id')
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'trash'
        context['count'] = self.model.objects.filter(deleted=True).count()
        return context


class ExpensessTypeCreate(LoginRequiredMixin, CreateView):
    login_url = ' /auth/login/'
    model = ExpnsessType
    template_name = 'forms/form_template.html'
    form_class = ExpensessTypeForm
    success_url = reverse_lazy('Core:ExpensessTypeList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'اضافة بند مصروفات جديد'
        context['message'] = 'add'
        context['action_url'] = reverse_lazy('Core:ExpensessTypeCreate')
        return context
    
    def get_success_url(self):
        messages.success(self.request, "تم اضافة بند مصروفات جديد بنجاح", extra_tags="success")

        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class ExpensessTypeUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ExpnsessType
    form_class = ExpensessTypeForm
    template_name = 'forms/form_template.html'
    success_url = reverse_lazy('Core:ExpensessTypeList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل بيانات بند المصروفات: ' + str(self.object)
        context['message'] = 'update'
        context['action_url'] = reverse_lazy('Core:ExpensessTypeUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self):
        messages.success(self.request, "تم تعديل بيانات بند المصروفات: " + str(self.object) + " ، بنجاح ", extra_tags="success")
        if self.request.POST.get('url'):
            return self.request.POST.get('url')
        else:
            return self.success_url


class ExpensessTypeDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ExpnsessType
    form_class = ExpensessTypeDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Core:ExpensessTypeList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف مؤقت لبند المصروفات: ' + str(self.object)
        context['message'] = 'delete'
        context['action_url'] = reverse_lazy('Core:ExpensessTypeDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = ExpnsessType.objects.get(id=self.kwargs['pk'])
        myform.deleted = 1
        myform.save()
        messages.success(self.request, " تم حذف بند المصروفات: " + str(self.object) + ' ، بشكل مؤقت بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class ExpensessTypeRestore(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ExpnsessType
    form_class = ExpensessTypeDeleteForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Core:ExpensessTypeTrashList')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'استرجاع بند المصروفات: ' + str(self.object)
        context['message'] = 'restore'
        context['action_url'] = reverse_lazy('Core:ExpensessTypeRestore', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        myform = ExpnsessType.objects.get(id=self.kwargs['pk'])
        myform.deleted = 0
        myform.save()
        messages.success(self.request, " تم استرجاع بند المصروفات: " + str(self.object) + ' ، بنجاح ', extra_tags="success")
        return redirect(self.get_success_url())


class ExpensessTypeSuperDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = ExpnsessType
    form_class = ExpensessTypeDeleteForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف بند المصروفات: ' + str(self.object)
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Core:ExpensessTypeSuperDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = ExpnsessType.objects.get(id=self.kwargs['pk'])
            my_form.delete()

            messages.success(self.request, " تم حذف بند المصروفات: " + str(self.object) + " ، بشكل نهائي بنجاح ", extra_tags="success")

        except ProtectedError:
            messages.error(
                self.request,
                "خطأ أثناء الحذف: لا يمكن حذف بند المصروفات: " + str(self.object) + " ، لأنه مرتبط بعمليات مهمة في النظام ",
                extra_tags="danger"
            )
        return redirect('Core:ExpensessTypeTrashList')


def ExpensessDetail(request):
    form = ExpensessForm()
    form.fields['expnsess_type'].queryset = ExpnsessType.objects.filter(deleted=False)
    form.fields['treasury'].queryset = Treasury.objects.filter(deleted=False)
    expensess_type = ExpnsessType.objects.all()
    object_list = Expnsess.objects.all().order_by('-id')
    action_url = reverse_lazy('Core:ExpensessCreate')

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
        'form': form,
        'action_url': action_url,
        'system_info': system_info,
        'date': datetime.now().date(),
        'expensess_type': expensess_type,
        'object_list': object_list
    }
    return render(request, 'core/expensses_list.html', context)


def ExpensessCreate(request):
    express_type = ExpnsessType.objects.get(id=request.POST.get('expnsess_type'))
    form = ExpensessForm(request.POST or None)
    if form.is_valid():
        try:
            obj = form.save(commit=False)
            obj.admin = request.user
            obj.expnsess_type = express_type
            obj.save()
            messages.success(request, " تم اضافة مصروف جديد تحت البند: " + str(obj.expnsess_type) + " ، بنجاح ", extra_tags="success")
        except ValidationError as e:
            messages.error(request, " حدث خطأ أثناء اضافة المصروف، حاول مرة أخري| " + e.message, extra_tags="danger")
        except Exception as e:
            messages.error(request, " حدث خطأ أثناء اضافة المصروف، حاول مرة أخري| " + str(e), extra_tags="danger")
    else:
        messages.error(request, " حدث خطأ أثناء اضافة المصروف، حاول مرة أخري ", extra_tags="danger")
    return redirect('Core:ExpensessDetail')


class ExpensessUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Expnsess
    form_class = ExpensessForm
    template_name = 'forms/update_form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'تعديل مصروف تحت البند: ' + str(self.object.expnsess_type)
        context['action_url'] = reverse_lazy('Core:ExpensessUpdate', kwargs={'pk': self.object.id})
        context['update_op'] = 'ExpensessUpdate'
        return context

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()

        if obj.expnsess_type.deleted:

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
                        بند المصروفات المرتبط بهذه العملية تم حذفه بشكل مؤقت وموجود حاليا في سلة المهملات.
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

            messages.success(self.request, " تم تعديل مصروف تحت البند: " + str(self.object.expnsess_type) + " ، بنجاح " , extra_tags="success")

            return redirect('Core:ExpensessDetail')

        except ValidationError as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل المصروف، حاول مرة أخري | " + e.message,
                extra_tags="danger"
            )

        except Exception as e:
            messages.error(
                self.request,
                " حدث خطأ أثناء تعديل المصروف، حاول مرة أخري | " + str(e),
                extra_tags="danger"
            )

        return redirect('Core:ExpensessDetail')

    def form_invalid(self, form):
        messages.error(
            self.request,
            "حدث خطأ أثناء تعديل المصروف، حاول مرة أخري",
            extra_tags="danger"
        )
        # return super().form_invalid(form)
        return redirect('Core:ExpensessDetail')


'''
class ExpensessDelete(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = Expnsess
    form_class = ExpensessForm
    template_name = 'forms/form_template.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'حذف المصروف : '
        context['message'] = 'super_delete'
        context['action_url'] = reverse_lazy('Core:ExpensessDelete', kwargs={'pk': self.object.id})
        return context

    def form_valid(self, form):
        try:
            my_form = Expnsess.objects.get(id=self.kwargs['pk'])
            my_form.delete()
            messages.success(self.request, " تم حذف المصروف " + " بنجاح ", extra_tags="success")
        except ValidationError as e:
            messages.error(self.request, e.message, extra_tags="danger")
        except Exception as e:
            messages.error(self.request, str(e), extra_tags="danger")
        return redirect('Core:ExpensessDetail')
'''


def ExpensessDelete(request, pk):
    try:
        pay = Expnsess.objects.get(id=pk)
        messages.success(request, " تم حذف مصروف تحت البند: " + str(pay.expnsess_type) + " ، بنجاح ", extra_tags="success")
        pay.delete()
    except ValidationError as e:
        messages.error(request, " حدث خطأ أثناء حذف المصروف، حاول مرة أخري | " + e.message, extra_tags="danger")
    except Exception as e:
        messages.error(request, " حدث خطأ أثناء حذف المصروف، حاول مرة أخري | " + str(e), extra_tags="danger")
    return redirect('Core:ExpensessDetail')


#######################################


class FactorySearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Factory
    paginate_by = 12
    template_name = 'Factory/factory_list.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['search'] = self.request.GET.get("factory")
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context
    
    def get_queryset(self):
        search = self.request.GET.get("factory")
        if search:
            queryset = self.model.objects.filter(name__icontains=search, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)

        # new
        last_30_days = timezone.now() - timedelta(days=30)
        queryset = queryset.annotate(
            recent_views=Count(
                'visits',
                filter=Q(visits__viewed_at__gte=last_30_days)
            )
        ).order_by('-recent_views', '-id')

        return queryset
        # return queryset.order_by('-id')

    
class ProductSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Product
    paginate_by = 12
    template_name = 'Products/product_list.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['product_serach'] = self.request.GET.get("product")
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context
    
    def get_queryset(self):
        product_serach = self.request.GET.get("product")
        if product_serach:
            queryset = self.model.objects.filter(name__icontains=product_serach, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')

    
class ProductSearch_size(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Product
    paginate_by = 12
    template_name = 'Products/product_list.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['product_serach_size'] = self.request.GET.get("product_size")
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context
    
    def get_queryset(self):
        product_serach = self.request.GET.get("product_size")
        if product_serach:
            SIZE_DICT = {label: value for value, label in SIZE}
            if product_serach == 'غير محدد':
                queryset = self.model.objects.filter(size__isnull=True, deleted=False)
            else:
                size_value = SIZE_DICT.get(product_serach)
                queryset = self.model.objects.filter(size__isnull=False, size=size_value, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class ProductSearch_category(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Product
    paginate_by = 12
    template_name = 'Products/product_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['product_serach_category'] = self.request.GET.get("product_category")
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        product_serach = self.request.GET.get("product_category")
        if product_serach:
            CATEGORY_DICT = {label: value for value, label in CATEGORY}
            if product_serach == 'غير محدد':
                queryset = self.model.objects.filter(category__isnull=True, deleted=False)
            else:
                category_value = CATEGORY_DICT.get(product_serach)
                queryset = self.model.objects.filter(category__isnull=False, category=category_value, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class WorkerSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Worker
    paginate_by = 12
    template_name = 'Worker/worker_list.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['worker_serach'] = self.request.GET.get("worker")
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context
    
    def get_queryset(self):
        search = self.request.GET.get("worker")
        if search:
            queryset = self.model.objects.filter(name__icontains=search, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class SellerSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = ProductSellers
    paginate_by = 12
    template_name = 'Products/productsellers_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['seller_serach'] = self.request.GET.get('seller')
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("seller")
        if search:
            queryset = self.model.objects.filter(name__icontains=search, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class SpSupplierSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Supplier
    paginate_by = 12
    template_name = 'Supplier/supplier_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['type'] = self.kwargs['type']
        context['search'] = self.request.GET.get("supplier")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("supplier")
        if search:
            queryset = self.model.objects.filter(name__icontains=search, deleted=False, type=int(self.kwargs['type']))
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False, type=int(self.kwargs['type']))
        return queryset.order_by('-id')


class TreasurySearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Treasury
    paginate_by = 12
    template_name = 'Treasury/treasury_list.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['treasury_serach_val'] = self.request.GET.get("treasury")
        context['type'] = 'list'
        context['count'] = self.get_queryset().count()
        return context
    
    def get_queryset(self):
        search = self.request.GET.get("treasury")
        if search:
            queryset = self.model.objects.filter(name__icontains=search, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class WoolSupplierSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = WoolSupplier
    paginate_by = 12
    template_name = 'WoolSupplier/supplier_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['wool_supplier_search'] = self.request.GET.get("wool_supplier")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("wool_supplier")
        if search:
            queryset = self.model.objects.filter(name__icontains=search, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class WoolSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Wool
    paginate_by = 12
    template_name = 'Wool/wool_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['wool_search'] = self.request.GET.get("wool")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("wool")
        if search:
            queryset = self.model.objects.filter(wool_name__icontains=search, deleted=False)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False)
        return queryset.order_by('-id')


class InvoiceSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Invoice
    paginate_by = 12
    template_name = 'Invoices/invoice_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        if self.request.GET.get("invoice"):
            if self.model.objects.filter(id=int(self.request.GET.get("invoice")), deleted=False):
                inv_type = self.model.objects.get(id=int(self.request.GET.get("invoice")), deleted=False).invoice_type
                context['type'] = inv_type
            else:
                context['type'] = 1
        else:
            context['type'] = 1
        context['invoice_serach'] = self.request.GET.get("invoice")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("invoice")
        if search:
            queryset = self.model.objects.filter(id=int(search), deleted=False)
            if queryset:
                inv_type = self.model.objects.get(id=int(search), deleted=False).invoice_type
                queryset = queryset.filter(invoice_type=inv_type)
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False, invoice_type=1)
        return queryset.order_by('-id')


class SpInvoiceSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Invoice
    paginate_by = 12
    template_name = 'Invoices/invoice_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['type'] = self.kwargs['type']
        context['invoice_serach'] = self.request.GET.get("invoice")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("invoice")
        if search:
            queryset = self.model.objects.filter(id=int(search), deleted=False, invoice_type=int(self.kwargs['type']))
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False, invoice_type=int(self.kwargs['type']))
        return queryset.order_by('-id')


class SellerInvoiceSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Invoice
    paginate_by = 12
    template_name = 'Invoices/invoice_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['type'] = self.kwargs['type']
        context['seller_invoice_search'] = self.request.GET.get("seller_invoice")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("seller_invoice")
        if search:
            queryset = self.model.objects.filter(seller__name__icontains=search, deleted=False, invoice_type=int(self.kwargs['type']))
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False, invoice_type=int(self.kwargs['type']))
        return queryset.order_by('-id')


class ClientInvoiceSearch(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = Invoice
    paginate_by = 12
    template_name = 'Invoices/invoice_list.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['message'] = 'active'
        context['page'] = 'active'
        context['type'] = self.kwargs['type']
        context['client_invoice_search'] = self.request.GET.get("client_invoice")
        context['count'] = self.get_queryset().count()
        return context

    def get_queryset(self):
        search = self.request.GET.get("client_invoice")
        if search:
            queryset = self.model.objects.filter(customer__icontains=search, deleted=False,
                                                 invoice_type=int(self.kwargs['type']))
            self.paginate_by = queryset.count()
        else:
            queryset = self.model.objects.filter(deleted=False, invoice_type=int(self.kwargs['type']))
        return queryset.order_by('-id')


##########################################


def SystemStatistics(request):
    st_time = request.POST.get('st_time')
    if not st_time:
        st_time = 'today'

    fltr = {}
    fltrr = {}
    fltrrr = {}

    if st_time == 'today':
        d = datetime.now().date()
        fltr['date'] = d
        fltrr['date__date'] = d
        fltrrr['operation_date__date'] = d

    if st_time == 'yesterday':
        d = datetime.now() - timedelta(days=1)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gte'] = d
        fltrr['date__date__gte'] = d
        fltrrr['operation_date__date__gte'] = d

    if st_time == '3days':
        d = datetime.now() - timedelta(days=3)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gt'] = d
        fltrr['date__date__gt'] = d
        fltrrr['operation_date__date__gt'] = d

    if st_time == '1week':
        d = datetime.now() - timedelta(weeks=1)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gt'] = d
        fltrr['date__date__gt'] = d
        fltrrr['operation_date__date__gt'] = d

    if st_time == '1month':
        d = datetime.now() - relativedelta(months=1)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gt'] = d
        fltrr['date__date__gt'] = d
        fltrrr['operation_date__date__gt'] = d

    if st_time == '3months':
        d = datetime.now() - relativedelta(months=3)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gt'] = d
        fltrr['date__date__gt'] = d
        fltrrr['operation_date__date__gt'] = d

    if st_time == '6months':
        d = datetime.now() - relativedelta(months=6)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gt'] = d
        fltrr['date__date__gt'] = d
        fltrrr['operation_date__date__gt'] = d

    if st_time == '1year':
        d = datetime.now() - relativedelta(years=1)
        d = d.strftime('%Y-%m-%d')
        fltr['date__gt'] = d
        fltrr['date__date__gt'] = d
        fltrrr['operation_date__date__gt'] = d

    inv1 = Invoice.objects.filter(invoice_type=1, close=True, **fltr)
    inv1_items = InvoiceItem.objects.filter(invoice__in=inv1)
    money_in = SellerPayments.objects.filter(paid_type=1, **fltrr)
    inv1_dict = {
        'invs': inv1.count(),
        'quants': inv1_items.aggregate(sum=Sum('quantity')).get('sum'),
        'total': inv1.aggregate(sum=Sum(F('total') - F('discount'))).get('sum'),
        'collects': money_in.aggregate(sum=Sum('paid_value')).get('sum'),
    }

    inv2 = Invoice.objects.filter(invoice_type=2, close=True, **fltr)
    inv2_items = InvoiceItem.objects.filter(invoice__in=inv2)
    money_out = SellerPayments.objects.filter(paid_type=2, **fltrr)
    inv2_dict = {
        'invs': inv2.count(),
        'quants': inv2_items.aggregate(sum=Sum('quantity')).get('sum'),
        'total': inv2.aggregate(sum=Sum(F('total') - F('discount'))).get('sum'),
        'collects': money_out.aggregate(sum=Sum('paid_value')).get('sum'),
    }

    inv3 = Invoice.objects.filter(invoice_type=3, close=True, **fltr)
    inv3_items = InvoiceItem.objects.filter(invoice__in=inv3)
    inv3_dict = {
        'invs': inv3.count(),
        'quants': inv3_items.aggregate(sum=Sum('quantity')).get('sum'),
        'total': inv3.aggregate(sum=Sum(F('total') - F('discount'))).get('sum'),
    }

    treasuries_in = TreasuryOperation.objects.filter(treasury__deleted=0, operation_type=1, **fltrrr)
    treasuries_out = TreasuryOperation.objects.filter(treasury__deleted=0, operation_type=2, **fltrrr)
    if treasuries_in:
        treasuries_in = treasuries_in.aggregate(sum=Sum('operation_value')).get('sum')
    else:
        treasuries_in = 0
    if treasuries_out:
        treasuries_out = treasuries_out.aggregate(sum=Sum('operation_value')).get('sum')
    else:
        treasuries_out = 0

    treasuries_balance = Treasury.objects.filter(deleted=0)
    if treasuries_balance:
        treasuries_balance = treasuries_balance.aggregate(sum=Sum('balance')).get('sum')
    else:
        treasuries_balance = 0
    treasuries_dict = {
        'treasuries_in': treasuries_in,
        'treasuries_out': treasuries_out,
        'treasuries_balance': treasuries_balance,
    }

    return render(request, 'components/statistics.html', {
        'st_time': st_time,
        'inv1_dict': inv1_dict,
        'inv2_dict': inv2_dict,
        'inv3_dict': inv3_dict,
        'treasuries_dict': treasuries_dict,
    })


class SystemInfoCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = SystemInformation
    template_name = 'forms/form_template.html'
    form_class = SystemInfoForm
    success_url = reverse_lazy('Core:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'بيانات النظام'
        context['message'] = 'info'
        context['action_url'] = reverse_lazy('Core:SystemInfoCreate')
        return context

    def get_success_url(self):
        messages.success(self.request, "تم حفظ بيانات النظام بنجاح", extra_tags="success")

        # if self.request.POST.get('url'):
        #     return self.request.POST.get('url')
        # else:
        #     return self.success_url
        # return reverse('Core:index')
        return self.request.META.get('HTTP_REFERER', '/')

    def form_valid(self, form):
        obj = form.save(commit=False)
        obj.pk = 1
        obj.save()

        info = obj

        logo = info.logo
        if logo:
            # Read the binary data of the image file
            image_data = logo.read()
            # Open the image using PIL
            img = Image.open(BytesIO(image_data))
            # Check if the image format is not PNG
            if img.format != 'PNG':
                # Convert the image to PNG
                img = img.convert('RGBA')
                png_data = BytesIO()
                img.save(png_data, format='PNG')
                png_file = SimpleUploadedFile("logo.png", png_data.getvalue(), content_type="image/png")
                # Save the converted PNG image back to the model
                info.logo = png_file
                info.save()

        return redirect(self.get_success_url())


class SystemInfoUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = SystemInformation
    template_name = 'forms/form_template.html'
    form_class = SystemInfoForm
    success_url = reverse_lazy('Core:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'بيانات النظام'
        context['message'] = 'info'
        context['info_obj'] = self.object
        context['action_url'] = reverse_lazy('Core:SystemInfoUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self):
        messages.success(self.request, " تم حفظ بيانات النظام بنجاح", extra_tags="success")

        # if self.request.POST.get('url'):
        #     return self.request.POST.get('url')
        # else:
        #     return self.success_url
        # return reverse('Core:index')
        return self.request.META.get('HTTP_REFERER', '/')

    def form_valid(self, form):
        obj = form.save()

        info = obj

        logo = info.logo
        if logo:
            # Read the binary data of the image file
            image_data = logo.read()
            # Open the image using PIL
            img = Image.open(BytesIO(image_data))
            # Check if the image format is not PNG
            if img.format != 'PNG':
                # Convert the image to PNG
                img = img.convert('RGBA')
                png_data = BytesIO()
                img.save(png_data, format='PNG')
                png_file = SimpleUploadedFile("logo.png", png_data.getvalue(), content_type="image/png")
                # Save the converted PNG image back to the model
                info.logo = png_file
                info.save()

        return redirect(self.get_success_url())


class SystemSettingsCreate(LoginRequiredMixin, CreateView):
    login_url = '/auth/login/'
    model = SystemSettings
    template_name = 'forms/settings_form.html'
    form_class = SystemSettingsForm
    success_url = reverse_lazy('Core:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'إعدادات النظام'
        context['message'] = 'settings'
        context['action_url'] = reverse_lazy('Core:SystemSettingsCreate')
        return context

    def get_success_url(self):
        messages.success(self.request, "تم حفظ إعدادات النظام بنجاح", extra_tags="success")
        return self.request.META.get('HTTP_REFERER', '/')

    def form_valid(self, form):
        obj = form.save(commit=False)
        obj.pk = 1
        obj.save()
        return redirect(self.get_success_url())


class SystemSettingsUpdate(LoginRequiredMixin, UpdateView):
    login_url = '/auth/login/'
    model = SystemSettings
    template_name = 'forms/settings_form.html'
    form_class = SystemSettingsForm
    success_url = reverse_lazy('Core:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'إعدادات النظام'
        context['message'] = 'settings'
        context['settings_obj'] = self.object
        context['action_url'] = reverse_lazy('Core:SystemSettingsUpdate', kwargs={'pk': self.object.id})
        return context

    def get_success_url(self):
        messages.success(self.request, " تم حفظ إعدادات النظام بنجاح", extra_tags="success")
        return self.request.META.get('HTTP_REFERER', '/')

    def form_valid(self, form):
        form.save()
        return redirect(self.get_success_url())


def SystemReports(request):
    return render(request, 'reports/reports.html', {})


def PrintSystemReports(request, no):
    report_name = ''
    report_data = []
    report_total = {}

    if int(no) == 1:
        report_name = 'تقرير جرد لمخزن المنتجات'

        products = Product.objects.filter(
            deleted=False
        )

        all_products = 0
        all_balance = 0

        for product in products:
            balance = get_product_balance(product)

            if float(balance) > 0:

                report_data.append({
                    'product': product,
                    'balance': balance
                })

                all_products += 1
                all_balance += balance

        report_total = {
            'all_products': all_products,
            'all_balance': all_balance
        }

    elif int(no) == 2:

        report_name = 'تقرير جرد لمخزن الخامات'

        wools = Wool.objects.all()

        all_wools = 0
        all_weight = 0
        all_count = 0

        for wool in wools:
            colors_data, total_weight, total_count = get_wool_balance(wool)

            if float(total_weight) > 0:
                report_data.append({
                    'wool': wool,
                    'colors_data': colors_data,
                    'total_weight': total_weight,
                    'total_count': total_count
                })

                all_wools += 1
                all_weight += total_weight
                all_count += total_count

        report_total = {
            'all_wools': all_wools,
            'all_weight': all_weight,
            'all_count': all_count
        }

    elif int(no) == 3:

        report_name = 'تقرير جرد مالي للخزائن'

        treasuries = Treasury.objects.filter(
            deleted=False
        )

        all_treasuries = 0
        all_deposit = 0
        all_withdrawals = 0
        all_balance = 0

        for treasury in treasuries:

            total_deposit, total_withdrawals, current_balance = get_treasury_balance(treasury)

            if float(current_balance) > 0:
                report_data.append({
                    'treasury': treasury,
                    'total_deposit': total_deposit,
                    'total_withdrawals': total_withdrawals,
                    'current_balance': current_balance
                })

                all_treasuries += 1
                all_deposit += total_deposit
                all_withdrawals += total_withdrawals
                all_balance += current_balance

        report_total = {
            'all_treasuries': all_treasuries,
            'all_deposit': all_deposit,
            'all_withdrawals': all_withdrawals,
            'all_balance': all_balance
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
        'no': int(no),
        'report_name': report_name,
        'report_data': report_data,
        'report_total': report_total
    }

    html_string = render_to_string('reports/print_report.html', context)
    html = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri())
    # pdf = html.write_pdf(stylesheets=[weasyprint.CSS('static/assets/css/invoice_pdf.css')], presentational_hints=True)
    css_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'css', 'invoice_pdf.css')
    pdf = html.write_pdf(stylesheets=[weasyprint.CSS(css_path)], presentational_hints=True)
    response = HttpResponse(pdf, content_type='application/pdf')
    # modal
    response['Content-Disposition'] = 'inline; filename="report.pdf"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response
