"""
GeM (Government e-Marketplace) Spider
URL: https://mkp.gem.gov.in/

Crawls tender listings, then follows individual tender pages.
Uses Playwright for JS-rendered pages.
"""
import re
import logging
from datetime import datetime, timezone
from urllib.parse import urljoin, urlencode

import scrapy
from scrapy_playwright.page import PageMethod

from crawler.items import TenderItem, PDFItem

logger = logging.getLogger(__name__)

GEM_BASE = "https://mkp.gem.gov.in"
GEM_BIDS_URL = "https://mkp.gem.gov.in/bids"


class GeMSpider(scrapy.Spider):
    name = "gem"
    allowed_domains = ["mkp.gem.gov.in", "gem.gov.in"]
    custom_settings = {
        "DOWNLOAD_HANDLERS": {
            "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
        }
    }

    # ─── Filters for high-value tenders only ──────────────────────
    MIN_BUDGET_INR = 500_000   # ₹5 lakh minimum

    def __init__(self, page: int = 1, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_page = int(page)

    def start_requests(self):
        """Start from the GeM bid listing page."""
        for page_num in range(self.start_page, self.start_page + 5):
            params = {"page": page_num, "bidStatus": "Active"}
            url = f"{GEM_BIDS_URL}?{urlencode(params)}"
            yield scrapy.Request(
                url,
                callback=self.parse_listing,
                meta={
                    "playwright": True,
                    "playwright_include_page": True,
                    "playwright_page_methods": [
                        PageMethod("wait_for_selector", "div.bid-card", timeout=15000),
                    ],
                    "page_num": page_num,
                },
                errback=self.handle_error,
            )

    async def parse_listing(self, response):
        """Parse the bid listing page and follow each bid detail."""
        page = response.meta.get("playwright_page")
        if page:
            await page.close()

        bid_links = response.css("a.bid-card-link::attr(href), a[href*='/bids/']::attr(href)").getall()
        logger.info(f"Found {len(bid_links)} bids on page {response.meta['page_num']}")

        for link in bid_links:
            full_url = urljoin(GEM_BASE, link)
            yield scrapy.Request(
                full_url,
                callback=self.parse_tender,
                meta={
                    "playwright": True,
                    "playwright_include_page": True,
                    "playwright_page_methods": [
                        PageMethod("wait_for_selector", "div.bid-detail", timeout=15000),
                    ],
                },
                errback=self.handle_error,
            )

    async def parse_tender(self, response):
        """Parse individual tender/bid detail page."""
        page = response.meta.get("playwright_page")
        if page:
            await page.close()

        def sel(css: str, default: str = "") -> str:
            return (response.css(css).get() or default).strip()

        def sel_all(css: str) -> list[str]:
            return [s.strip() for s in response.css(css).getall() if s.strip()]

        # ─ Extract raw budget and filter low-value tenders ─────────
        budget_raw = sel(
            "span.bid-value::text, td:contains('Estimated Value') + td::text, "
            ".estimated-value::text"
        )
        budget_inr = self._parse_budget(budget_raw)
        if budget_inr and budget_inr < self.MIN_BUDGET_INR:
            logger.debug(f"Skipping low-budget tender: ₹{budget_inr:,.0f} < ₹{self.MIN_BUDGET_INR:,.0f}")
            return

        tender_id = sel(
            "span.bid-id::text, td:contains('Bid Number') + td::text, .bid-number::text"
        ) or self._extract_id_from_url(response.url)

        item = TenderItem(
            tender_id=tender_id or response.url.split("/")[-1],
            source="gem",
            source_url=response.url,
            scraped_at=datetime.now(timezone.utc).isoformat(),
            title=sel("h1.bid-title::text, .bid-name::text, h1::text"),
            authority=sel("td:contains('Ministry') + td::text, .ministry::text"),
            department=sel("td:contains('Organisation') + td::text, .organisation::text"),
            state=sel("td:contains('State') + td::text, .state::text"),
            published_date=sel("td:contains('Published') + td::text, .publish-date::text"),
            deadline=sel(
                "td:contains('Bid End Date') + td::text, "
                "td:contains('Closing Date') + td::text, .bid-end-date::text"
            ),
            budget_raw=budget_raw,
            category=sel("td:contains('Category') + td::text, .category::text"),
            eligibility=sel("td:contains('Eligibility') + td::text, .eligibility::text"),
            location="Pan India",
            raw_text="\n".join(response.css("*::text").getall()),
            raw_html=response.text[:20000],   # cap to 20KB
            status="active",
            corrigendum_count=0,
            pdf_urls=sel_all("a[href$='.pdf']::attr(href)"),
        )

        yield item

        # ─ Also queue PDF downloads ─────────────────────────────────
        for pdf_url in (item.get("pdf_urls") or []):
            full_pdf = urljoin(GEM_BASE, pdf_url)
            yield PDFItem(
                pdf_url=full_pdf,
                source_tender_id=tender_id,
                source="gem",
                downloaded_at=datetime.now(timezone.utc).isoformat(),
            )

    # ─── Helpers ─────────────────────────────────────────────────

    def _parse_budget(self, raw: str) -> float | None:
        """Convert '₹5,00,000' or '50 Lakh' or '2 Cr' to float INR."""
        if not raw:
            return None
        raw = raw.replace(",", "").replace("₹", "").replace("INR", "").strip()
        multipliers = {"lakh": 100_000, "lac": 100_000, "crore": 10_000_000, "cr": 10_000_000}
        for word, mult in multipliers.items():
            match = re.search(rf"([\d.]+)\s*{word}", raw, re.IGNORECASE)
            if match:
                return float(match.group(1)) * mult
        numbers = re.findall(r"[\d.]+", raw)
        return float(numbers[0]) if numbers else None

    def _extract_id_from_url(self, url: str) -> str:
        parts = url.rstrip("/").split("/")
        return parts[-1] if parts else ""

    def handle_error(self, failure):
        logger.error(f"Request failed: {failure.request.url} — {failure.value}")
