import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from club.models import AssociationContact, Entry, ProjectResult, ResultSource


class Command(BaseCommand):
    help = "在空白本地站点载入仓库中的公开活动、成果和出处。"

    @transaction.atomic
    def handle(self, *args, **options):
        if settings.PRODUCTION:
            raise CommandError("此命令用于社员本机预览。")
        if Entry.objects.exists() or ProjectResult.objects.exists():
            self.stdout.write("本地站点已有内容，保留当前活动与成果。")
            return

        path = Path(settings.BASE_DIR) / "club" / "data" / "public_catalog.json"
        catalog = json.loads(path.read_text(encoding="utf-8"))
        events = {}
        for fields in catalog["activities"]:
            source_id = fields.pop("id")
            events[source_id] = Entry.objects.create(**fields, public=True, published=True)
        for fields in catalog["results"]:
            source_id = fields.pop("entry_id")
            citations = fields.pop("citations")
            result = ProjectResult.objects.create(**fields, state="approved", public_summary=True,
                entry=events[source_id] if source_id is not None else None)
            ResultSource.objects.bulk_create([
                ResultSource(result=result, citation=text) for text in citations
            ])
        contact = AssociationContact.objects.get(pk=1)
        for field, value in catalog["contact"].items():
            if not getattr(contact, field):
                setattr(contact, field, value)
        contact.save()
        self.stdout.write(f"已载入 {len(events)} 项公开活动、{len(catalog['results'])} 项成果。")
