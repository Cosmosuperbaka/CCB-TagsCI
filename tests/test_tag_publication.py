import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from character_tags_evaluation.user_tag_processor import UserTagProcessor


class TagPublicationTest(unittest.TestCase):
    def test_merge_publishes_matching_full_and_diff_without_overwriting_base(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            base = path / 'id_tags.json'
            js = path / 'id_tags.js'
            source = '{"1":["蓝发"],"2":["紫瞳"]}'
            base.write_text(source, encoding='utf-8')
            processor = UserTagProcessor()
            processor.merge_and_save(str(base), {}, {}, str(js))
            previous = json.loads((path / 'id_tags.full.json').read_bytes())
            previous_sha = hashlib.sha256(js.read_bytes()).hexdigest()

            processor.merge_and_save(str(base), {}, {'1': {'高中生': 4}}, str(js))

            full_bytes = (path / 'id_tags.full.json').read_bytes()
            full = json.loads(full_bytes)
            diff = json.loads((path / 'id_tags.diff.json').read_bytes())
            self.assertEqual(base.read_text(encoding='utf-8'), source)
            self.assertEqual(diff['baseSha256'], previous_sha)
            self.assertEqual(diff['fullSha256'], hashlib.sha256(full_bytes).hexdigest())
            self.assertEqual(diff['targetSha256'], hashlib.sha256(js.read_bytes()).hexdigest())
            self.assertEqual(diff['counts']['total'], len(full))
            self.assertIn('高中生', diff['changed']['1'])
            for key in diff['removed']:
                del previous[key]
            previous.update(diff['added'])
            previous.update(diff['changed'])
            self.assertEqual(previous, full)
            self.assertEqual(processor.parse_js_id_tags(str(js)), full)

    def test_missing_feedback_is_an_error(self):
        """GitHub 会把不存在的 secret 展开成空字符串，不能因此当成没有反馈。"""
        with tempfile.TemporaryDirectory() as temp:
            for uri in ('', 'mongodb://example.com'):
                processor = UserTagProcessor(mongo_uri=uri)
                processor.project_root = temp
                with self.subTest(uri=uri), \
                        mock.patch.object(processor, '_load_mongo_feedback', return_value=({}, {})):
                    with self.assertRaises(RuntimeError):
                        processor.load_feedback_data(local_fallback_dir=temp)

    def test_local_feedback_is_used_without_database(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / 'tags.character_tags.json').write_text(
                '[{"_id": 1, "tagCounts": {"蓝发": 3}}]', encoding='utf-8'
            )
            processor = UserTagProcessor(mongo_uri='')
            processor.project_root = temp
            self.assertEqual(processor.load_feedback_data(local_fallback_dir=temp), ({'1': {'蓝发': 3}}, {}))

    def test_votes_of_synonyms_are_added_up(self):
        documents = [{'_id': 1, 'tagCounts': {'银发': 9, '白发': 2, '蓝瞳': 1}}]
        self.assertEqual(
            UserTagProcessor(mongo_uri='')._parse_raw_documents(documents), {'1': {'银发': 11, '蓝瞳': 1}}
        )


if __name__ == '__main__':
    unittest.main()
