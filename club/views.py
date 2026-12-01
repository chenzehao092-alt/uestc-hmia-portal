import csv
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .forms import (
    Application,
    MoneyForm,
    ProfileForm,
    Signup,
    share_options,
)
from .models import (
    AssociationContact,
    Audit,
    Entry,
    Finance,
    KINDS,
    Participation,
    Profile,
    RequestNote,
    Review,
    STATES,
    TRACKS,
)

ACTIVITY_KINDS = ["event", "training", "opportunity"]
DIRECTORIES = {
    "activities": ("活动广场", ACTIVITY_KINDS),
    "projects": ("项目成果", ["project"]),
    "search": ("全站搜索", list(KINDS)),
}


def context(request):
    data = {"navkey": request.path.strip("/").split("/")[0]}
    if request.path.startswith("/manage/") and request.user.is_staff:
        from django.contrib import admin
        data.update(admin.site.each_context(request), tool_base="admin/activity_tool.html", area="timeline")
    return data


def member(user):
    return user.is_authenticated and (
        user.is_staff
        or Profile.objects.filter(
            user=user, verified=True, state__in=["active", "alumni"]
        ).exists()
    )


def visible(user):
    qs = Entry.objects.filter(published=True)
    return qs if member(user) else qs.filter(public=True)


def money_manager(user):
    return user.is_superuser or user.has_perm("club.change_finance")


def manages(user, e):
    if user.is_staff:
        return True
    if e.org_id and not e.org.approved:
        return False
    return e.owner_id == user.id


def scoped(user):
    if user.is_staff:
        return Entry.objects.all()
    allowed_org = Q(org__isnull=True) | Q(org__approved=True)
    return Entry.objects.filter(
        allowed_org, Q(owner=user) | Q(reviewers=user)
    ).distinct()


def log(user, action, obj, detail=""):
    Audit.objects.create(
        actor=user,
        action=action,
        target=f"{obj._meta.model_name} #{obj.pk}",
        detail=detail,
    )


def pageform(req, title, form, button="保存", intro=""):
    return render(req, "form.html", locals())


def profile_for(user):
    return Profile.objects.get_or_create(
        user=user,
        defaults={
            "name": user.get_full_name() or user.username,
            "verified": user.is_superuser,
            "state": "active" if user.is_superuser else "pending",
        },
    )[0]


def home(request):
    entries = visible(request.user)
    activities = entries.filter(kind__in=ACTIVITY_KINDS).newest_first()
    return render(
        request,
        "home.html",
        {
            "cards": activities[:2],
            "agenda": entries.filter(start__gte=timezone.now())
            .order_by("start")[:4],
        },
    )


def directory(request, section):
    title, kinds = DIRECTORIES[section]
    rows = visible(request.user).filter(kind__in=kinds)
    query = request.GET.get("q", "").strip()[:140]
    track = request.GET.get("track", "")
    if query:
        rows = rows.filter(
            Q(title__icontains=query)
            | Q(summary__icontains=query)
            | Q(host__icontains=query)
            | Q(body__icontains=query)
            | Q(track__in=[key for key, label in TRACKS.items() if query in label])
        )
    if track in TRACKS:
        rows = rows.filter(track=track)
    search_context = {}
    if section == "search":
        kind = request.GET.get("kind", "")
        if kind in kinds:
            rows = rows.filter(kind=kind)
        search_context = {"kind": kind, "types": KINDS.items()}
    from .results import catalog
    results = []
    if section == "projects" or (section == "search" and not request.GET.get("open") and
                                 request.GET.get("kind", "") in ("", "result")):
        results = catalog(request.user, query, track)
    if section == "search":
        search_context["types"] = [*KINDS.items(), ("result", "项目成果")]
        if request.GET.get("kind") == "result":
            rows = rows.none()
    if section != "projects" and request.GET.get("open"):
        rows = rows.filter(deadline__gt=timezone.now())
    return render(
        request,
        "directory.html",
        {
            "title": title,
            "section": section,
            "rows": rows.newest_first(),
            "results": results,
            "tracks": TRACKS.items(),
            "track": track,
            **search_context,
            "query": query,
        },
    )


def detail(request, pk):
    rows = visible(request.user)
    if request.user.is_authenticated:
        rows = Entry.objects.filter(Q(pk__in=rows) | Q(pk__in=scoped(request.user)))
    e = get_object_or_404(rows, pk=pk)
    mine = (
        e.participants.filter(user=request.user).order_by("-pk").first()
        if request.user.is_authenticated
        else None
    )
    used = e.participants.filter(
        state__in=["joined", "accepted", "attended", "finished"]
    ).count()
    from .materials import allowed_materials

    return render(
        request,
        "detail.html",
        {
            "project_results": e.results.filter(state="approved") if e.published else [],
            "materials": allowed_materials(request.user, e),
            "e": e,
            "mine": mine,
            "used": used,
            "can_manage": request.user.is_authenticated
            and scoped(request.user).filter(pk=pk).exists(),
        },
    )


def about(request):
    contact = AssociationContact.objects.first()
    return render(request, "about.html", {"contact": contact})


class MemberLogin(LoginView):
    template_name = "login.html"

    def form_valid(self, form):
        profile_for(form.get_user())
        return super().form_valid(form)


def send_verification(request):
    token = signing.dumps(
        {"u": request.user.pk, "email": request.user.email}, salt="verify"
    )
    url = request.build_absolute_uri(reverse("verify", args=[token]))
    send_mail(
        "验证协会账号邮箱",
        f"请在两天内打开此链接完成验证：\n{url}",
        None,
        [request.user.email],
    )


def signup(request):
    form = Signup(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            form.add_error("email", "这个邮箱已注册。")
        else:
            login(request, user, backend="club.access.OfficeBackend")
            return resend(request)
    return pageform(
        request,
        "注册协会账号",
        form,
        "创建账号",
        "已有社员与新成员均可在此注册，邮箱也是你的登录账号。",
    )


@login_required
@require_POST
def resend(request):
    profile_for(request.user)
    if not request.user.profile.verified:
        try:
            send_verification(request)
            messages.success(request, "验证邮件已发出。请检查邮箱。")
        except (OSError, RuntimeError):
            messages.error(request, "邮件服务暂时不可用，可稍后重新发送。")
    return redirect("me")


def verify(request, token):
    try:
        data = signing.loads(token, salt="verify", max_age=172800)
        p = get_object_or_404(Profile, user_id=data["u"], user__email=data["email"])
        p.verified = True
        p.save(update_fields=["verified"])
        messages.success(request, "邮箱已验证。秘书处核验会籍后即可开放内部权限。")
    except signing.BadSignature:
        messages.error(request, "验证链接已失效，请重新发送。")
    return redirect("me")


@login_required
def me(request):
    from .contributions import approved_for
    p = profile_for(request.user)
    records = request.user.participations.select_related("entry").order_by("-created")
    return render(
        request,
        "me.html",
        {
            "p": p,
            "records": records,
            "approved_work": approved_for(request.user),
            "personal_archive": p.archive_documents.select_related("entry").order_by("-entry__start", "path"),
            "certs": records.filter(state="finished"),
            "notes": RequestNote.objects.filter(user=request.user).order_by("-pk"),
            "managed": scoped(request.user),
        },
    )


@login_required
def edit_profile(request):
    form = ProfileForm(request.POST or None, instance=profile_for(request.user))
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("me")
    return pageform(request, "编辑个人档案", form)


@login_required
def cv(request):
    p = profile_for(request.user)
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = 'attachment; filename="association-records.csv"'
    response.write("\ufeff")
    w = csv.writer(response)

    def safe(value):
        s = str(value) if value is not None else ""
        return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s

    w.writerow(["姓名", "事项", "类别", "进度", "成绩", "贡献与反馈"])
    for r in request.user.participations.select_related("entry"):
        w.writerow(
            [
                safe(v)
                for v in (
                    p.name,
                    r.entry.title,
                    r.entry.get_kind_display(),
                    r.get_state_display(),
                    r.score,
                    r.feedback,
                )
            ]
        )
    from .contributions import approved_for
    for item in approved_for(request.user):
        w.writerow([safe(p.name), safe(item.record.entry.title), "个人活动内容", "审核通过", "", safe(item.title + " " + item.text)])
    return response


@login_required
def apply(request, pk):
    p = profile_for(request.user)
    e = get_object_or_404(visible(request.user), pk=pk)
    if not member(request.user) and (e.kind != "event" or not p.verified):
        messages.info(request, "请先验证邮箱；内部业务还需秘书处核验会籍。")
        return redirect("me")
    form = Application(
        request.POST if request.method == "POST" else None, entry=e, member=request.user
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            e = Entry.objects.select_for_update().get(pk=pk)
            records = e.participants
            current = records.filter(user=request.user).exclude(
                state__in=["withdrawn", "rejected", "returned"]
            )
            data = form.cleaned_data
            reason = ""
            if e.closed or not e.published:
                reason = "本事项已关闭。"
            elif current.exists():
                reason = "你已提交过，请在个人工作台查看进度。"
            elif (
                e.prerequisite_id
                and not Participation.objects.filter(
                    user=request.user, entry_id=e.prerequisite_id, state="finished"
                ).exists()
            ):
                reason = "请先完成要求的前置培训。"
            state = "applied"
            if e.kind in ("event", "training"):
                state = (
                    "wait"
                    if records.filter(
                        state__in=["joined", "attended", "finished"]
                    ).count()
                    >= e.capacity
                    else "joined"
                )
            if reason:
                form.add_error(None, reason)
            else:
                snap = {"姓名": p.name}
                if e.kind == "opportunity":
                    snap.update(
                        {
                            label: value
                            for k, label, value in share_options(request.user)
                            if k in data["share"]
                        }
                    )
                    snap["本轮评审标准"] = e.rules
                r = records.create(
                    user=request.user,
                    state=state,
                    statement=data.get("statement", ""),
                    work=data.get("work", ""),
                    snapshot=snap,
                )
                log(request.user, "提交申请", r)
                messages.success(request, STATES[state])
                return redirect("detail", pk=pk)
    label = {
        "opportunity": "提交申请",
        "project": "申请加入项目",
    }.get(e.kind, "确认报名")
    info = e.title + " · " + e.place
    if e.kind == "opportunity":
        info += "。评委将看到你的姓名、申请说明、提交的作品及你勾选的资料。"
    return pageform(request, label, form, label, info)


@login_required
@require_POST
@transaction.atomic
def withdraw(request, pk):
    item = get_object_or_404(Participation, user=request.user, pk=pk)
    e = Entry.objects.select_for_update().get(pk=item.entry_id)
    item.refresh_from_db()
    if item.state in ["joined", "wait", "applied", "accepted"]:
        was_joined = item.state == "joined"
        item.state = "withdrawn"
        item.save(update_fields=["state"])
        log(request.user, "撤回", item)
        if was_joined and not e.closed:
            waiting = e.participants.filter(state="wait").order_by("created").first()
            if waiting:
                waiting.state = "joined"
                waiting.save(update_fields=["state"])
                waiting.user.club_notices.create(
                    title=e.title + " · 候补递补", text="你已获得正式名额，请按时参加。"
                )
        messages.success(request, "已撤回。")
    return redirect("me")


@login_required
def edit_entry(request, pk=None):
    permission = "club.change_entry" if pk else "club.add_entry"
    if not request.user.is_staff or not request.user.has_perm(permission):
        raise PermissionDenied
    if pk:
        entry = get_object_or_404(Entry, pk=pk)
        return redirect("admin:club_entry_change", entry.pk)
    return redirect("admin:club_entry_add")


@login_required
@require_POST
def correction(request, pk):
    item = get_object_or_404(Participation, user=request.user, pk=pk)
    note = request.POST.get("text", "").strip()[:2000]
    if note:
        RequestNote.objects.create(user=request.user, item=item, text=note)
        messages.success(request, "已提交复核申请。")
    return redirect("me")
