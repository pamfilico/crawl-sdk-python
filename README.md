# crawl-sdk-python

Python SDK for a batches service: send items, get a receipt at once, results come back by webhook. Each item key is
run once. The service holds the providers' keys and spends their credits; your app holds only its own key (`crawl_…`).
The SDK has no address of its own: you give it the address of the install you use.

- [Overview](#overview)
- [Install](#install)
- [Keys](#keys)
- [Quickstart](#quickstart)
- [Send items](#send-items)
- [Item keys: run once](#item-keys-run-once)
- [The webhook](#the-webhook)
- [Find works](#find-works)
- [Providers and credits](#providers-and-credits)
- [Errors](#errors)
- [Versions](#versions)

## Overview

```mermaid
sequenceDiagram
  participant A as Your app
  participant S as The service
  participant P as Provider
  A->>S: send_items(provider, kind, items)
  S-->>A: receipt at once (accepted, refused per key)
  S->>P: each item
  P-->>S: result
  S->>A: webhook to callback_url (item.done … batch.ended)
  A->>S: work_by_key(key): read the result before saving it
```

Your app hands items over and gets an answer at once. The work happens after the answer; each item comes back on its
own, as it finishes.

## Install

```bash
poetry add "git+https://github.com/pamfilico/crawl-sdk-python.git#v0.1.0"
```

Python 3.10+, one dependency (`requests`).

## Keys

The operator of the service gives you an account key; with it you make an app, and the app's environment key
(`crawl_…`, scopes `batches:read`, `batches:write`, `usage:read`) is the one the SDK uses. The account key cannot send
items (403). Keep the key in your settings, never in code.

```python
from crawl_sdk import CrawlService

service = CrawlService(api_url="https://<your service>", api_key=settings.service_key)
```

## Quickstart

```python
receipt = service.send_items(
    "echo", "echo",                                    # the free provider every install has, for trying
    [{"key": "row-1", "input": {"text": "hello"}, "metadata": {"row_id": 1}}],
    user_id="client-42",
    callback_url="https://you.example/webhooks/service",
)
receipt["refused"]          # [] : every item was accepted

work = service.work_by_key("row-1")
work["state"]               # "queued" → "running" → "done"
work["result"]              # {"echo": {"text": "hello"}}
work["metadata"]            # {"row_id": 1}: yours, returned as sent
```

## Send items

`send_items(provider, kind, items, user_id, callback_url, options=None)`

| Argument | Rule |
|---|---|
| `provider`, `kind` | what runs the items: see `providers()` |
| `items[].key` | your id for the item, up to 300 characters. Run once: see below |
| `items[].input` | what the provider needs (an object) |
| `items[].metadata` | your own object: your ids. Never read by the service; returned with the result |
| `user_id` | your user or tenant the work is for: on every webhook, and a key for usage |
| `callback_url` | where the webhooks go |
| `options` | the provider's options for the whole call |

The answer is the receipt, returned before anything runs. Keys it did not take are in `receipt["refused"]` with their
reason; the rest goes ahead.

| Reason | When |
|---|---|
| `no_key` / `key_too_long` | no key, or more than 300 characters |
| `twice_in_batch` | the same key twice in one call: the second is refused |
| `input_is_not_an_object` / `metadata_is_not_an_object` | wrong type |
| `already_submitted` | the key was sent before and is waiting, running or done; comes with its `work_id` and `state` |

When every key was already submitted the service answers 409; the SDK returns that as `{"refused": [...]}`, not an
error: ask `work_by_key` for those results.

### Page reads, crawls and sitemaps

| Method | Each item | Provider kind |
|---|---|---|
| `send_page_reads(what, reads, user_id, callback_url)` | `{"key", "website_id", "url", "metadata"}`; `what`: `emails`, `phones`, `logos`, `cms`, `text`, `metadata` or `socials` | `crawlfast`, `read_<what>` |
| `send_homepage_crawls(crawls, user_id, callback_url, recrawl=False, with_text=False)` | `{"key", "url", "metadata"}` | `crawlfast`, `crawl_homepage` |
| `send_site_crawls(crawls, user_id, callback_url, recrawl=False, with_text=False, max_pages=None, use_sitemap=True, one_language=True)` | `{"key", "url", "metadata"}` | `crawlfast`, `crawl_site` |
| `send_sitemap_reads(reads, user_id, callback_url, max_addresses=None)` | `{"key", "url" and/or "website_id", "metadata"}` | `crawlfast`, `read_sitemap` |

A whole-website crawl reads the addresses the sitemap names as well as the links, the most useful pages first, and of a
page in several languages only one: English when there is one, else the website's own language. Its result says
`locales`, `locale_kept` and `sitemap` (the numbers, or `null`). `send_sitemap_reads` crawls nothing: it lists the
addresses, each with its `locale` and whether it is the one `kept`.

`ended_works_of_batch(batch_id)` reads every done or failed work of a batch, 1000 a call.

## Item keys: run once

A provider call costs money, and an app that retries after a timeout cannot tell whether the first call got in. So
the service refuses a key it already has:

| The key was sent before and its work is… | A new item with that key is… |
|---|---|
| queued, running, retrying or done | refused: `already_submitted` |
| failed | accepted (send it again to try again) |
| never seen | accepted |

## The webhook

The service posts to your `callback_url` about every 10 seconds while items finish, one post carrying every event
since the last:

```json
{"batch_id": "8132…", "event_id": "67c2…", "user_id": "client-42",
 "events": [
   {"kind": "item.done", "work_id": "bcde…", "key": "row-1", "metadata": {"row_id": 1},
    "state": "done", "units": 1, "result": {"echo": {"text": "hello"}}},
   {"kind": "batch.ended", "counts": {"done": 1, "failed": 0}}
 ]}
```

**The webhook is not signed.** Treat it as a nudge: take the keys from it, keep the ones you sent, and read each with
`work_by_key` before saving anything.

```python
def receive(body):
    for event in body.get("events", []):
        if event.get("kind") in ("item.done", "item.failed") and is_mine(event.get("key")):
            work = service.work_by_key(event["key"])         # the truth, asked with your key
            if work and work["state"] == "done":
                save(work["metadata"], work["result"])
            elif work and work["state"] == "failed":
                mark_failed(work["metadata"], work.get("reason"))
    return 200          # answer within 10 seconds; save in a background job if it takes longer
```

Answer 2xx within 10 seconds; anything else is tried again for 24 hours. The same event can arrive twice: the key
makes saving it twice harmless. No webhook at all (your app cannot be reached)? Ask `work_by_key` for the keys you
sent a while ago: same answer.

## Find works

`works(**filters)`: one page of works.

| Filter | Example |
|---|---|
| `state` | `"done,failed"` |
| `provider`, `kind` | `"echo"` |
| `key` | `"row-1"` |
| `user_id` | `"client-42"` |
| `metadata` | `{"row_id": 1}` (matched by containment) |
| `limit`, `after` | paging: pass the last `work_id` as `after` |

## Providers and credits

`providers()`: every provider, its kinds, and whether it is paused. `credits(provider)`: that provider's balance,
asked now.

## Is the work moving?

`pulse()` answers with totals of the whole service: the workers seen in the last 90 seconds, what waits and since when,
what finished in the last hour, webhooks that could not be delivered, and paused providers. `health` only says the API
is up. Send a free `echo` item with `user_id` `"pulse"` now and then: it is counted apart, under `test`, and deleted
after a day.

## Errors

Every failure is an `CrawlServiceError` with the HTTP status and the service's words:

| Raised when | Example |
|---|---|
| no key given | `no key for the service` (before any call) |
| a wrong key | `GET /works: HTTP 401: …` |
| the account key used to send items | `POST /batches: HTTP 403: …` |
| every item refused for a reason other than `already_submitted` | `POST /batches: HTTP 400: …` |

## Versions

Releases are tags (`vX.Y.Z`); see [CHANGELOG.md](CHANGELOG.md). Pin one in your install line.

## Develop

```bash
make test        # no network: requests is replaced by a fake service
```
