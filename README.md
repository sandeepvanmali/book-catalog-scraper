# Book Catalogue Scraper

A beginner-friendly Python data extraction pipeline for the [Books to Scrape](https://books.toscrape.com/) practice website. It turns book catalogue HTML into structured CSV data and produces JSON statistics that can be used as a starting point for data analysis.

## What it does

- Downloads catalogue pages and follows the next-page link.
- Extracts the full book title, GBP price, star rating, availability and product URL.
- Cleans text, converts ratings into integers and validates prices.
- Deduplicates records by product URL, reports malformed records and avoids repeated pages.
- Writes a CSV and summary JSON with average, minimum and maximum prices and rating and availability counts.
- Includes offline HTML fixtures and unit tests so the pipeline can be tested without a network connection.

```mermaid
flowchart TD
    A[Fetch catalogue HTML] --> B[Parse book cards]
    B --> C[Normalize and validate]
    C --> D[Remove duplicates]
    D --> E[Write CSV]
    D --> F[Write summary JSON]
```

## Requirements

- Python 3.10 or later
- Internet access for live extraction

Only the Python standard library is used. No installation of third-party packages is needed.

## Run the scraper

From the project folder:

```bash
python scraper.py --pages 3
```

This retrieves up to three catalogue pages, then writes `output/books.csv` and `output/books.summary.json`. The default delay between page requests is one second.

To specify a different CSV destination:

```bash
python scraper.py --pages 2 --output output/catalogue.csv
```

For an offline demonstration using illustrative fixtures:

```bash
python scraper.py --demo --pages 2
```

The offline mode is a test with sample data. It should not be described as a live scrape.

## Output schema

| Field | Description |
| --- | --- |
| `title` | Full book title |
| `price_gbp` | Clean price in British pounds |
| `rating` | Integer star rating from 1 to 5 |
| `availability` | Normalized stock status |
| `product_url` | Absolute product page URL |

## Project structure

```
book-catalog-scraper/
├── scraper.py
├── README.md
├── fixtures/
│   ├── page1.html
│   └── page2.html
├── sample_output/
│   ├── demo_books.csv
│   ├── demo_books.summary.json
│   ├── live_books.csv
│   └── live_books.summary.json
└── tests/
    └── test_scraper.py
```

## Test the project

```bash
python -m unittest discover -s tests -v
```

The six tests cover field extraction, pagination, duplicate handling, page limits, malformed records, empty pages and output validation.

## Verified live run

The live scraper was tested on 21 December 2026 with two catalogue pages.

| Measure | Result |
| --- | ---: |
| Pages processed | 2 |
| Unique books | 40 |
| Rejected records | 0 |
| Average price | £34.96 |
| Minimum price | £12.84 |
| Maximum price | £57.25 |

The live CSV and the corresponding JSON summary are available in `sample_output/`.

## Implementation decisions

- Python's `HTMLParser` processes tags and attributes without needing an extra dependency. Book cards are identified by their `product_pod` class.
- Whitespace is normalized, prices are represented using `Decimal` and the website's rating classes become integers.
- Page URLs are followed from the HTML, rather than assuming a page number or a fixed number of pages.
- The fetcher retries transient network failures, the scraper checks for circular pages and a set prevents duplicate product URLs.
- The summary provides descriptive statistics. This is a data collection and preprocessing project, not a trained machine learning model.

## Limitations

The parser targets the HTML structure of Books to Scrape, which is intended for scraping practice. If the page structure changes, the parser may need updating. The catalogue contains fictional/sample products and the prices are for demonstration. The scraper only accesses catalogue pages, uses a small default page limit and pauses between requests.

The `fixtures/` files and offline sample output contain intentionally illustrative records, not claims about the live catalogue.

The initial implementation was created with AI assistance. The included test commands and live output make its behaviour reproducible.
