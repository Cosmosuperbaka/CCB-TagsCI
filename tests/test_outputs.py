"""发布前检查 outputs/extra_tags 的真实产物，拦住会让前端裂图或出现空标签的数据。"""
import html
import json
import re
import unittest

from extra_tags_crawler.common import OUTPUT_ASSETS_DIR, OUTPUT_JSON_DIR

ICON_PATTERN = re.compile(r"/assets/extra_tags/([^'\">]+)")


class OutputDataTest(unittest.TestCase):
    def iter_sections(self):
        paths = sorted(OUTPUT_JSON_DIR.glob("*.json"))
        self.assertTrue(paths)
        for path in paths:
            for cid, sections in json.loads(path.read_text(encoding="utf-8")).items():
                for section, tags in sections.items():
                    if section != "_name":
                        yield f"{path.stem}/{cid}/{section}", tags

    def test_sections_have_named_tags(self):
        broken = [
            where for where, tags in self.iter_sections()
            if not isinstance(tags, dict) or not tags
            or not all(tag.strip() and content.strip() for tag, content in tags.items())
        ]
        self.assertEqual(broken, [])

    def test_referenced_icons_exist(self):
        existing = {path.relative_to(OUTPUT_ASSETS_DIR).as_posix() for path in OUTPUT_ASSETS_DIR.rglob("*.*")}
        missing = {
            icon for _, tags in self.iter_sections()
            for content in tags.values() for icon in map(html.unescape, ICON_PATTERN.findall(content))
        } - existing
        self.assertEqual(sorted(missing), [])


if __name__ == "__main__":
    unittest.main()
