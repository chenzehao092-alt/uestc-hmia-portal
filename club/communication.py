from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import models
from django.shortcuts import get_object_or_404, redirect
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import User, Participation
from .views import manages, log, scoped


class Notice(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="club_notices"
    )
    title = models.CharField(max_length=180)
    text = models.TextField(blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]


@login_required
@require_POST
def interview(request, pk):
    r = get_object_or_404(
        Participation.objects.filter(entry__in=scoped(request.user)),
        pk=pk,
        entry__kind="opportunity",
        state__in=["applied", "wait"],
    )
    e = r.entry
    if (
        not manages(request.user, e)
        or r.user_id == request.user.id
        or (e.review_until and e.review_until <= timezone.now())
    ):
        raise PermissionDenied
    time = parse_datetime(request.POST.get("time", ""))
    place = request.POST.get("place", "").strip()[:200]
    if time and timezone.is_naive(time):
        time = timezone.make_aware(time)
    if not time or time <= timezone.now() or not place:
        messages.error(request, "请填写将来的面试时间和地点。")
    else:
        text = f"{timezone.localtime(time):%Y-%m-%d %H:%M} · {place}"
        Notice.objects.create(user=r.user, title=e.title + " · 面试邀请", text=text)
        log(request.user, "安排面试", r, text)
        messages.success(request, "面试安排已发送至候选人的站内通知。")
    return redirect("roster", pk=e.pk)
