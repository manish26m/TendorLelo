"""
CPPP (Central Public Procurement Portal) Spider
URL: https://eprocure.gov.in/cppp/

Static HTML — uses plain Scrapy (no Playwright needed for listing pages).
"""
import logging
from datetime import datetime, timezone
from urllib.parse import urljoin

import scrapy

from crawler.items import TenderItem, PDFItem

logger = logging.getLogger(__name__)
CPPP_BASE = "https://eprocure.gov.in"
CPPP_LIST = "https://eprocure.gov.in/cppp/tendersallocated/cpppuid"


class CPPPSpider(scrapy.Spider):
    name = "cppp"
    allowed_domains = ["eprocure.gov.in"]
    MIN_BUDGET_INR = 500_000

    def start_requests(self):
        for page in range(1, 6):
            url = f"{CPPP_LIST}?page={page}"
            yield scrapy.Request(url, callback=self.parse_listing, meta={"page": page})

    def parse_listing(self, response):
        rows = response.css("table.list_table tr, tr.even, tr.odd")
        logger.info(f"Found {len(rows)} rows on CPPP page {response.meta['page']}")

        for row in rows:
            link = row.css("a::attr(href)").get()
            if not link or "tendersallocated" not in link:
                continue
            full_url = urljoin(CPPP_BASE, link)
            yield scrapy.Request(full_url, callback=self.parse_tender, errback=self.handle_error)

        # Follow next page
        next_page = response.css("a:contains('Next')::attr(href)").get()
        if next_page:
            yield scrapy.Request(urljoin(CPPP_BASE, next_page), callback=self.parse_listing,
                                 meta={"page": response.meta["page"] + 1})

    def parse_tender(self, response):
        def td(label: str) -> str:
            return (
                response.css(f"td:contains('{label}') + td::text").get() or ""
            ).strip()

        budget_raw = td("Tender Value") or td("Estimated Value") or td("EMD Amount")

        item = TenderItem(
            tender_id=td("Tender ID") or td("Tender Reference Number"),
            source="cppp",
            source_url=response.url,
            scraped_at=datetime.now(timezone.utc).isoformat(),
            title=response.css("h2.tender_title::text, .tender-title::text, h1::text").get("").strip(),
            authority=td("Organisation Name") or td("Ministry"),
            department=td("Organisation Name"),
            state=td("State"),
            published_date=td("Published Date") or td("Bid Opening Date"),
            deadline=td("Bid Submission Closing Date") or td("Closing Date"),
            budget_raw=budget_raw,
            category=td("Product Category"),
            eligibility=td("Eligibility"),
            location=td("Tender Location") or "Pan India",
            raw_text="\n".join(response.css("*::text").getall()),
            raw_html=response.text[:20000],
            status="active",
            corrigendum_count=0,
            pdf_urls=[
                urljoin(CPPP_BASE, href)
                for href in response.css("a[href$='.pdf']::attr(href)").getall()
            ],
        )
        yield item

        for pdf_url in (item.get("pdf_urls") or []):
            yield PDFItem(
                pdf_url=pdf_url,
                source_tender_id=item["tender_id"],
                source="cppp",
                downloaded_at=datetime.now(timezone.utc).isoformat(),
            )

    def handle_error(self, failure):
        logger.error(f"CPPP request failed: {failure.request.url} — {failure.value}")
