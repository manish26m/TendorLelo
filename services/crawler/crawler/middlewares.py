"""
Anti-bot middlewares: rotating user-agents, proxy rotation, smart retry.
"""
import random
import logging
from fake_useragent import UserAgent
from scrapy.exceptions import NotConfigured
from scrapy.downloadermiddlewares.retry import RetryMiddleware as _BaseRetry

logger = logging.getLogger(__name__)
_ua = UserAgent()


class RotatingUserAgentMiddleware:
    """Replaces the default UA with a randomized realistic one."""

    def process_request(self, request, spider):
        request.headers["User-Agent"] = _ua.random
        # Add realistic browser headers
        request.headers.setdefault(
            "Accept",
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        )
        request.headers.setdefault("Accept-Language", "en-IN,en;q=0.9,hi;q=0.8")
        request.headers.setdefault("DNT", "1")


class ProxyMiddleware:
    """Rotates through a list of proxies from settings."""

    def __init__(self, proxy_list: list[str]):
        if not proxy_list:
            raise NotConfigured("PROXY_LIST is empty — proxy middleware disabled")
        self.proxies = proxy_list
        logger.info(f"ProxyMiddleware initialized with {len(self.proxies)} proxies")

    @classmethod
    def from_crawler(cls, crawler):
        raw = crawler.settings.get("PROXY_LIST", "")
        proxies = [p.strip() for p in raw.split(",") if p.strip()]
        return cls(proxies)

    def process_request(self, request, spider):
        proxy = random.choice(self.proxies)
        request.meta["proxy"] = proxy
        logger.debug(f"Using proxy: {proxy} for {request.url}")


class RetryMiddleware(_BaseRetry):
    """Extended retry with jitter to avoid thundering herd."""

    def get_retry_request(self, request, reason, spider):
        retry = super().get_retry_request(request, reason=reason, spider=spider)
        if retry:
            jitter = random.uniform(1, 5)
            retry.meta["download_latency"] = jitter
            logger.warning(f"Retrying {request.url} after {jitter:.1f}s — reason: {reason}")
        return retry
