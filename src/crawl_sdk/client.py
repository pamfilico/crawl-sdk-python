"""The crawl service's SDK: hand it batches of crawl work, read each work's result back. Plain HTTP over ``requests``.

    client = CrawlService(api_url="https://<your crawl service>", api_key="crawl_…")
    client.send_page_reads(what, reads, user_id, callback_url)   crawlfast reads saved pages: emails, phones, logos, cms
    client.send_homepage_crawls(crawls, user_id, callback_url)   crawlfast crawls homepages
    client.send_items(provider, kind, items, user_id, callback_url, options=None)   answered at once, per key
    client.work_by_key(key)                                    what the service knows of one key now, or None
    client.works(**filters)                                    works by state, kind, key, metadata (one page)
    client.providers()                                         the providers and kinds the service offers
    client.credits(provider)                                   a provider's balance, asked now

Why an SDK with its own address and key: the service can be installed anywhere, so the SDK knows no address of its
own. A caller builds one client from its own settings and passes nothing else.

Making a service's own SDK from this template: scripts/rename-service (README, "Make a service's SDK").
Does NOT save anything: it only asks.
"""
from __future__ import annotations

import json

import requests

#: Seconds per call: the service answers at once (the work happens after the answer)
TIMEOUT = 20


#: What crawlfast can read from a website's saved pages (the provider "crawlfast", kinds "read_<what>")
PAGE_READS = ("emails", "phones", "logos", "cms")


class CrawlServiceError(Exception):
    """The service could not be asked, or refused the request as a whole."""


class CrawlService:
    def __init__(self, api_url: str, api_key: str | None, timeout: float = TIMEOUT):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def _headers(self) -> dict:
        if not self.api_key:
            raise CrawlServiceError("no key for the service")
        return {"Authorization": f"Bearer {self.api_key}"}

    def _get(self, path: str, params: dict | None = None):
        response = requests.get(f"{self.api_url}{path}", params=params, headers=self._headers(), timeout=self.timeout)
        if response.status_code != 200:
            raise CrawlServiceError(f"GET {path}: HTTP {response.status_code}: {response.text[:300]}")
        return response.json()

    def send_items(self, provider: str, kind: str, items: list[dict], user_id: str, callback_url: str,
                   options: dict | None = None) -> dict:
        """Post items for ``provider``/``kind``. Each item: {"key", "input", "metadata"}. Returns the receipt; refused
        keys are in receipt["refused"] with their reason.

        Every key already submitted (409) is not an error: the answer is {"refused": [...]} and the caller asks for
        those keys' results. Example refusal: {"key": "row-1", "reason": "already_submitted", "state": "done"}.
        """
        body = {"user_id": user_id, "callback_url": callback_url, "provider": provider, "kind": kind, "items": items}
        if options:
            body["options"] = options
        response = requests.post(f"{self.api_url}/batches", json=body, headers=self._headers(), timeout=self.timeout)
        if response.status_code == 202:
            return response.json()
        if response.status_code == 409:
            return {"refused": response.json().get("detail", {}).get("refused", [])}
        raise CrawlServiceError(f"POST /batches: HTTP {response.status_code}: {response.text[:300]}")

    def send_page_reads(self, what: str, reads: list[dict], user_id: str, callback_url: str) -> dict:
        """Ask crawlfast, through the service, to read what is on websites' saved pages: kind "read_<what>" of the
        provider "crawlfast". ``what``: one of PAGE_READS. Each read: {"key", "website_id", "url", "metadata"}; the
        work's result is crawlfast's answer for that website. Nothing is crawled.
        Example: send_page_reads("logos", [{"key": "logos:lead-7", "website_id": "…", "url": "https://example.test"}],
        "client-42", "https://<you>/webhooks/crawl") -> {"batch_id": "…", "refused": []}"""
        if what not in PAGE_READS:
            raise CrawlServiceError(f"what is one of {', '.join(PAGE_READS)}")
        items = [{"key": read["key"], "input": {"website_id": read["website_id"], "url": read.get("url") or ""},
                  "metadata": read.get("metadata") or {}} for read in reads]
        return self.send_items("crawlfast", f"read_{what}", items, user_id, callback_url)

    def send_homepage_crawls(self, crawls: list[dict], user_id: str, callback_url: str = "",
                             recrawl: bool = False) -> dict:
        """Ask crawlfast, through the service, to crawl homepages: kind "crawl_homepage" of the provider "crawlfast".
        Each crawl: {"key", "url", "metadata"}. ``recrawl``: crawl again an address the service crawled before."""
        items = [{"key": crawl["key"], "input": {"url": crawl["url"]}, "metadata": crawl.get("metadata") or {}}
                 for crawl in crawls]
        return self.send_items("crawlfast", "crawl_homepage", items, user_id, callback_url,
                               options={"recrawl": True} if recrawl else None)

    def works(self, **filters) -> list[dict]:
        """One page of works. Filters: state ("done,failed"), provider, kind, key, user_id, metadata (a dict, matched
        by containment), limit, after."""
        params = {name: value for name, value in filters.items() if value is not None}
        if isinstance(params.get("metadata"), dict):
            params["metadata"] = json.dumps(params["metadata"])
        return self._get("/works", params).get("works") or []

    def ended_works_of_batch(self, batch_id: str) -> list[dict]:
        """Every work of the batch that is done or failed, read 1000 a call. What a webhook's keys are collected from:
        one call for a thousand, instead of one per key. Example: [{"key": "row-1", "state": "done", "result": {…}}]."""
        ended, after = [], None
        while True:
            params = {"batch_id": batch_id, "state": "done,failed", "limit": 1000}
            if after:
                params["after"] = after
            page = self._get("/works", params)
            ended += page.get("works") or []
            after = page.get("next_after")
            if not after:
                return ended

    def work_by_key(self, key: str) -> dict | None:
        """The service's work for this key as it is now, or None (never sent). A key that failed and was sent again
        has two works: the one still alive wins, else the last. Example: {"state": "running", "retries": 1, …}."""
        found = self.works(key=key)
        if not found:
            return None
        alive = [work for work in found if work.get("state") != "failed"]
        return (alive or found)[-1]

    def providers(self) -> list[dict]:
        """The providers and their kinds, and whether each is paused. Example: [{"key": "echo", "kinds": ["echo"],
        "paused": false, …}]."""
        return self._get("/providers")

    def credits(self, provider: str) -> dict:
        """A provider's balance, asked now."""
        return self._get(f"/providers/{provider}/credits")

    def pulse(self) -> dict:
        """Is the work moving? Totals of the whole service: ``turn`` (whose workers take the work), ``workers`` seen in
        the last 90 s, ``works`` (waiting, oldest_waiting_at, running, done_last_hour, failed_last_hour,
        last_finished_at, …), ``webhooks`` not delivered, ``paused_providers``, and ``test`` (works sent with
        user_id "pulse", counted apart and deleted after a day)."""
        return self._get("/pulse")
