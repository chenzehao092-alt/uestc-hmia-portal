from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import Entry, Finance, Office, Organization, Participation, Profile, Review
from .governance import RosterInvite, Milestone


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AssociationFlows(TestCase):
    def setUp(self):
        self.u = self.account("alice")
        self.other = self.account("bob")
        self.staff = self.account("coach", True)

    def account(self, name, admin=False):
        u = get_user_model().objects.create_user(
            name, email=name + "@example.org", is_staff=admin
        )
        Profile.objects.create(user=u, name=name, verified=True, state="active")
        if admin:
            Office.objects.create(user=u, role="president", start=timezone.localdate())
        return u

    def entry(self, kind="event", **overrides):
        t = timezone.now() + timedelta(days=5)
        fields = dict(
            title="测试事项",
            kind=kind,
            body="介绍",
            summary="简介",
            host="协会",
            place="线上",
            start=t,
            deadline=t,
            capacity=1,
            published=True,
            owner=self.staff,
        )
        fields.update(overrides)
        return Entry.objects.create(**fields)

    def post(self, name, pk, data=None):
        return self.client.post(reverse(name, args=[pk]), data or {})

    def test_public_and_member_pages(self):
        e = self.entry()
        for path in [
            "/",
            "/activities/",
            "/projects/",
            "/search/?q=测试",
            "/about/",
            "/register/",
            "/login/",
            f"/entry/{e.pk}/",
            "/password/",
        ]:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        private = self.entry(public=False)
        self.assertEqual(
            self.client.get(reverse("detail", args=[private.pk])).status_code, 404
        )
        self.client.force_login(self.u)
        for path in [
            "/me/",
            "/finance/",
            "/me/edit/",
            "/me/export/",
        ]:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertEqual(
            self.client.get(reverse("detail", args=[private.pk])).status_code, 200
        )

    def test_member_edits_student_id_phone_and_selects_interest(self):
        self.client.force_login(self.u)
        self.u.profile.direction = "具身智能"
        self.u.profile.save(update_fields=["direction"])
        edit = reverse("edit_profile")
        form = self.client.get(edit).context["form"]
        self.assertEqual(form["direction"].value(), "具身智能")
        self.assertEqual(
            list(form.fields["direction"].choices)[1:],
            [("具身智能", "具身智能"), ("脑机接口", "脑机接口")],
        )
        details = {
            "name": self.u.profile.name,
            "student_id": "00123456",
            "phone": "+86 138-0013-8000",
            "direction": "脑机接口",
        }
        self.assertRedirects(self.client.post(edit, details), reverse("me"))
        self.u.profile.refresh_from_db()
        self.assertEqual(self.u.profile.student_id, "00123456")
        self.assertEqual(self.u.profile.phone, "+86 138-0013-8000")
        self.assertEqual(self.u.profile.direction, "脑机接口")
        self.assertContains(self.client.get(reverse("me")), details["phone"])

        details["direction"] = "其他"
        result = self.client.post(edit, details)
        self.assertIn("direction", result.context["form"].errors)
        self.u.profile.refresh_from_db()
        self.assertEqual(self.u.profile.direction, "脑机接口")

    def test_public_contact_information_is_editable_in_admin(self):
        about = reverse("about")
        edit = reverse("admin:club_associationcontact_change", args=[1])
        self.assertContains(self.client.get(about), "协会联系方式待公布")

        details = {
            "email": "club+contact@example.org",
            "phone": "+86 (28) 1234-5678",
            "wechat_public": "协会测试公众号",
            "qq_group": "123456",
            "_save": "保存",
        }
        self.client.force_login(self.u)
        self.assertEqual(self.client.post(edit, details).status_code, 302)
        self.assertContains(self.client.get(about), "协会联系方式待公布")

        self.client.force_login(self.staff)
        response = self.client.post(edit, details)
        self.assertRedirects(response, edit)
        self.assertRedirects(self.client.get(reverse("admin:club_associationcontact_changelist")), edit)
        self.client.logout()
        page = self.client.get(about)
        self.assertContains(page, 'href="mailto:club%2Bcontact@example.org"')
        self.assertContains(page, 'href="tel:+862812345678"')
        self.assertContains(page, "协会测试公众号")
        self.assertContains(page, "123456")
        self.assertNotContains(page, "<dt>联系地址</dt>")

    def test_register_verify_requires_membership_review_even_with_legacy_invite(self):
        RosterInvite.objects.create(name="社员甲", email="new@example.org")
        pwd = "River-Slate-9638-Turbine"
        r = self.client.post(
            "/register/",
            dict(name="社员甲", email="new@example.org", password1=pwd, password2=pwd),
        )
        self.assertRedirects(r, "/me/")
        p = Profile.objects.get(user__email="new@example.org")
        self.assertFalse(p.verified)
        token_url = mail.outbox[0].body.splitlines()[-1].split("testserver")[-1]
        self.client.get(token_url)
        p.refresh_from_db()
        self.assertTrue(p.verified)
        self.assertEqual(p.state, "pending")
        self.client.post("/logout/")
        self.assertRedirects(
            self.client.post("/login/", dict(username="new@example.org", password=pwd)),
            "/me/",
        )

    def test_waitlist_promotion_and_duplicate(self):
        e = self.entry()
        for user in [self.u, self.u, self.other]:
            self.client.force_login(user)
            self.post("apply", e.pk)
        self.assertEqual(e.participants.count(), 2)
        self.assertEqual(e.participants.get(user=self.other).state, "wait")
        self.client.force_login(self.u)
        self.post("withdraw", e.participants.get(user=self.u).pk)
        self.assertEqual(e.participants.get(user=self.other).state, "joined")

    def test_training_assessment_and_correction(self):
        e = self.entry("training")
        self.client.force_login(self.u)
        self.post("apply", e.pk)
        r = e.participants.get()
        self.post(
            "work", r.pk, {"statement": "任务报告", "work": "https://example.org/code"}
        )
        self.client.force_login(self.staff)
        self.post(
            "assess", r.pk, {"action": "finished", "score": 88, "note": "完成导航"}
        )
        self.client.force_login(self.u)
        self.assertContains(self.client.get("/me/"), "88")
        self.post("correction", r.pk, {"text": "请复核"})
        self.assertContains(self.client.get("/me/"), "请复核")

    def test_snapshot_reviewer_scope_and_transfer(self):
        e = self.entry("opportunity")
        unrelated = self.entry("opportunity")
        project = self.entry("project")
        e.reviewers.add(self.other)
        self.client.force_login(self.u)
        self.post("apply", e.pk, dict(statement="材料", consent="on", share=["email"]))
        r = e.participants.get()
        self.assertEqual(r.snapshot["邮箱"], self.u.email)
        self.assertNotIn("学院或单位", r.snapshot)
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.get(reverse("roster", args=[unrelated.pk])).status_code, 404
        )
        self.post("assess", r.pk, dict(action="review", note="可复现", score=90))
        self.assertEqual(Review.objects.get().score, 90)
        self.post("assess", r.pk, dict(action="accepted"))
        r.refresh_from_db()
        self.assertEqual(r.state, "applied")
        self.client.force_login(self.staff)
        self.post("assess", r.pk, dict(action="accepted"))
        self.post("assess", r.pk, dict(action="transfer", project=project.pk))
        self.assertTrue(
            project.participants.filter(state="accepted", user=self.u).exists()
        )
        self.client.post(
            reverse("milestone", args=[project.pk]),
            {"title": "演示", "due": timezone.localdate(), "complete": "on"},
        )
        self.assertEqual(Milestone.objects.count(), 1)

    def test_activity_plaza_and_legacy_links(self):
        items = [self.entry(kind, title=kind) for kind in ("event", "training", "opportunity")]
        response = self.client.get("/activities/", {"kind": "event"})
        self.assertNotContains(response, 'name="kind"')
        for item in items:
            self.assertContains(response, f"/entry/{item.pk}/")

        for old in ("training", "opportunities"):
            self.assertRedirects(self.client.get(f"/{old}/"), "/activities/")
        for label in ("机会大厅", "培训课堂", "设备预约", "合作与招募"):
            self.assertNotContains(self.client.get("/"), label)

    def test_catalog_orders_seasons_and_places_unknown_year_last(self):
        today = timezone.now()
        unknown = self.entry(start=None, track="bci")
        recent = self.entry(start=today, track="bci")
        seasonal = self.entry(start=None, season_sort=today - timedelta(days=1), track="bci")
        expected = [recent, seasonal, unknown]
        for path in ["/activities/?track=bci", "/search/?q=脑机接口"]:
            self.assertEqual(list(self.client.get(path).context["rows"]), expected)
        self.assertEqual(list(self.client.get("/").context["cards"]), expected[:2])

    def test_application_filter_and_historical_activity_form(self):
        self.client.force_login(self.staff)
        entry = self.entry(archive_key="legacy", roster_notes="旧资料署名")
        form = self.client.get(reverse("admin:club_entry_change", args=[entry.pk])).context["adminform"].form
        self.assertFalse({"roster_notes", "add_people", "remove_people"} & form.fields.keys())
        url = reverse("admin:club_participation_changelist")
        for state, group in [("wait", "pending"), ("applied", "pending"), ("joined", "approved"),
                             ("accepted", "approved"), ("attended", "approved"), ("finished", "approved"),
                             ("withdrawn", "withdrawn"), ("rejected", None)]:
            record = entry.participants.create(state=state, user=self.u)
            for option in ("pending", "approved", "withdrawn"):
                cl = self.client.get(url, {"application_status": option}).context["cl"]
                self.assertEqual(list(cl.result_list), [record] if group == option else [])
            record.delete()

    def test_admin_only_publishing(self):
        org = Organization.objects.create(name="测试机构", contact=self.other, approved=True)
        e = self.entry("opportunity", owner=self.other, org=org)
        self.client.force_login(self.other)
        for path in ["/manage/new/", f"/manage/{e.pk}/edit/", f"/manage/{e.pk}/material/"]:
            self.assertEqual(self.client.post(path, {"title":"不应发布"}).status_code, 403)
        self.client.force_login(self.staff)
        self.assertRedirects(self.client.get("/manage/new/"), reverse("admin:club_entry_add"))
        self.assertRedirects(self.client.get(f"/manage/{e.pk}/edit/"), reverse("admin:club_entry_change",args=[e.pk]))

    def test_retired_equipment_is_unavailable(self):
        device = self.entry("equipment", title="历史器材记录")
        self.client.force_login(self.staff)
        for path in ["/equipment/", f"/entry/{device.pk}/", f"/entry/{device.pk}/apply/", f"/manage/{device.pk}/", f"/manage/{device.pk}/material/"]:
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertNotContains(self.client.get("/search/"), device.title)
        self.assertNotContains(self.client.get("/admin/"), device.title)

    def test_staff_workspace_bill_lifecycle_and_visibility(self):
        Office.objects.create(user=self.u, role="admin", start=timezone.localdate())
        e = self.entry()
        private = self.entry(published=False, personnel_rules="内部规则")
        self.client.force_login(self.u)
        home = self.client.get(reverse("admin:index"))
        self.assertContains(home, "活动时间轴")
        self.assertContains(home, e.title)
        self.assertEqual(self.client.get(reverse("admin:activity", args=[private.pk])).status_code, 200)
        new = reverse("admin:file_bill")
        data = dict(entry=private.pk, title="活动交通费", kind="expense", source="协会经费", amount="80.50")
        data["entry"] = e.pk
        desk = reverse("admin:expenses")
        self.assertRedirects(self.client.post(new, data), desk)
        bill = Finance.objects.get()
        self.assertContains(self.client.get(reverse("admin:activity", args=[e.pk])), bill.title)
        self.assertEqual(bill.paid, Decimal("80.50"))
        self.assertNotIn("state", [field.name for field in Finance._meta.fields])
        self.assertContains(self.client.get(desk), "80.50")
        self.assertNotContains(self.client.get(desk), "审批")
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(desk).status_code, 302)
        self.assertEqual(self.client.get(reverse("admin:activity", args=[e.pk])).status_code, 302)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(desk), bill.title)
        for model in ["organization", "rosterinvite"]:
            self.assertEqual(self.client.get(f"/admin/club/{model}/").status_code, 404)

    def test_finance_partial_idempotent_and_separation(self):
        self.client.force_login(self.u)
        payload = dict(kind="expense", title="元件", amount="860.00", source="活动经费")
        self.assertEqual(self.client.post("/finance/new/", payload).status_code, 403)
        f = Finance.objects.create(applicant=self.staff, paid=200, **payload)
        self.assertEqual(self.post("pay", f.pk, dict(action="pay", total="600.00", reference="test")).status_code, 403)
        self.client.force_login(self.staff)
        for _ in range(2):
            self.post(
                "pay", f.pk, dict(action="pay", total="600.00", reference="TEST-1")
            )
        f.refresh_from_db()
        self.assertEqual(f.paid, Decimal(600))
        self.post("pay", f.pk, dict(action="pay", total="860.00", reference="TEST-2"))
        f.refresh_from_db()
        self.assertEqual(f.paid, Decimal(860))

    def test_expired_review_window_revokes_external_access(self):
        e = self.entry("opportunity", review_until=timezone.now() - timedelta(days=1))
        e.reviewers.add(self.other)
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.get(reverse("roster", args=[e.pk])).status_code, 403
        )
