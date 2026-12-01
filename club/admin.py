from django.shortcuts import redirect
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import (
    AssociationContact,
    Audit,
    CONFIRMED_STATES,
    Entry,
    Finance,
    Participation,
    Profile,
    RequestNote,
)
from .views import log
from .covers import EntryForm
from .models import ProjectResult, ResultSource
from .results import ResultForm
from .materials import Material
from .communication import Notice




admin.site.site_header = "人机智能协会 · 管理后台"
admin.site.site_title = "协会管理"
admin.site.index_title = "协会业务管理"


@admin.register(AssociationContact)
class AssociationContactAdmin(admin.ModelAdmin):
    fields = ("email", "phone", "wechat", "wechat_public", "qq_group", "address")
    list_display = ("__str__", "email")

    def changelist_view(self, request, extra_context=None):
        return redirect("admin:club_associationcontact_change", 1)

    def response_post_save_change(self, request, obj):
        return redirect("admin:club_associationcontact_change", obj.pk)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ResultSourceInline(admin.TabularInline):
    model = ResultSource
    extra = 0
    fields = ("citation", "document")


@admin.register(ProjectResult)
class ResultAdmin(admin.ModelAdmin):
    form = ResultForm
    fields = (*ResultForm.Meta.fields, "public_summary", "author", "state", "note")
    readonly_fields = ("author",)
    list_display = ("title", "entry", "credit", "state", "recorded_period")
    list_filter = ("state", "track")
    search_fields = ("title", "description", "credit", "entry__title")

    def get_inlines(self, request, obj):
        if request.method == "POST" and "sources-TOTAL_FORMS" not in request.POST:
            return ()
        return (ResultSourceInline,)

    def get_changeform_initial_data(self, request):
        data = super().get_changeform_initial_data(request)
        data["state"] = "approved"
        return data

    def save_model(self, request, obj, form, change):
        if not change:
            obj.author = request.user
        super().save_model(request, obj, form, change)
        if change and "state" in form.changed_data and obj.author_id:
            obj.author.club_notices.create(title=f"项目成果{obj.get_state_display()}", text=f"{obj.title}　{obj.note}")


class ActivityResultInline(admin.StackedInline):
    model = ProjectResult
    form = ResultForm
    fields = ("title", "track", "recorded_period", "description", "credit", "link", "file")
    verbose_name = "活动成果"
    verbose_name_plural = "新增活动成果（保存后发布）"
    extra = 0
    can_delete = False

    def get_queryset(self, request):
        # Existing results are edited in the results workspace, including their reviews.
        return super().get_queryset(request).none()


@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    change_form_template = "admin/entry_change.html"

    def changelist_view(self, request, extra_context=None):
        if request.method == "GET" and "_popup" not in request.GET:
            return redirect("admin:index")
        return super().changelist_view(request, extra_context)

    list_display = ("title", "kind", "host", "published", "sample")
    list_filter = ("kind", "published", "sample")
    search_fields = ("title", "host")
    form = EntryForm
    fieldsets = (
        ("活动概况", {"fields": ("title", "track", "summary", "body", "cover")}),
        ("活动安排", {"fields": ("place", "start", "deadline", "host", "owner", "capacity")}),
        ("活动资料", {"fields": ("related_files",)}),
        ("成果与发布", {"fields": ("deliverable", ("public", "published"), "sample")}),
    )

    def get_inlines(self, request, obj):
        if obj and (request.method != "POST" or "results-TOTAL_FORMS" in request.POST):
            return (ActivityResultInline,)
        return ()

    def save_formset(self, request, form, formset, change):
        if formset.model is ProjectResult:
            for item in formset.save(commit=False):
                item.author, item.state = request.user, "approved"
                item.save()
                log(request.user, "发布活动成果", item)
            formset.save_m2m()
        else:
            super().save_formset(request, form, formset, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        entry = form.instance
        for upload in form.cleaned_data["related_files"]:
            doc = Material.objects.create(entry=entry, title=upload.name[:120], file=upload)
            log(request.user, "添加活动资料", doc)

    actions = ("publish",)

    @admin.action(permissions=["change"], description="发布所选事项")
    def publish(self, request, qs):
        for e in qs:
            e.published = True
            e.save(update_fields=["published"])
            log(request.user, "发布", e)

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        from .contributions import approved_for
        if obj:
            context["approved_work"] = approved_for(obj.user)
        return super().render_change_form(request, context, add, change, form_url, obj)

    change_list_template = "admin/profile_list.html"
    change_form_template = "admin/profile_change.html"
    readonly_fields = ("user",)

    list_display = ("name", "college", "verified", "state")
    list_filter = ("state", "verified")
    search_fields = ("name", "user__email")
    actions = ("approve",)

    @admin.action(description="确认已验证邮箱的成员入会")
    def approve(self, request, qs):
        for p in qs.filter(verified=True):
            p.state = "active"
            p.save(update_fields=["state"])
            log(request.user, "核验会籍", p)


@admin.register(RequestNote)
class CorrectionAdmin(admin.ModelAdmin):
    list_display = ("user", "item", "created", "reply")
    readonly_fields = ("user", "item", "text", "created")


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Audit)
class AuditAdmin(ReadOnly):
    list_display = ("at", "actor", "action", "target")
    search_fields = ("action", "target")


class ApplicationStatusFilter(admin.SimpleListFilter):
    title = "申请状态"
    parameter_name = "application_status"
    groups = {
        "pending": ("待审核", ("applied", "wait")),
        "approved": ("已通过", CONFIRMED_STATES),
        "withdrawn": ("已撤回", ("withdrawn",)),
    }

    def lookups(self, request, model_admin):
        return [(key, label) for key, (label, _) in self.groups.items()]

    def queryset(self, request, queryset):
        if self.value() in self.groups:
            return queryset.filter(state__in=self.groups[self.value()][1])
        return queryset


@admin.register(Participation)
class PartAdmin(ReadOnly):
    list_display = ("entry", "user", "application_status", "score", "review_link")
    list_filter = (ApplicationStatusFilter,)
    search_fields = ("entry__title", "user__username", "user__profile__name")

    @admin.display(description="申请状态")
    def application_status(self, obj):
        for label, states in ApplicationStatusFilter.groups.values():
            if obj.state in states:
                return label
        return obj.get_state_display()

    @admin.display(description="报名管理")
    def review_link(self, obj):
        return format_html('<a href="{}">查看本场报名</a>', reverse("roster", args=[obj.entry_id]))
    exclude = ("begin", "end")


@admin.register(Finance)
class FinanceAdmin(ReadOnly):
    list_display = ("title", "applicant", "kind", "amount", "paid")
    exclude = ("receipt",)
