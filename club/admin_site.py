from django.contrib import messages
from django.contrib.admin import AdminSite
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path
from functools import partial
from . import contributions, history, library, offices
from django.utils import timezone


class AssociationSite(AdminSite):
    def app_index(self, request, app_label, extra_context=None):
        if not self.get_app_list(request, app_label):
            raise Http404
        return redirect("admin:index")

    def each_context(self, request):
        return {**super().each_context(request), "library_categories": library.CATEGORIES.items(), "baidu_share": library.video_share_url()}

    def get_urls(self):
        from .operations import pay

        return [
            path("contributions/<int:pk>/review/", self.admin_view(contributions.moderate), name="moderate_contribution"),
            path("archives/", self.admin_view(partial(history.files, self)), name="history_files"),
            path("archives/<int:pk>/file/", self.admin_view(partial(history.filing, self)), name="history_filing"),
            path("offices/", self.admin_view(partial(offices.directory, self)), name="offices"),
            path("offices/<int:pk>/", self.admin_view(partial(offices.appoint, self)), name="appoint"),
            path("club/term/", self.admin_view(partial(offices.directory, self))),
            path("library/<slug:category>/", self.admin_view(partial(library.listing, self)), name="library"),
            path("library/<slug:category>/zip/", self.admin_view(library.download), name="library_zip"),
            path("library/<slug:category>/files/<int:number>/", self.admin_view(library.download), name="library_file"),
            path("timeline/<int:pk>/", self.admin_view(self.activity), name="activity"),
            path("expenses/", self.admin_view(self.expenses), name="expenses"),
            path("expenses/new/", self.admin_view(self.file_bill), name="file_bill"),
            path("expenses/<int:pk>/process/", self.admin_view(pay),
                 {"destination": "admin:expenses"}, name="process_bill"),
        ] + super().get_urls()

    def entries(self, request):
        from .models import Entry
        from .views import visible

        if self._registry[Entry].has_view_permission(request):
            return Entry.objects.all()
        return visible(request.user)

    def bills(self, request):
        from .models import Finance

        rows = Finance.objects.select_related("entry", "applicant")
        if request.user.has_perm("club.view_finance") or request.user.has_perm("club.change_finance"):
            return rows
        return rows.filter(applicant=request.user)

    def screen(self, request, template, title, **data):
        request.current_app = self.name
        return TemplateResponse(request, "admin/" + template + ".html", {
            **self.each_context(request), "title": title, **data,
        })

    def index(self, request, extra_context=None):
        from .views import money_manager

        entries = self.entries(request)
        counts = entries.aggregate(total=Count("pk"), upcoming=Count("pk", filter=Q(
            published=True, start__gte=timezone.now())))
        query = request.GET.get("q", "").strip()
        state = request.GET.get("state", "")
        if query:
            entries = entries.filter(Q(title__icontains=query) | Q(host__icontains=query))
        filters = {"draft": Q(published=False),
                   "published": Q(published=True)}
        if state in filters:
            entries = entries.filter(filters[state])
        sample = request.GET.get("sample", "")
        if sample in ("0", "1"):
            entries = entries.filter(sample=sample == "1")
        elif sample == "history":
            entries = entries.exclude(archive_key=None)
        from .models import CONFIRMED_STATES, Participation
        entries = entries.prefetch_related(Prefetch("participants", queryset=Participation.objects.filter(state__in=CONFIRMED_STATES).select_related("user__profile"), to_attr="confirmed_people"))
        page = Paginator(entries.select_related("owner").annotate(pending_count=Count("participants__contributions", filter=Q(participants__contributions__state="pending"))).newest_first(), 12).get_page(request.GET.get("page"))
        return self.screen(request, "operations_home", "活动时间轴", page=page, counts=counts,
                           query=query, state=state, sample=sample, area="timeline", manager=money_manager(request.user),
                           bill_count=self.bills(request).count(), **(extra_context or {}))

    def activity(self, request, pk):
        from .models import CONFIRMED_STATES, Contribution, Entry
        entry = get_object_or_404(self.entries(request).select_related("owner", "org", "prerequisite"), pk=pk)
        full = self._registry[Entry].has_view_permission(request)
        bills = self.bills(request).filter(entry=entry)
        records = entry.participants.filter(Q(state__in=CONFIRMED_STATES) | Q(contributions__state="approved")).distinct().select_related("user__profile").order_by("pk").prefetch_related(
            Prefetch("contributions", queryset=Contribution.objects.filter(state="approved"), to_attr="approved_items"))
        people = {}
        for record in records:
            previous = people.get(record.user_id)
            if previous:
                record.approved_items = previous.approved_items + record.approved_items
            people[record.user_id] = record
        pending = Contribution.objects.filter(record__entry=entry, state="pending").select_related("record__user__profile")
        return self.screen(request, "activity_workspace", entry.title, entry=entry, full=full,
                           roster=True, people=people.values(), pending_items=pending, rows=bills.order_by("-pk")[:5], bill_count=bills.count(),
                           area="timeline")

    def expenses(self, request):
        from .models import Finance
        from .views import money_manager

        rows = self.bills(request)
        entry_id = request.GET.get("entry", "")
        entry = None
        if entry_id:
            if not entry_id.isascii() or not entry_id.isdigit() or len(entry_id) > 18:
                raise Http404
            entry = get_object_or_404(self.entries(request), pk=int(entry_id))
            rows = rows.filter(entry=entry)
        totals = rows.aggregate(
            budget=Sum("amount", filter=Q(kind="budget")),
            expense=Sum("paid", filter=Q(kind="expense")),
            income=Sum("paid", filter=Q(kind="income")),
        )
        kind = request.GET.get("kind", "")
        kinds = Finance._meta.get_field("kind").choices
        if kind in dict(kinds):
            rows = rows.filter(kind=kind)
        return self.screen(request, "expense_desk", "财务与报销", area="finance", totals=totals,
                           manager=money_manager(request.user), kinds=kinds,
                           kind=kind, entry=entry,
                           page=Paginator(rows.order_by("-created", "-pk"), 20).get_page(request.GET.get("page")))

    def file_bill(self, request):
        from .operations import bill_form, submit_bill

        form = bill_form(request, self.entries(request).order_by("-start"))
        if request.method == "POST" and form.is_valid():
            submit_bill(form, request.user)
            messages.success(request, "财务单据已登记。")
            return redirect("admin:expenses")
        return self.screen(request, "expense_form", "新建财务单据", area="finance", form=form)
