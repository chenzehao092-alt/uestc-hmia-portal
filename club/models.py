from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from .result_dates import result_period, validate_result_period

User = settings.AUTH_USER_MODEL
KINDS = {
    "event": "活动",
    "training": "培训",
    "opportunity": "合作机会",
    "project": "项目",
}
TRACKS = {"bci": "脑机接口", "robot": "具身智能", "general": "综合交流"}
PROFILE_DIRECTIONS = {TRACKS[track]: TRACKS[track] for track in ("robot", "bci")}
PHONE_VALIDATOR = RegexValidator(
    r"\A\+?[0-9() -]*[0-9][0-9() -]*\Z", "请输入有效的电话号码。"
)
STATES = {
    "joined": "报名成功",
    "wait": "候补中",
    "applied": "待审核",
    "accepted": "已通过",
    "rejected": "未通过",
    "withdrawn": "已撤回",
    "attended": "已出席",
    "finished": "已完成",
    "borrowed": "使用中",
    "returned": "已归还",
}
class AssociationContact(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    email = models.EmailField("协会邮箱", blank=True)
    phone = models.CharField(
        "联系电话",
        max_length=32,
        blank=True,
        validators=[PHONE_VALIDATOR],
    )
    wechat = models.CharField("微信号", max_length=80, blank=True)
    wechat_public = models.CharField("微信公众号", max_length=100, blank=True)
    qq_group = models.CharField("QQ群", max_length=40, blank=True)
    address = models.CharField("联系地址", max_length=200, blank=True)

    def __str__(self):
        return "协会联系方式"

    @property
    def phone_dial(self):
        return self.phone.translate(str.maketrans("", "", " ()-"))

    class Meta:
        verbose_name = verbose_name_plural = "协会联系方式"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(id=1), name="association_contact_singleton"
            )
        ]


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    name = models.CharField("姓名", max_length=60)
    college = models.CharField("学院或单位", max_length=100, blank=True)
    student_id = models.CharField("学号", max_length=32, blank=True)
    phone = models.CharField(
        "电话", max_length=32, blank=True, validators=[PHONE_VALIDATOR]
    )
    direction = models.CharField(
        "兴趣方向", max_length=80, blank=True, choices=PROFILE_DIRECTIONS
    )
    bio = models.TextField("个人介绍与技能", blank=True, max_length=2000)
    portfolio = models.URLField("作品链接", blank=True)
    verified = models.BooleanField("邮箱已验证", default=False)
    state = models.CharField(
        "会籍",
        max_length=12,
        choices={
            "pending": "待核验",
            "active": "正式社员",
            "alumni": "校友",
            "partner": "合作导师",
        },
        default="pending",
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = verbose_name_plural = "成员档案"


class Organization(models.Model):
    name = models.CharField("机构名称", max_length=120, unique=True)
    contact = models.ForeignKey(
        User, verbose_name="机构联系人", on_delete=models.PROTECT
    )
    description = models.TextField("机构与合作意向")
    approved = models.BooleanField("已核验", default=False)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = verbose_name_plural = "合作机构"


class EntryQuerySet(models.QuerySet):
    def newest_first(self):
        from django.db.models.functions import Coalesce
        return self.annotate(timeline_at=Coalesce("start", "season_sort")).order_by(
            models.F("timeline_at").desc(nulls_last=True), "-pk"
        )


class EntryManager(models.Manager.from_queryset(EntryQuerySet)):
    def get_queryset(self):
        return super().get_queryset().filter(kind__in=KINDS)


class Entry(models.Model):
    objects = EntryManager()
    kind = models.CharField("类型", max_length=20, choices=KINDS, default="event")
    title = models.CharField("名称", max_length=140)
    track = models.CharField("方向", max_length=14, choices=TRACKS, default="general")
    summary = models.CharField("简介", max_length=220)
    body = models.TextField("详细介绍")
    place = models.CharField("地点或平台", max_length=120)
    host = models.CharField("主办方", max_length=100)
    owner = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name="负责人",
        related_name="owned_entries",
    )
    org = models.ForeignKey(
        Organization,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        verbose_name="合作机构",
    )
    reviewers = models.ManyToManyField(
        User, blank=True, related_name="reviews", verbose_name="评委"
    )
    review_until = models.DateTimeField("外部评审访问截止", blank=True, null=True)
    start = models.DateTimeField("开始时间", null=True)
    deadline = models.DateTimeField("报名截止", null=True)
    capacity = models.PositiveIntegerField("参与名额", default=30)
    activity_format = models.CharField("活动形式", max_length=12, blank=True, choices={"onsite": "线下", "online": "线上", "hybrid": "线上线下结合"})
    personnel_rules = models.TextField("人员分工与执行规则", blank=True, help_text="供后台使用，可填写签到职责、评审分工和现场安排。")
    rules = models.TextField("参与条件与评分标准", blank=True)
    deliverable = models.TextField("成果与复盘", blank=True)
    prerequisite = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        verbose_name="所需培训",
        limit_choices_to={"kind": "training"},
    )
    image = models.CharField(
        "配图",
        max_length=10,
        choices={"eeg": "脑电信号", "robot": "机器人", "lab": "电子实验"},
        default="", blank=True,
    )
    roster_notes = models.TextField("未注册人员与历史名单", blank=True, help_text="可注明姓名、角色和资料来源。注册后请核对并添加对应账号。")
    cover = models.ImageField("活动配图", upload_to="covers/%Y/%m/", blank=True)
    archive_key = models.SlugField(null=True, blank=True, unique=True, editable=False)
    date_caption = models.CharField("资料记载的时间", max_length=120, blank=True)
    date_source = models.TextField("日期依据", blank=True)
    season_sort = models.DateTimeField(null=True, blank=True, editable=False)
    published = models.BooleanField("已发布", default=False)
    public = models.BooleanField("公开展示", default=True)
    sample = models.BooleanField("示例内容", default=False)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    @property
    def start_label(self):
        if self.start is None:
            return self.date_caption or "未填写"
        local = timezone.localtime(self.start)
        if self.date_caption and local.hour == local.minute == 0:
            return local.strftime("%Y-%m-%d")
        return local.strftime("%Y-%m-%d %H:%M")

    @property
    def timeline_time(self):
        if not self.start:
            return self.date_caption or "日期待定"
        return self.start_label[11:]

    @property
    def closed(self):
        return self.deadline is None or self.deadline <= timezone.now()

    class Meta:
        verbose_name = verbose_name_plural = "协会事项"


class ParticipationManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(entry__kind__in=KINDS)


CONFIRMED_STATES = ("joined", "accepted", "attended", "finished")


class Participation(models.Model):
    @property
    def confirmed(self):
        return self.state in CONFIRMED_STATES

    objects = ParticipationManager()
    entry = models.ForeignKey(
        Entry,
        on_delete=models.PROTECT,
        related_name="participants",
        verbose_name="事项",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="participations",
        verbose_name="社员",
    )
    state = models.CharField("进度", max_length=16, choices=STATES)
    statement = models.TextField("申请与任务材料", blank=True, max_length=4000)
    work = models.URLField("作品或提交链接", blank=True)
    snapshot = models.JSONField("申请时授权的材料", default=dict)
    score = models.PositiveSmallIntegerField("成绩", null=True, blank=True)
    feedback = models.TextField("评语或贡献说明", blank=True)
    begin = models.DateTimeField("预约开始", null=True, blank=True)
    end = models.DateTimeField("预约结束", null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "user"],
                condition=models.Q(begin__isnull=True)
                & ~models.Q(state__in=["withdrawn", "rejected", "returned"]),
                name="one_current_application_per_member",
            )
        ]
        verbose_name = verbose_name_plural = "参与记录"


class Finance(models.Model):
    entry = models.ForeignKey(
        Entry,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        verbose_name="关联活动或项目",
    )
    applicant = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="expenses", verbose_name="经办人"
    )
    title = models.CharField("用途或收入说明", max_length=160)
    kind = models.CharField(
        "类型",
        max_length=12,
        choices={"expense": "支出", "income": "收入", "budget": "预算"},
    )
    amount = models.DecimalField("金额（元）", max_digits=11, decimal_places=2)
    source = models.CharField("经费来源", max_length=120)
    receipt = models.FileField(
        "凭证（PDF 或图片）", upload_to="receipts/%Y/%m/", blank=True
    )
    paid = models.DecimalField("已收付金额", max_digits=11, decimal_places=2, default=0)
    reference = models.CharField("付款或校内单号", max_length=120, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = verbose_name_plural = "财务单据"


class Review(models.Model):
    record = models.ForeignKey(
        Participation, on_delete=models.PROTECT, related_name="ratings"
    )
    reviewer = models.ForeignKey(User, on_delete=models.PROTECT)
    score = models.PositiveSmallIntegerField("评审分数")
    note = models.TextField("评审意见")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["record", "reviewer"], name="one_review_per_reviewer"
            )
        ]


class Audit(models.Model):
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    action = models.CharField("操作", max_length=120)
    target = models.CharField("对象", max_length=160)
    detail = models.TextField("变更记录", blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = verbose_name_plural = "操作日志"


class RequestNote(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    item = models.ForeignKey(
        Participation, null=True, blank=True, on_delete=models.PROTECT
    )
    text = models.TextField("说明")
    reply = models.TextField("处理答复", blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = verbose_name_plural = "更正与复核申请"

class Office(models.Model):
    ROLES = (("president", "社长"), ("admin", "管理员"))
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="office")
    role = models.CharField(max_length=12, choices=ROLES)
    start = models.DateField()
    end = models.DateField(null=True, blank=True)

    @classmethod
    def role_for(cls, user_id):
        today = timezone.localdate()
        return cls.objects.filter(user_id=user_id, start__lte=today).filter(
            models.Q(end__isnull=True) | models.Q(end__gte=today)
        ).values_list("role", flat=True).first() or "member"

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(end__isnull=True) | models.Q(end__gte=models.F("start")), name="office_dates_in_order")]


class ArchiveDocument(models.Model):
    entry = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="archive_documents")
    category = models.CharField(max_length=24)
    path = models.CharField(max_length=480)
    digest = models.CharField(max_length=64)
    personal = models.BooleanField(default=False)
    profile = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name="archive_documents")

    @property
    def filename(self):
        return self.path.rsplit("/", 1)[-1]

    def __str__(self):
        return self.path

    @property
    def event_folder(self):
        return "/".join(self.path.split("/")[2:-1]) or "活动原件"

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(fields=["category", "path"], name="unique_archive_document"),
            models.CheckConstraint(condition=models.Q(personal=True) | models.Q(profile__isnull=True), name="assign_only_personal_files"),
        ]

class Contribution(models.Model):
    record = models.ForeignKey(Participation, related_name="contributions", on_delete=models.PROTECT)
    title = models.CharField("内容标题", max_length=140)
    text = models.TextField("内容说明", max_length=6000, blank=True)
    file = models.FileField("附件", upload_to="contributions/%Y/%m/", blank=True, max_length=240)
    link = models.URLField("作品链接", blank=True)
    state = models.CharField(max_length=12, choices={"pending": "待审核", "approved": "已通过", "returned": "已退回"}, default="pending")
    note = models.CharField("审核意见", max_length=500, blank=True)
    reviewer = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    reviewed = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    submission_key = models.UUIDField()

    class Meta:
        ordering = ["-created", "-pk"]
        constraints = [models.UniqueConstraint(fields=["record", "submission_key"], name="same_activity_submission_request")]

class ProjectResult(models.Model):
    recorded_period = models.CharField("成果记录时间", max_length=40, blank=True,
        validators=[validate_result_period],
        help_text="按资料填写，如 2026年5月8日、2026年1月19日至20日、2026年8月或2026年春季学期。时间未知可留空。")
    period_sort = models.DateField(null=True, editable=False)
    public_summary = models.BooleanField("公开成果简介", default=False,
        help_text="审核通过后，游客也可阅读标题、署名和说明。关联活动、作品链接与附件沿用原访问权限。")
    title = models.CharField("成果名称", max_length=140)
    track = models.CharField("研究方向", max_length=14, choices=TRACKS, default="general")
    description = models.TextField("成果说明", max_length=6000)
    credit = models.CharField("公开署名", max_length=160, blank=True)
    link = models.URLField("作品链接", blank=True)
    file = models.FileField("成果附件", upload_to="results/%Y/%m", max_length=240, blank=True)
    entry = models.ForeignKey(Entry, verbose_name="关联活动", related_name="results", blank=True,
                              null=True, on_delete=models.PROTECT)
    author = models.ForeignKey(User, verbose_name="提交账号", related_name="project_results",
                               null=True, on_delete=models.SET_NULL, editable=False)
    state = models.CharField("审核状态", max_length=10, default="pending",
                             choices={"pending": "待审核", "approved": "已通过", "returned": "已退回"})
    note = models.CharField("审核意见", max_length=500, blank=True)
    updated = models.DateTimeField("更新时间", auto_now=True)

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        if fields is None or "recorded_period" in fields:
            self.recorded_period, self.period_sort = result_period(self.recorded_period)
            if fields is not None:
                kwargs["update_fields"] = set(fields) | {"period_sort"}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    class Meta:
        ordering = [models.F("period_sort").desc(nulls_last=True), "-pk"]
        verbose_name = verbose_name_plural = "项目成果"


class ResultSource(models.Model):
    result = models.ForeignKey(ProjectResult, related_name="sources", on_delete=models.CASCADE)
    document = models.ForeignKey(ArchiveDocument, verbose_name="原始文件", on_delete=models.PROTECT,
                                 null=True, blank=True)
    citation = models.CharField("公开来源说明", max_length=180,
        help_text="填写署名、文本名称；引用汇总表时可注明行号。")

    class Meta:
        ordering = ["pk"]
        verbose_name = verbose_name_plural = "提交文本来源"
        constraints = [models.UniqueConstraint(fields=["result", "document"], name="unique_result_source")]
