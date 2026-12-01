from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from .models import Office
from .views import log

User = get_user_model()


class AppointmentForm(forms.Form):
    role = forms.ChoiceField(label="账号身份", choices=[("member", "社员"), *Office.ROLES])
    start = forms.DateField(label="任期开始", required=False, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    end = forms.DateField(label="任期结束（含当天）", required=False, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def clean(self):
        values = super().clean()
        if values.get("role") != "member":
            if not values.get("start"):
                self.add_error("start", "请选择开始日期。")
            if values.get("start") and values.get("end") and values["end"] < values["start"]:
                self.add_error("end", "结束日期不能早于开始日期。")
        return values


def directory(site, request):
    q = request.GET.get("q", "").strip()
    users = User.objects.select_related("office", "profile").order_by("username")
    if q:
        users = users.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(profile__name__icontains=q))
    return site.screen(request, "offices", "职务任期", query=q, area="offices",
                       page=Paginator(users, 40).get_page(request.GET.get("page")), today=timezone.localdate())


def appoint(site, request, pk):
    if not request.user.has_perm("club.change_office"):
        raise PermissionDenied
    person = get_object_or_404(User.objects.select_related("office"), pk=pk)
    office = getattr(person, "office", None)
    form = AppointmentForm(request.POST if request.method == "POST" else None, initial={
        "role": office.role if office else "member", "start": office.start if office else timezone.localdate(),
        "end": office.end if office else None,
    })
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            list(User.objects.select_for_update().filter(pk__in={request.user.pk, pk}).order_by("pk"))
            if Office.role_for(request.user.pk) != "president":
                raise PermissionDenied
            role = form.cleaned_data["role"]
            if role == "member":
                Office.objects.filter(user_id=pk).delete()
            else:
                Office.objects.update_or_create(user_id=pk, defaults={k: form.cleaned_data[k] for k in ("role", "start", "end")})
            active = Office.role_for(pk) != "member"
            User.objects.filter(pk=pk).update(is_staff=active, is_superuser=False)
            log(request.user, "调整职务任期", person, f"{dict(form.fields['role'].choices)[role]} {form.cleaned_data['start'] or ''} 至 {form.cleaned_data['end'] or '长期'}")
        messages.success(request, "账号身份与任期已更新。")
        return redirect("me" if pk == request.user.pk and not active else "admin:offices")
    return site.screen(request, "appointment", "调整职务任期", person=person, form=form, area="offices")
