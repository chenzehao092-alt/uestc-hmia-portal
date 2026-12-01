from io import BytesIO
from uuid import uuid4
from django import forms
from django.core.files.base import ContentFile
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.cache import patch_cache_control
from PIL import Image, ImageOps, UnidentifiedImageError
from .materials import validate_attachment
from .models import Entry


class CoverInput(forms.ClearableFileInput):
    template_name = "admin/cover_input.html"


class RelatedUploadInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class RelatedUploads(forms.FileField):
    widget = RelatedUploadInput

    def clean(self, data, initial=None):
        values = data if isinstance(data, (tuple, list)) else [data]
        clean_one = super().clean
        return [validate_attachment(clean_one(value)) for value in values if value]


class EntryForm(forms.ModelForm):
    related_files = RelatedUploads(label="上传活动资料", required=False, help_text="可一次选择多个文件，每份不超过 8 MB。上传后管理员和已确认的参与人可下载。")

    class Meta:
        model = Entry
        fields = "__all__"
        widgets = {"cover": CoverInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}
        help_texts = {"cover": "支持 JPG、PNG、WebP，最大 8 MB。留空可直接发布文字活动。"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["start"].required = False
        self.fields["deadline"].required = False
        self.fields["start"].help_text = "确切日期未知时可以留空。"
        self.fields["deadline"].help_text = "留空表示不开放报名。"

    def clean_cover(self):
        upload = self.cleaned_data.get("cover")
        if not upload or "cover" not in self.files:
            return upload
        if upload.size > 8 * 1024 * 1024:
            raise forms.ValidationError("配图请控制在 8 MB 以内。")
        try:
            with Image.open(upload) as original:
                if original.format not in ("JPEG", "PNG", "WEBP") or original.width * original.height > 24000000:
                    raise forms.ValidationError("请选择 2400 万像素以内的 JPG、PNG 或 WebP 图片。")
                image = ImageOps.exif_transpose(original).convert("RGBA" if original.has_transparency_data else "RGB")
                image.thumbnail((2400, 2400))
                output = BytesIO()
                image.save(output, "WEBP", quality=87)
        except (OSError, UnidentifiedImageError, Image.DecompressionBombError, ValueError):
            raise forms.ValidationError("图片无法读取，请重新上传。")
        return ContentFile(output.getvalue(), name=f"{uuid4().hex}.webp")


def cover(request, pk):
    from .views import scoped, visible

    entries = visible(request.user)
    if request.user.is_authenticated:
        entries = Entry.objects.filter(Q(pk__in=entries) | Q(pk__in=scoped(request.user)))
    entry = get_object_or_404(entries, pk=pk)
    if not entry.cover:
        raise Http404
    response = FileResponse(entry.cover.open("rb"), content_type="image/webp")
    patch_cache_control(response, private=True, no_store=True)
    return response
