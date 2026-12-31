from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from Wool.forms import WoolUnitDeleteForm, WoolUnitForm
from Wool.models import WoolUnit


class UnitList(LoginRequiredMixin, ListView):
    login_url = '/auth/login/'
    model = WoolUnit
    template_name = 'Wool/unit_list.html'

    def get_queryset(self):
        return WoolUnit.objects.order_by('deleted', 'id')


class UnitFormMixin(LoginRequiredMixin):
    login_url = '/auth/login/'
    model = WoolUnit
    form_class = WoolUnitForm
    template_name = 'forms/form_template.html'

    def get_success_url(self):
        return reverse('Wool:UnitList')

    def form_invalid(self, form):
        # the form lives in a modal: report the problem on the list page
        for errors in form.errors.values():
            messages.error(self.request, ' '.join(errors), extra_tags='danger')
        return redirect('Wool:UnitList')


class UnitCreate(UnitFormMixin, CreateView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(title='إضافة وحدة', message='add', action_url=reverse_lazy('Wool:UnitCreate'))
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'تمت إضافة الوحدة: {self.object}', extra_tags='success')
        return response


class UnitUpdate(UnitFormMixin, UpdateView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(title=f'تعديل الوحدة: {self.object}', message='update',
                       action_url=reverse_lazy('Wool:UnitUpdate', kwargs={'pk': self.object.pk}))
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'تم تعديل الوحدة: {self.object}', extra_tags='success')
        return response


class UnitToggle(UnitFormMixin, UpdateView):
    """Soft delete / restore."""
    form_class = WoolUnitDeleteForm
    deleted = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        name = 'UnitDelete' if self.deleted else 'UnitRestore'
        context.update(title=('حذف' if self.deleted else 'استرجاع') + f' الوحدة: {self.object}',
                       message='delete' if self.deleted else 'restore',
                       action_url=reverse_lazy('Wool:' + name, kwargs={'pk': self.object.pk}))
        return context

    def form_valid(self, form):
        WoolUnit.objects.filter(pk=self.object.pk).update(deleted=self.deleted)
        messages.success(self.request, ('تم حذف' if self.deleted else 'تم استرجاع') + f' الوحدة: {self.object}',
                         extra_tags='success')
        return redirect(self.get_success_url())
