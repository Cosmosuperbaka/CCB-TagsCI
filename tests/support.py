import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup

from extra_tags_crawler import common

CRAWLER_ROOT = common.PROJECT_ROOT / "extra_tags_crawler"


def load_crawler(subject_id: str):
    """爬虫目录名带空格和括号，不能用 import 语句加载。"""
    path = next(CRAWLER_ROOT.glob(f"*({subject_id})/crawler.py"))
    spec = importlib.util.spec_from_file_location(f"crawler_{subject_id}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def soup(markup: str) -> BeautifulSoup:
    return BeautifulSoup(markup, "html.parser")


def character(name: str, chinese_name: str = "") -> dict[str, str]:
    return {"name": name, "chinese_name": chinese_name}


class OutputTestCase(unittest.TestCase):
    """把产物目录换成临时目录，避免测试改到真实数据。"""

    def setUp(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        self.json_dir = root / "extra_tags"
        self.assets_dir = root / "assets"
        self.json_dir.mkdir()
        for name, value in (("OUTPUT_JSON_DIR", self.json_dir), ("OUTPUT_ASSETS_DIR", self.assets_dir)):
            patcher = mock.patch.object(common, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def add_icon(self, subject_id: str, name: str):
        directory = self.assets_dir / subject_id
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).touch()

    def write_output(self, subject_id: str, data: dict):
        (self.json_dir / f"{subject_id}.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )

    def read_output(self, subject_id: str) -> dict:
        return json.loads((self.json_dir / f"{subject_id}.json").read_text(encoding="utf-8"))
