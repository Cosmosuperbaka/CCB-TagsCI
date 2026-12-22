import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

from character_tags_crawler.utils import network
from extra_tags_crawler import common, run_all
from tests.support import OutputTestCase, character, load_crawler, soup

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16


class SaveExtraTagsTest(OutputTestCase):
    def test_crawled_section_replaces_stale_tags(self):
        self.write_output("1", {"10": {"_name": "旧名", "稀有度": {"3星": "精锐"}, "手工": {"甲": "甲"}}})
        common.save_extra_tags("1", {"10": {"稀有度": {"4星": "超稀有"}}})
        self.assertEqual(
            self.read_output("1"),
            {"10": {"_name": "旧名", "手工": {"甲": "甲"}, "稀有度": {"4星": "超稀有"}}},
        )

    def test_unmatched_characters_are_kept(self):
        existing = {str(i): {"属性": {"火": "火"}} for i in range(10)}
        self.write_output("1", existing)
        common.save_extra_tags("1", {str(i): {"属性": {"水": "水"}} for i in range(8)})
        saved = self.read_output("1")
        self.assertEqual(saved["7"], {"属性": {"水": "水"}})
        self.assertEqual(saved["9"], {"属性": {"火": "火"}})

    def test_suspiciously_small_result_leaves_file_untouched(self):
        existing = {str(i): {"属性": {"火": "火"}} for i in range(10)}
        self.write_output("1", existing)
        for count in (0, 7):
            with self.subTest(count=count), self.assertRaises(common.CrawlError):
                common.save_extra_tags("1", {str(i): {"属性": {"水": "水"}} for i in range(count)})
        self.assertEqual(self.read_output("1"), existing)

    def test_mostly_empty_section_leaves_file_untouched(self):
        existing = {str(i): {"命途": {"巡猎": "巡猎"}, "属性": {"火": "火"}} for i in range(10)}
        self.write_output("1", existing)
        for filled in (0, 7):
            crawled = {
                str(i): {"命途": {"巡猎": "巡猎"} if i < filled else {}, "属性": {"水": "水"}} for i in range(10)
            }
            with self.subTest(filled=filled), self.assertRaisesRegex(common.CrawlError, "命途"):
                common.save_extra_tags("1", crawled)
        self.assertEqual(self.read_output("1"), existing)

    def test_section_may_lose_a_few_tags(self):
        self.write_output("1", {str(i): {"宝具": {"红": "红"}} for i in range(10)})
        common.save_extra_tags("1", {str(i): {"宝具": {"红": "红"} if i < 8 else {}} for i in range(10)})
        self.assertEqual(self.read_output("1")["9"], {})

    def test_empty_tags_and_sections_are_dropped(self):
        common.save_extra_tags("1", {"10": {"阵营": {}, "是否感染": {"": ""}, "属性": {"": "", "火": "火"}}})
        self.assertEqual(self.read_output("1"), {"10": {"属性": {"火": "火"}}})

    def test_numeric_tags_sort_by_value(self):
        common.save_extra_tags("1", {"10": {"难度": {"10": "", "9": "", "高": ""}}})
        self.assertEqual(list(self.read_output("1")["10"]["难度"]), ["9", "10", "高"])


class StarLabelTest(unittest.TestCase):
    def test_missing_star_gives_no_label(self):
        for value, expected in (("5", "5星"), ("5星", "5星"), ("0", "0星"), ("", ""), ("星", ""), ("暂无", "")):
            with self.subTest(value=value):
                self.assertEqual(common.star_label(value), expected)


class IconSetTest(OutputTestCase):
    def test_wiki_text_is_escaped(self):
        icons = common.IconSet("1")
        self.assertEqual(icons.render("x", "<img src=x onerror=alert(1)>"), "&lt;img src=x onerror=alert(1)&gt;")
        self.assertEqual(common.plain_tags(["<b>"]), {"<b>": "&lt;b&gt;"})

        self.add_icon("1", "a'b.png")
        rendered = icons.render("a'b", "a'b", "a'b")
        self.assertEqual(rendered, "<img src='/assets/extra_tags/1/a&#x27;b.png' alt='a&#x27;b' />a&#x27;b")

    def test_falls_back_to_text_without_icon(self):
        icons = common.IconSet("1")
        self.assertEqual(icons.image_only(["5星"]), {"5星": "5星"})
        self.add_icon("1", "5星.svg")
        self.assertEqual(icons.image_only(["5星"]), {"5星": "<img src='/assets/extra_tags/1/5星.svg' alt='5星' />"})


class CrawlFailureTest(OutputTestCase):
    def test_page_without_characters_is_an_error(self):
        with mock.patch.object(common, "safe_soup", return_value=soup("<html></html>")):
            with self.assertRaises(common.CrawlError):
                common.crawl_bangumi_characters("1")

    def test_missing_wiki_table_is_an_error(self):
        with self.assertRaises(common.CrawlError):
            common.select_rows(soup("<table></table>"), "#CardSelectTr tr[data-param1]", "测试")

    def test_bangumi_timeout_keeps_existing_output(self):
        existing = {"10": {"命途": {"巡猎": "巡猎"}}}
        self.write_output("360097", existing)
        with mock.patch.object(common, "safe_soup", side_effect=requests.ReadTimeout):
            with self.assertRaises(requests.ReadTimeout):
                load_crawler("360097").main()
        self.assertEqual(self.read_output("360097"), existing)

    def test_parses_original_and_chinese_names(self):
        page = soup(
            '<div class="item"><h2 class="subtitle"><a href="/character/12">空崎ヒナ</a>'
            '<span class="tip">空崎日奈</span></h2></div>'
            '<div class="item"><h2 class="subtitle"><a href="/person/3">声优</a></h2></div>'
        )
        self.assertEqual(common.parse_bangumi_characters(page), {"12": character("空崎ヒナ", "空崎日奈")})


class NetworkTest(unittest.TestCase):
    def test_retries_apply_to_https_requests(self):
        for url in ("https://example.com/", "http://example.com/"):
            self.assertGreater(network.global_session.get_adapter(url).max_retries.total, 0)

    def download(self, status: int, content: bytes, path: Path):
        response = mock.Mock(status_code=status, content=content)
        response.elapsed.total_seconds.return_value = 0
        session = mock.Mock(**{"get.return_value": response})
        network.safe_download("https://example.com/a.png", str(path), cooldown=0, verbose=False, session=session)

    def test_download_rejects_error_pages(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.png"
            with self.assertRaises(requests.HTTPError):
                self.download(404, PNG, path)
            with self.assertRaises(ValueError):
                self.download(200, b"<html>blocked</html>", path)
            self.assertEqual(list(Path(temp).iterdir()), [])

            self.download(200, PNG, path)
            self.assertEqual(path.read_bytes(), PNG)

    def test_retry_ignores_server_requested_wait(self):
        retries = network.global_session.get_adapter("https://example.com/").max_retries
        self.assertFalse(retries.respect_retry_after_header)
        self.assertTrue(retries.is_retry("GET", 429))

    def test_exhausted_retries_return_the_last_response(self):
        self.assertFalse(network.global_session.get_adapter("https://example.com/").max_retries.raise_on_status)

    def test_icon_failures_are_not_fatal(self):
        icons = {"火.png": ["File:火.png"], "水.png": ["File:水.png"], "冰.png": ["File:冰.png"]}
        found = {"火.png": "https://example.com/1", "水.png": "https://example.com/2"}
        failures = [requests.HTTPError("404"), ValueError("不是图片")]
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.object(network, "resolve_wiki_image_urls", return_value=found), \
                    mock.patch.object(network, "safe_download", side_effect=failures) as download:
                network.download_wiki_icons("https://example.com/api.php", icons, Path(temp), {})
            self.assertEqual(download.call_count, 2)

            for error in (requests.ConnectionError("断网"), requests.HTTPError("403"), ValueError("不是 JSON")):
                with self.subTest(error=error), \
                        mock.patch.object(network, "resolve_wiki_image_urls", side_effect=error), \
                        mock.patch.object(network, "safe_download") as download:
                    network.download_wiki_icons("https://example.com/api.php", icons, Path(temp), {})
                    download.assert_not_called()

    def test_resolves_icon_titles(self):
        page = {"title": "文件:命途 巡猎.png", "imageinfo": [{"url": "https://example.com/a.png"}]}
        response = mock.Mock(status_code=200, **{"json.return_value": {"query": {"pages": {
            "1": page, "-1": {"title": "文件:没有.png", "missing": ""},
        }}}})
        with mock.patch.object(network.global_session, "get", return_value=response):
            self.assertEqual(
                network.resolve_wiki_image_urls("https://example.com/api.php", ["File:命途_巡猎.png"], {}),
                {"命途 巡猎.png": "https://example.com/a.png"},
            )


class RunAllTest(unittest.TestCase):
    def test_failure_does_not_stop_later_crawlers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, code in (("a", "raise SystemExit(3)"), ("b", "open('b.done', 'w')")):
                (root / name).mkdir()
                (root / name / "crawler.py").write_text(
                    f"import os; os.chdir({str(root)!r})\n{code}\n", encoding="utf-8"
                )
            self.assertEqual(run_all.run_crawlers(root), ["a"])
            self.assertTrue((root / "b.done").exists())

    def test_failure_is_annotated_only_by_the_real_run(self):
        """测试也在 Actions 里跑，run_crawlers 自己输出标注会让每次运行都多一条假报错。"""
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "a").mkdir()
            (Path(temp) / "a" / "crawler.py").write_text("raise SystemExit(3)", encoding="utf-8")
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    run_all.run_crawlers(Path(temp))
                self.assertNotIn("::error", output.getvalue())
                with contextlib.redirect_stdout(io.StringIO()) as output, \
                        mock.patch.object(run_all, "run_crawlers", return_value=["a"]):
                    self.assertEqual(run_all.main(), 1)
                self.assertIn("::error title=Extra Tags 爬虫失败::a", output.getvalue())

    def test_crawlers_import_without_pythonpath(self):
        script = Path(run_all.__file__).parent / "Honkai Star Rail(360097)" / "crawler.py"
        code = f"import runpy; runpy.run_path({str(script)!r}, run_name='probe')"
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, "-c", code], cwd=temp, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
