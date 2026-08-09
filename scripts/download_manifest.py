#!/usr/bin/env python3
"""Download full-size film-cell listing images from an audited JSON manifest."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


USER_AGENT = "FilmCellResearch/1.0 (+local archival research)"
SAFE_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass(frozen=True)
class Job:
    item: dict[str, Any]
    image_path: Path
    metadata_path: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "manifest",
        type=Path,
        nargs="+",
        help="one or more manifest files or directories (directories are searched recursively)",
    )
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def safe_component(value: Any, field: str, pattern: re.Pattern[str]) -> str:
    text = str(value or "")
    if not pattern.fullmatch(text):
        raise ValueError(f"unsafe or missing {field}: {text!r}")
    return text


def load_jobs(manifest_path: Path, output: Path) -> list[Job]:
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or not isinstance(payload.get("items"), list):
        raise ValueError("unsupported manifest schema")

    jobs: list[Job] = []
    seen: set[tuple[str, str, str]] = set()
    for item in payload["items"]:
        source = safe_component(item.get("source"), "source", SAFE_SLUG)
        seller = safe_component(item.get("seller"), "seller", SAFE_SLUG)
        movie = safe_component(item.get("movie"), "movie", SAFE_SLUG)
        item_id = safe_component(item.get("item_id"), "item_id", SAFE_ID)
        url = str(item.get("original_image_url") or "")
        parsed_url = urllib.parse.urlsplit(url)
        if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username:
            raise ValueError(f"unexpected image URL for {item_id}: {url!r}")
        key = (source, seller, item_id)
        if key in seen:
            continue
        seen.add(key)
        folder = output / source / seller / movie / item_id
        jobs.append(Job(item, folder / "listing-main.jpg", folder / "metadata.json"))
    return jobs


def expand_manifest_paths(paths: list[Path]) -> list[Path]:
    """Expand files/directories into a stable, de-duplicated manifest list."""
    expanded: dict[Path, None] = {}
    for path in paths:
        if path.is_dir():
            candidates = path.rglob("*.json")
        elif path.is_file():
            candidates = (path,)
        else:
            raise ValueError(f"manifest path does not exist: {path}")
        for candidate in candidates:
            expanded[candidate.resolve()] = None
    return sorted(expanded)


def load_all_jobs(manifest_paths: list[Path], output: Path) -> list[Job]:
    """Load many manifests and discard repeated source/seller/item jobs."""
    jobs_by_key: dict[tuple[str, str, str], Job] = {}
    for manifest_path in expand_manifest_paths(manifest_paths):
        for job in load_jobs(manifest_path, output):
            item = job.item
            key = (str(item["source"]), str(item["seller"]), str(item["item_id"]))
            jobs_by_key.setdefault(key, job)
    return list(jobs_by_key.values())


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """Return (width, height) from a JPEG header without external packages."""
    if not data.startswith(b"\xff\xd8"):
        return None
    offset = 2
    sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while offset + 9 <= len(data):
        if data[offset] != 0xFF:
            offset += 1
            continue
        marker = data[offset + 1]
        offset += 2
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(data):
            break
        length = struct.unpack(">H", data[offset : offset + 2])[0]
        if length < 2 or offset + length > len(data):
            break
        if marker in sof:
            height, width = struct.unpack(">HH", data[offset + 3 : offset + 7])
            return width, height
        offset += length
    return None


def already_valid(job: Job) -> bool:
    if not job.image_path.is_file() or not job.metadata_path.is_file():
        return False
    try:
        meta = json.loads(job.metadata_path.read_text(encoding="utf-8"))
        return (
            job.image_path.stat().st_size == meta["bytes"]
            and meta["sha256"] == hashlib.sha256(job.image_path.read_bytes()).hexdigest()
        )
    except (OSError, KeyError, json.JSONDecodeError):
        return False


def fetch(url: str, timeout: float, retries: int) -> tuple[bytes, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "image/jpeg,image/*;q=0.8"},
    )
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content_type = response.headers.get_content_type()
                data = response.read()
            if not content_type.startswith("image/") or not data.startswith(b"\xff\xd8"):
                raise ValueError(f"unexpected response: {content_type}, {len(data)} bytes")
            return data, content_type
        except (OSError, urllib.error.HTTPError, ValueError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(0.75 * (2**attempt))
    assert last_error is not None
    raise last_error


def download(job: Job, *, force: bool, timeout: float, retries: int) -> tuple[str, str]:
    item_id = str(job.item["item_id"])
    if not force and already_valid(job):
        return "skipped", item_id

    data, content_type = fetch(str(job.item["original_image_url"]), timeout, retries)
    dimensions = jpeg_size(data)
    if dimensions is None:
        raise ValueError(f"could not read JPEG dimensions for {item_id}")

    job.image_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".listing-main-", dir=job.image_path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, job.image_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise

    metadata = {
        **job.item,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "content_type": content_type,
        "bytes": len(data),
        "width": dimensions[0],
        "height": dimensions[1],
        "sha256": hashlib.sha256(data).hexdigest(),
        "file": job.image_path.name,
    }
    temporary_meta = job.metadata_path.with_suffix(".json.tmp")
    temporary_meta.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary_meta, job.metadata_path)
    return "downloaded", item_id


def main() -> int:
    args = parse_args()
    if args.workers < 1 or args.retries < 1:
        raise SystemExit("--workers and --retries must be positive")
    jobs = load_all_jobs(args.manifest, args.output)
    print(f"Manifest contains {len(jobs)} unique items")
    if args.dry_run:
        for job in jobs:
            print(f"would download {job.item['original_image_url']} -> {job.image_path}")
        return 0

    counts = {"downloaded": 0, "skipped": 0, "failed": 0}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(
                download,
                job,
                force=args.force,
                timeout=args.timeout,
                retries=args.retries,
            ): job
            for job in jobs
        }
        for future in concurrent.futures.as_completed(futures):
            job = futures[future]
            try:
                status, item_id = future.result()
                counts[status] += 1
                print(f"{status:10} {item_id}")
            except Exception as exc:  # report all failures; keep harvesting other items
                counts["failed"] += 1
                print(f"failed     {job.item['item_id']}: {exc}", file=sys.stderr)

    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
