from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from .models import Profile, Finance


class Signup(UserCreationForm):
    email = forms.EmailField(label="邮箱", max_length=150)
    name = forms.CharField(label="姓名", max_length=60)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if self.Meta.model.objects.filter(username=email).exists():
            raise forms.ValidationError("这个邮箱已有账号，请直接登录。")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            Profile.objects.create(user=user, name=self.cleaned_data["name"])
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
            "name", "college", "student_id", "phone", "direction", "bio", "portfolio"
        ]
        widgets = {
            "phone": forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}),
        }


class Application(forms.Form):
    statement = forms.CharField(
        label="申请说明", widget=forms.Textarea, max_length=4000, required=False
    )
    work = forms.URLField(label="作品或任务链接", required=False)
    share = forms.MultipleChoiceField(
        label="本次允许评委查看的材料",
        choices=[],
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    consent = forms.BooleanField(
        label="我同意本机会负责人和指定评委查看本页所列的申请材料。"
    )
    def __init__(self, *args, entry, member, **kwargs):
        super().__init__(*args, **kwargs)
        if entry.kind != "opportunity":
            del self.fields["share"], self.fields["consent"]
        else:
            self.fields["statement"].required = True
            self.fields["share"].choices = [
                (k, f"{label} · {value}") for k, label, value in share_options(member)
            ]
        if entry.kind == "event":
            del self.fields["statement"], self.fields["work"]


def share_options(user):
    p = user.profile
    items = [
        ("college", "学院或单位", p.college),
        ("bio", "技能与介绍", p.bio),
        ("portfolio", "作品集", p.portfolio),
        ("email", "邮箱", user.email),
    ]
    for r in user.participations.filter(
        entry__kind="training", state="finished"
    ).select_related("entry"):
        items.append(
            (
                f"training-{r.pk}",
                r.entry.title,
                str(r.score) + " 分" if r.score is not None else "已结业",
            )
        )
    return [item for item in items if item[2]]


class MoneyForm(forms.ModelForm):
    class Meta:
        model = Finance
        fields = ["kind", "entry", "title", "source", "amount", "reference", "receipt"]

    def clean_amount(self):
        v = self.cleaned_data["amount"]
        if v <= 0:
            raise forms.ValidationError("金额必须大于零。")
        return v

    def clean_receipt(self):
        file = self.cleaned_data.get("receipt")
        if file:
            head = file.read(12)
            file.seek(0)
            if file.size > 8 * 1024 * 1024 or not head.startswith(
                (b"%PDF-", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")
            ):
                raise forms.ValidationError("请上传 8 MB 以内的 PDF、PNG 或 JPEG。")
        return file
