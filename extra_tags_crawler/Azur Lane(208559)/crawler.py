"""碧蓝航线：来源为 Bwiki 舰船定位筛选表。"""
import html
import re
import sys
from pathlib import Path

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    IconSet, candidate_names, crawl_bangumi_characters, row_param,
    save_extra_tags, select_rows, split_values, wiki_headers,
)

SUBJECT_ID = "208559"
WIKI_ROOT = "https://wiki.biligame.com/blhx/"
WIKI_URL = WIKI_ROOT + "%E8%88%B0%E8%88%B9%E5%AE%9A%E4%BD%8D%E7%AD%9B%E9%80%89"

# 科研舰船的「方案」稀有度与同级普通舰船归为一档
STARS = {
    "普通": 1, "稀有": 2, "精锐": 3,
    "超稀有": 4, "最高方案": 4, "海上传奇": 5, "决战方案": 5,
}


def parse_ships(soup) -> dict[str, dict]:
    """返回 {舰名: 舰船}。同一艘船的改型共用舰名，保留稀有度最高的一行。"""
    ships = {}
    for row in select_rows(soup, "tr.divsort", "碧蓝航线"):
        cells = row.find_all("td")
        name = cells[1].get_text(strip=True) if len(cells) > 1 else ""
        if not name:
            continue
        rarity = row_param(row, 2)
        types = split_values(row_param(row, 1))
        if rarity not in STARS or not types:
            print(f"警告: 碧蓝航线舰船 {name} 的稀有度「{rarity}」或类型 {types} 无法识别，已跳过")
            continue
        ship = {
            "stars": STARS[rarity],
            "rarity": rarity,
            "type": types[0],
            "faction": row_param(row, 3),
        }
        # 括号里是和谐名或皮肤名
        base_name = re.split(r"[(（]", name)[0].strip()
        for key in {name, base_name, re.sub(r"\.?改$", "", base_name)}:
            if key not in ships or ship["stars"] > ships[key]["stars"]:
                ships[key] = ship
    return ships


def match_ship(info: dict[str, str], ships: dict[str, dict]) -> dict | None:
    for candidate in [*candidate_names(info), info["chinese_name"].replace("·", "")]:
        if candidate in ships:
            return ships[candidate]
    return None


def build_tags(characters: dict, ships: dict[str, dict], icons: IconSet) -> dict[str, dict]:
    tags = {}
    for cid, info in characters.items():
        ship = match_ship(info, ships)
        if ship:
            tags[cid] = {
                "稀有度": {f"{ship['stars']}星": html.escape(ship["rarity"])},
                "类型": icons.tags([ship["type"]]),
                "阵营": icons.tags([ship["faction"]]),
            }
    return tags


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    ships = parse_ships(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    icons = IconSet(SUBJECT_ID)
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [ship[field] for ship in ships.values() for field in ("type", "faction")],
        ["图标-{}.png", "Logo-{}.png", "Logo-阵营图标-{}.png", "{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, ships, icons))


if __name__ == "__main__":
    main()
