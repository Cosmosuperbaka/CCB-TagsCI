"""明日方舟：来源为 Bwiki 干员数据表，阵营图标来自 PRTS。"""
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, candidate_names, collect, crawl_bangumi_characters, plain_tags,
    row_param, save_extra_tags, select_rows, split_values, wiki_headers,
)

SUBJECT_ID = "225878"
WIKI_ROOT = "https://wiki.biligame.com/arknights/"
WIKI_URL = WIKI_ROOT + "%E5%B9%B2%E5%91%98%E6%95%B0%E6%8D%AE%E8%A1%A8"
PRTS_ROOT = "https://prts.wiki/"

# 站位和其余招募标签在来源里是同一列
POSITIONS = {"近战位", "远程位"}

# 来源里个别干员没有按「是 / 否」填写
INFECTED_VALUES = {"是": "是", "感染": "是", "否": "否", "非": "否"}

# 彩虹六号联动干员，Bangumi 用英文代号
ALIASES = {"Frost": "霜华", "Tachanka": "战车", "Blitz": "闪击", "Ash": "灰烬"}


def parse_infected(value: str, name: str) -> str:
    if value and value not in INFECTED_VALUES:
        print(f"警告: 明日方舟干员 {name} 的感染状态「{value}」无法识别，已跳过")
    return INFECTED_VALUES.get(value, "")


def parse_operators(soup) -> dict[str, list[dict]]:
    """返回 {干员名: [各形态]}，阿米娅等干员每个职业各占一行。"""
    operators = {}
    for row in select_rows(soup, "tr.divsort", "明日方舟"):
        name = row.find("td").get_text(strip=True)
        stars = split_values(row_param(row, 2))
        if not name or not stars or not stars[0].isdigit():
            continue
        tags = split_values(row_param(row, 5))
        operators.setdefault(name, []).append({
            "star": stars[0],
            "profession": row_param(row, 1),
            "position": [tag for tag in tags if tag in POSITIONS],
            "tags": [tag for tag in tags if tag not in POSITIONS],
            "faction": split_values(row_param(row, 4)),
            "infected": parse_infected(row_param(row, 7), name),
        })
    return operators


def match_operator(info: dict[str, str], operators: dict[str, list[dict]]) -> list[dict] | None:
    for candidate in [info["name"], *candidate_names(info), ALIASES.get(info["name"])]:
        if candidate in operators:
            return operators[candidate]
    return None


def build_tags(characters: dict, operators: dict[str, list[dict]], icons: IconSet) -> dict[str, dict]:
    tags = {}
    for cid, info in characters.items():
        own = match_operator(info, operators)
        if not own:
            continue
        infected = collect(own, "infected")
        tags[cid] = {
            "_name": info["name"],
            "稀有度": {f"{star}星": icons.render(f"{star}star", alt=f"{star}星") for star in collect(own, "star")},
            "职业": {name: icons.render(name, f" {name}", name) for name in collect(own, "profession")},
            "站位": plain_tags(collect(own, "position")),
            "标签": plain_tags(collect(own, "tags")),
            "阵营": {name: icons.render(name, f" {name}", name) for name in collect(own, "faction")},
            "是否感染": plain_tags(["是"] if "是" in infected else infected),
        }
    return tags


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    operators = parse_operators(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    forms = [form for own in operators.values() for form in own]
    icons = IconSet(SUBJECT_ID)
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [f"{star}star" for star in collect(forms, "star")] + collect(forms, "profession"),
        ["{}.png", "图标-{}.png", "Logo-{}.png", "职业-{}.png"],
    )
    icons.download(
        PRTS_ROOT + "api.php", PRTS_ROOT, collect(forms, "faction"),
        ["Logo_{}.png", "Logo_{}.PNG", "{}.png", "{}.PNG"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, operators, icons))


if __name__ == "__main__":
    main()
