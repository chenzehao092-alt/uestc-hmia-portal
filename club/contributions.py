from pathlib import Path
from uuid import uuid4
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.views.decorators.http import require_POST
from .materials import validate_attachment
from .models import CONFIRMED_STATES, Contribution, Participation
from .views import log


class SubmissionForm(forms.ModelForm):
    submission_key = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)

    class Meta:
        model = Contribution
        fields = ("title", "text", "file", "link", "submission_key")
        help_texts = {"file": "支持文档、表格、演示稿和图片，最大 8 MB。"}

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        return validate_attachment(upload) if upload else upload

    def clean(self):
        values = super().clean()
        if not any(values.get(k) for k in ("text", "file", "link")):
            raise forms.ValidationError("请填写说明、上传附件或提供作品链接。")
        return values


@login_required
def submit(request, pk):
    record = get_object_or_404(Participation.objects.select_related("entry"), pk=pk, user=request.user,
                               state__in=CONFIRMED_STATES)
    form = SubmissionForm(request.POST if request.method == "POST" else None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            record = get_object_or_404(Participation.objects.select_for_update(), pk=pk, user=request.user,
                                       state__in=CONFIRMED_STATES)
            if not record.contributions.filter(submission_key=form.cleaned_data["submission_key"]).exists():
                item = form.save(commit=False)
                item.record = record
                item.save()
                log(request.user, "提交活动内容", item)
        messages.success(request, "已提交，等待管理员审核。")
        return redirect("contribute", pk=pk)
    return render(request, "contribute.html", {"record": record, "form": form,
                  "items": record.contributions.all(), "materials": record.entry.materials.all()})


@login_required
def attachment(request, pk):
    rows = Contribution.objects.exclude(file="")
    if not request.user.is_staff:
        rows = rows.filter(record__user=request.user)
    item = get_object_or_404(rows, pk=pk)
    response = FileResponse(item.file.open("rb"), as_attachment=True, filename=Path(item.file.name).name,
                            content_type="application/octet-stream")
    patch_cache_control(response, private=True, no_store=True)
    return response


@require_POST
@transaction.atomic
def moderate(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    item = get_object_or_404(Contribution.objects.select_for_update().select_related("record"), pk=pk)
    if item.record.user_id == request.user.pk:
        raise PermissionDenied
    decision = request.POST.get("decision")
    note = request.POST.get("note", "").strip()
    if item.state != "pending":
        messages.info(request, "这份内容已处理。")
    elif decision not in ("approved", "returned") or len(note) > 500 or (decision == "returned" and not note):
        messages.error(request, "退回时请填写原因，审核意见最多 500 字。")
    else:
        item.state, item.note, item.reviewer, item.reviewed = decision, note, request.user, timezone.now()
        item.save(update_fields=["state", "note", "reviewer", "reviewed"])
        log(request.user, "审核活动内容", item, item.get_state_display())
        item.record.user.club_notices.create(title=f"活动内容{item.get_state_display()}", text=f"{item.title}　{note}")
        messages.success(request, f"内容{item.get_state_display()}。")
    return redirect("admin:activity", pk=item.record.entry_id)


def approved_for(user):
    return Contribution.objects.filter(record__user=user, state="approved").select_related("record__entry")
