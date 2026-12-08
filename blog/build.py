"""Build the public, database-free edition of the association site."""
import json
import re
import shutil
import sys
from datetime import date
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
NAV = {"": "首页", "posts": "协会手记", "activities": "活动记录", "projects": "项目成果", "about": "关于协会"}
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
        items.append(dict(
            title=meta["title"], author=meta["author"], summary=meta["summary"],
            period=meta.get("period", f"{day.year}年{day.month}月{day.day}日"),
            sort=day, track=TRACKS[meta["track"]], cover=meta.get("cover", ""),
            url=f"{folder}/{path.stem}/", file=path.relative_to(ROOT).as_posix(),
            body=markdown.markdown(body, extensions=["extra", "sane_lists"], tab_length=4),
            related=meta.get("projects", []), sources=[],
        ))
    return sorted(items, key=lambda x: x["sort"], reverse=True)


def projects():
    catalog = json.loads((ROOT / "club/data/public_catalog.json").read_text(encoding="utf-8"))
    results = []
    for n, row in enumerate(catalog["results"], 1):
        period = row["recorded_period"]
        numbers = [int(x) for x in re.findall(r"\d+", period)]
        start = date(*numbers[:2], numbers[-1] if len(numbers) > 2 else 1)
        results.append(dict(
            title=row["title"], author=row["credit"], period=period, sort=start,
            track=TRACKS[row["track"]], url=f"projects/{n}/", file="club/data/public_catalog.json",
            summary=row["description"].split("。")[0] + "。", sources=row["citations"],
            body=markdown.markdown(row["description"]), cover="", related=[],
        ))
    return results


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
    for name in ("art", "fonts"):
        shutil.copytree(ROOT / "static" / name, assets / name)
    for name in ("association-emblem.png", "neural-flow.js"):
        shutil.copy2(ROOT / "static" / name, assets)
    for name in ("journal.css", "journal.js"):
        shutil.copy2(BLOG / name, assets)
    for path in (BLOG / "images").glob("*"):
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif"}:
            shutil.copy2(path, assets / path.name)

    results = projects()
    groups = {"posts": articles("posts"), "activities": articles("activities"),
              "projects": sorted(results, key=lambda x: x["sort"], reverse=True)}
    env.globals.update(groups=groups, results=results)

    def write(url, template, title, **context):
        target = out / url / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        html = env.get_template(template).render(section=url.split("/")[0], title=title, **context)
        target.write_text(html, encoding="utf-8")

    write("", "home.html", "电子科技大学人机智能协会")
    write("about/", "about.html", NAV["about"])
    index = []
    for group, items in groups.items():
        write(group + "/", "list.html", NAV[group], items=items)
        for i, item in enumerate(items):
            if any(n < 1 or n > len(results) for n in item["related"]):
                raise ValueError(f"{item['title']} 关联的成果编号有误")
            write(item["url"], "article.html", item["title"], item=item, following=items[(i+1) % len(items)])
            index.append({k: item[k] for k in ("title", "author", "track", "url", "summary")} | {"kind": NAV[group]})
    (out / "search.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    checker = CheckLinks(out)
    for page in out.rglob("*.html"):
        checker.page = page
        checker.feed(page.read_text(encoding="utf-8"))
    print(" · ".join(f"{NAV[key]} {len(items)}" for key, items in groups.items()))


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT, prefix=".blog-build-") as tmp:
        build(Path(tmp))
        output = ROOT / "_site"
        if output.exists():
            shutil.rmtree(output)
        Path(tmp).rename(output)
