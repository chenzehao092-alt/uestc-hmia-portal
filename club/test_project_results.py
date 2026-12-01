from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import ArchiveDocument, Entry, Office, Profile, ProjectResult, ResultSource


class ResultWorkflow(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.student = users.create_user("student")
        self.editor = users.create_user("editor")
        Office.objects.create(user=self.editor, role="admin", start=timezone.localdate())
        self.event = Entry.objects.create(title="讲座", public=True, published=True)
        self.data = {"title": "抓取实验", "track": "robot", "description": "复现结果", "credit": "实验小组"}

    def test_source_links_follow_original_assignment(self):
        result = ProjectResult.objects.create(**self.data, entry=self.event, state="approved")
        doc = ArchiveDocument.objects.create(entry=self.event, category="activities", personal=True,
                                            path="交流/汇报.docx", digest="a" * 64)
        ResultSource.objects.create(result=result, document=doc, citation="个人汇报，第 2 页")
        detail = reverse("result_detail", args=[result.pk])
        link = reverse("archive_document", args=[doc.pk])
        self.assertContains(self.client.get(detail), "个人汇报，第 2 页")
        self.assertNotContains(self.client.get(detail), link)
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(detail), link)
        doc.profile = Profile.objects.get_or_create(user=self.student, defaults={"name": "汇报人"})[0]
        doc.save(update_fields=["profile"])
        self.assertContains(self.client.get(detail), link)
        self.client.force_login(self.editor)
        self.assertContains(self.client.get(detail), link)

    def test_public_summary_preserves_private_event_and_resources(self):
        self.event.public = False
        self.event.save(update_fields=["public"])
        result = ProjectResult.objects.create(**self.data, entry=self.event, public_summary=True,
            file="results/private.pdf", link="https://example.org/private")
        detail = reverse("result_detail", args=[result.pk])
        download = reverse("result_file", args=[result.pk])
        self.assertEqual(self.client.get(detail).status_code, 404)
        result.state = "approved"
        result.save(update_fields=["state"])
        self.assertContains(self.client.get("/projects/"), result.title)
        page = self.client.get(detail)
        self.assertContains(page, result.description)
        for private in (download, result.link, reverse("detail", args=[self.event.pk])):
            self.assertNotContains(page, private)
        self.assertEqual(self.client.get(download).status_code, 404)
        self.client.force_login(self.editor)
        self.assertContains(self.client.get(detail), download)

    def test_recorded_period_controls_public_order_after_edits(self):
        self.client.force_login(self.student)
        for period in ("2026-08", "2026年5月8日", "2026年春季学期", "2026年1月19日至20日", ""):
            self.client.post(reverse("result_submit"), {**self.data, "recorded_period": period})
        invalid = self.client.post(reverse("result_submit"), {**self.data, "recorded_period": "2026年2月30日"})
        self.assertContains(invalid, "请填写有效日期")
        results = ProjectResult.objects.all()
        results.update(state="approved")
        old = results.get(recorded_period="2026年1月19日至20日")
        old.description = "补充研学记录"
        old.save()
        self.client.logout()
        page = self.client.get("/projects/")
        self.assertEqual([r.recorded_period for r in page.context["results"]],
                         ["2026年8月", "2026年5月8日", "2026年春季学期", "2026年1月19日至20日", ""])
        self.assertContains(page, "时间待核实")
        self.assertContains(self.client.get(reverse("result_detail", args=[old.pk])), "2026年1月19日至20日")

    def test_member_review_visibility_and_resubmission(self):
        with TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            self.client.force_login(self.student)
            self.client.post(reverse("result_submit"), {**self.data, "state": "approved",
                "file": SimpleUploadedFile("report.pdf", b"%PDF-report")})
            item = ProjectResult.objects.get()
            self.assertEqual((item.state, item.author, item.entry), ("pending", self.student, None))
            file_url = reverse("result_file", args=[item.pk])
            detail = reverse("result_detail", args=[item.pk])
            self.client.logout()
            for path in (detail, file_url):
                self.assertEqual(self.client.get(path).status_code, 404)
            self.assertNotContains(self.client.get("/projects/"), item.title)
            self.client.force_login(self.editor)
            edit = reverse("admin:club_projectresult_change", args=[item.pk])
            self.assertContains(self.client.get(edit), file_url)
            self.assertEqual(self.client.post(edit, {**self.data, "state": "returned", "note": "请补充数据"}).status_code, 302)
            self.client.force_login(self.student)
            self.assertContains(self.client.get("/me/"), "请补充数据")
            revise = reverse("result_revise", args=[item.pk])
            self.assertEqual(self.client.post(revise, self.data).status_code, 302)
            self.client.force_login(self.editor)
            self.assertEqual(self.client.post(edit, {**self.data, "state": "approved"}).status_code, 302)
            self.client.logout()
            self.assertContains(self.client.get("/projects/?track=robot"), item.title)
            self.assertContains(self.client.get("/search/?q=抓取"), item.title)
            self.assertContains(self.client.get(detail), "复现结果")
            response = self.client.get(file_url)
            self.assertEqual(b"".join(response.streaming_content), b"%PDF-report")
            response.close()

    def test_publish_from_event_edit_and_internal_visibility(self):
        self.client.force_login(self.editor)
        url = reverse("admin:club_entry_change", args=[self.event.pk])
        self.assertContains(self.client.get(url), "results-TOTAL_FORMS")
        payload = {"title": self.event.title, "summary": "活动", "body": "活动内容", "host": "协会",
                   "place": "校内", "capacity": 20, "track": "robot", "published": "on", "public": "on",
                   "results-TOTAL_FORMS": "1", "results-INITIAL_FORMS": "0",
                   **{"results-0-" + key: value for key, value in self.data.items()}}
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        result = self.event.results.get()
        self.assertEqual((result.author, result.state), (self.editor, "approved"))
        self.assertContains(self.client.get(reverse("admin:activity", args=[self.event.pk])), result.title)
        self.client.logout()
        self.assertContains(self.client.get(reverse("detail", args=[self.event.pk])), result.title)
        self.event.public = False
        self.event.save(update_fields=["public"])
        self.assertNotContains(self.client.get("/projects/"), result.title)
        self.assertEqual(self.client.get(reverse("result_detail", args=[result.pk])).status_code, 404)
