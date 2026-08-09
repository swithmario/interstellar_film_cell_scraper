import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]


def load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


MERGE = load_script("merge_manifests")
AUDIT = load_script("audit_corpus")


class MergeTests(unittest.TestCase):
    def test_merge_is_sorted_and_deduplicated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a = {"source": "ebay", "seller": "seller", "movie": "tenet", "item_id": "2"}
            b = {"source": "ebay", "seller": "seller", "movie": "dunkirk", "item_id": "1"}
            first, second = root / "first.json", root / "second.json"
            first.write_text(json.dumps({"schema_version": 1, "items": [a, b]}), encoding="utf-8")
            second.write_text(json.dumps({"schema_version": 1, "items": [a]}), encoding="utf-8")
            result = MERGE.merge([second, first])
            self.assertEqual(result["count"], 2)
            self.assertEqual([item["item_id"] for item in result["items"]], ["1", "2"])
            self.assertEqual(result["conflicts"], [])

    def test_merge_reports_conflicting_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = {"source": "ebay", "seller": "seller", "movie": "tenet", "item_id": "2"}
            for name, title in (("a.json", "First"), ("b.json", "Changed")):
                (root / name).write_text(json.dumps({"schema_version": 1, "items": [
                    {**base, "title": title}
                ]}), encoding="utf-8")
            result = MERGE.merge([root / "b.json", root / "a.json"])
            self.assertEqual(len(result["conflicts"]), 1)
            self.assertEqual(result["items"][0]["title"], "First")


class AuditTests(unittest.TestCase):
    def test_audit_finds_exact_duplicates_and_bad_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = b"same image bytes"
            digest = hashlib.sha256(image).hexdigest()
            for item_id in ("1", "2"):
                folder = root / "ebay" / "seller" / "interstellar" / item_id
                folder.mkdir(parents=True)
                (folder / "listing-main.jpg").write_bytes(image)
                (folder / "metadata.json").write_text(json.dumps({
                    "source": "ebay", "seller": "seller", "movie": "interstellar",
                    "item_id": item_id, "file": "listing-main.jpg",
                    "bytes": len(image) if item_id == "1" else 1, "sha256": digest,
                    "width": 1600, "height": 1395,
                }), encoding="utf-8")
            result = AUDIT.audit(root, verify_hashes=True)
            self.assertEqual(result["summary"]["images"], 2)
            self.assertEqual(result["summary"]["unique_hashes"], 1)
            self.assertEqual(result["summary"]["duplicate_groups"], 1)
            self.assertEqual(result["summary"]["problems"], 1)
            self.assertEqual(result["summary"]["by_movie"], {"interstellar": 2})

    def test_audit_reports_orphan_image(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "ebay" / "seller" / "tenet" / "1"
            folder.mkdir(parents=True)
            (folder / "listing-main.jpg").write_bytes(b"orphan")
            result = AUDIT.audit(root)
            self.assertEqual(result["summary"]["images"], 0)
            self.assertEqual(result["problems"][0]["problem"], "image has no valid metadata")


if __name__ == "__main__":
    unittest.main()
