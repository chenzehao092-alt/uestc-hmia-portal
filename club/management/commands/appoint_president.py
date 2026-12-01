from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from club.models import Office
from club.views import log


class Command(BaseCommand):
    help = "在服务器为已有账号设置社长任期，用于初次部署或恢复管理权。"

    def add_arguments(self, parser):
        parser.add_argument("username")

    @transaction.atomic
    def handle(self, username, **options):
        user = get_user_model().objects.select_for_update().filter(username=username, is_active=True).first()
        if not user:
            raise CommandError("未找到此有效账号。")
        if settings.PRODUCTION and not (user.email and getattr(getattr(user, "profile", None), "verified", False)):
            raise CommandError("请先完成账号邮箱验证。")
        Office.objects.update_or_create(user=user, defaults={"start": timezone.localdate(), "end": None, "role": "president"})
        user.is_staff, user.is_superuser = True, False
        user.save(update_fields=["is_staff", "is_superuser"])
        log(None, "服务器指定社长", user)
        self.stdout.write("已设置社长任期。")
