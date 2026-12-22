"""崩坏：星穹铁道：来源为 Bwiki 角色筛选页。"""
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, assign_forms, collect, crawl_bangumi_characters, normalize_name,
    row_param, save_extra_tags, select_rows, strip_brackets, wiki_headers,
)

SUBJECT_ID = "360097"
WIKI_ROOT = "https://wiki.biligame.com/sr/"
WIKI_URL = WIKI_ROOT + "%E8%A7%92%E8%89%B2%E7%AD%9B%E9%80%89"

# Wiki 只有「开拓者」，Bangumi 按男女主角分成两个条目
TRAILBLAZERS = {"星", "穹"}


def parse_forms(soup) -> list[dict]:
    forms = []
    for row in select_rows(soup, "#CardSelectTr tr[data-param1]", "星穹铁道"):
        cells = row.find_all("td")
        # 未实装角色只有占位行，没有名称单元格
        if len(cells) < 2:
            continue
        name = strip_brackets(cells[1].get_text(strip=True)).replace("•", "·")
        forms.append({
            "form_name": name,
            "base_name": name.split("·")[0].strip(),
            "rarity": row_param(row, 1),
            "path": row_param(row, 2),
            "element": row_param(row, 3),
            "faction": row_param(row, 7),
        })
    return forms


def is_same(bangumi_name: str, wiki_name: str) -> bool:
    if wiki_name == "开拓者" and bangumi_name in TRAILBLAZERS:
        return True
    return normalize_name(bangumi_name) == normalize_name(wiki_name)


def build_tags(characters: dict, forms: list[dict], icons: IconSet) -> dict[str, dict]:
    return {
        cid: {
            "稀有度": icons.image_only(collect(own, "rarity")),
            "命途": icons.tags(collect(own, "path")),
            "属性": icons.tags(collect(own, "element")),
            "阵营": icons.tags(collect(own, "faction")),
        }
        for cid, own in assign_forms(characters, forms, is_same).items()
    }


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    forms = parse_forms(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    icons = IconSet(SUBJECT_ID)
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [name for field in ("rarity", "path", "element", "faction") for name in collect(forms, field)],
        ["命途_{}.png", "命途-{}.png", "属性_{}.png", "属性-{}.png", "图标_{}.png", "Logo_{}.png", "{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, icons))


if __name__ == "__main__":
    main()
