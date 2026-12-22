"""各作品 Extra Tags 爬虫共用的抓取、匹配、图标与保存逻辑。"""
import html
import os
import re
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from character_tags_crawler.utils.file import load_json, save_json_pretty
from character_tags_crawler.utils.network import download_wiki_icons, safe_soup

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_JSON_DIR = PROJECT_ROOT / "outputs" / "extra_tags"
OUTPUT_ASSETS_DIR = PROJECT_ROOT / "outputs" / "assets" / "extra_tags"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# 本次的角色数或某个分类的覆盖数少于现有产物的这个比例时，视为来源异常，拒绝写入
MIN_MATCH_RATIO = 0.8


class CrawlError(RuntimeError):
    """来源页面缺失或结构变化，继续下去会写出错误数据。"""


def wiki_headers(referer: str) -> dict[str, str]:
    # Bwiki 会拦截没有站内 Referer 的请求
    return {"User-Agent": USER_AGENT, "Referer": referer}


# ---- Bangumi 角色 ----

def parse_bangumi_characters(soup: BeautifulSoup) -> dict[str, dict[str, str]]:
    characters = {}
    for subtitle in soup.select("div.item h2.subtitle"):
        anchor = subtitle.find("a", href=re.compile(r"^/character/\d+"))
        if not anchor:
            continue
        chinese_name = subtitle.find("span", class_="tip")
        characters[re.search(r"\d+", anchor["href"]).group()] = {
            "name": anchor.get_text(strip=True),
            "chinese_name": chinese_name.get_text(strip=True) if chinese_name else "",
        }
    return characters


def crawl_bangumi_characters(subject_id: str) -> dict[str, dict[str, str]]:
    """返回 {角色 ID: {"name": 原名, "chinese_name": 中文名}}。"""
    url = f"https://bgm.tv/subject/{subject_id}/characters"
    characters = parse_bangumi_characters(
        safe_soup(url, headers={"User-Agent": USER_AGENT}, cooldown=1.5)
    )
    if not characters:
        raise CrawlError(f"[{subject_id}] Bangumi 角色页没有解析到任何角色: {url}")
    print(f"[{subject_id}] Bangumi 上共有 {len(characters)} 个角色。")
    return characters


def candidate_names(info: dict[str, str]) -> list[str]:
    return [name for name in (info["chinese_name"], info["name"]) if name]


# ---- Wiki 数据 ----

def select_rows(soup: BeautifulSoup, selector: str, source: str) -> list[Tag]:
    rows = soup.select(selector)
    if not rows:
        raise CrawlError(f"[{source}] 页面里没有找到数据行，Wiki 的页面结构可能变了: {selector}")
    return rows


def row_param(row: Tag, index: int) -> str:
    return row.get(f"data-param{index}", "").strip()


def split_values(text: str) -> list[str]:
    return [value.strip() for value in re.split(r"[,，]", text) if value.strip()]


def star_label(value: str) -> str:
    """星级缺失时返回空串，否则会拼出一个只有「星」字的标签。"""
    number = value.removesuffix("星")
    return f"{number}星" if number.isdecimal() else ""


def strip_brackets(name: str) -> str:
    return re.sub(r"[(（].*?[)）]", "", name).strip()


def normalize_name(name: str) -> str:
    """去掉间隔号、空格等符号，只比较文字本身。"""
    return re.sub(r"\W", "", name)


def assign_forms(
    characters: dict[str, dict[str, str]],
    forms: Iterable[dict],
    is_same: Callable[[str, str], bool],
) -> dict[str, list[dict]]:
    """把 Wiki 上的每个形态归到 Bangumi 角色。

    形态在 Bangumi 有独立条目时归独立条目，没有时并入主形态的条目。
    """
    assigned = {}
    for form in forms:
        for wiki_name in (form["form_name"], form["base_name"]):
            matched = [
                cid for cid, info in characters.items()
                if any(is_same(candidate, wiki_name) for candidate in candidate_names(info))
            ]
            if matched:
                for cid in matched:
                    assigned.setdefault(cid, []).append(form)
                break
    return assigned


def collect(forms: Iterable[dict], field: str) -> list[str]:
    """合并多个形态的同一字段，去掉空值并排序。字段可以是单值或列表。"""
    values = set()
    for form in forms:
        value = form[field]
        values.update([value] if isinstance(value, str) else value)
    return sorted(value for value in values if value)


# ---- 图标与展示 ----

class IconSet:
    """某个作品的本地图标，负责下载缺失图标并生成标签的展示 HTML。"""

    def __init__(self, subject_id: str):
        self.subject_id = subject_id
        self.directory = OUTPUT_ASSETS_DIR / subject_id

    def download(
        self, api_url: str, referer: str, names: Iterable[str], title_patterns: Iterable[str]
    ) -> None:
        """title_patterns 是 Wiki 文件名的可能写法，用 {} 代表图标名。"""
        patterns = list(title_patterns)
        icons = {
            f"{name}.png": [f"File:{pattern.format(name)}" for pattern in patterns]
            for name in names
            if name and not self.find(name)
        }
        download_wiki_icons(api_url, icons, self.directory, wiki_headers(referer))

    def find(self, name: str) -> str | None:
        for suffix in (".png", ".svg"):
            if (self.directory / f"{name}{suffix}").exists():
                return f"{name}{suffix}"
        return None

    def render(self, name: str, text: str = "", alt: str = "") -> str:
        """有图标时返回「图标 + text」，没有时退回纯文字。

        前端用 innerHTML 渲染，而文字来自任何人都能编辑的 Wiki，必须转义。
        """
        filename = self.find(name)
        if not filename:
            return html.escape((text or alt).strip())
        alt_attr = f" alt='{html.escape(alt)}' " if alt else ""
        src = html.escape(f"/assets/extra_tags/{self.subject_id}/{filename}")
        return f"<img src='{src}'{alt_attr}/>{html.escape(text)}"

    def tags(self, values: Iterable[str]) -> dict[str, str]:
        return {value: self.render(value, value) for value in values}

    def image_only(self, values: Iterable[str]) -> dict[str, str]:
        return {value: self.render(value, alt=value) for value in values}


def plain_tags(values: Iterable[str]) -> dict[str, str]:
    return {value: html.escape(value) for value in values}


# ---- 保存 ----

def _tag_sort_key(tag: str):
    return (0, int(tag), tag) if tag.isdecimal() else (1, 0, tag)


def _clean_character(sections: dict) -> dict:
    cleaned = {}
    for section, tags in sections.items():
        if not isinstance(tags, dict):
            cleaned[section] = tags
            continue
        named = {tag: tags[tag] for tag in sorted(tags, key=_tag_sort_key) if tag}
        if named:
            cleaned[section] = named
    return cleaned


def _check_sections(subject_id: str, existing: dict[str, dict], crawled: dict[str, dict]) -> None:
    """来源少了一列或改了列名时，角色数量不变而整类标签变空，要按分类单独检查。"""
    before = Counter(section for cid in crawled for section in existing.get(cid, {}))
    after = Counter(
        section for sections in crawled.values() for section in _clean_character(sections)
    )
    for section in {section for sections in crawled.values() for section in sections}:
        if after[section] < before[section] * MIN_MATCH_RATIO:
            raise CrawlError(
                f"[{subject_id}] 只有 {after[section]} 个角色抓到「{section}」，现有产物有 "
                f"{before[section]} 个，来源可能异常，保留现有产物"
            )


def save_extra_tags(subject_id: str, new_tags: dict[str, dict]) -> None:
    """把本次抓取结果写入产物。

    本次匹配到的角色，爬虫给出的分类整类替换旧值，否则升星、改属性后新旧标签会并存；
    爬虫不给出的键以及没匹配到的旧角色原样保留。
    """
    path = OUTPUT_JSON_DIR / f"{subject_id}.json"
    existing = load_json(str(path)) if path.exists() else {}
    if not new_tags or len(new_tags) < len(existing) * MIN_MATCH_RATIO:
        raise CrawlError(
            f"[{subject_id}] 只匹配到 {len(new_tags)} 个角色，现有产物有 {len(existing)} 个，"
            "来源可能异常，保留现有产物"
        )
    _check_sections(subject_id, existing, new_tags)

    merged = dict(existing)
    for cid, sections in new_tags.items():
        kept = {key: value for key, value in existing.get(cid, {}).items() if key not in sections}
        merged[cid] = _clean_character({**kept, **sections})

    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".json.part")
    save_json_pretty(merged, str(temp_path), verbose=False)
    os.replace(temp_path, path)
    print(f"[{subject_id}] 已写入 {len(new_tags)} 个角色，另保留 {len(merged) - len(new_tags)} 个旧角色。")
