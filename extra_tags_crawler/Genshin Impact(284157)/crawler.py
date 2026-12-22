"""原神：来源为 Bwiki 角色筛选页。"""
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, collect, crawl_bangumi_characters, row_param,
    save_extra_tags, select_rows, star_label, wiki_headers,
)

SUBJECT_ID = "284157"
WIKI_ROOT = "https://wiki.biligame.com/ys/"
WIKI_URL = WIKI_ROOT + "%E8%A7%92%E8%89%B2%E7%AD%9B%E9%80%89"

# Wiki 上每种元素的旅行者各占一行，Bangumi 按男女主角分成两个条目
TRAVELERS = ("空", "荧")
NO_ELEMENT = {"无", "与旅行者相同"}

# Bangumi 条目名与 Wiki 不一致的角色
WIKI_NAMES_BY_ID = {"80855": "埃洛伊"}


def parse_forms(soup) -> dict[str, list[dict]]:
    """返回 {角色名: [各形态]}。"""
    forms = {}
    for row in select_rows(soup, "#CardSelectTr tr[data-param1]", "原神"):
        cells = row.find_all("td")
        anchor = cells[1].find("a") if len(cells) > 1 else None
        rarity = star_label(row_param(row, 1))
        if not anchor or not rarity:
            continue
        name = anchor.get_text(strip=True)
        is_traveler = "旅行者" in name
        element = row_param(row, 3)
        if element in NO_ELEMENT:
            element = ""
        if is_traveler and not element:
            continue
        form = {
            "rarity": rarity,
            "weapon": row_param(row, 2),
            "element": element,
            "nation": "其它" if is_traveler else row_param(row, 5).replace("其他", "其它"),
        }
        for key in TRAVELERS if is_traveler else (name,):
            forms.setdefault(key, []).append(form)
    return forms


def build_tags(characters: dict, forms: dict[str, list[dict]], icons: IconSet) -> dict[str, dict]:
    def labeled(values: list[str]) -> dict[str, str]:
        return {value: icons.render(value, value, value) for value in values}

    tags = {}
    for cid, info in characters.items():
        own = forms.get(WIKI_NAMES_BY_ID.get(cid, info["name"]))
        if own:
            tags[cid] = {
                "稀有度": icons.image_only(collect(own, "rarity")),
                "属性": labeled(collect(own, "element")),
                "武器类型": labeled(collect(own, "weapon")),
                "所属": labeled(collect(own, "nation")),
            }
    return tags


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    forms = parse_forms(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    icons = IconSet(SUBJECT_ID)
    all_forms = [form for own in forms.values() for form in own]
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [name for field in ("rarity", "element", "weapon", "nation") for name in collect(all_forms, field)],
        ["{}.png", "图标-{}.png", "Logo-{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, icons))


if __name__ == "__main__":
    main()
