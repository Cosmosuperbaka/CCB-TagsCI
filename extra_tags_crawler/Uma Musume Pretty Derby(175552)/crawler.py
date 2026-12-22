"""赛马娘：来源为 Bwiki 赛马娘图鉴，同一角色的多个衣装合并到一个条目。"""
import re
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, candidate_names, collect, crawl_bangumi_characters, plain_tags,
    save_extra_tags, select_rows, wiki_headers,
)

SUBJECT_ID = "175552"
WIKI_ROOT = "https://wiki.biligame.com/umamusume/"
WIKI_URL = WIKI_ROOT + "%E8%B5%9B%E9%A9%AC%E5%A8%98%E5%9B%BE%E9%89%B4"

# 图鉴表格没有列标识，只能按列序号取值
NAME_COLUMN = 1
STAR_COLUMN = 2
APTITUDE_COLUMNS = {
    "场地": {"草地": 8, "泥地": 9},
    "距离": {"短距离": 10, "英里": 11, "中距离": 12, "长距离": 13},
    "跑法": {"领跑": 14, "跟前": 15, "居中": 16, "后追": 17},
}
COLUMN_COUNT = 18

# 初始或觉醒后达到这些评级才算擅长
GOOD_GRADES = {"A", "B"}
GRADE_PATTERN = re.compile(r"[SABCDEFUG]")


def parse_name(cell) -> str:
    """日文名；【】里的是衣装称号。"""
    for span in cell.find_all("span", attrs={"lang": "ja"}):
        text = span.get_text(strip=True)
        if text and not (text.startswith("【") and text.endswith("】")):
            return text
    return next((text for a in cell.find_all("a") if (text := a.get_text(strip=True))), "")


def parse_grade(cell) -> str:
    hidden = cell.find("div")
    if hidden and (text := hidden.get_text(strip=True)):
        return text
    for text in [*(img["alt"] for img in cell.find_all("img", alt=True)), cell.get_text(" ", strip=True)]:
        if match := GRADE_PATTERN.search(text):
            return match.group()
    return ""


def parse_stars(cell) -> str:
    if images := cell.find_all("img"):
        return str(len(images))
    digits = re.search(r"\d+", cell.get_text())
    return digits.group() if digits else ""


def parse_forms(soup) -> dict[str, list[dict]]:
    """返回 {日文名: [各衣装]}。"""
    forms = {}
    for row in select_rows(soup, "#CardSelectTr tr[data-param1]", "赛马娘"):
        cells = row.find_all("td")
        if len(cells) < COLUMN_COUNT:
            continue
        form = {"star": parse_stars(cells[STAR_COLUMN])}
        for section, columns in APTITUDE_COLUMNS.items():
            form[section] = [
                name for name, index in columns.items() if parse_grade(cells[index]) in GOOD_GRADES
            ]
        forms.setdefault(parse_name(cells[NAME_COLUMN]), []).append(form)
    return forms


def build_tags(characters: dict, forms: dict[str, list[dict]], icons: IconSet) -> dict[str, dict]:
    tags = {}
    for cid, info in characters.items():
        own = forms.get(info["name"])
        if own:
            tags[cid] = {
                "_name": candidate_names(info)[0],
                "稀有度": {
                    f"{star}星": icons.render(f"{star}star", alt=f"{star}星") for star in collect(own, "star")
                },
                **{section: plain_tags(collect(own, section)) for section in APTITUDE_COLUMNS},
            }
    return tags


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    forms = parse_forms(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, IconSet(SUBJECT_ID)))


if __name__ == "__main__":
    main()
