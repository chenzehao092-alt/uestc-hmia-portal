from datetime import timedelta
from tempfile import TemporaryDirectory
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import Contribution, Entry, Office, Profile


class ParticipationWorkflow(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.admin = users.create_user("operator")
        self.member = users.create_user("student")
        self.outsider = users.create_user("another")
        Office.objects.create(user=self.admin, role="admin", start=timezone.localdate())
        self.profile = Profile.objects.create(user=self.member, name="林同学")
        self.other_profile = Profile.objects.create(user=self.outsider, name="林同学")
        self.client.force_login(self.admin)
        self.data = dict(title="交流活动", track="bci", summary="说明", body="内容", place="校内",
                         start_0="2027-01-01", start_1="09:00", deadline_0="2026-12-31", deadline_1="12:00",
                         host="协会", capacity="12", _save="保存")

    def test_activity_upload_submission_review_and_archives(self):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            add = reverse("admin:club_entry_add")
            form = self.client.get(add).context["adminform"].form
            for field in ("add_people", "remove_people", "roster_notes"):
                self.assertNotIn(field, form.fields)
            deadline = timezone.localdate() + timedelta(days=5)
            data = {**self.data, "public": "on", "published": "on", "deadline_0": deadline.isoformat(),
                    "start_0": (deadline + timedelta(days=1)).isoformat(),
                    "add_people": [self.other_profile.pk], "related_files": [
                SimpleUploadedFile("handout.txt", b"handout"), SimpleUploadedFile("tasks.pdf", b"%PDF-material")]}
            self.assertEqual(self.client.post(add, data).status_code, 302)
            entry = Entry.objects.get()
            self.assertFalse(entry.participants.exists())
            self.profile.verified = True
            self.profile.save(update_fields=["verified"])
            self.client.force_login(self.member)
            self.assertEqual(self.client.post(reverse("apply", args=[entry.pk])).status_code, 302)
            record = entry.participants.get()
            self.assertEqual(record.user, self.member)
            self.client.force_login(self.admin)
            admin_event = reverse("admin:activity", args=[entry.pk])
            event = self.client.get(admin_event)
            self.assertContains(event, "林同学")
            self.assertContains(event, "handout.txt")
            edit = reverse("admin:club_entry_change", args=[entry.pk])
            self.assertEqual(self.client.post(edit, {**self.data, "related_files": SimpleUploadedFile("new.txt", b"new")}).status_code, 302)
            self.assertEqual(entry.materials.count(), 3)
            submit = reverse("contribute", args=[record.pk])
            self.client.force_login(self.member)
            self.assertContains(self.client.get(reverse("me")), submit)
            self.assertContains(self.client.get(submit), "tasks.pdf")
            material = reverse("material", args=[entry.materials.get(title="new.txt").pk])
            response = self.client.get(material)
            self.assertEqual(b"".join(response.streaming_content), b"new")
            response.close()
            key = str(uuid4())
            payload = {"title":"个人复盘", "text":"我的发现", "submission_key":key}
            self.assertRedirects(self.client.post(submit, {**payload, "file": SimpleUploadedFile("mine.txt", b"original")}), submit)
            self.client.post(submit, payload)
            item = Contribution.objects.get()
            self.assertEqual(item.state, "pending")
            attachment = reverse("contribution_attachment", args=[item.pk])
            profile = reverse("admin:club_profile_change", args=[self.profile.pk])
            self.assertNotContains(self.client.get("/me/"), "个人复盘")
            self.client.force_login(self.outsider)
            self.assertEqual(self.client.get(attachment).status_code, 404)
            self.assertEqual(self.client.post(submit, payload).status_code, 404)
            self.assertEqual(self.client.get(material).status_code, 403)
            self.client.force_login(self.admin)
            self.assertNotContains(self.client.get(profile), "个人复盘")
            self.assertContains(self.client.get(admin_event), "待审核的活动内容")
            moderate = reverse("admin:moderate_contribution", args=[item.pk])
            self.assertRedirects(self.client.post(moderate, {"decision":"approved"}), admin_event)
            self.client.post(moderate, {"decision":"returned","note":"重复请求"})
            item.refresh_from_db()
            self.assertEqual(item.state, "approved")
            self.assertContains(self.client.get(profile), "个人复盘")
            self.assertContains(self.client.get(admin_event), "我的发现")
            self.assertNotContains(self.client.get(reverse("admin:club_profile_change", args=[self.other_profile.pk])), "个人复盘")
            self.client.force_login(self.member)
            self.assertContains(self.client.get("/me/"), "个人复盘")
            response = self.client.get(attachment)
            self.assertEqual(b"".join(response.streaming_content), b"original")
            response.close()
            self.client.force_login(self.admin)
            edit_form = self.client.get(edit).context["adminform"].form
            for field in ("add_people", "remove_people", "roster_notes"):
                self.assertNotIn(field, edit_form.fields)
            self.client.post(edit, {**self.data, "remove_people":[self.profile.pk]})
            record.refresh_from_db()
            self.assertTrue(record.confirmed)
            self.client.force_login(self.member)
            self.client.post(reverse("withdraw", args=[record.pk]))
            self.assertEqual(self.client.get(submit).status_code, 404)
            self.assertContains(self.client.get("/me/"), "个人复盘")

    def test_own_submission_and_return(self):
        self.client.post(reverse("admin:club_entry_add"), self.data)
        entry = Entry.objects.get()
        record = entry.participants.create(user=self.admin, state="joined")
        payload = {"title":"阶段小结", "text":"记录", "submission_key":str(uuid4())}
        self.client.post(reverse("contribute",args=[record.pk]), payload)
        item = Contribution.objects.get()
        url = reverse("admin:moderate_contribution",args=[item.pk])
        self.assertEqual(self.client.post(url, {"decision":"approved"}).status_code, 403)
        Office.objects.create(user=self.outsider, role="admin", start=timezone.localdate())
        self.client.force_login(self.outsider)
        self.client.post(url, {"decision":"returned"})
        item.refresh_from_db()
        self.assertEqual(item.state, "pending")
        self.client.post(url, {"decision":"returned", "note":"请补全实验结果"})
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("contribute",args=[record.pk])), "请补全实验结果")
        self.assertNotContains(self.client.get("/me/export/"), "阶段小结")
