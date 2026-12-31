# Changelog

Versions are git tags (`vX.Y.Z`); install one with
`poetry add "git+https://github.com/pamfilico/crawl-sdk-python.git#vX.Y.Z"`. The version is also in
`pyproject.toml` and `crawl_sdk.__version__`: change all three together.

## v0.6.1

- `waiting_works(...)`: what is not answered yet, filtered, a page at a time, with the total and the counts per state; `held=True` only the
  crawls that stand still. A website asked for twice is listed once.
- `try_work_now(work_id)` and `stop_work(work_id)`: a crawl that stands still goes on now, or is not tried any more.
- A held work's `waits_for` also says `tries`, `tried_at` and `http_status`.

## v0.5.0

- `send_page_reads` also asks for `metadata` (titles, descriptions, headings, structured data) and `socials` (the social
  accounts a website links to).

## v0.4.1

- `send_sitemap_reads`: a website's sitemap and the languages it is in; nothing is crawled.
- `send_site_crawls` reads the sitemap too and stays in one language, English when there is one. Off with
  `use_sitemap=False`, `one_language=False`. Results also carry `locales`, `locale_kept` and `sitemap`.

## v0.3.0

- `send_site_crawls`: whole websites. `with_text` on both crawls: the words on each page. Page read `text`.

## v0.2.0

- `pulse()`: is the work moving (workers alive, what waits, what finished, webhooks not delivered).

## v0.1.0

- `CrawlService(api_url, api_key)`: `send_page_reads`, `send_homepage_crawls`, `send_items`, `works`, `ended_works_of_batch`, `work_by_key`, `providers`, `credits`.
- Every key already submitted (409) is returned as `{"refused": [...]}`, not raised.
