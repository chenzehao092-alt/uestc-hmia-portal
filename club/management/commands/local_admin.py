import secrets
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from club.models import Office
from club.views import profile_for


class Command(BaseCommand):
    help = "仅在全新本机数据库初始化一位社长和七位管理员。"

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if settings.PRODUCTION:
            raise CommandError("生产环境请先注册并验证邮箱，再用 appoint_president 指定初任社长。")
        User = get_user_model()
        if User.objects.exists():
            return
        today = timezone.localdate()
        credentials = []
        for n in range(1, 9):
            username = f"hmia-admin-{n:02}"
            password = secrets.token_urlsafe(22)
            user = User.objects.create_user(username, password=password, is_staff=True, first_name=f"协会账号 {n:02}")
            profile_for(user)
            Office.objects.create(user=user, role="president" if n == 1 else "admin", start=today,
                                  end=None if n == 1 else today + timedelta(days=364))
            credentials.append(f"{username}\t{password}")
        with (settings.STATE / "八个后台管理员账号.txt").open("x", encoding="utf-8-sig") as out:
            out.write("\n".join(credentials) + "\n")
