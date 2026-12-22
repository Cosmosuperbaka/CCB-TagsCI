import json
import unittest
from unittest import mock

import requests

from extra_tags_crawler.common import CrawlError, IconSet
from tests.support import OutputTestCase, character, load_crawler, soup


def card_table(rows: str) -> object:
    return soup(f'<table class="CardSelect" id="CardSelectTr"><tbody>{rows}</tbody></table>')


def tag_names(sections: dict) -> dict:
    return {
        section: sorted(tags) if isinstance(tags, dict) else tags
        for section, tags in sections.items()
    }


class StarRailTest(OutputTestCase):
    def test_path_and_element_are_separate_sections(self):
        crawler = load_crawler("360097")
        row = (
            '<tr data-param1="5星" data-param2="{}" data-param3="{}" data-param7="{}">'
            "<td></td><td>{}</td></tr>"
        )
        forms = crawler.parse_forms(card_table(
            row.format("智识", "雷", "星穹列车", "丹恒") + row.format("毁灭", "虚数", "仙舟「罗浮」", "丹恒•饮月")
            + row.format("存护", "火", "星穹列车", "开拓者•存护") + row.format("毁灭", "物理", "星穹列车", "开拓者•毁灭")
            + '<tr data-param1=""><td>未实装</td></tr>'
        ))
        characters = {
            "1": character("丹恒"), "2": character("丹恒·饮月"), "3": character("星"), "4": character("穹"),
        }
        tags = {cid: tag_names(v) for cid, v in crawler.build_tags(characters, forms, IconSet("360097")).items()}
        self.assertEqual(
            tags["1"], {"稀有度": ["5星"], "命途": ["智识"], "属性": ["雷"], "阵营": ["星穹列车"]}
        )
        self.assertEqual(tags["2"]["命途"], ["毁灭"])
        self.assertEqual(tags["3"], tags["4"])
        self.assertEqual(tags["3"]["命途"], ["存护", "毁灭"])


class ZenlessTest(OutputTestCase):
    def setUp(self):
        super().setUp()
        self.crawler = load_crawler("380974")

    @staticmethod
    def page(name: str, **printouts) -> dict:
        fields = {"稀有度": ["S"], "属性": [], "特性": [], "阵营": [], "伤害类型": []}
        return {name: {"printouts": fields | printouts}}

    def test_sections_follow_source_fields(self):
        forms = self.crawler.parse_forms(
            self.page("雅", 属性=["烈霜"], 特性=["异常"], 伤害类型=["斩击"], 阵营=["对空六课"])
        )
        tags = self.crawler.build_tags({"1": character("雅")}, forms, IconSet("380974"))
        self.assertEqual(tag_names(tags["1"]), {
            "稀有度": ["S"], "属性": ["烈霜"], "特性": ["异常"], "伤害类型": ["斩击"], "阵营": ["对空六课"],
        })

    def test_fetches_every_page(self):
        pages = [
            {"query": {"results": self.page("甲")}, "query-continue-offset": 100},
            {"query": {"results": self.page("乙")}},
        ]
        responses = [mock.Mock(**{"json.return_value": page}) for page in pages]
        with mock.patch.object(self.crawler, "safe_get", side_effect=responses) as get:
            self.assertEqual(list(self.crawler.fetch_results()), ["甲", "乙"])
        self.assertIn("offset%3D100", get.call_args.args[0])

    def test_api_error_is_raised(self):
        for payload in ({"error": {"code": "x"}}, {"query": {"results": []}}):
            response = mock.Mock(**{"json.return_value": payload})
            with self.subTest(payload=payload), mock.patch.object(self.crawler, "safe_get", return_value=response):
                with self.assertRaises(CrawlError):
                    self.crawler.fetch_results()


class WutheringWavesTest(OutputTestCase):
    def test_sections(self):
        crawler = load_crawler("385208")
        forms = crawler.parse_forms(card_table(
            '<tr data-param1="衍射" data-param2="5" data-param3="佩枪" data-param4="生存治疗,牵引">'
            "<td><a>图</a><a>莉莉</a></td></tr>"
            '<tr data-param1="" data-param2=""><td>未实装</td></tr>'
        ))
        tags = crawler.build_tags({"1": character("莉莉")}, forms, IconSet("385208"))
        self.assertEqual(tag_names(tags["1"]), {
            "稀有度": ["5星"], "属性": ["衍射"], "武器类型": ["佩枪"], "战斗风格": ["牵引", "生存治疗"],
        })


class PunishingTest(OutputTestCase):
    def setUp(self):
        super().setUp()
        self.crawler = load_crawler("293554")
        row = (
            '<tr data-param1="x" data-param2="S" data-param3="{}" data-param4="双枪" '
            'data-param5="{}" data-param6="灰鸦小队" data-param8="{}"><td><a>{}</a></td></tr>'
        )
        self.forms = self.crawler.parse_forms(card_table(
            row.format("破甲型", "雷, 主物理", "无", "里·异火") + row.format("进攻型", "火", "焚烧", "里·超刻")
            + row.format("进攻型", "物理", "无", "尼尔·2B") + '<tr data-param1=""><td>未实装</td></tr>'
        ))

    def build(self, characters):
        tags = self.crawler.build_tags(characters, self.forms, IconSet("293554"))
        return {cid: tag_names(value) for cid, value in tags.items()}

    def test_frames_merge_into_character(self):
        self.assertEqual(self.build({"1": character("里")})["1"], {
            "稀有度": ["S"], "机体类型": ["装甲型", "进攻型"], "属性": ["主物理", "火", "雷"],
            "武器类型": ["双枪"], "效应": ["焚烧"], "阵营": ["灰鸦小队"],
        })

    def test_name_containing_another_name_is_not_matched(self):
        self.assertEqual(self.build({"1": character("维萨里"), "2": character("哈里乔")}), {})

    def test_crossover_alias(self):
        self.assertIn("1", self.build({"1": character("ヨルハ二号B型", "寄叶二号B型")}))


class BlueArchiveTest(OutputTestCase):
    DETAIL = {"stars": 3, "weapon": "mg", "position": "后排"}

    def setUp(self):
        super().setUp()
        self.crawler = load_crawler("300648")

    def forms(self, *names):
        students = {
            name: {
                "name": name, "school": "格黑娜", "squad": "STRIKER", "role": "攻击手",
                "attackType": "爆炸", "defenseType": "重装甲",
            }
            for name in names
        }
        return self.crawler.parse_forms(students, {name: self.DETAIL for name in names})

    def test_sections(self):
        tags = self.crawler.build_tags(
            {"1": character("空崎ヒナ", "空崎日奈")}, self.forms("日奈"), IconSet("300648")
        )
        self.assertEqual(tag_names(tags["1"]), {
            "稀有度": ["3星"], "所属": ["格黑娜学园"], "定位": ["输出"], "站位": ["后排"], "部队": ["STRIKER"],
            "攻击类型": ["爆发"], "防御类型": ["重装甲"], "武器类型": ["MG"],
        })

    def test_longest_given_name_wins(self):
        characters = {
            "1": character("一之瀬アスナ", "一之濑明日奈"),
            "2": character("空崎ヒナ", "空崎日奈"),
            "3": character("別人", "路人日奈"),
        }
        assigned = self.crawler.assign_students(characters, self.forms("日奈", "日奈（泳装）", "明日奈"))
        self.assertEqual(
            {cid: [form["base_name"] for form in own] for cid, own in assigned.items()},
            {"1": ["明日奈"], "2": ["日奈", "日奈"]},
        )

    def test_detail_page(self):
        page = '<i class="romajiStar">★★</i><i class="weaponType">sr</i><i class="propertyRow">Back</i>'
        self.assertEqual(
            self.crawler.parse_detail(soup(page), "x"), {"stars": 2, "weapon": "SR", "position": "后排"}
        )

    def test_incomplete_detail_page_is_not_guessed(self):
        with self.assertRaises(CrawlError):
            self.crawler.parse_detail(soup('<i class="romajiStar">★★</i>'), "x")

    def test_unfinished_detail_pages_only_skip_that_student(self):
        complete = '<i class="romajiStar">★★</i><i class="weaponType">sr</i><i class="propertyRow">Back</i>'
        cache_file = self.json_dir / "cache.json"
        cache_file.write_text(json.dumps({"旧": self.DETAIL}), encoding="utf-8")
        pages = [soup('<i class="romajiStar">★★</i>'), requests.HTTPError("404"), soup(complete)]
        with mock.patch.object(self.crawler, "CACHE_FILE", cache_file), \
                mock.patch.object(self.crawler, "safe_soup", side_effect=pages):
            details = self.crawler.fetch_details(["旧", "缺字段", "没有页面", "新"])
        self.assertEqual(list(details), ["旧", "新"])
        self.assertEqual(json.loads(cache_file.read_text(encoding="utf-8")), details)

        student = {
            "name": "日奈", "school": "格黑娜", "squad": "STRIKER", "role": "攻击手",
            "attackType": "爆炸", "defenseType": "重装甲",
        }
        self.assertEqual(len(self.crawler.parse_forms({"新": student, "缺字段": student}, details)), 1)


class FateTest(OutputTestCase):
    def test_sections_and_missing_noble_phantasm(self):
        crawler = load_crawler("109378")
        header = "id,star,faction,class_link,class_icon,np_card,np_type,prop1_marker,prop2_marker"
        rows = [
            "1,5,地&人,Saber,/x/%E9%87%91%E5%8D%A1Saber.png,/x/Buster.png,全体,1,1",
            "2,0,兽,BeastⅦ,/x/Beast.png,,,4,36",
        ]
        # 来源把整份 CSV 写在 JS 字符串里，换行是字面的 \n
        names = r"id=1\nname_cn=阿尔托莉雅〔Alter〕\nname_link=x\n\nid=2\nname_cn=提亚马特"
        csv_text = r"\n".join([header, *rows])
        page = soup(
            f'<script>override_data = "{names}";\nfunction get_csv() {{}}\n'
            f"raw_str = '{csv_text}';</script>"
        )
        tags = crawler.build_tags(
            {"1": character("x", "阿尔托莉雅(Alter)"), "2": character("提亚马特")},
            crawler.parse_servants(page), IconSet("109378"),
        )
        self.assertEqual(tag_names(tags["1"]), {
            "_name": "阿尔托莉雅(Alter)", "稀有度": ["5星"], "职阶": ["Saber"],
            "属性": ["善", "秩序"], "阵营": ["人", "地"], "宝具": ["Buster全体"],
        })
        self.assertEqual(tag_names(tags["2"])["属性"], ["恶", "混沌"])
        self.assertEqual(tags["2"]["宝具"], {})


class ArknightsTest(OutputTestCase):
    def build(self, infected="是", name="阿米娅", tags="远程位, 输出"):
        crawler = load_crawler("225878")
        row = (
            f'<tr class="divsort" data-param1="{{}}" data-param2="5,资深干员" data-param4="罗德岛" '
            f'data-param5="{{}}" data-param7="{infected}"><td>{name}</td></tr>'
        )
        operators = crawler.parse_operators(soup(
            f"<table>{row.format('术师', tags)}{row.format('近卫', '近战位, 输出')}</table>"
        ))
        characters = {"1": character("Frost" if name == "霜华" else name)}
        return tag_names(crawler.build_tags(characters, operators, IconSet("225878"))["1"])

    def test_position_is_split_from_tags(self):
        self.assertEqual(self.build(), {
            "_name": "阿米娅", "稀有度": ["5星"], "职业": ["术师", "近卫"], "站位": ["近战位", "远程位"],
            "标签": ["输出"], "阵营": ["罗德岛"], "是否感染": ["是"],
        })

    def test_infected_values_are_normalized(self):
        for source, expected in (("感染", ["是"]), ("非", ["否"]), ("", []), ("不详", [])):
            with self.subTest(source=source):
                self.assertEqual(self.build(infected=source)["是否感染"], expected)

    def test_crossover_alias(self):
        self.assertEqual(self.build(name="霜华")["_name"], "Frost")


class AzurLaneTest(OutputTestCase):
    def test_highest_rarity_of_refits(self):
        crawler = load_crawler("208559")
        row = (
            '<tr class="divsort" data-param1="轻巡,前排先锋" data-param2="{}" data-param3="白鹰">'
            "<td></td><td>{}</td></tr>"
        )
        ships = crawler.parse_ships(soup(
            "<table>" + row.format("精锐", "圣路易斯") + row.format("超稀有", "圣路易斯.改")
            + row.format("新稀有度", "未知舰")
            + row.format("精锐", "无类型舰").replace("轻巡,前排先锋", "") + "</table>"
        ))
        tags = crawler.build_tags(
            {"1": character("St. Louis", "圣路易斯"), "2": character("未知舰"), "3": character("无类型舰")},
            ships, IconSet("208559"),
        )
        self.assertEqual(tags, {"1": {
            "稀有度": {"4星": "超稀有"}, "类型": {"轻巡": "轻巡"}, "阵营": {"白鹰": "白鹰"},
        }})


class GenshinTest(OutputTestCase):
    def test_traveler_collects_every_element(self):
        crawler = load_crawler("284157")
        row = (
            '<tr data-param1="5" data-param2="单手剑" data-param3="{}" data-param5="{}">'
            "<td></td><td><a>{}</a></td></tr>"
        )
        forms = crawler.parse_forms(card_table(
            row.format("风", "蒙德", "旅行者（风）") + row.format("岩", "璃月", "旅行者（岩）")
            + row.format("无", "其他", "旅行者") + row.format("冰", "其他", "埃洛伊")
        ))
        characters = {"1": character("空"), "2": character("荧"), "80855": character("Aloy")}
        tags = {cid: tag_names(v) for cid, v in crawler.build_tags(characters, forms, IconSet("284157")).items()}
        self.assertEqual(
            tags["1"], {"稀有度": ["5星"], "属性": ["岩", "风"], "武器类型": ["单手剑"], "所属": ["其它"]}
        )
        self.assertEqual(tags["1"], tags["2"])
        self.assertEqual(tags["80855"]["属性"], ["冰"])


class UmaMusumeTest(OutputTestCase):
    def test_outfits_merge_and_low_grades_are_ignored(self):
        crawler = load_crawler("175552")

        def row(stars, grades):
            cells = [""] * 8 + [f"<div>{grade}</div>" for grade in grades]
            cells[1] = '<span lang="ja">【称号】</span><span lang="ja">スペシャルウィーク</span>'
            cells[2] = "<img alt=''>" * stars
            return '<tr data-param1="x">' + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"

        forms = crawler.parse_forms(card_table(row(3, "AGFCAAGABC") + row(1, "AGFBAAGABC")))
        tags = crawler.build_tags(
            {"1": character("スペシャルウィーク", "特别周")}, forms, IconSet("175552")
        )
        self.assertEqual(tag_names(tags["1"]), {
            "_name": "特别周", "稀有度": ["1星", "3星"], "场地": ["草地"],
            "距离": ["中距离", "英里", "长距离"], "跑法": ["居中", "跟前"],
        })


if __name__ == "__main__":
    unittest.main()
