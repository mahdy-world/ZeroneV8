"""PDF helpers for cheques (WeasyPrint, same approach as the invoice / factory reports)."""
import base64
import mimetypes
import os
from datetime import datetime

import weasyprint
from django.conf import settings
from django.http import HttpResponse
from django.template.loader import render_to_string

from Core.models import SystemInformation


def file_to_data_uri(field_file):
    """An ImageField file -> data: URI (so WeasyPrint needs no HTTP request / login)."""
    if not field_file:
        return None
    try:
        path = field_file.path
        if not os.path.exists(path):
            return None
        mime = mimetypes.guess_type(path)[0] or 'image/png'
        with open(path, 'rb') as fh:
            return f"data:{mime};base64,{base64.b64encode(fh.read()).decode('utf-8')}"
    except Exception:
        return None


def system_info_with_logo():
    info = SystemInformation.objects.all().last()
    if info is not None:
        info.logo_base64 = file_to_data_uri(info.logo)
    return info


def render_pdf(request, template, context, filename='cheques.pdf'):
    context = dict(context)
    context.setdefault('system_info', system_info_with_logo())
    context.setdefault('printed_at', datetime.now())
    context.setdefault('printed_by', request.user.get_username())
    html_string = render_to_string(template, context)
    pdf = weasyprint.HTML(string=html_string, base_url=request.build_absolute_uri()).write_pdf()
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="{filename}"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response
