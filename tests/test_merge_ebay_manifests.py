import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "merge_ebay_manifests.py"
SPEC = importlib.util.spec_from_file_location("merge_ebay_manifests", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def item(item_id: str, group: str = "abc~XYZ") -> dict:
    return {
        "source": "ebay",
        "seller": "monotoys",
        "movie": "interstellar",
        "item_id": item_id,
        "title": f"Interstellar IMAX Film Cell {item_id}",
        "price_gbp": 12.34,
        "listing_url": f"https://www.ebay.co.uk/itm/{item_id}",
        "image_group": group,
        "observed_image_url": f"https://i.ebayimg.com/images/g/{group}/s-l500.webp",
        "original_image_url": f"https://i.ebayimg.com/images/g/{group}/s-l1600.jpg",
    }


def write_page(path: Path, items: list[dict]) -> None:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "captured_at": "2026-08-07T19:21:21.357Z",
                "source_page": "https://www.ebay.co.uk/sch/i.html?_pgn=1",
                "query": "Interstellar IMAX cell",
                "count": len(items),
                "items": items,
            }
        ),
        encoding="utf-8",
    )


class MergeManifestTests(unittest.TestCase):
    def test_combines_pages_and_deduplicates_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            one, two = root / "one.json", root / "two.json"
            write_page(one, [item("123456789012"), item("123456789013", "def")])
            duplicate = item("123456789013", "def")
            duplicate["price_gbp"] = 15.0
            write_page(two, [duplicate, item("123456789014", "ghi")])
            result = MODULE.combine([one, two])
            self.assertEqual(result["count"], 3)
            self.assertEqual(len(result["source_pages"]), 2)
            by_id = {entry["item_id"]: entry for entry in result["items"]}
            self.assertEqual(by_id["123456789013"]["price_gbp"], 15.0)

    def test_rejects_count_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            write_page(path, [item("123456789012")])
            payload = json.loads(path.read_text())
            payload["count"] = 99
            path.write_text(json.dumps(payload))
            with self.assertRaisesRegex(MODULE.ManifestError, "count"):
                MODULE.load_manifest(path)

    def test_rejects_item_url_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            bad = item("123456789012")
            bad["listing_url"] = "https://www.ebay.co.uk/itm/999999999999"
            write_page(path, [bad])
            with self.assertRaisesRegex(MODULE.ManifestError, "does not match item_id"):
                MODULE.load_manifest(path)

    def test_rejects_non_original_image(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            bad = item("123456789012")
            bad["original_image_url"] = "https://i.ebayimg.com/images/g/abc~XYZ/s-l500.webp"
            write_page(path, [bad])
            with self.assertRaisesRegex(MODULE.ManifestError, "s-l1600"):
                MODULE.load_manifest(path)

    def test_rejects_conflicting_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            one, two = root / "one.json", root / "two.json"
            write_page(one, [item("123456789012", "first")])
            write_page(two, [item("123456789012", "second")])
            with self.assertRaisesRegex(MODULE.ManifestError, "conflicts on"):
                MODULE.combine([one, two])

    def test_rejects_mixed_movie_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            one, two = root / "one.json", root / "two.json"
            write_page(one, [item("123456789012")])
            other = item("123456789013", "def")
            other["movie"] = "dunkirk"
            write_page(two, [other])
            with self.assertRaisesRegex(MODULE.ManifestError, "does not match"):
                MODULE.combine([one, two])

    def test_atomic_writer_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "out.json"
            path.write_text("keep me", encoding="utf-8")
            with self.assertRaisesRegex(MODULE.ManifestError, "--force"):
                MODULE.write_atomic(path, {"ok": True}, False)
            self.assertEqual(path.read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
