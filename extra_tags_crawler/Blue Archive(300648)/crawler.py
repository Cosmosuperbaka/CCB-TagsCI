"""碧蓝档案：来源为 Bwiki 学生列表，星级、武器与站位在各学生的详情页。"""
import json
import sys
from pathlib import Path
from urllib.parse import quote

import requests

# 允许直接运行本文件，不依赖外部设置 PYTHONPATH
sys.path.append(str(Path(__file__).resolve().parents[2]))

from character_tags_crawler.utils.network import safe_get, safe_soup
from extra_tags_crawler.common import (
    CrawlError, IconSet, candidate_names, collect, crawl_bangumi_characters,
    save_extra_tags, strip_brackets, wiki_headers,
)

SUBJECT_ID = "300648"
WIKI_ROOT = "https://wiki.biligame.com/ba/"
LIST_URL = WIKI_ROOT + "index.php?title=MediaWiki:StudentList.jp.json&action=raw"

# 详情页每个学生一次请求且内容基本不变，缓存随仓库提交
CACHE_FILE = Path(__file__).resolve().parent / "crawler_cache.json"

SCHOOLS = {
    "SRT": "SRT特殊学院", "千年": "千年科学学园", "圣三一": "三一综合学园",
    "山海经": "山海经高级中学", "格黑娜": "格黑娜学园", "瓦尔基里": "瓦尔基里警察学校",
    "百鬼夜行": "百鬼夜行联合学院", "红冬": "赤冬联邦学园", "阿拜多斯": "阿拜多斯高中",
    "阿里乌斯": "阿里乌斯分校", "海兰德": "海兰德铁道学园", "联动": "其它",
}
ROLES = {
    "支援手": "辅助", "攻击手": "输出", "坦克": "坦克", "治疗手": "治疗", "战术支援": "载具支援",
}
ATTACK_TYPES = {"爆炸": "爆发", "爆发": "爆发", "贯通": "贯通", "神秘": "神秘", "振动": "振动"}
DEFENSE_TYPES = {
    "轻装": "轻装甲", "重装": "重装甲", "特殊": "特殊装甲", "弹力": "弹力装甲",
    "轻装甲": "轻装甲", "重装甲": "重装甲", "特殊装甲": "特殊装甲", "弹力装甲": "弹力装甲",
}
POSITIONS = {"FRONT": "前排", "MIDDLE": "中排", "BACK": "后排"}

# 与游戏内一致：攻击类型和克制的防御类型同色
COLORS = {
    "爆发": "#920008", "贯通": "#BD8901", "神秘": "#226F9B", "振动": "#794394",
    "轻装甲": "#920008", "重装甲": "#BD8901", "特殊装甲": "#226F9B", "弹力装甲": "#794394",
}

# Bwiki 与 Bangumi 译名不同的角色
ALIASES = {
    "阿露": "爱露", "尼禄": "妮露", "切里诺": "洁莉诺", "淳子": "纯子",
    "花绘": "花江", "爱莉": "爱理", "遥香": "春香", "枫香": "风香",
    "小鸟": "亚都梨", "朱音": "茜", "叶渚": "康娜", "佳代": "卡娅",
    "明里": "明莉", "阳奈": "希奈", "真纪": "真姬",
}


def translate(mapping: dict[str, str], value: str, field: str) -> str:
    if value not in mapping:
        print(f"警告: 碧蓝档案出现未登记的{field}「{value}」，直接使用原文")
    return mapping.get(value, value)


def parse_detail(soup, romaji: str) -> dict:
    stars = soup.find(class_="romajiStar")
    weapon = soup.find(class_="weaponType")
    position = next(
        (POSITIONS[text] for row in soup.find_all(class_="propertyRow")
         if (text := row.get_text(strip=True).upper()) in POSITIONS),
        None,
    )
    detail = {
        "stars": len(stars.get_text(strip=True)) if stars else 0,
        "weapon": weapon.get_text(strip=True).upper() if weapon else "",
        "position": position,
    }
    if not all(detail.values()):
        raise CrawlError(f"[碧蓝档案] {romaji} 的详情页缺少星级、武器或站位: {detail}")
    return detail


def fetch_details(names: list[str]) -> dict[str, dict]:
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    cached = len(cache)
    for name in names:
        if name in cache:
            continue
        try:
            page = safe_soup(
                WIKI_ROOT + quote(name), headers=wiki_headers(WIKI_ROOT + "Students"), cooldown=0.5
            )
            cache[name] = parse_detail(page, name)
        except (CrawlError, requests.RequestException) as e:
            # 新学生常常先进列表、后补详情页，留到下次再抓，不影响其他学生
            print(f"警告: 碧蓝档案学生 {name} 暂时跳过: {e}")
    if len(cache) > cached:
        CACHE_FILE.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
        )
        print(f"[碧蓝档案] 新增 {len(cache) - cached} 个学生的详情缓存。")
    return cache


def parse_forms(students: dict[str, dict], details: dict[str, dict]) -> list[dict]:
    forms = []
    for romaji, student in students.items():
        detail = details.get(romaji)
        if not detail:
            continue
        forms.append({
            "base_name": strip_brackets(student["name"]),
            "rarity": f"{detail['stars']}星",
            "squad": student["squad"],
            "role": translate(ROLES, student["role"], "职能"),
            "position": detail["position"],
            "attack_type": translate(ATTACK_TYPES, student["attackType"], "攻击类型"),
            "defense_type": translate(DEFENSE_TYPES, student["defenseType"], "防御类型"),
            "weapon": detail["weapon"].upper(),
            "school": translate(SCHOOLS, student["school"], "学校"),
        })
    return forms


def assign_students(characters: dict, forms: list[dict]) -> dict[str, list[dict]]:
    """把各形态归到 Bangumi 角色，返回 {角色 ID: [形态]}。

    Bangumi 用全名、Bwiki 只有名，只能按后缀匹配。取最长的后缀，
    「一之濑明日奈」才会归「明日奈」而不是「日奈」；仍有多人时取列表里靠前的，
    后面的是名字相同而 Bwiki 尚未收录的角色。
    """
    wiki_names = {}
    for form in forms:
        base_name = form["base_name"]
        wiki_names[base_name] = wiki_names[ALIASES.get(base_name, base_name)] = base_name

    owners = {}
    for cid, info in characters.items():
        for candidate in candidate_names(info):
            suffixes = [name for name in wiki_names if candidate.endswith(name)]
            if suffixes:
                owners.setdefault(wiki_names[max(suffixes, key=len)], cid)
                break

    assigned = {}
    for form in forms:
        if cid := owners.get(form["base_name"]):
            assigned.setdefault(cid, []).append(form)
    return assigned


def colored(values: list[str], icons: IconSet) -> dict[str, str]:
    return {
        value: f"<span style='color: {COLORS[value]};'>{value}</span>"
        if value in COLORS else icons.render(value, value)
        for value in values
    }


def build_tags(characters: dict, forms: list[dict], icons: IconSet) -> dict[str, dict]:
    return {
        cid: {
            "稀有度": icons.image_only(collect(own, "rarity")),
            "所属": icons.tags(collect(own, "school")),
            "定位": icons.tags(collect(own, "role")),
            "站位": icons.tags(collect(own, "position")),
            "部队": icons.tags(collect(own, "squad")),
            "攻击类型": colored(collect(own, "attack_type"), icons),
            "防御类型": colored(collect(own, "defense_type"), icons),
            "武器类型": icons.tags(collect(own, "weapon")),
        }
        for cid, own in assign_students(characters, forms).items()
    }


def main():
    characters = crawl_bangumi_characters(SUBJECT_ID)
    students = safe_get(LIST_URL, headers=wiki_headers(WIKI_ROOT), cooldown=1).json()
    forms = parse_forms(students, fetch_details(list(students)))
    icons = IconSet(SUBJECT_ID)
    icons.download(
        WIKI_ROOT + "api.php", WIKI_ROOT,
        [name for field in ("rarity", "role", "weapon", "school") for name in collect(forms, field)],
        ["图标-{}.png", "Logo-{}.png", "Logo-阵营图标-{}.png", "{}.png", "角色稀有度{}.png",
         "学校-{}.png", "武器-{}.png"],
    )
    save_extra_tags(SUBJECT_ID, build_tags(characters, forms, icons))


if __name__ == "__main__":
    main()
