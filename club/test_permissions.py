from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from django.contrib.admin.models import LogEntry, DELETION
from django.test import TestCase, override_settings
from django.utils import timezone
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from .library import archive_path
from .models import Entry, Office, Participation, Profile
from .materials import Material


class PermissionBoundaries(TestCase):
    def setUp(self):
        User = get_user_model()
        self.a = User.objects.create_user("alpha")
        self.b = User.objects.create_user("beta")
        for u in [self.a, self.b]:
            Profile.objects.create(
                user=u, name=u.username, state="active", verified=True
            )
        self.t = timezone.now() + timedelta(days=3)
        self.e = Entry.objects.create(
            kind="opportunity",
            title="演示招募",
            start=self.t,
            deadline=self.t,
            published=True,
            owner=self.a,
        )

    def test_staff_can_reach_entries_from_home_and_confirm_deletion(self):
        path = "/admin/club/entry/"
        data = {"action": "delete_selected", "_selected_action": str(self.e.pk)}
        self.client.force_login(self.a)
        self.assertEqual(self.client.post(path, {**data, "post": "yes"}).status_code, 302)
        self.assertTrue(Entry.objects.filter(pk=self.e.pk).exists())
        Office.objects.create(user=self.a, role="admin", start=timezone.localdate())
        home = self.client.get("/admin/")
        self.assertNotContains(home, f'href="{path}"')
        self.assertContains(home, 'value="delete_selected"')
        self.assertRedirects(self.client.get(path), "/admin/")
        confirmation = self.client.post(path, data)
        self.assertContains(confirmation, self.e.title)
        self.assertTrue(Entry.objects.filter(pk=self.e.pk).exists())
        record = Participation.objects.create(entry=self.e, user=self.b, state="joined")
        blocked = self.client.post(path, {**data, "post": "yes"})
        self.assertTrue(blocked.context["protected"])
        self.assertTrue(Entry.objects.filter(pk=self.e.pk).exists())
        record.delete()
        self.assertEqual(self.client.post(path, {**data, "post": "yes"}, follow=True).status_code, 200)
        self.assertFalse(Entry.objects.filter(pk=self.e.pk).exists())
        self.assertTrue(LogEntry.objects.filter(user=self.a, object_id=str(self.e.pk), action_flag=DELETION).exists())

    def test_temporary_role_expiry(self):
        today = timezone.localdate()
        role = Office.objects.create(user=self.a, role="admin", start=today, end=today)
        self.client.force_login(self.a)
        self.assertEqual(self.client.get("/admin/expenses/").status_code, 200)
        role.start = role.end = today - timedelta(days=1)
        role.save()
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertFalse(self.a.has_perm("club.change_finance"))

    def test_office_changes_include_self_and_multiple_presidents(self):
        today = timezone.localdate()
        Office.objects.create(user=self.a, role="president", start=today)
        self.client.force_login(self.a)
        target = f"/admin/offices/{self.b.pk}/"
        for role in ("admin", "president"):
            self.assertRedirects(self.client.post(target, {"role": role, "start": today}), "/admin/offices/")
            self.assertEqual(Office.role_for(self.b.pk), role)
            if role == "admin":
                self.client.force_login(self.b)
                self.assertEqual(self.client.post(target, {"role": "president", "start": today}).status_code, 403)
                self.client.force_login(self.a)
        self.assertRedirects(self.client.post(f"/admin/offices/{self.a.pk}/", {"role": "member"}), "/me/")
        self.assertEqual(self.client.get("/admin/expenses/").status_code, 302)
        self.client.force_login(self.b)
        self.assertEqual(self.client.get("/admin/offices/").status_code, 200)

    def test_library_downloads_are_private_and_original(self):
        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            path = archive_path("recruitment")
            path.parent.mkdir(parents=True)
            with ZipFile(path, "w") as archive:
                archive.writestr("02_招新与宣传/简历/材料.pdf", b"%PDF-test")
            url = "/admin/library/recruitment/"
            self.client.force_login(self.a)
            for suffix in ("", "zip/", "files/0/"):
                self.assertEqual(self.client.get(url + suffix).status_code, 302)
            Office.objects.create(user=self.a, role="admin", start=timezone.localdate())
            self.assertContains(self.client.get(url), "材料.pdf")
            self.assertNotContains(self.client.get(url, {"q": "不匹配"}), "材料.pdf")
            for suffix, expected in (("zip/", path.read_bytes()), ("files/0/", b"%PDF-test")):
                response = self.client.get(url + suffix)
                self.assertEqual(b"".join(response.streaming_content), expected)
                response.close()
            self.assertEqual(self.client.get(url + "files/99/").status_code, 404)

    def test_private_material(self):
        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            doc = Material.objects.create(
                entry=self.e,
                title="资料",
                file=SimpleUploadedFile("note.txt", b"private"),
            )
            path = f"/material/{doc.pk}/"
            self.assertEqual(self.client.get(path).status_code, 404)
            self.client.force_login(self.b)
            self.assertEqual(self.client.get(path).status_code, 404)
            Participation.objects.create(user=self.b, entry=self.e, state="accepted")
            response = self.client.get(path)
            self.assertEqual(b"".join(response.streaming_content), b"private")
            response.close()

    def test_interview_notice_and_expiry(self):
        r = Participation.objects.create(user=self.b, entry=self.e, state="applied")
        self.client.force_login(self.a)
        date = timezone.localtime(self.t).strftime("%Y-%m-%dT%H:%M")
        self.client.post(
            f"/manage/application/{r.pk}/interview/", {"time": date, "place": "研讨室"}
        )
        self.client.force_login(self.b)
        self.assertContains(self.client.get("/me/"), "面试邀请")
        self.e.reviewers.add(self.b)
        self.e.review_until = timezone.now() - timedelta(days=1)
        self.e.save()
        self.assertEqual(self.client.get(f"/manage/{self.e.pk}/").status_code, 403)

    @override_settings(
        PRODUCTION=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
    )
    def test_production_staff_challenge(self):
        Office.objects.create(user=self.a, role="admin", start=timezone.localdate())
        self.a.is_staff = True
        self.a.email = "alpha@example.org"
        self.a.save()
        self.client.force_login(self.a)
        self.assertTrue(self.client.get("/me/").url.startswith("/staff-verification/"))
        self.client.post("/staff-verification/")
        import re

        code = re.search(r"\d{6}", mail.outbox[0].body).group()
        self.client.post("/staff-verification/", {"code": code})
        self.assertEqual(self.client.get("/me/").status_code, 200)
        self.assertEqual(self.client.post("/demo/").status_code, 404)
