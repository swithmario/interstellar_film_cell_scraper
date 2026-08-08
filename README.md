# Film Cell Scraper

Small Python downloaders for turning exported image-URL lists into numbered local image collections.
I built these scripts while collecting reference scans of 70 mm film cells: a browser scraper produced newline-delimited image URLs, and the Python step fetched the corresponding preview images into a predictable directory for later review and organization.

The visible result is a folder such as `downloaded_images/` containing `image_0.png`, `image_1.png`, and subsequent downloads in the same order as the source list.

## Run

Requires Python 3.10 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python images1.py path/to/image_urls.txt downloaded_images
```

The input is a plain text file with one direct image URL per line. The output directory is created automatically. Each request reports its HTTP status or exception and successful downloads receive deterministic numeric filenames.

## Included scripts

| File | Purpose |
|---|---|
| `images1.py` | Download every URL in order. Its historical default input is `ebrn.csv`. |
| `images2.py` | Retry the original row-817 download and write `image_817.png`. |
| `images3.py` | Preserve the later batch variant whose historical default input is `ebay_image_links.csv`. |

All three scripts accept an input path and output directory as their first two command-line arguments. Their no-argument defaults preserve the original one-off workflow.

## Project boundary

The original Web Scraper configuration was not retained. Its eBay, collector-site, and spreadsheet exports contain third-party listing data and image links, so they are deliberately excluded from this public repository. The source-only history contains no downloaded film images or marketplace datasets.

## Scope

This is a retained acquisition utility, not a general web-crawling framework. It downloads direct URLs sequentially, keeps the original request and naming behavior, and does not parse listing pages, deduplicate images, resume batches, or validate usage rights. Use it only for material that you are permitted to download.
