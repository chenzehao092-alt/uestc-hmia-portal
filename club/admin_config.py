from django.contrib.admin.apps import AdminConfig


class AssociationAdminConfig(AdminConfig):
    default_site = "club.admin_site.AssociationSite"

    def ready(self):
        super().ready()
        from django.contrib import admin
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group

        # The association manages accounts through member profiles and office terms.
        admin.site.unregister([get_user_model(), Group])
