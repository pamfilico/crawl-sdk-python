"""The crawl service's Python SDK: hand it batches of crawl work (crawlfast reads saved pages, crawls homepages), read
each work's result back."""
from crawl_sdk.client import PAGE_READS, CrawlService, CrawlServiceError

__all__ = ["PAGE_READS", "CrawlService", "CrawlServiceError"]
__version__ = "0.4.1"
