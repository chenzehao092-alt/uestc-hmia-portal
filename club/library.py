import os
from pathlib import Path, PurePosixPath
from tempfile import SpooledTemporaryFile
from shutil import copyfileobj
from zipfile import ZipFile
from django.conf import settings
from django.http import FileResponse, Http404
from django.shortcuts import redirect
from django.urls import reverse

CATEGORIES = {
    "governance": ("协会管理", "01_协会管理.zip"),
    "recruitment": ("招新与宣传", "02_招新与宣传.zip"),
}
EVENT_ARCHIVES = {
    "activities": ("活动与交流", "03_活动与交流.zip"),
    "internships": ("研学与实习", "04_研学与实习.zip"),
}
SOURCE_ARCHIVES = {**CATEGORIES, **EVENT_ARCHIVES}
def video_share_url():
    local_setting = settings.STATE / "video-share-url"
    return os.environ.get("HMIA_VIDEO_SHARE_URL") or (
        local_setting.read_text(encoding="utf-8").strip() if local_setting.is_file() else ""
    )


def archive_path(category):
    if category not in SOURCE_ARCHIVES:
        raise Http404
    return Path(settings.MEDIA_ROOT) / "library" / SOURCE_ARCHIVES[category][1]


def listing(site, request, category):
    if category in EVENT_ARCHIVES:
        return redirect(reverse("admin:index", query={"sample": "history"}))
    archive = archive_path(category)
    q = request.GET.get("q", "").strip()
    files = []
    if archive.exists():
        with ZipFile(archive) as source:
            for number, info in enumerate(source.infolist()):
                if info.is_dir():
                    continue
                path = PurePosixPath(info.filename)
                folder = "/".join(path.parts[1:-1]) or "综合资料"
                if q.casefold() in (folder + "/" + path.name).casefold():
                    files.append((folder, path.name, info.file_size, number))
    return site.screen(request, "library", CATEGORIES[category][0], category=category, query=q,
                       files=sorted(files), installed=archive.exists())


def download(request, category, number=None):
    if category not in CATEGORIES:
        raise Http404
    archive = archive_path(category)
    if not archive.is_file():
        raise Http404
    if number is None:
        return FileResponse(archive.open("rb"), as_attachment=True, filename=archive.name)
    with ZipFile(archive) as source:
        entries = source.infolist()
        if not 0 <= number < len(entries) or entries[number].is_dir():
            raise Http404
        entry = entries[number]
        stream = SpooledTemporaryFile(max_size=4 * 1024 * 1024)
        try:
            with source.open(entry) as original:
                copyfileobj(original, stream)
            stream.seek(0)
            return FileResponse(stream, as_attachment=True, filename=PurePosixPath(entry.filename).name,
                                content_type="application/octet-stream")
        except Exception:
            stream.close()
            raise
