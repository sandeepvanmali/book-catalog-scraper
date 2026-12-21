import csv
import json
import tempfile
import unittest
from pathlib import Path
from scraper import START_URL, build_summary, demo_fetcher, extract_books, scrape, write_outputs


class TestCatalogueScraper(unittest.TestCase):
    def test_parse_fields_and_next_link(self):
        books, next_url, rejected = extract_books(demo_fetcher(START_URL), START_URL)
        self.assertEqual(len(books), 2)
        self.assertEqual(books[0].title, "Data Pipelines & Testing")
        self.assertEqual(books[0].price_gbp, "24.50")
        self.assertEqual(books[0].rating, 4)
        self.assertEqual(books[0].availability, "In stock")
        self.assertEqual(next_url, START_URL + "catalogue/page-2.html")
        self.assertFalse(rejected)

    def test_pagination_and_duplicate_removal(self):
        books, pages, rejected = scrape(demo_fetcher, max_pages=2, delay=0)
        self.assertEqual(pages, 2)
        self.assertEqual(len(books), 3)
        self.assertEqual(len({b.product_url for b in books}), 3)
        self.assertFalse(rejected)

    def test_page_limit(self):
        books, pages, _ = scrape(demo_fetcher, max_pages=1, delay=0)
        self.assertEqual((len(books), pages), (2, 1))

    def test_invalid_record_is_rejected(self):
        html = demo_fetcher(START_URL).replace("£24.50", "invalid")
        books, _, rejected = extract_books(html, START_URL)
        self.assertEqual(len(books), 1)
        self.assertEqual(len(rejected), 1)

    def test_rejects_empty_catalogue(self):
        with self.assertRaises(ValueError):
            scrape(lambda _: "<html></html>", delay=0)

    def test_summary_and_csv_roundtrip(self):
        books, pages, rejected = scrape(demo_fetcher, max_pages=2, delay=0)
        summary = build_summary(books, pages, rejected, source="test fixture")
        self.assertEqual(summary["average_price_gbp"], "24.92")
        self.assertEqual(summary["lowest_price_gbp"], "18.25")
        self.assertEqual(summary["availability_counts"], {"In stock": 2, "Out of stock": 1})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "books.csv"
            json_path = write_outputs(books, summary, path)
            with path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0]["price_gbp"], "24.50")
            self.assertEqual(json.loads(json_path.read_text()), summary)


if __name__ == "__main__":
    unittest.main()
