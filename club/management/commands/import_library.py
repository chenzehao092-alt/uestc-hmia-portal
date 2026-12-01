from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
from django.core.management.base import BaseCommand, CommandError
from club.library import SOURCE_ARCHIVES, archive_path


class Command(BaseCommand):
    help = "将四个分类 ZIP 校验后导入服务器私有资料库。"

    def add_arguments(self, parser):
        parser.add_argument("directory")

    def handle(self, directory, **options):
        for key, (label, name) in SOURCE_ARCHIVES.items():
            original = Path(directory) / name
            target = archive_path(key)
            if not original.is_file():
                raise CommandError(f"找不到 {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=target.parent, delete=False) as out:
                stage = Path(out.name)
            try:
                with original.open("rb") as src, stage.open("wb") as dest:
                    copyfileobj(src, dest)
                with original.open("rb") as src, stage.open("rb") as dest:
                    if file_digest(src, "sha256").digest() != file_digest(dest, "sha256").digest():
                        raise CommandError(f"{name} 校验失败")
                with ZipFile(stage) as z:
                    if z.testzip():
                        raise CommandError(f"{name} 压缩内容损坏")
                    count = sum(not i.is_dir() for i in z.infolist())
                stage.replace(target)
                self.stdout.write(f"{label}：{count} 份")
            finally:
                stage.unlink(missing_ok=True)
