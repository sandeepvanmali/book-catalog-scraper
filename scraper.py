"""Extract a book catalogue into clean CSV and basic descriptive statistics."""

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from http.client import IncompleteRead

START_URL = "https://books.toscrape.com/"
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
CSV_FIELDS = ["title", "price_gbp", "rating", "availability", "product_url"]
ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Book:
    title: str
    price_gbp: str
    rating: int
    availability: str
    product_url: str


def clean_text(value):
    """Collapse indentation and repeated spaces in HTML text."""
    return " ".join(value.split())


class CatalogueParser(HTMLParser):
    """Read book cards and the next-page link from the catalogue HTML."""

    def __init__(self, page_url):
        super().__init__(convert_charrefs=True)
        self.page_url = page_url
        self.books = []
        self.rejected = []
        self.next_url = None
        self._book = None
        self._in_title = False
        self._in_next = False
        self._capture = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        if tag == "article" and "product_pod" in classes:
            self._book = {}
        elif self._book is not None:
            if tag == "h3":
                self._in_title = True
            elif tag == "a" and self._in_title:
                self._book["title"] = attrs.get("title", "")
                self._book["href"] = attrs.get("href", "")
            elif tag == "p":
                if "star-rating" in classes:
                    self._book["rating"] = next(
                        (RATINGS[name] for name in classes if name in RATINGS), None
                    )
                elif "price_color" in classes:
                    self._capture = "price"
                    self._text = []
                elif "availability" in classes:
                    self._capture = "availability"
                    self._text = []

        if tag == "li" and "next" in classes:
            self._in_next = True
        elif tag == "a" and self._in_next and attrs.get("href"):
            self.next_url = urljoin(self.page_url, attrs["href"])

    def handle_data(self, data):
        if self._capture is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "h3":
            self._in_title = False
        elif tag == "li":
            self._in_next = False
        elif tag == "p" and self._capture and self._book is not None:
            self._book[self._capture] = clean_text("".join(self._text))
            self._capture = None
            self._text = []
        elif tag == "article" and self._book is not None:
            try:
                self.books.append(self._normalize(self._book))
            except (ValueError, InvalidOperation, KeyError) as exc:
                self.rejected.append(f"{self._book.get('title', 'Untitled')}: {exc}")
            finally:
                self._book = None
                self._in_title = False
                self._capture = None
                self._text = []

    def _normalize(self, card):
        title = clean_text(card["title"])
        raw_price = card["price"]
        if not re.fullmatch(r"£\s*\d+(\.\d{2})", raw_price):
            raise ValueError("invalid GBP price")
        price = Decimal(raw_price.replace("£", "").strip())
        rating = card["rating"]
        availability = clean_text(card["availability"])
        href = card["href"]
        if not title or not href or not availability or rating not in RATINGS.values():
            raise ValueError("missing title, URL, rating or availability")
        url = urljoin(self.page_url, href)
        if urlparse(url).scheme not in ("http", "https"):
            raise ValueError("invalid product URL")
        return Book(title, f"{price:.2f}", rating, availability, url)


def extract_books(html, page_url):
    parser = CatalogueParser(page_url)
    parser.feed(html)
    parser.close()
    return parser.books, parser.next_url, parser.rejected


def fetch_page(url, timeout=30, attempts=3):
    """Fetch a practice-site page, retrying temporary network errors."""
    request = Request(url, headers={"User-Agent": "BookCatalogueLearningProject/1.0"})
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=timeout) as response:
                encoding = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(encoding, errors="replace")
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
        except (URLError, TimeoutError, IncompleteRead):
            if attempt == attempts - 1:
                raise
        time.sleep(2 ** attempt)


def scrape(fetcher, max_pages=3, delay=1.0, start_url=START_URL):
    """Follow pagination, validate each record and remove duplicate product URLs."""
    if max_pages < 1:
        raise ValueError("max_pages must be at least 1")
    if delay < 0:
        raise ValueError("delay must not be negative")
    books = []
    seen_products = set()
    visited = set()
    rejected = []
    page_url = start_url
    while page_url and len(visited) < max_pages:
        if page_url in visited:
            break
        if urlparse(page_url).netloc != urlparse(start_url).netloc:
            raise ValueError("pagination attempted to leave the practice site")
        if visited and delay:
            time.sleep(delay)
        page_books, next_url, page_rejected = extract_books(fetcher(page_url), page_url)
        if not page_books:
            raise ValueError(f"No valid catalogue records on {page_url}")
        for book in page_books:
            if book.product_url not in seen_products:
                seen_products.add(book.product_url)
                books.append(book)
        rejected.extend(page_rejected)
        visited.add(page_url)
        page_url = next_url
    return books, len(visited), rejected


def build_summary(books, pages, rejected, source):
    prices = [Decimal(book.price_gbp) for book in books]
    return {
        "source": source,
        "pages_processed": pages,
        "unique_books": len(books),
        "rejected_records": len(rejected),
        "average_price_gbp": f"{sum(prices) / len(prices):.2f}" if prices else None,
        "lowest_price_gbp": f"{min(prices):.2f}" if prices else None,
        "highest_price_gbp": f"{max(prices):.2f}" if prices else None,
        "rating_counts": {str(r): n for r, n in sorted(Counter(b.rating for b in books).items())},
        "availability_counts": dict(sorted(Counter(b.availability for b in books).items())),
    }


def write_outputs(books, summary, output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(asdict(book) for book in books)
    summary_path = output.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary_path


def demo_fetcher(url):
    fixtures = {
        START_URL: ROOT / "fixtures" / "page1.html",
        urljoin(START_URL, "catalogue/page-2.html"): ROOT / "fixtures" / "page2.html",
    }
    if url not in fixtures:
        raise ValueError(f"No demo page for {url}")
    return fixtures[url].read_text(encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=3, help="maximum catalogue pages")
    parser.add_argument("--output", type=Path, help="destination CSV filename")
    parser.add_argument("--demo", action="store_true", help="use offline illustrative fixtures")
    args = parser.parse_args()
    if args.pages < 1 or args.pages > 50:
        parser.error("--pages must be between 1 and 50")
    if args.demo:
        fetcher, delay, source = demo_fetcher, 0, "offline illustrative fixtures"
        output = args.output or ROOT / "output" / "books_demo.csv"
    else:
        fetcher, delay, source = fetch_page, 1.0, START_URL
        output = args.output or ROOT / "output" / "books.csv"
    try:
        books, pages, rejected = scrape(fetcher, args.pages, delay)
        summary = build_summary(books, pages, rejected, source)
        summary_path = write_outputs(books, summary, output)
    except (OSError, ValueError, IncompleteRead) as exc:
        print(f"Extraction failed: {exc}", file=sys.stderr)
        return 1
    for message in rejected:
        print(f"Rejected: {message}", file=sys.stderr)
    print(f"Extracted {len(books)} unique books from {pages} page(s).")
    print(f"CSV: {output}\nSummary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
