from django.contrib.auth.backends import ModelBackend
from .models import Office


# Both offices have the same operational permissions. Appointments are separate.
OPERATIONS = frozenset("club." + p for p in (
    "view_entry", "add_entry", "change_entry", "delete_entry", "view_profile",
    "change_profile", "view_associationcontact", "change_associationcontact",
    "view_participation", "view_requestnote", "change_requestnote", "view_audit",
    "view_projectresult", "add_projectresult", "change_projectresult",
    "view_resultsource", "add_resultsource", "change_resultsource", "delete_resultsource",
    "view_term", "view_finance", "change_finance",
))


def current_role(user):
    if not user or not user.is_authenticated or not user.is_active:
        return "member"
    if hasattr(user, "_office_role"):
        return user._office_role
    return Office.role_for(user.pk)


class OfficeBackend(ModelBackend):
    def prepare(self, user):
        if user is not None:
            user._office_role = Office.role_for(user.pk)
            user.is_superuser = False
            user.is_staff = user.is_active and user._office_role != "member"
        return user

    def authenticate(self, request, **credentials):
        return self.prepare(super().authenticate(request, **credentials))

    def get_user(self, user_id):
        return self.prepare(super().get_user(user_id))

    def get_user_permissions(self, user_obj, obj=None):
        return set()

    def get_group_permissions(self, user_obj, obj=None):
        return set()

    def get_all_permissions(self, user_obj, obj=None):
        role = current_role(user_obj)
        if obj is not None or role == "member":
            return set()
        return OPERATIONS | {"club.change_office"} if role == "president" else OPERATIONS

    def has_module_perms(self, user_obj, app_label):
        return app_label == "club" and current_role(user_obj) != "member"
