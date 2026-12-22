"""Fate/Grand Order：来源为 Mooncell 英灵图鉴页内嵌的脚本数据。"""
import csv
import re
import sys
from pathlib import Path
from urllib.parse import unquote

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_soup
from extra_tags_crawler.common import (
    CrawlError, IconSet, candidate_names, collect, crawl_bangumi_characters, plain_tags,
    save_extra_tags, star_label, wiki_headers,
)

SUBJECT_ID = "109378"
WIKI_ROOT = "https://fgo.wiki/"
WIKI_URL = WIKI_ROOT + "w/%E8%8B%B1%E7%81%B5%E5%9B%BE%E9%89%B4"

# 来源用位标记存属性，一个从者可以同时有多个；未列出的高位是「其他」，不作为标签
ORDER_BITS = {1: "秩序", 2: "中立", 4: "混沌"}
MORAL_BITS = {1: "善", 2: "中庸", 4: "恶"}


def decode_bits(marker: str, names: dict[int, str]) -> list[str]:
    return [name for bit, name in names.items() if int(marker or 0) & bit]


def extract_script(soup) -> str:
    for script in soup.find_all("script"):
        if script.string and "raw_str" in script.string and "override_data" in script.string:
            return script.string
    raise CrawlError("[FGO] 英灵图鉴页面里没有找到从者数据脚本")


def parse_names(script: str) -> dict[str, dict[str, str]]:
    match = re.search(r'override_data\s*=\s*"(.*?)"\s*;?\s*function get_csv\(\)', script, re.DOTALL)
    if not match:
        raise CrawlError("[FGO] 没有找到从者名称数据 override_data")
    names = {}
    for block in match.group(1).replace("\\n", "\n").strip().split("\n\n"):
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        fields = {key.strip(): value.strip() for key, value in fields.items()}
        if fields.get("id"):
            names[fields["id"]] = fields
    return names


def parse_servants(soup) -> list[dict]:
    script = extract_script(soup)
    names = parse_names(script)
    match = re.search(r"raw_str\s*=\s*(['\"`])(.*?)\1", script, re.DOTALL)
    if not match:
        raise CrawlError("[FGO] 没有找到从者属性数据 raw_str")

    servants = []
    for row in csv.DictReader(match.group(2).replace("\\n", "\n").strip().splitlines()):
        if row["id"] not in names:
            continue
        name = names[row["id"]]
        servants.append({
            "names": {name.get("name_cn", ""), name.get("name_link", "")} - {""},
            "rarity": star_label(row["star"]),
            "class_name": row["class_link"].strip(),
            "class_icon": Path(unquote(row["class_icon"])).stem,
            "alignment": decode_bits(row["prop1_marker"], ORDER_BITS)
            + decode_bits(row["prop2_marker"], MORAL_BITS),
            "attribute": [value.strip() for value in row["faction"].split("&")],
            # 敌方 Beast 等没有宝具卡的从者，这两列都是空的
            "np_card": Path(row["np_card"]).stem,
            "np_type": row["np_type"].strip(),
        })
    if not servants:
        raise CrawlError("[FGO] 从者数据为空")
    return servants


def normalize_brackets(name: str) -> str:
    return name.translate(str.maketrans("〔〕[]（）・", "()()()·")).strip()


def match_servants(characters: dict, servants: list[dict]) -> dict[str, list[dict]]:
    by_name = {}
    for servant in servants:
        for name in {normalize_brackets(name) for name in servant["names"]}:
            by_name.setdefault(name, []).append(servant)

    matched = {}
    for cid, info in characters.items():
        for candidate in candidate_names(info):
            if own := by_name.get(normalize_brackets(candidate)):
                matched[cid] = own
                break
    return matched


def build_tags(characters: dict, servants: list[dict], icons: IconSet) -> dict[str, dict]:
    tags = {}
    for cid, own in match_servants(characters, servants).items():
        tags[cid] = {
            "_name": candidate_names(characters[cid])[0],
            "稀有度": icons.image_only(collect(own, "rarity")),
            "职阶": {s["class_name"]: icons.render(s["class_icon"], s["class_name"]) for s in own},
            "属性": plain_tags(collect(own, "alignment")),
            "阵营": plain_tags(collect(own, "attribute")),
            "宝具": {
                s["np_card"] + s["np_type"]: icons.render(s["np_card"], s["np_type"], s["np_card"])
                for s in own if s["np_card"] and s["np_type"]
            },
        }
    return tags


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    servants = parse_servants(safe_soup(WIKI_URL, headers=wiki_headers(WIKI_ROOT), cooldown=2))
    icons = IconSet(SUBJECT_ID)
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [name for own in match_servants(characters, servants).values()
         for field in ("rarity", "class_icon", "np_card") for name in collect(own, field)],
        ["{}.png", "图标-{}.png", "Logo-{}.png", "职阶-{}.png", "配卡-{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, servants, icons))


if __name__ == "__main__":
    main()
