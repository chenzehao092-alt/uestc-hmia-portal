from hashlib import file_digest
from zipfile import ZipFile
from tempfile import SpooledTemporaryFile
from shutil import copyfileobj
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils.cache import patch_cache_control
from .library import archive_path
from .models import ArchiveDocument, Entry, Profile
from .views import log


def readable_documents(user):
    if user.is_staff:
        return ArchiveDocument.objects.all()
    if user.is_authenticated:
        return ArchiveDocument.objects.filter(personal=True, profile__user=user)
    return ArchiveDocument.objects.none()


@login_required
def document(request, pk):
    row = get_object_or_404(readable_documents(request.user), pk=pk)
    stream = SpooledTemporaryFile(max_size=4 * 1024 * 1024)
    try:
        with ZipFile(archive_path(row.category)) as archive, archive.open(row.path) as source:
            copyfileobj(source, stream)
        stream.seek(0)
        if file_digest(stream, "sha256").hexdigest() != row.digest:
            raise Http404("文件版本已变化，请联系管理员核对。")
        stream.seek(0)
        response = FileResponse(stream, as_attachment=True, filename=row.filename, content_type="application/octet-stream")
        patch_cache_control(response, private=True, no_store=True)
        return response
    except (FileNotFoundError, KeyError):
        stream.close()
        raise Http404
    except Exception:
        stream.close()
        raise


class MemberChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.name} · {obj.user.username}"


class FilingForm(forms.Form):
    profile = MemberChoice(label="归属成员", queryset=Profile.objects.select_related("user").order_by("name"),
                           required=False, empty_label="待核对，暂不归入成员档案")
    previous = forms.IntegerField(widget=forms.HiddenInput, required=False)


def filing(site, request, pk):
    row = get_object_or_404(ArchiveDocument.objects.select_related("profile", "entry"), pk=pk, personal=True)
    form = FilingForm(request.POST if request.method == "POST" else None,
                      initial={"profile": row.profile_id, "previous": row.profile_id})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            row = ArchiveDocument.objects.select_for_update().get(pk=pk)
            if row.profile_id != form.cleaned_data["previous"]:
                form.add_error(None, "归属已被更新，请刷新后核对。")
            else:
                old = row.profile_id
                row.profile = form.cleaned_data["profile"]
                row.save(update_fields=["profile"])
                log(request.user, "核对档案归属", row, f"{old} → {row.profile_id}")
                messages.success(request, "材料归属已保存。")
                return redirect("admin:history_files")
    return site.screen(request, "history_filing", "核对个人材料归属", row=row, form=form)


def files(site, request):
    rows = ArchiveDocument.objects.select_related("entry", "profile__user")
    event = request.GET.get("event", "")
    if event:
        rows = rows.filter(entry__archive_key=get_object_or_404(Entry, archive_key=event).archive_key)
    scope = request.GET.get("scope", "pending" if not event else "")
    if scope == "pending":
        rows = rows.filter(personal=True, profile__isnull=True)
    elif scope == "assigned":
        rows = rows.filter(profile__isnull=False)
    elif scope == "shared":
        rows = rows.filter(personal=False)
    q = request.GET.get("q", "").strip()
    if q:
        rows = rows.filter(Q(path__icontains=q) | Q(profile__name__icontains=q) | Q(entry__title__icontains=q))
    return site.screen(request, "history_files", "活动档案材料", page=Paginator(rows, 30).get_page(request.GET.get("page")),
                       events=Entry.objects.exclude(archive_key=None), event=event, scope=scope, query=q)
