import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "download_manifest.py"
SPEC = importlib.util.spec_from_file_location("download_manifest", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class ManifestTests(unittest.TestCase):
    def test_load_jobs_builds_source_aware_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
            manifest = tmp_path / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "items": [
                            {
                                "source": "ebay",
                                "seller": "monotoys",
                                "movie": "interstellar",
                                "item_id": "123456789012",
                                "original_image_url": "https://i.ebayimg.com/images/g/abc/s-l1600.jpg",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            jobs = MODULE.load_jobs(manifest, tmp_path / "data")
            self.assertEqual(
                jobs[0].image_path,
                tmp_path / "data/ebay/monotoys/interstellar/123456789012/listing-main.jpg",
            )

    def test_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
            manifest = tmp_path / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "items": [
                            {
                                "source": "ebay",
                                "seller": "../escape",
                                "movie": "interstellar",
                                "item_id": "123",
                                "original_image_url": "https://i.ebayimg.com/images/g/abc/s-l1600.jpg",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "seller"):
                MODULE.load_jobs(manifest, tmp_path / "data")

    def test_load_all_jobs_deduplicates_across_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
            item = {
                "source": "example", "seller": "archive", "movie": "dunkirk",
                "item_id": "cell-1",
                "original_image_url": "https://images.example.org/cell-1.jpg",
            }
            for name in ("one.json", "two.json"):
                (tmp_path / name).write_text(
                    json.dumps({"schema_version": 1, "items": [item]}), encoding="utf-8"
                )
            jobs = MODULE.load_all_jobs([tmp_path], tmp_path / "data")
            self.assertEqual(len(jobs), 1)

    def test_rejects_non_https_image_url(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp_path = Path(directory)
            manifest = tmp_path / "manifest.json"
            manifest.write_text(json.dumps({"schema_version": 1, "items": [{
                "source": "example", "seller": "archive", "movie": "tenet",
                "item_id": "1", "original_image_url": "http://example.org/cell.jpg",
            }]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected image URL"):
                MODULE.load_jobs(manifest, tmp_path / "data")
