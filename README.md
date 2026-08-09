# Film cell scraper

Film cell scraper collects high-resolution film-cell listing images and keeps
their source metadata. It prepares image sets for later frame identification,
classification, and registration.

The primary workflow uses JSON manifests. A manifest records each marketplace
listing and its best known image URL. The downloader validates each response,
writes the image to a stable source-aware path, and records its dimensions and
SHA-256 hash.

The repository contains source code and tests only. It does not contain
marketplace exports, listing manifests, generated catalogs, or downloaded
images.

## Main features

- Download multiple manifests with one worker pool.
- Resume an interrupted download without repeating valid files.
- Store images by source, seller, film, and listing ID.
- Validate JPEG files before they replace an existing file.
- Record dimensions, byte count, source URLs, and SHA-256 hashes.
- Merge overlapping discovery manifests and reject conflicting records.
- Audit a corpus for missing files, low-resolution images, and exact duplicates.
- Use only the Python standard library for the primary workflow.

## Repository structure

```text
scripts/
  download_manifest.py       Download and validate manifest image records.
  merge_manifests.py         Merge manifests from one or more sources.
  merge_ebay_manifests.py    Apply strict validation to eBay browser exports.
  audit_corpus.py            Build a catalog and verify a downloaded corpus.
tests/                       Standard-library unit tests.
legacy/                      Retained URL-list download scripts.
AGENTS.md                    Handover information for coding agents.
```

Generated data uses this local structure:

```text
manifests/<source>/<seller>/<batch>.json
data/<source>/<seller>/<film>/<listing_id>/
  listing-main.jpg
  metadata.json
```

Source and seller directories prevent collisions between marketplace IDs.
Film directories make later frame-matching work easier. Listing IDs remain
stable when a seller changes a title.

## Requirements

The primary scripts require Python 3.10 or later. They have no third-party
dependencies.

The scripts in `legacy/` require the `requests` package from
`requirements.txt`.

## Download images

Pass one manifest, multiple manifests, or a directory that contains manifests:

```bash
python3 scripts/download_manifest.py manifests --workers 16
```

The downloader removes duplicate `(source, seller, item_id)` jobs before it
starts the worker pool. It skips a file when its saved size and SHA-256 hash are
valid. Use `--force` to download it again.

Useful commands:

```bash
python3 scripts/download_manifest.py manifests/example.json --dry-run
python3 scripts/download_manifest.py manifests --workers 4
python3 scripts/download_manifest.py manifests --force
```

For eBay manifests, use the largest exposed JPEG URL. Current listing pages
typically expose `s-l1600.jpg`. A search result can initially show only a small
WebP thumbnail.

## Merge manifests

Discovery jobs can write separate files. Merge them after collection:

```bash
python3 scripts/merge_manifests.py manifests/ebay \
  --output manifests/merged/all_ebay.json
```

The merger sorts records and removes exact overlaps. It reports a conflict when
two records use the same source, seller, and listing ID but disagree about the
stable listing or image identity.

Use the stricter eBay merger for paginated browser exports from one seller and
one film:

```bash
python3 scripts/merge_ebay_manifests.py \
  manifests/ebay/example_seller/example_film_page_*.json \
  --output manifests/ebay/example_seller/example_film.json
```

This command validates eBay hosts, listing IDs, image-group IDs, image size
variants, declared counts, seller scope, and film scope.

## Audit a corpus

Build a searchable JSON catalog and verify every saved hash:

```bash
python3 scripts/audit_corpus.py \
  --data data \
  --output catalog.json \
  --verify-hashes
```

The report includes:

- counts by source and film;
- image dimensions and total byte count;
- exact duplicate groups;
- missing image or metadata files;
- byte-count and hash mismatches;
- images below the configured long-edge threshold.

The default low-resolution threshold is 1200 pixels on the long edge. A low
resolution flag is not an integrity failure. Some listings expose no larger
source image.

## Test

Run the test suite without installing dependencies:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/*.py
```

GitHub Actions runs the same unit tests on supported Python versions.

## Manifest boundary

Manifests can contain current prices, seller names, listing URLs, and direct
image URLs. Keep these files private unless publication is intentional and
permitted. The repository ignores `manifests/`, `data/`, and generated catalog
files by default.

The software does not determine image copyright or usage rights. Only download
and use material when you have permission to do so.

## Legacy scripts

The `legacy/` directory preserves the original one-off downloaders. They read a
newline-delimited URL list and create numbered PNG files. They do not validate
image types, resume safely, deduplicate records, or retain listing metadata.
Use the manifest workflow for new work.
