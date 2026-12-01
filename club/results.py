from pathlib import Path

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.cache import patch_cache_control

from .materials import validate_attachment
from .history import readable_documents
from .models import ProjectResult, TRACKS
from .views import log, visible


class ResultFileInput(forms.ClearableFileInput):
    template_name = "result_file_input.html"


class ResultForm(forms.ModelForm):
    class Meta:
        model = ProjectResult
        fields = ("title", "track", "recorded_period", "description", "credit", "entry", "link", "file")
        widgets = {"file": ResultFileInput()}
        help_texts = {
            "credit": "可填写个人或团队希望公开的名称。",
            "entry": "独立完成的成果可留空。关联活动时，展示范围跟随活动。",
            "file": "可选，最大 8 MB。审核通过后，关联活动的读者可下载附件。独立成果的附件随成果发布。",
        }

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        return validate_attachment(upload) if self.add_prefix("file") in self.files and upload else upload

    def clean(self):
        data = super().clean()
        if data.get("state") == "returned" and not data.get("note"):
            self.add_error("note", "请填写退回原因，方便社员修改。")
        return data


def published(user, *, include_summaries=True):
    scope = Q(entry__isnull=True) | Q(entry__in=visible(user))
    if include_summaries:
        scope |= Q(public_summary=True)
    return ProjectResult.objects.filter(state="approved").filter(scope).select_related("entry")


def catalog(user, q, track):
    rows = published(user)
    if track in TRACKS:
        rows = rows.filter(track=track)
    if q:
        rows = rows.filter(Q(title__icontains=q) | Q(description__icontains=q) |
                           Q(credit__icontains=q) | Q(entry__in=visible(user), entry__title__icontains=q) |
                           Q(track__in=[key for key, label in TRACKS.items() if q in label]))
    return rows


@login_required
@transaction.atomic
def submit(request, pk=None):
    item = None
    if pk is not None:
        item = get_object_or_404(ProjectResult.objects.select_for_update(), pk=pk,
                                 author=request.user, state="returned")
    form = ResultForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=item)
    form.fields["entry"].queryset = visible(request.user).newest_first()
    if request.method == "POST" and form.is_valid():
        result = form.save(commit=False)
        result.author, result.state, result.note = request.user, "pending", ""
        result.save()
        log(request.user, "提交项目成果", result)
        messages.success(request, "成果已提交，可在我的工作台查看审核结果。")
        return redirect("me")
    return render(request, "form.html", {"title": "修改并重新提交成果" if item else "提交项目成果",
                  "button": "提交审核", "form": form, "intro": item.note if item else "提交前请确认说明、作品链接及附件可以向读者展示。"})


def result_for(request, pk, *, include_summaries=True):
    rows = published(request.user, include_summaries=include_summaries)
    if request.user.is_authenticated:
        rows = ProjectResult.objects.all() if request.user.is_staff else ProjectResult.objects.filter(
            Q(pk__in=rows) | Q(author=request.user))
    return get_object_or_404(rows.select_related("entry"), pk=pk)


def detail(request, pk):
    item = result_for(request, pk)
    show_entry = item.entry_id and (request.user.is_staff or visible(request.user).filter(pk=item.entry_id).exists())
    is_author = request.user.is_authenticated and request.user.pk == item.author_id
    sources = item.sources.annotate(can_read=Exists(
        readable_documents(request.user).filter(pk=OuterRef("document_id"))))
    return render(request, "result_detail.html", {"item": item, "show_entry": show_entry,
                  "sources": sources, "show_resources": not item.entry_id or show_entry or is_author})


def download(request, pk):
    item = result_for(request, pk, include_summaries=False)
    if not item.file:
        raise Http404
    response = FileResponse(item.file.open("rb"), as_attachment=True, filename=Path(item.file.name).name,
                            content_type="application/octet-stream")
    patch_cache_control(response, private=True, no_store=True)
    return response
