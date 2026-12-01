from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from django.views.generic.base import RedirectView
from club import views as v, operations as op
from club import governance as g, materials as files
from club.communication import interview
from club import contributions, results
from club.covers import cover
from club.history import document

urlpatterns = [
    path("projects/submit/", results.submit, name="result_submit"),
    path("projects/<int:pk>/revise/", results.submit, name="result_revise"),
    path("projects/<int:pk>/", results.detail, name="result_detail"),
    path("projects/<int:pk>/file/", results.download, name="result_file"),
    path("participation/<int:pk>/contribute/", contributions.submit, name="contribute"),
    path("contribution/<int:pk>/attachment/", contributions.attachment, name="contribution_attachment"),
    path("entry/<int:pk>/cover/", cover, name="entry_cover"),
    path("archives/document/<int:pk>/", document, name="archive_document"),
    path("manage/application/<int:pk>/interview/", interview, name="interview"),
    path("manage/<int:pk>/material/", files.upload, name="upload_material"),
    path("material/<int:pk>/", files.download, name="material"),
    path("staff-verification/", g.staff_verify, name="staff_verify"),
    path("handover/", g.handover, name="handover"),
    path("manage/<int:pk>/milestone/", g.milestone, name="milestone"),
    path("manage/<int:pk>/milestone/<int:item>/", g.milestone, name="edit_milestone"),
    path("", v.home, name="home"),
    path("about/", v.about, name="about"),
    path("admin/", admin.site.urls),
    path("login/", v.MemberLogin.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("register/", v.signup, name="signup"),
    path(
        "password/",
        auth.PasswordResetView.as_view(
            template_name="reset.html",
            email_template_name="reset_email.txt",
            subject_template_name="reset_subject.txt",
        ),
        name="password_reset",
    ),
    path(
        "password/sent/",
        auth.PasswordResetDoneView.as_view(template_name="reset_sent.html"),
        name="password_reset_done",
    ),
    path(
        "password/<uidb64>/<token>/",
        auth.PasswordResetConfirmView.as_view(template_name="reset.html"),
        name="password_reset_confirm",
    ),
    path(
        "password/complete/",
        auth.PasswordResetCompleteView.as_view(template_name="reset_complete.html"),
        name="password_reset_complete",
    ),
    path("verify/<str:token>/", v.verify, name="verify"),
    path("resend/", v.resend, name="resend"),
    path("me/", v.me, name="me"),
    path("me/edit/", v.edit_profile, name="edit_profile"),
    path("me/export/", v.cv, name="cv"),
    path("entry/<int:pk>/", v.detail, name="detail"),
    path("entry/<int:pk>/apply/", v.apply, name="apply"),
    path("participation/<int:pk>/withdraw/", v.withdraw, name="withdraw"),
    path("participation/<int:pk>/correction/", v.correction, name="correction"),
    path("participation/<int:pk>/work/", op.submit_work, name="work"),
    path("training/", RedirectView.as_view(pattern_name="activities", query_string=True)),
    path("opportunities/", RedirectView.as_view(pattern_name="activities", query_string=True)),
    path("manage/new/", v.edit_entry, name="new_entry"),
    path("manage/<int:pk>/edit/", v.edit_entry, name="edit_entry"),
    path("manage/<int:pk>/", op.roster, name="roster"),
    path("assess/<int:pk>/", op.assess, name="assess"),
    path("finance/", op.finances, name="finances"),
    path("finance/new/", op.file_expense, name="file_expense"),
    path("finance/<int:pk>/receipt/", op.receipt, name="receipt"),
    path("finance/<int:pk>/process/", op.pay, name="pay"),
] + [
    path(section + "/", v.directory, {"section": section}, name=section)
    for section in v.DIRECTORIES
]
