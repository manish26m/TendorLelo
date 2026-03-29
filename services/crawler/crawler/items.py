import scrapy


class TenderItem(scrapy.Item):
    # ─── Identity ────────────────────────────────────────────────
    tender_id = scrapy.Field()
    source = scrapy.Field()          # "gem" | "cppp" | "maha" etc.
    source_url = scrapy.Field()
    scraped_at = scrapy.Field()

    # ─── Core Fields ─────────────────────────────────────────────
    title = scrapy.Field()
    authority = scrapy.Field()
    department = scrapy.Field()
    state = scrapy.Field()
    published_date = scrapy.Field()
    deadline = scrapy.Field()
    budget_raw = scrapy.Field()      # raw string: "₹5,00,000" or "50 Lakh"
    category = scrapy.Field()        # supply / works / service / consulting
    sector = scrapy.Field()
    location = scrapy.Field()
    eligibility = scrapy.Field()

    # ─── Documents ───────────────────────────────────────────────
    pdf_urls = scrapy.Field()        # list of PDF links
    raw_html = scrapy.Field()        # raw page html for re-extraction
    raw_text = scrapy.Field()        # plain text extracted

    # ─── Status ──────────────────────────────────────────────────
    status = scrapy.Field()          # "active" | "corrigendum" | "cancelled"
    corrigendum_count = scrapy.Field()


class VendorItem(scrapy.Item):
    vendor_name = scrapy.Field()
    website = scrapy.Field()
    scraped_at = scrapy.Field()
    raw_html = scrapy.Field()
    raw_text = scrapy.Field()
    source = scrapy.Field()


class PDFItem(scrapy.Item):
    pdf_url = scrapy.Field()
    source_tender_id = scrapy.Field()
    source = scrapy.Field()
    downloaded_at = scrapy.Field()
    file_content_b64 = scrapy.Field()   # base64 encoded bytes
