from io import BytesIO
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from .models import ArchiveDocument, Entry, Office, Profile, Review, Participation
from .library import archive_path


class ActivityArchives(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.staff = users.create_user("manager")
        Office.objects.create(user=self.staff, role="admin", start=timezone.localdate())
        self.member = users.create_user("member")
        self.profile = Profile.objects.create(user=self.member, name="成员")
        self.other = users.create_user("another")
        self.client.force_login(self.staff)

    def test_upload_review_and_access(self):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            image = BytesIO()
            Image.new("RGB", (80, 40), "teal").save(image, "PNG")
            path = reverse("admin:club_entry_add")
            page = self.client.get(path)
            self.assertContains(page, 'type="file"')
            for field in ("kind", "image", "activity_format", "reviewers", "review_until", "prerequisite", "rules", "personnel_rules"):
                self.assertNotContains(page, f'name="{field}"')
            data = dict(title="上传配图测试", track="bci", summary="说明", body="说明", host="协会",
                        place="校内", capacity="15", start_0="2027-06-01", start_1="10:00:00",
                        deadline_0="2027-05-31", deadline_1="18:00:00", public="on", published="on", _save="保存")
            response = self.client.post(path, {**data, "cover": SimpleUploadedFile("test.png", image.getvalue(), "image/png")})
            self.assertEqual(response.status_code, 302)
            e = Entry.objects.get(title=data["title"])
            self.assertEqual(e.kind, "event")
            self.assertFalse(e.image)
            r = Participation.objects.create(entry=e, user=self.member, state="joined")
            self.client.post(reverse("assess", args=[r.pk]), {"action": "review", "score": "85", "note": "已核对"})
            self.assertTrue(Review.objects.filter(record=r, reviewer=self.staff, score=85).exists())
            self.client.logout()
            url = reverse("entry_cover", args=[e.pk])
            self.assertContains(self.client.get(reverse("detail", args=[e.pk])), url)
            response = self.client.get(url)
            self.assertEqual(Image.open(BytesIO(b"".join(response.streaming_content))).size, (80, 40))
            response.close()
            e.published = False
            e.save(update_fields=["published"])
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_file_identity_and_manual_assignment(self):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            paths = {"activities": "03_活动与交流/05月08日_脑机交流会_年份未注明/成员笔记.docx",
                     "internships": "04_研学与实习/2026年暑期实习/普通活动申请/材料.docx"}
            for category, name in paths.items():
                archive = archive_path(category)
                archive.parent.mkdir(exist_ok=True, parents=True)
                with ZipFile(archive, "w") as z:
                    z.writestr(name, b"original")
            call_command("import_activity_history", verbosity=0)
            doc = ArchiveDocument.objects.get(personal=True)
            url = reverse("archive_document", args=[doc.pk])
            node = self.client.get(reverse("admin:activity", args=[doc.entry_id]))
            self.assertContains(node, f'href="{url}"')
            for category in paths:
                old = reverse("admin:library", args=[category])
                self.assertNotContains(node, f'href="{old}"')
                self.assertRedirects(self.client.get(old), "/admin/?sample=history")
                self.assertEqual(self.client.get(old + "zip/").status_code, 404)
                self.assertEqual(self.client.get(old + "files/0/").status_code, 404)
            edit = reverse("admin:history_filing", args=[doc.pk])
            self.client.force_login(self.member)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.force_login(self.staff)
            self.assertRedirects(self.client.post(edit, {"profile": self.profile.pk}), reverse("admin:history_files"))
            call_command("import_activity_history", verbosity=0)
            self.assertEqual(ArchiveDocument.objects.count(), 2)
            self.assertEqual(Entry.objects.count(), 2)
            self.client.force_login(self.other)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.force_login(self.member)
            self.assertContains(self.client.get(reverse("me")), doc.filename)
            response = self.client.get(url)
            self.assertEqual(b"".join(response.streaming_content), b"original")
            response.close()
            with ZipFile(archive_path("activities"), "w") as z:
                z.writestr(paths["activities"], b"other user's replacement")
            self.assertEqual(self.client.get(url).status_code, 404)
