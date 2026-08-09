#!/usr/bin/env python3
"""Audit downloaded film-cell metadata and emit a searchable corpus catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def audit(
    data_root: Path, *, verify_hashes: bool = False, min_long_edge: int = 1200
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    problems: list[dict[str, str]] = []
    hashes: dict[str, list[str]] = defaultdict(list)
    cataloged_images: set[Path] = set()

    for metadata_path in sorted(data_root.rglob("metadata.json")):
        relative_metadata = metadata_path.relative_to(data_root).as_posix()
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append({"path": relative_metadata, "problem": f"invalid metadata: {exc}"})
            continue
        image_path = metadata_path.parent / str(metadata.get("file", "listing-main.jpg"))
        relative_image = image_path.relative_to(data_root).as_posix()
        if not image_path.is_file():
            problems.append({"path": relative_image, "problem": "missing image"})
            continue
        cataloged_images.add(image_path.resolve())
        actual_bytes = image_path.stat().st_size
        if metadata.get("bytes") != actual_bytes:
            problems.append({"path": relative_image, "problem": "byte size mismatch"})
        expected_hash = str(metadata.get("sha256", ""))
        if verify_hashes:
            actual_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
            if expected_hash != actual_hash:
                problems.append({"path": relative_image, "problem": "sha256 mismatch"})
        if expected_hash:
            hashes[expected_hash].append(relative_image)
        records.append(
            {
                "source": metadata.get("source"),
                "seller": metadata.get("seller"),
                "movie": metadata.get("movie"),
                "item_id": metadata.get("item_id"),
                "title": metadata.get("title"),
                "listing_url": metadata.get("listing_url"),
                "original_image_url": metadata.get("original_image_url"),
                "file": relative_image,
                "width": metadata.get("width"),
                "height": metadata.get("height"),
                "bytes": actual_bytes,
                "sha256": expected_hash,
            }
        )

    for image_path in sorted(data_root.rglob("listing-main.*")):
        if image_path.resolve() not in cataloged_images:
            problems.append(
                {
                    "path": image_path.relative_to(data_root).as_posix(),
                    "problem": "image has no valid metadata",
                }
            )

    duplicate_groups = [files for files in hashes.values() if len(files) > 1]
    dimensions = Counter(f"{r['width']}x{r['height']}" for r in records)
    low_resolution = [
        record["file"]
        for record in records
        if max(record["width"] or 0, record["height"] or 0) < min_long_edge
    ]
    return {
        "schema_version": 1,
        "root": str(data_root.resolve()),
        "summary": {
            "images": len(records),
            "bytes": sum(record["bytes"] for record in records),
            "unique_hashes": len(hashes),
            "duplicate_groups": len(duplicate_groups),
            "problems": len(problems),
            "low_resolution": len(low_resolution),
            "min_long_edge": min_long_edge,
            "by_source": dict(sorted(Counter(str(r["source"] or "unknown") for r in records).items())),
            "by_movie": dict(sorted(Counter(str(r["movie"] or "unknown") for r in records).items())),
            "dimensions": dict(sorted(dimensions.items())),
        },
        "duplicates": duplicate_groups,
        "low_resolution": low_resolution,
        "problems": problems,
        "items": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("catalog.json"))
    parser.add_argument("--verify-hashes", action="store_true")
    parser.add_argument("--min-long-edge", type=int, default=1200)
    args = parser.parse_args()
    result = audit(
        args.data, verify_hashes=args.verify_hashes, min_long_edge=args.min_long_edge
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = result["summary"]
    print(
        f"images={summary['images']} unique={summary['unique_hashes']} "
        f"duplicate_groups={summary['duplicate_groups']} problems={summary['problems']}"
    )
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
