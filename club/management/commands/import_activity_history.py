from collections import defaultdict
from datetime import datetime
from io import BytesIO
import re
from xml.etree import ElementTree
from hashlib import file_digest
from pathlib import PurePosixPath
from zipfile import ZipFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from club.library import archive_path
from club.models import ArchiveDocument, Entry

# Each row records what the archive actually says. Seasonal ordering is separate
# from the event date; unknown years have no sort anchor.
EVENTS = {
    "may-exchange": ("脑机接口研究进展交流会", "2026 年 5 月 8 日", "2026-05-08", "bci", "",
                     "资料夹标注 5 月 8 日，协会确认年份为 2026 年。", "成员研究进展汇总、交流提问与研究笔记。"),
    "wang-lecture": ("王昱婧博士脑机接口讲座", "2025 年 11 月 22 日", "2025-11-22", "bci", "",
                     "活动资料夹标注「2025-11-22_王昱婧博士脑机接口讲座」。", "讲座资料包含四份专利和两份研究论文。"),
    "shanghai-winter": ("寒假上海脑机接口企业研学", "2026 年寒假 · 具体日期待核实", None, "bci", "上海",
                        "寒假研学目录和《上海研学行圆满落幕》确认学期与行程，未给出确切日期。",
                        "协会赴上海韶脑传感、博睿康开展企业研学，留存交流问题、成员思考和活动总结。"),
    "summer-internship": ("脑机接口与具身智能暑期企业实习", "2026 年 7 月 21 日至 8 月 22 日", "2026-07-21", "general", "上海、深圳",
                          "活动申请表及涉外活动安全预案列出实习起止日期和地点。",
                          "活动档案包含报名投递、学习资料、实习安排与报备文件。报名材料仅表示申请。"),
    "agibot-exchange": ("智元实习阶段调研与总结交流", "2026 年 8 月 8、15、22 日（通知安排）", "2026-08-08", "robot", "",
                        "《智元实习_阶段调研与材料提交通知》列出三个交流节点，原始提交及交流增补目录留有阶段材料。",
                        "按实习阶段整理个人调研与总结。三个日期为通知安排，具体出席情况待核对。"),
}


def classify(path):
    folder = path.parts[1]
    if "年份未注明" in folder:
        return "may-exchange", path.suffix.lower() == ".docx"
    if "王昱婧" in folder:
        return "wang-lecture", False
    if folder == "2026年寒假上海研学":
        return "shanghai-winter", "成员思想与想法汇报" in path.parts
    if folder == "2026年暑期实习":
        if "智元实习总结与交流" in path.parts:
            return "agibot-exchange", path.parent.name not in {"交流增补版", "原始提交材料_原816目录"}
        if path.name == "智元实习_阶段调研与材料提交通知.docx":
            return "agibot-exchange", False
        return "summer-internship", "报名问卷与简历投递" in path.parts and path.suffix.lower() in {".doc", ".docx", ".pdf"}
    raise CommandError(f"未识别的活动资料目录：{folder}")


def sheet_names(data, column, header_row):
    """Read only the named roster column, excluding student IDs and contact details."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with ZipFile(BytesIO(data)) as book:
        strings = []
        if "xl/sharedStrings.xml" in book.namelist():
            strings = ["".join(t.itertext()) for t in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
        names = []
        for row in sheet.findall(".//s:row", ns):
            number = int(row.get("r"))
            if number < header_row:
                continue
            cell = row.find(f"s:c[@r='{column}{number}']", ns)
            if cell is None:
                continue
            value = cell.findtext("s:v", "", ns)
            if cell.get("t") == "s":
                value = strings[int(value)]
            elif cell.get("t") == "inlineStr":
                value = "".join(cell.find("s:is", ns).itertext())
            value = value.strip()
            if number == header_row and value != "姓名":
                raise CommandError("名单表头已变更，请核对原件。")
            if number > header_row and re.fullmatch(r"[\u3400-\u9fff·]{2,12}", value):
                names.append(value)
        return names


def credited_people(archive, item, key):
    path = PurePosixPath(item.filename)
    if key == "wang-lecture":
        return "主讲人", ["王昱婧"]
    if key == "may-exchange" and path.name.endswith("成员研究进展与交流汇总.xlsx"):
        return "研究进展汇总表列名", sheet_names(archive.read(item), "A", 1)
    if key == "summer-internship" and path.name.endswith("涉外活动人员名单.xlsx"):
        return "活动报备名单", sheet_names(archive.read(item), "B", 2)
    if key == "agibot-exchange" and "智元实习总结与交流" in path.parts and path.parent.name not in {"交流增补版", "原始提交材料_原816目录"}:
        return "阶段材料署名", [path.parent.name]
    if key == "shanghai-winter" and "成员思想与想法汇报" in path.parts:
        return "想法材料署名（出席待核实）", [path.stem.split("—")[0].strip()]
    return "", []


def midnight(date):
    return timezone.make_aware(datetime.fromisoformat(date)) if date else None


def get_activity(key):
    title, caption, date, track, place, source, summary = EVENTS[key]
    entry, _ = Entry.objects.get_or_create(archive_key=key, defaults=dict(
        title=title, track=track, date_caption=caption, date_source=source, start=midnight(date),
        season_sort=midnight("2026-01-01") if key == "shanghai-winter" else None,
        host="协会", place=place or "资料未载", capacity=0, summary=summary, body=summary,
        public=False, published=False))
    return entry


class Command(BaseCommand):
    help = "从已导入的活动与交流、研学与实习原包建立历史活动和材料索引。可重复执行。"

    @transaction.atomic
    def handle(self, *args, **options):
        activities = {}
        people = defaultdict(dict)
        total = 0
        for category in ("activities", "internships"):
            path = archive_path(category)
            if not path.is_file():
                raise CommandError("请先使用 import_library 导入原始资料包。")
            with ZipFile(path) as archive:
                for item in archive.infolist():
                    if item.is_dir():
                        continue
                    key, personal = classify(PurePosixPath(item.filename))
                    label, names = credited_people(archive, item, key)
                    if names:
                        people[key].setdefault(label, {}).update(dict.fromkeys(names))
                    if key not in activities:
                        activities[key] = get_activity(key)
                    with archive.open(item) as stream:
                        digest = file_digest(stream, "sha256").hexdigest()
                    row, created = ArchiveDocument.objects.get_or_create(category=category, path=item.filename, defaults={
                        "entry": activities[key], "digest": digest, "personal": personal})
                    if not created and row.digest != digest:
                        raise CommandError(f"原件内容已变化，请先核对：{item.filename}")
                    if not created and row.personal != personal:
                        if row.profile_id:
                            raise CommandError(f"已归入成员档案的文件分类发生变化，请先核对：{item.filename}")
                        row.personal = personal
                        row.save(update_fields=["personal"])
                    total += 1
        for key, labels in people.items():
            notes = "\n".join(f"{label}：{'、'.join(names)}" for label, names in labels.items())
            Entry.objects.filter(pk=activities[key].pk, roster_notes="").update(roster_notes=notes)
        self.stdout.write(f"已核对 {len(activities)} 个活动、{total} 份原件。")
