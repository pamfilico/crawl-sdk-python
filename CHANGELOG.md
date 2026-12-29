# Changelog

Versions are git tags (`vX.Y.Z`); install one with
`poetry add "git+https://github.com/pamfilico/crawl-sdk-python.git#vX.Y.Z"`. The version is also in
`pyproject.toml` and `crawl_sdk.__version__`: change all three together.

## v0.2.0

- `pulse()`: is the work moving (workers alive, what waits, what finished, webhooks not delivered).

## v0.1.0

- `CrawlService(api_url, api_key)`: `send_page_reads`, `send_homepage_crawls`, `send_items`, `works`, `ended_works_of_batch`, `work_by_key`, `providers`, `credits`.
- Every key already submitted (409) is returned as `{"refused": [...]}`, not raised.
