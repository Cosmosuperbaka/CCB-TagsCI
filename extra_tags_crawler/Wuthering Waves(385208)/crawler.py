"""鸣潮：来源为 Bwiki 共鸣者列表。"""
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, assign_forms, collect, crawl_bangumi_characters, normalize_name, plain_tags,
    row_param, save_extra_tags, select_rows, split_values, star_label, strip_brackets, wiki_headers,
)

SUBJECT_ID = "385208"
WIKI_ROOT = "https://wiki.biligame.com/wutheringwaves/"
WIKI_URL = WIKI_ROOT + "%E5%85%B1%E9%B8%A3%E8%80%85"


def parse_forms(soup) -> list[dict]:
    forms = []
    for row in select_rows(soup, "#CardSelectTr tr[data-param1]", "鸣潮"):
        anchors = row.find("td").find_all("a")
        # 未实装角色只有占位行，没有名称链接
        if not anchors:
            continue
        name = anchors[-1].get_text(strip=True)
        forms.append({
            "form_name": name,
            "base_name": strip_brackets(name).split("·")[0].strip(),
            "element": row_param(row, 1),
            "rarity": star_label(row_param(row, 2)),
            "weapon": row_param(row, 3),
            "styles": split_values(row_param(row, 4)),
        })
    return forms


def is_same(bangumi_name: str, wiki_name: str) -> bool:
    return normalize_name(bangumi_name) == normalize_name(wiki_name)


def build_tags(characters: dict, forms: list[dict], icons: IconSet) -> dict[str, dict]:
    return {
        cid: {
            "稀有度": icons.image_only(collect(own, "rarity")),
            "属性": icons.tags(collect(own, "element")),
            "武器类型": icons.tags(collect(own, "weapon")),
            "战斗风格": plain_tags(collect(own, "styles")),
        }
        for cid, own in assign_forms(characters, forms, is_same).items()
    }


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    forms = parse_forms(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    icons = IconSet(SUBJECT_ID)
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [name for field in ("rarity", "element", "weapon") for name in collect(forms, field)],
        ["图标-{}.png", "Logo-{}.png", "{}.png", "属性-{}.png", "武器-{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, icons))


if __name__ == "__main__":
    main()
