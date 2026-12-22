"""绝区零：来源为 Bwiki 的语义查询接口。"""
import sys
from pathlib import Path
from urllib.parse import urlencode

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_get
from extra_tags_crawler.common import (
    CrawlError, IconSet, assign_forms, collect, crawl_bangumi_characters, normalize_name,
    plain_tags, save_extra_tags, strip_brackets, wiki_headers,
)

SUBJECT_ID = "380974"
WIKI_ROOT = "https://wiki.biligame.com/zzz/"
API_URL = WIKI_ROOT + "api.php"
PAGE_SIZE = 100

# Wiki 用简称、Bangumi 用全名的角色
FULL_NAMES = {
    "猫又": "猫宫又奈", "比利": "比利·奇德", "安比": "安比·德玛拉",
    "妮可": "妮可·德玛拉", "露西": "露西雅娜·德·蒙特夫",
    "派派": "派派·温贝鲁", "简": "简·杜",
    "凯撒": "凯撒·金", "可琳": "可琳·威克斯", "本": "本·比格",
    "珂蕾妲": "珂蕾妲·贝洛伯格", "安东": "安东·伊万诺夫", "格莉丝": "格莉丝·巴雷特",
    "艾莲": "艾莲·乔", "莱卡恩": "冯·莱卡恩",
    "奥菲丝&「鬼火」": "奥菲丝·马格努森",
}


def fetch_results() -> dict[str, dict]:
    results = {}
    offset = 0
    while True:
        query = f"[[Category:角色]]|?稀有度|?属性|?特性|?阵营|?伤害类型|limit={PAGE_SIZE}|offset={offset}"
        url = f"{API_URL}?{urlencode({'action': 'ask', 'format': 'json', 'query': query})}"
        data = safe_get(url, headers=wiki_headers(WIKI_ROOT), cooldown=1).json()
        if "query" not in data:
            raise CrawlError(f"[绝区零] 接口没有返回查询结果: {data}")
        page = data["query"]["results"]
        # 没有结果时接口返回空列表而不是空字典
        results.update(page or {})
        next_offset = data.get("query-continue-offset")
        if next_offset is None:
            break
        offset = next_offset
    if not results:
        raise CrawlError("[绝区零] 接口没有返回任何角色")
    return results


def parse_forms(results: dict[str, dict]) -> list[dict]:
    forms = []
    for name, page in results.items():
        fields = page["printouts"]
        forms.append({
            "form_name": name,
            "base_name": strip_brackets(name),
            "rarity": fields["稀有度"],
            "element": fields["属性"],
            "specialty": fields["特性"],
            "damage_type": fields["伤害类型"],
            "faction": fields["阵营"],
        })
    return forms


def is_same(bangumi_name: str, wiki_name: str) -> bool:
    return normalize_name(bangumi_name) in {
        normalize_name(wiki_name), normalize_name(FULL_NAMES.get(wiki_name, wiki_name)),
    }


def build_tags(characters: dict, forms: list[dict], icons: IconSet) -> dict[str, dict]:
    return {
        cid: {
            "稀有度": icons.image_only(collect(own, "rarity")),
            "属性": icons.tags(collect(own, "element")),
            "特性": icons.tags(collect(own, "specialty")),
            "伤害类型": plain_tags(collect(own, "damage_type")),
            "阵营": icons.tags(collect(own, "faction")),
        }
        for cid, own in assign_forms(characters, forms, is_same).items()
    }


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    forms = parse_forms(fetch_results())
    icons = IconSet(SUBJECT_ID)
    icons.download(
        API_URL, WIKI_ROOT,
        [name for field in ("rarity", "element", "specialty", "faction") for name in collect(forms, field)],
        ["角色稀有度{}.png", "图标-{}.png", "Logo-阵营图标-{}.png", "{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, icons))


if __name__ == "__main__":
    main()
