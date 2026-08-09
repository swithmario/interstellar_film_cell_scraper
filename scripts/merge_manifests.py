#!/usr/bin/env python3
"""Merge discovered-listing manifests into one deterministic manifest."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def merge(paths: list[Path]) -> dict[str, Any]:
    items: dict[tuple[str, str, str], dict[str, Any]] = {}
    sources: list[str] = []
    conflicts: list[dict[str, str]] = []
    for path in sorted({path.resolve() for path in paths}):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1 or not isinstance(payload.get("items"), list):
            raise ValueError(f"unsupported manifest schema: {path}")
        sources.append(str(path))
        for item in payload["items"]:
            try:
                key = tuple(str(item[field]) for field in ("source", "seller", "item_id"))
            except KeyError as exc:
                raise ValueError(f"missing {exc.args[0]} in {path}") from exc
            previous = items.get(key)
            if previous is None:
                items[key] = item
            elif previous != item:
                conflicts.append({"key": "/".join(key), "kept_from": "first manifest"})

    ordered = [items[key] for key in sorted(items)]
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_manifests": sources,
        "count": len(ordered),
        "conflicts": conflicts,
        "items": ordered,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifests", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths: list[Path] = []
    for path in args.manifests:
        paths.extend(path.rglob("*.json") if path.is_dir() else [path])
    result = merge(paths)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {result['count']} unique items to {args.output}")
    if result["conflicts"]:
        print(f"warning: {len(result['conflicts'])} conflicting duplicate records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
