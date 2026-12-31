"""The SDK against a fake service: no network. Each test replaces requests.get / requests.post with what the service
answers (shapes from the service's docs)."""
import pytest

import crawl_sdk.client as client_module
from crawl_sdk import CrawlService, CrawlServiceError


class Answer:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
        self.text = str(body)

    def json(self):
        return self._body


@pytest.fixture
def calls(monkeypatch):
    """Records every call; the test sets ``calls.answer`` to what the service says."""
    class Calls(list):
        answer = Answer(200, {})

    seen = Calls()

    def post(url, json=None, params=None, headers=None, timeout=None):
        seen.append(("POST", url, json if params is None else params, headers))
        return seen.answer

    def get(url, params=None, headers=None, timeout=None):
        seen.append(("GET", url, params, headers))
        return seen.answer

    monkeypatch.setattr(client_module.requests, "post", post)
    monkeypatch.setattr(client_module.requests, "get", get)
    return seen


def test_send_items_posts_one_batch_with_the_key(calls):
    calls.answer = Answer(202, {"batch_id": "b1", "refused": []})
    service = CrawlService("https://api.example.test/", "crawl_test")
    items = [{"key": "row-1", "input": {"text": "hello"}, "metadata": {"row_id": 1}}]

    receipt = service.send_items("echo", "echo", items, "client-1", "https://me.example/hooks")

    assert receipt["batch_id"] == "b1"
    method, url, body, headers = calls[0]
    assert (method, url) == ("POST", "https://api.example.test/batches")
    assert body["provider"] == "echo" and body["kind"] == "echo" and body["items"] == items
    assert "options" not in body
    assert headers == {"Authorization": "Bearer crawl_test"}


def test_every_key_already_sent_is_an_answer_not_an_error(calls):
    refused = [{"key": "row-1", "reason": "already_submitted", "state": "done"}]
    calls.answer = Answer(409, {"detail": {"refused": refused}})
    assert CrawlService("https://s", "crawl_test").send_items("echo", "echo", [], "u", "https://h") == {"refused": refused}


def test_work_by_key_prefers_the_work_still_alive(calls):
    calls.answer = Answer(200, {"works": [{"work_id": "old", "state": "failed"}, {"work_id": "new", "state": "running"}]})
    assert CrawlService("https://s", "crawl_test").work_by_key("row-1")["work_id"] == "new"
    assert calls[0][2] == {"key": "row-1"}


def test_work_by_key_never_sent(calls):
    calls.answer = Answer(200, {"works": []})
    assert CrawlService("https://s", "crawl_test").work_by_key("row-9") is None


def test_no_key_says_so_before_any_call(calls):
    with pytest.raises(CrawlServiceError, match="no key"):
        CrawlService("https://s", None).work_by_key("row-1")
    assert calls == []


def test_a_refused_request_raises_with_the_status(calls):
    calls.answer = Answer(401, {"detail": "a valid key is required"})
    with pytest.raises(CrawlServiceError, match="HTTP 401"):
        CrawlService("https://s", "crawl_wrong").works(state="done")


def test_pulse_asks_the_service(calls):
    calls.answer = Answer(200, {"turn": "production", "workers": []})
    assert CrawlService("https://api.example.test", "crawl_test").pulse()["turn"] == "production"
    assert calls[0][:2] == ("GET", "https://api.example.test/pulse")
    assert calls[0][3] == {"Authorization": "Bearer crawl_test"}


def test_only_what_differs_is_sent_for_a_site(calls):
    calls.answer = Answer(202, {"batch_id": "b1"})
    service = CrawlService("https://s", "crawl_test")
    service.send_site_crawls([{"key": "k", "url": "https://x.test"}], "u", "https://h", with_text=True)
    assert calls[0][2]["kind"] == "crawl_site" and calls[0][2]["options"] == {"with_text": True}
    service.send_site_crawls([{"key": "k", "url": "https://x.test"}], "u", "https://h", use_sitemap=False, one_language=False)
    assert calls[1][2]["options"] == {"use_sitemap": False, "one_language": False}


def test_sitemap_reads(calls):
    calls.answer = Answer(202, {"batch_id": "b1"})
    reads = [{"key": "a", "url": "https://x.test"}, {"key": "b", "website_id": "w-1", "url": "https://y.test", "metadata": {"n": 1}}]
    CrawlService("https://s", "crawl_test").send_sitemap_reads(reads, "u", "https://h", max_addresses=100)
    body = calls[0][2]
    assert (body["provider"], body["kind"], body["options"]) == ("crawlfast", "read_sitemap", {"max_addresses": 100})
    assert body["items"] == [{"key": "a", "input": {"url": "https://x.test"}, "metadata": {}},
                             {"key": "b", "input": {"url": "https://y.test", "website_id": "w-1"}, "metadata": {"n": 1}}]


def test_what_waits(calls):
    calls.answer = Answer(200, {"works": [], "total": 0, "page": 1, "page_size": 25})
    service = CrawlService("https://s", "crawl_test")
    assert service.waiting_works(user_id="c-1", kind="crawl_site", search="x.test")["total"] == 0
    assert calls[0][:2] == ("GET", "https://s/works/waiting")
    assert calls[0][2] == {"user_id": "c-1", "kind": "crawl_site", "search": "x.test", "page": 1, "page_size": 25}
    service.waiting_works(held=True)
    assert calls[1][2] == {"held": "true", "page": 1, "page_size": 25}


def test_trying_a_held_website_now_or_stopping_it(calls):
    calls.answer = Answer(200, {"work_id": "w", "outcome": "stopped", "works": 2})
    service = CrawlService("https://s", "crawl_test")
    assert service.stop_work("w", user_id="c-1")["works"] == 2 and service.try_work_now("w")
    assert [call[1:3] for call in calls] == [("https://s/works/w/stop", {"user_id": "c-1"}), ("https://s/works/w/now", None)]
    calls.answer = Answer(404, {"detail": "no such work"})
    with pytest.raises(CrawlServiceError) as refused:
        service.stop_work("w")
    assert refused.value.status == 404
