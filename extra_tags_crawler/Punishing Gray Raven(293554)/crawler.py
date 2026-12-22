"""战双帕弥什：来源为 Bwiki 机体图鉴，同一角色的多台机体合并到一个条目。"""
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, assign_forms, collect, crawl_bangumi_characters, normalize_name,
    row_param, save_extra_tags, select_rows, split_values, strip_brackets, wiki_headers,
)

SUBJECT_ID = "293554"
WIKI_ROOT = "https://wiki.biligame.com/zspms/"
WIKI_URL = WIKI_ROOT + "%E6%9C%BA%E4%BD%93%E5%9B%BE%E9%89%B4"

# 联动角色在 Bangumi 上沿用原作条目名
ALIASES = {
    "2B": "寄叶二号B型",
    "9S": "寄叶九号S型",
    "A2": "寄叶A型二号",
    "BRS": "黑岩射手",
}


def parse_forms(soup) -> list[dict]:
    forms = []
    for row in select_rows(soup, "#CardSelectTr tr[data-param1]", "战双帕弥什"):
        anchors = row.find("td").find_all("a")
        # 未实装机体只有占位行，没有名称链接
        if not anchors:
            continue
        name = strip_brackets(anchors[-1].get_text(strip=True))
        character, _, frame = name.partition("·")
        # 尼尔联动的「角色」是作品名，机体名才是角色
        base_name = frame if character == "尼尔" else character
        forms.append({
            "form_name": name,
            "base_name": base_name.strip(),
            "rarity": row_param(row, 2),
            "frame_type": row_param(row, 3).replace("破甲型", "装甲型"),
            "weapon": row_param(row, 4),
            "elements": split_values(row_param(row, 5)),
            "faction": row_param(row, 6),
            "effects": [effect for effect in split_values(row_param(row, 8)) if effect != "无"],
        })
    return forms


def is_same(bangumi_name: str, wiki_name: str) -> bool:
    return normalize_name(bangumi_name) == normalize_name(ALIASES.get(wiki_name, wiki_name))


def build_tags(characters: dict, forms: list[dict], icons: IconSet) -> dict[str, dict]:
    return {
        cid: {
            "稀有度": icons.image_only(collect(own, "rarity")),
            "机体类型": icons.tags(collect(own, "frame_type")),
            "属性": icons.tags(collect(own, "elements")),
            "武器类型": icons.tags(collect(own, "weapon")),
            "效应": icons.tags(collect(own, "effects")),
            "阵营": icons.tags(collect(own, "faction")),
        }
        for cid, own in assign_forms(characters, forms, is_same).items()
    }


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    forms = parse_forms(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    icons = IconSet(SUBJECT_ID)
    fields = ("rarity", "frame_type", "elements", "weapon", "effects", "faction")
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [name for own in assign_forms(characters, forms, is_same).values()
         for field in fields for name in collect(own, field)],
        ["图标-{}.png", "Logo-{}.png", "{}.png", "职业-{}.png", "属性-{}.png",
         "武器-{}.png", "效应-{}.png", "阵营-{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, icons))


if __name__ == "__main__":
    main()
