"""Build the public, database-free edition of the association site."""
import json
import re
import shutil
import sys
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

BLOG = Path(__file__).resolve().parent
ROOT = BLOG.parent
BASE = "/" if "--local" in sys.argv else "/uestc-hmia-portal/"
REPO = "https://github.com/chenzehao092-alt/uestc-hmia-portal"
NAV = {"": "首页", "activities": "活动记录", "projects": "项目成果", "about": "关于协会"}
TRACKS = {"bci": "脑机接口", "robot": "具身智能", "general": "协会动态"}
env = Environment(loader=FileSystemLoader(BLOG / "templates"), autoescape=True, undefined=StrictUndefined)
env.globals.update(base=BASE, repo=REPO, nav=NAV)


def articles(folder):
    items = []
    for path in sorted((BLOG / folder).glob("*.md")):
        raw = path.read_text(encoding="utf-8-sig")
        if not raw.startswith("---\n") or "\n---\n" not in raw:
            raise ValueError(f"{path.name} 缺少文章头信息")
        metadata, body = raw[4:].split("\n---\n", 1)
        meta = yaml.safe_load(metadata)
        if meta.get("draft"):
            continue
        if not re.fullmatch("[a-z0-9-]+", path.stem):
            raise ValueError(f"{path.name} 请用小写英文、数字和连字符命名")
        for field in ("title", "author", "summary", "date", "track"):
            if not meta.get(field):
                raise ValueError(f"{path.name} 缺少 {field}")
        if not body.strip():
            raise ValueError(f"{path.name} 缺少正文")
        day = date.fromisoformat(str(meta["date"]))
        period = meta.get("period")
        items.append(dict(
            title=meta["title"], author=meta["author"], summary=meta["summary"],
            period=period or f"{day.year}年{day.month}月{day.day}日",
            calendar_date=None if period else day.isoformat(),
            sort=day, track=TRACKS[meta["track"]], cover=meta.get("cover", ""),
            cover_alt=meta.get("cover_alt", ""),
            url=f"{folder}/{path.stem}/", file=path.relative_to(ROOT).as_posix(),
            body=markdown.markdown(body, extensions=["extra", "sane_lists"], tab_length=4),
        ))
    return sorted(items, key=lambda x: x["sort"], reverse=True)


def member_results():
    records = json.loads((BLOG / "member-results.json").read_text(encoding="utf-8"))
    names = set()
    for member in records:
        name = member["name"].strip()
        if not name or name in names or not member["summary"].strip():
            raise ValueError(f"成员姓名重复或成果为空：{name}")
        member.update(name=name, track=TRACKS[member["track"]])
        names.add(name)
    return records


class CheckLinks(HTMLParser):
    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key not in ("href", "src", "srcset", "data-desktop", "data-mobile") or not value:
                continue
            url = urlsplit(value)
            if url.scheme or not url.path:
                continue
            path = unquote(url.path)
            target = self.folder / path.removeprefix(BASE) if path.startswith(BASE) else self.page.parent / path
            if target.is_dir():
                target /= "index.html"
            if not target.resolve().is_relative_to(self.folder.resolve()) or not target.is_file():
                raise ValueError(f"{self.page.name} 中的站内链接无效 {value}")


def build(out):
    assets = out / "assets"
    assets.mkdir()
    versions = {}
    shutil.copytree(ROOT / "static" / "art" / "advisers", assets / "art" / "advisers")
    shutil.copytree(ROOT / "static" / "fonts", assets / "fonts")
    shutil.copy2(ROOT / "static" / "association-emblem.png", assets)
    for name in ("journal.css", "journal.js"):
        content = (BLOG / name).read_bytes()
        (assets / name).write_bytes(content)
        versions[name] = sha256(content).hexdigest()[:12]
    for path in (BLOG / "images").glob("*"):
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif"}:
            shutil.copy2(path, assets / path.name)

    activities = articles("activities")
    members = member_results()
    index = [dict(title=m["name"], author="", track=m["track"], summary=m["summary"],
                  kind=NAV["projects"]) for m in members]
    index += [{k: item[k] for k in ("title", "author", "track", "url", "summary")}
              | {"kind": NAV["activities"]} for item in activities]
    search_data = json.dumps(index, ensure_ascii=False).encode("utf-8")
    (out / "search.json").write_bytes(search_data)
    versions["search.json"] = sha256(search_data).hexdigest()[:12]
    env.globals.update(activities=activities, members=members, versions=versions)

    def write(url, template, title, **context):
        target = out / url / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        html = env.get_template(template).render(section=url.split("/")[0], title=title, **context)
        target.write_text(html, encoding="utf-8")

    write("", "home.html", "电子科技大学人机智能协会")
    write("about/", "about.html", NAV["about"])
    write("activities/", "list.html", NAV["activities"])
    write("projects/", "projects.html", NAV["projects"])
    for i, item in enumerate(activities):
        following = activities[i + 1] if i + 1 < len(activities) else None
        write(item["url"], "article.html", item["title"], item=item, following=following)
    checker = CheckLinks(out)
    for page in out.rglob("*.html"):
        checker.page = page
        checker.feed(page.read_text(encoding="utf-8"))
    print(f"Built {len(activities)} activities and {len(members)} member results.")


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT, prefix=".blog-build-") as tmp:
        build(Path(tmp))
        output = ROOT / "_site"
        if output.exists():
            shutil.rmtree(output)
        Path(tmp).rename(output)
