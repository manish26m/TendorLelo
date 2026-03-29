import os
from dotenv import load_dotenv

load_dotenv()

BOT_NAME = "tendorlelo"
SPIDER_MODULES = ["crawler.spiders"]
NEWSPIDER_MODULE = "crawler.spiders"

# ─── Performance ──────────────────────────────────────────────────
CONCURRENT_REQUESTS = int(os.getenv("CRAWLER_CONCURRENT_REQUESTS", 8))
CONCURRENT_REQUESTS_PER_DOMAIN = 2
DOWNLOAD_DELAY = float(os.getenv("CRAWLER_DOWNLOAD_DELAY", 3))
RANDOMIZE_DOWNLOAD_DELAY = True   # random between 0.5x – 1.5x of DOWNLOAD_DELAY
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 2
AUTOTHROTTLE_MAX_DELAY = 30
AUTOTHROTTLE_TARGET_CONCURRENCY = 2.0

# ─── Anti-bot ─────────────────────────────────────────────────────
DOWNLOADER_MIDDLEWARES = {
    "scrapy.downloadermiddlewares.useragent.UserAgentMiddleware": None,
    "crawler.middlewares.RotatingUserAgentMiddleware": 400,
    "crawler.middlewares.ProxyMiddleware": 410,
    "crawler.middlewares.RetryMiddleware": 550,
    "scrapy.downloadermiddlewares.retry.RetryMiddleware": None,
    "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler": 800,
}

PLAYWRIGHT_BROWSER_TYPE = "chromium"
PLAYWRIGHT_LAUNCH_OPTIONS = {
    "headless": True,
    "args": [
        "--no-sandbox",
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
    ],
}

# ─── Retry ────────────────────────────────────────────────────────
RETRY_ENABLED = True
RETRY_TIMES = 3
RETRY_HTTP_CODES = [429, 500, 502, 503, 504, 522, 524, 408]

# ─── Pipelines ────────────────────────────────────────────────────
ITEM_PIPELINES = {
    "crawler.pipelines.ValidationPipeline": 100,
    "crawler.pipelines.DeduplicationPipeline": 200,
    "crawler.pipelines.KafkaProducerPipeline": 300,
}

# ─── Feeds & Storage ─────────────────────────────────────────────
FEEDS = {}   # Not saving to files; everything goes to Kafka

# ─── Logging ─────────────────────────────────────────────────────
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s [%(name)s] %(levelname)s: %(message)s"

# ─── Politeness ───────────────────────────────────────────────────
ROBOTSTXT_OBEY = False          # govt portals often block scrapy in robots.txt
COOKIES_ENABLED = True
DOWNLOAD_TIMEOUT = 30

# ─── Playwright handler ───────────────────────────────────────────
DOWNLOAD_HANDLERS = {
    "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
    "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
}
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
