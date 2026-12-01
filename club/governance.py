from datetime import timedelta
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import models, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from .models import Audit, Entry, Finance, Participation, Profile, User, Office
import secrets


class RosterInvite(models.Model):
    name = models.CharField("名册姓名", max_length=60)
    email = models.EmailField("认领邮箱", unique=True)
    claimed = models.OneToOneField(
        User, null=True, blank=True, on_delete=models.PROTECT, verbose_name="认领账号"
    )

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = verbose_name_plural = "老社员待认领名册"


class Term(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT, verbose_name="任职人")
    group = models.ForeignKey(
        Group, on_delete=models.PROTECT, verbose_name="职务权限组"
    )
    start = models.DateField("任期开始")
    end = models.DateField("任期结束")

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.end and self.start and self.end < self.start:
            raise ValidationError("任期结束不能早于开始。")

    class Meta:
        verbose_name = verbose_name_plural = "职务任期"


class Milestone(models.Model):
    entry = models.ForeignKey(
        Entry, on_delete=models.CASCADE, related_name="milestones", verbose_name="项目"
    )
    title = models.CharField("里程碑或分工", max_length=140)
    due = models.DateField("截止日期")
    result = models.TextField("进展与成果", blank=True)
    link = models.URLField("交付链接", blank=True)
    complete = models.BooleanField("已完成", default=False)

    class Meta:
        ordering = ["due"]


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ["title", "due", "result", "link", "complete"]
        widgets = {"due": forms.DateInput(attrs={"type": "date"})}


@login_required
def milestone(request, pk, item=None):
    from .views import manages, pageform, log

    e = get_object_or_404(Entry, kind="project", pk=pk)
    if not manages(request.user, e):
        raise PermissionDenied
    row = get_object_or_404(Milestone, entry=e, pk=item) if item else None
    form = MilestoneForm(request.POST or None, instance=row)
    if request.method == "POST" and form.is_valid():
        m = form.save(commit=False)
        m.entry = e
        m.save()
        log(request.user, "更新里程碑", m)
        return redirect("roster", pk=pk)
    return pageform(request, "项目里程碑", form)


@login_required
def handover(request):
    from .views import money_manager

    if not request.user.has_perm("club.view_term"):
        raise PermissionDenied
    today = timezone.localdate()
    return render(
        request,
        "handover.html",
        {
            "terms": Office.objects.filter(
                end__gte=today, end__lte=today + timedelta(days=60)
            ).select_related("user"),
            "unowned": Entry.objects.filter(owner=None),
            "funds": Finance.objects.filter(paid__lt=F("amount")).exclude(
                kind="budget"
            )
            if money_manager(request.user)
            else [],
        },
    )


class StaffChallenge:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            settings.PRODUCTION
            and request.user.is_authenticated
            and request.user.is_staff
            and request.path not in ("/staff-verification/", "/logout/")
            and request.session.get("staff_verified") != request.user.pk
        ):
            from django.urls import reverse
            from urllib.parse import urlencode

            return redirect(
                reverse("staff_verify")
                + "?"
                + urlencode({"next": request.get_full_path()})
            )
        return self.get_response(request)


@login_required
def staff_verify(request):
    if not request.user.is_staff:
        raise PermissionDenied
    target = request.GET.get("next", "/me/")
    if not url_has_allowed_host_and_scheme(
        target, {request.get_host()}, require_https=settings.PRODUCTION
    ):
        target = "/me/"
    now = int(timezone.now().timestamp())
    msg = ""
    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        if code:
            challenge = request.session.get("staff_challenge", {})
            actual = salted_hmac("staff-2fa", code).hexdigest()
            valid = (
                challenge.get("until", 0) > now
                and challenge.get("tries", 5) < 5
                and constant_time_compare(actual, challenge.get("hash", ""))
            )
            if valid:
                request.session.pop("staff_challenge", None)
                request.session["staff_verified"] = request.user.pk
                request.session.cycle_key()
                return redirect(target)
            challenge["tries"] = challenge.get("tries", 0) + 1
            request.session["staff_challenge"] = challenge
            msg = "验证码无效或已到期。"
        elif (
            now - request.session.get("staff_last_send", 0) >= 60 and request.user.email
        ):
            code = f"{secrets.randbelow(1000000):06d}"
            send_mail(
                "协会管理员登录验证",
                "登录验证码 " + code + "，十分钟内有效。",
                None,
                [request.user.email],
            )
            request.session["staff_challenge"] = {
                "hash": salted_hmac("staff-2fa", code).hexdigest(),
                "until": now + 600,
                "tries": 0,
            }
            request.session["staff_last_send"] = now
            msg = "验证码已发送至管理员绑定邮箱。"
        else:
            msg = "请稍后重试，并确认账号已绑定邮箱。"
    return render(request, "challenge.html", {"notice": msg})
