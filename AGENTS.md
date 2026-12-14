# Agent handover

## Shared development rules

Read [Dev instructions](../../AGENTS.md). Their current source, runtime, shared-model,
output and naming convention replaces older generic rules in this handover.
Preserve project-specific contracts, explicit pauses and current resource limits.

## Purpose

This public repository contains tools that collect and verify film-cell listing
images. The image sets support later frame identification and registration.

## Current state

The manifest workflow is the primary implementation. It supports concurrent
downloads, safe resume behavior, metadata capture, manifest merging, corpus
audits, and exact-hash duplicate detection. The standard-library tests pass.

## Repository structure

- `scripts/`: Primary command-line tools.
- `tests/`: Unit tests for validation, merging, downloading, and auditing.
- `legacy/`: Original sequential URL-list downloaders. Do not use these for new
  workflows.
- `.github/workflows/tests.yml`: GitHub Actions test workflow.

## Build

The primary tools require no build step and no third-party package.

## Run

```bash
python3 scripts/download_manifest.py manifests --workers 16
python3 scripts/merge_manifests.py manifests --output merged_manifest.json
python3 scripts/audit_corpus.py --data data --output catalog.json
```

## Test

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/*.py
```

## Dependencies

The primary workflow requires Python 3.10 or later. The retained scripts in
`legacy/` require `requests`.

## Related repositories

Frame matching and registration are separate downstream tasks. Do not add
copyrighted reference films or frame databases to this public repository.

## Private / public boundary

This repository is public. Do not commit downloaded film-cell images,
marketplace exports, listing manifests, generated catalogs, cookies, browser
profiles, credentials, or private seller data. These paths are ignored, but an
agent must still inspect the staged diff before each commit.

## Constraints

- Preserve source provenance in every manifest and metadata record.
- Use stable source, seller, film, and listing-ID paths.
- Request the largest exposed source image. Do not substitute a thumbnail.
- Keep downloads resumable and atomic.
- Reject conflicting identities instead of silently choosing one record.
- Use lowercase snake case for project-owned meaningful filenames.
- Use descriptive names and versions; keep timestamps in metadata.
- Use the actual writing machine's suffix in commit subjects.

## Known limitations

- Dynamic marketplaces can block non-browser discovery requests.
- The repository does not contain a standalone authenticated browser crawler.
- Some listings expose source images with a long edge below 1200 pixels.
- Exact-hash deduplication does not find recompressed or cropped duplicates.
- One listing can contain a composite photograph of several physical cells.

## Current work

The public repository upgrade replaces the legacy workflow with the tested
manifest pipeline. The legacy scripts remain available for provenance.

## Next steps

- Add a configurable browser-assisted discovery exporter.
- Support all gallery images from one listing.
- Add perceptual duplicate detection and cell extraction from composite images.
- Connect normalized cells to the separate frame-matching pipeline.

## Documentation and Git identity

Use first person for personal decisions and experience in README prose. Use
direct technical language for software behaviour and instructions. Do not
describe the maintainer as "the owner". Preserve quoted source wording and
technical ownership terms.

Local commits must use `swithmario` and
`28229111+swithmario@users.noreply.github.com`. Verify both author and committer
before pushing. Histories were corrected on 15SEP2026; compare an older checkout
with the corrected remote before merging or pushing it. Record Mac Mini M4 in
commits made on this machine.
