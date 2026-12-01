from pathlib import Path
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import models
from django.http import FileResponse
from django.utils.cache import patch_cache_control
from django.shortcuts import get_object_or_404, redirect
from .models import CONFIRMED_STATES, Entry
from .views import log, manages, pageform, visible


class Material(models.Model):
    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="materials")
    title = models.CharField("材料名称", max_length=120)
    file = models.FileField("文件", upload_to="materials/%Y/%m")
    audience = models.CharField(
        "可见范围",
        max_length=12,
        choices={"public": "跟随事项可见范围", "participant": "仅确认参与者与负责人"},
        default="participant",
    )

    class Meta:
        verbose_name = verbose_name_plural = "活动与项目材料"


class MaterialForm(forms.ModelForm):
    class Meta:
        model = Material
        fields = ["title", "file", "audience"]

    def clean_file(self):
        f = self.cleaned_data["file"]
        return validate_attachment(f)


def validate_attachment(f):
    if f.size > 8 * 1024 * 1024 or Path(f.name).suffix.lower() not in {
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png",
        ".txt",
        ".csv",
        ".md",
        ".doc", ".xls", ".ppt", ".webp", ".zip",
        ".pptx",
        ".docx",
        ".xlsx",
    }:
        raise forms.ValidationError("请上传 8 MB 以内的文档、表格、演示稿、图片或 ZIP。")
    return f


def allowed_materials(user, e):
    all_files = e.materials.all()
    if user.is_authenticated and (
        manages(user, e)
        or e.participants.filter(
            user=user,
            state__in=[
                "joined",
                "accepted",
                "attended",
                "finished",
                "borrowed",
                "returned",
            ],
        ).exists()
    ):
        return all_files
    return all_files.filter(audience="public")


@login_required
def upload(request, pk):
    e = get_object_or_404(Entry, pk=pk)
    if not request.user.is_staff or not request.user.has_perm("club.change_entry"):
        raise PermissionDenied
    form = MaterialForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        doc = form.save(commit=False)
        doc.entry = e
        doc.save()
        log(request.user, "添加材料", doc)
        messages.success(request, "材料已保存。")
        return redirect("detail", pk=pk)
    return pageform(request, "上传活动资料", form, "保存材料", e.title)


def download(request, pk):
    doc = get_object_or_404(Material.objects.select_related("entry"), pk=pk)
    get_object_or_404(Entry, pk=doc.entry_id)
    owns = request.user.is_authenticated and manages(request.user, doc.entry)
    participant = request.user.is_authenticated and doc.entry.participants.filter(user=request.user, state__in=CONFIRMED_STATES).exists()
    if not owns and not participant and not visible(request.user).filter(pk=doc.entry_id).exists():
        raise PermissionDenied
    get_object_or_404(allowed_materials(request.user, doc.entry), pk=pk)
    response = FileResponse(doc.file.open("rb"), as_attachment=True)
    patch_cache_control(response, private=True, no_store=True)
    return response
