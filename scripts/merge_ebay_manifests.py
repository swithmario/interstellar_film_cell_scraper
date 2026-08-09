#!/usr/bin/env python3
"""Validate and combine browser-exported eBay search-result manifests.

The input format is schema version 1 used by this repository. Duplicate item
IDs are collapsed only when their stable identity fields agree; conflicting
duplicates stop the merge rather than silently choosing one page's data.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ITEM_ID = re.compile(r"^[0-9]{9,15}$")
IMAGE_GROUP = re.compile(r"^[A-Za-z0-9_~-]+$")
EBAY_HOST = re.compile(r"^(?:www\.)?ebay\.[a-z.]+$")
IMAGE_HOST = "i.ebayimg.com"
IDENTITY_FIELDS = (
    "source",
    "seller",
    "movie",
    "item_id",
    "listing_url",
    "image_group",
    "original_image_url",
)


class ManifestError(ValueError):
    """A manifest is malformed or contains contradictory records."""


def _fail(path: Path, location: str, message: str) -> None:
    raise ManifestError(f"{path}: {location}: {message}")


def _string(path: Path, item: dict[str, Any], field: str, index: int) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        _fail(path, f"items[{index}].{field}", "must be a non-empty string")
    return value


def _validate_url(path: Path, value: str, location: str, host: str | None = None) -> None:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        _fail(path, location, "must be an absolute HTTPS URL without credentials")
    if host is not None and parsed.hostname != host:
        _fail(path, location, f"unexpected host {parsed.hostname!r}")


def validate_item(path: Path, raw: Any, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        _fail(path, f"items[{index}]", "must be an object")
    item = dict(raw)
    source = _string(path, item, "source", index)
    seller = _string(path, item, "seller", index)
    movie = _string(path, item, "movie", index)
    item_id = _string(path, item, "item_id", index)
    title = _string(path, item, "title", index)
    listing_url = _string(path, item, "listing_url", index)
    image_group = _string(path, item, "image_group", index)
    observed = _string(path, item, "observed_image_url", index)
    original = _string(path, item, "original_image_url", index)

    if source != "ebay":
        _fail(path, f"items[{index}].source", "must be 'ebay'")
    for field, value in (("seller", seller), ("movie", movie)):
        if not SLUG.fullmatch(value):
            _fail(path, f"items[{index}].{field}", "must be a lowercase slug")
    if not ITEM_ID.fullmatch(item_id):
        _fail(path, f"items[{index}].item_id", "must contain 9-15 digits")
    if not IMAGE_GROUP.fullmatch(image_group):
        _fail(path, f"items[{index}].image_group", "contains invalid characters")
    if len(title) > 500:
        _fail(path, f"items[{index}].title", "is implausibly long")

    _validate_url(path, listing_url, f"items[{index}].listing_url")
    listing = urlparse(listing_url)
    if not EBAY_HOST.fullmatch(listing.hostname or ""):
        _fail(path, f"items[{index}].listing_url", "is not an eBay URL")
    if not re.fullmatch(rf"/itm/(?:[^/]+/)?{re.escape(item_id)}/?", listing.path):
        _fail(path, f"items[{index}].listing_url", "does not match item_id")

    for field, value in (("observed_image_url", observed), ("original_image_url", original)):
        _validate_url(path, value, f"items[{index}].{field}", IMAGE_HOST)
        parsed = urlparse(value)
        if not parsed.path.startswith(f"/images/g/{image_group}/"):
            _fail(path, f"items[{index}].{field}", "does not match image_group")
    if not urlparse(original).path.endswith("/s-l1600.jpg"):
        _fail(path, f"items[{index}].original_image_url", "must select s-l1600.jpg")

    price = item.get("price_gbp")
    if price is not None and (
        isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price < 0
    ):
        _fail(path, f"items[{index}].price_gbp", "must be a finite non-negative number or null")
    return item


def load_manifest(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ManifestError(f"{path}: could not read JSON: {exc}") from exc
    if not isinstance(payload, dict):
        _fail(path, "$", "must be an object")
    if payload.get("schema_version") != 1:
        _fail(path, "schema_version", "must equal 1")
    items = payload.get("items")
    if not isinstance(items, list):
        _fail(path, "items", "must be an array")
    if payload.get("count") != len(items):
        _fail(path, "count", f"must equal items length ({len(items)})")
    source_page = payload.get("source_page")
    if not isinstance(source_page, str):
        _fail(path, "source_page", "must be a string")
    _validate_url(path, source_page, "source_page")
    if not EBAY_HOST.fullmatch(urlparse(source_page).hostname or ""):
        _fail(path, "source_page", "is not an eBay URL")
    captured_at = payload.get("captured_at")
    if not isinstance(captured_at, str):
        _fail(path, "captured_at", "must be an ISO-8601 string")
    try:
        datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError:
        _fail(path, "captured_at", "must be an ISO-8601 string")
    return payload, [validate_item(path, item, index) for index, item in enumerate(items)]


def combine(paths: list[Path]) -> dict[str, Any]:
    if not paths:
        raise ManifestError("at least one input manifest is required")
    pages: list[dict[str, Any]] = []
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    expected_scope: tuple[str, str, str] | None = None
    first_query: Any = None
    for path in paths:
        payload, items = load_manifest(path)
        if not pages:
            first_query = payload.get("query")
        pages.append({"file": str(path), "source_page": payload["source_page"], "count": len(items)})
        for item in items:
            scope = (item["source"], item["seller"], item["movie"])
            if expected_scope is None:
                expected_scope = scope
            elif scope != expected_scope:
                _fail(path, "items", f"scope {scope!r} does not match {expected_scope!r}")
            key = (item["source"], item["item_id"])
            previous = merged.get(key)
            if previous is None:
                merged[key] = item
                continue
            conflicts = [field for field in IDENTITY_FIELDS if previous.get(field) != item.get(field)]
            if conflicts:
                _fail(path, f"item {item['item_id']}", f"conflicts on {', '.join(conflicts)}")
            # Prefer the newest page's volatile presentation metadata.
            merged[key] = {**previous, **item}

    return {
        "schema_version": 1,
        "captured_at": datetime.now().astimezone().isoformat(),
        "source_pages": pages,
        "query": first_query,
        "count": len(merged),
        "items": sorted(merged.values(), key=lambda item: item["item_id"]),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="page manifests to combine")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="replace an existing output")
    return parser.parse_args()


def write_atomic(path: Path, payload: dict[str, Any], force: bool) -> None:
    if path.exists() and not force:
        raise ManifestError(f"{path}: already exists (use --force to replace it)")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    args = parse_args()
    payload = combine(args.inputs)
    write_atomic(args.output, payload, args.force)
    page_total = sum(page["count"] for page in payload["source_pages"])
    print(f"combined {page_total} rows from {len(args.inputs)} pages into {payload['count']} unique items")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
