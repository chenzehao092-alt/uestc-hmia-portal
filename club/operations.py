from decimal import Decimal, InvalidOperation
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone
from .models import Entry, Finance, Participation, Review, STATES
from .forms import MoneyForm
from .views import log, manages, member, money_manager, pageform, scoped, visible

FLOW = {
    "event": {"joined": ["attended"], "attended": ["finished"]},
    "training": {
        "joined": ["attended", "finished"],
        "attended": ["finished"],
        "finished": ["finished"],
    },
    "opportunity": {
        "applied": ["accepted", "withdrawn"],
        "wait": ["accepted", "withdrawn"],
        "accepted": ["finished"],
    },
    "project": {
        "applied": ["accepted", "withdrawn"],
        "accepted": ["finished"],
        "finished": ["finished"],
    },
}


@login_required
def roster(request, pk):
    e = get_object_or_404(scoped(request.user), pk=pk)
    records = (
        e.participants.exclude(state="withdrawn")
        .order_by("created")
        .prefetch_related("ratings")
    )
    expired = e.review_until and e.review_until <= timezone.now()
    if (
        expired
        and not request.user.is_staff
        and (e.org_id or not manages(request.user, e))
    ):
        raise PermissionDenied
    rows = [
        (r, [(s, "撤回申请" if s == "withdrawn" else STATES[s]) for s in FLOW[e.kind].get(r.state, [])]) for r in records
    ]
    return render(
        request,
        "roster.html",
        {
            "e": e,
            "rows": rows,
            "manager": manages(request.user, e),
            "projects": scoped(request.user).filter(kind="project"),
        },
    )


@login_required
@require_POST
@transaction.atomic
def assess(request, pk):
    r = get_object_or_404(Participation, pk=pk)
    e = get_object_or_404(
        Entry.objects.select_for_update().filter(
            pk__in=scoped(request.user).values("pk")
        ),
        pk=r.entry_id,
    )
    r.refresh_from_db()
    if r.user_id == request.user.id or r.state == "withdrawn":
        raise PermissionDenied
    if (
        e.review_until
        and e.review_until <= timezone.now()
        and not request.user.is_staff
        and (e.org_id or not manages(request.user, e))
    ):
        raise PermissionDenied
    action = request.POST.get("action")
    note = request.POST.get("note", "").strip()[:2000]
    score = request.POST.get("score", "").strip()
    if score and (
        not score.isascii() or not score.isdigit() or not 0 <= int(score) <= 100
    ):
        messages.error(request, "请填写 0–100 的整数。")
        return redirect("roster", pk=e.pk)
    if action == "review" and (request.user.is_staff or e.kind == "opportunity") and note and score:
        Review.objects.update_or_create(
            record=r,
            reviewer=request.user,
            defaults={"score": int(score), "note": note},
        )
        log(request.user, "独立评审", r, score + " " + note)
    elif (
        manages(request.user, e)
        and action == "transfer"
        and e.kind == "opportunity"
        and r.state == "accepted"
    ):
        target = get_object_or_404(
            Entry.objects.select_for_update(),
            kind="project",
            pk=request.POST.get("project"),
        )
        if not manages(request.user, target):
            raise PermissionDenied
        existing = (
            target.participants.filter(user=r.user)
            .exclude(state__in=["withdrawn", "returned", "rejected"])
            .first()
        )
        if existing and existing.state in ("accepted", "finished"):
            messages.info(request, "社员已在项目中。")
        elif (
            target.participants.filter(state__in=["accepted", "finished"]).count()
            >= target.capacity
        ):
            messages.error(request, "项目名额已满。")
        else:
            if existing:
                existing.state = "accepted"
                existing.save(update_fields=["state"])
            else:
                target.participants.create(
                    user=r.user,
                    state="accepted",
                    snapshot={"姓名": r.snapshot.get("姓名", ""), "来源机会": e.title},
                )
            log(request.user, "录取转入项目", target, f"申请 #{r.pk}")
    elif manages(request.user, e) and action in FLOW[e.kind].get(r.state, []):
        if (
            action == "accepted"
            and e.participants.filter(state__in=["accepted", "finished"]).count()
            >= e.capacity
        ):
            messages.error(request, "录取名额已满。")
            return redirect("roster", pk=e.pk)
        old = r.get_state_display()
        r.state = action
        r.feedback = note or r.feedback
        if score:
            r.score = int(score)
        r.save()
        log(
            request.user,
            "更新参与记录",
            r,
            f"{old} → {r.get_state_display()} / {r.score} / {r.feedback}",
        )
        r.user.club_notices.create(
            title=e.title + " · " + r.get_state_display(), text=r.feedback
        )
    else:
        messages.error(request, "当前状态或材料不支持这项操作。")
    return redirect("roster", pk=e.pk)


class Submission(forms.Form):
    statement = forms.CharField(
        label="任务报告或贡献说明", max_length=4000, widget=forms.Textarea
    )
    work = forms.URLField(label="作品链接", required=False)


@login_required
def submit_work(request, pk):
    r = get_object_or_404(
        Participation,
        pk=pk,
        user=request.user,
        entry__kind__in=["training", "project"],
        state__in=["joined", "attended", "accepted"],
    )
    form = Submission(
        request.POST or None, initial={"statement": r.statement, "work": r.work}
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            Entry.objects.select_for_update().get(pk=r.entry_id)
            r.refresh_from_db()
            if r.state not in ["joined", "attended", "accepted"]:
                raise PermissionDenied
            r.statement = form.cleaned_data["statement"]
            r.work = form.cleaned_data["work"]
            r.save(update_fields=["statement", "work"])
            log(request.user, "提交任务材料", r)
        return redirect("me")
    return pageform(request, "提交任务与作品", form, "保存材料", r.entry.title)


@login_required
def finances(request):
    if not member(request.user):
        raise PermissionDenied
    qs = (
        Finance.objects.all()
        if money_manager(request.user)
        else Finance.objects.filter(applicant=request.user)
    )
    totals = {
        k: Finance.objects.filter(kind=k).aggregate(
            v=Sum("amount" if k == "budget" else "paid")
        )["v"]
        or Decimal(0)
        for k in ["income", "expense", "budget"]
    }
    groups = {}
    for row in (
        Finance.objects.all()
        .values("entry_id", "entry__title", "kind")
        .annotate(authorized=Sum("amount"), settled=Sum("paid"))
    ):
        key = row["entry_id"]
        values = groups.setdefault(
            key,
            {
                "name": row["entry__title"] or "协会公共经费",
                "budget": 0,
                "committed": 0,
                "paid": 0,
                "remaining": 0,
                "outstanding": 0,
            },
        )
        if row["kind"] == "budget":
            values["budget"] += row["authorized"]
        if row["kind"] == "expense":
            values["committed"] += row["authorized"]
            values["paid"] += row["settled"]
        values["remaining"] = values["budget"] - values["committed"]
        values["outstanding"] = values["committed"] - values["paid"]
    return render(
        request,
        "finance.html",
        {
            "rows": qs.select_related("entry").order_by("-pk"),
            "groups": groups.values(),
            "totals": totals,
            "balance": totals["income"] - totals["expense"],
            "manager": money_manager(request.user),
        },
    )


def bill_form(request, entries):
    form = MoneyForm(
        request.POST if request.method == "POST" else None,
        request.FILES or None,
        initial={"entry": request.GET.get("entry"), "kind": "expense"},
    )
    form.fields["entry"].queryset = entries
    return form


@transaction.atomic
def submit_bill(form, applicant):
    bill = form.save(commit=False)
    bill.paid = 0 if bill.kind == "budget" else bill.amount
    bill.applicant = applicant
    bill.save()
    log(applicant, "登记财务单据", bill)
    return bill


@login_required
def file_expense(request):
    if not money_manager(request.user):
        raise PermissionDenied
    return redirect("admin:file_bill", preserve_request=request.method == "POST")


@login_required
def receipt(request, pk):
    f = get_object_or_404(Finance, pk=pk)
    if f.applicant_id != request.user.id and not money_manager(request.user):
        raise PermissionDenied
    if not f.receipt:
        raise PermissionDenied
    return FileResponse(f.receipt.open("rb"), as_attachment=True)


@login_required
@require_POST
@transaction.atomic
def pay(request, pk, destination="finances"):
    f = get_object_or_404(Finance.objects.select_for_update(), pk=pk)
    if not money_manager(request.user):
        raise PermissionDenied
    if request.POST.get("action") != "pay" or f.kind == "budget":
        return redirect(destination)
    try:
        total = Decimal(request.POST.get("total", ""))
    except InvalidOperation:
        total = Decimal(-1)
    ref = request.POST.get("reference", "").strip()[:120]
    if not total.is_finite() or not f.paid < total <= f.amount or total.as_tuple().exponent < -2 or not ref:
        messages.error(request, "请填写流水号和正确的累计收付金额。")
        return redirect(destination)
    f.paid, f.reference = total, ref
    f.save(update_fields=["paid", "reference"])
    log(request.user, "登记实际收付", f, f"{total} / {ref}")
    return redirect(destination)
