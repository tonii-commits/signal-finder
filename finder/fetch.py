"""Download a company's public web pages, politely.

Rules this file enforces:
- obey robots.txt
- one honest user agent, a short timeout, a size cap, and a pause between requests
- a failed site returns a reason. It never crashes the run.
"""

from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

USER_AGENT = "signal-finder/0.1 (small research tool; obeys robots.txt)"
MAX_BYTES = 1_500_000
SOCIAL_HOSTS = ("facebook.com", "instagram.com", "linktr.ee", "yelp.com", "nextdoor.com")
# Pages worth a second look, because they are where signals usually live.
USEFUL_LINK = re.compile(r"career|job|hiring|employ|join|book|schedul|request|quote|estimate|location|about", re.I)


@dataclass
class Site:
    url: str
    status: str  # "ok", "no_website", "social_only", "blocked_by_robots" or "error: ..."
    pages: dict[str, str] = field(default_factory=dict)  # url -> html


def host_matches(host: str, domain: str) -> bool:
    """True for the domain itself and its subdomains, never for lookalikes."""
    host = host.lower().split(":")[0]
    return host == domain or host.endswith("." + domain)


def normalize(url: str) -> str:
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    return url


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if tag == "a" and name == "href" and value:
                self.found.append(value)


def useful_links(html: str, base: str, limit: int) -> list[str]:
    parser = _Links()
    parser.feed(html)
    home = urlparse(base)
    picked: list[str] = []
    for href in parser.found:
        try:
            full = urljoin(base, href).split("#")[0]
            parts = urlparse(full)
        except ValueError:
            continue  # a malformed link on someone's site is not our problem
        if parts.scheme not in ("http", "https") or parts.netloc != home.netloc:
            continue
        if full.rstrip("/") == base.rstrip("/") or full in picked:
            continue
        if USEFUL_LINK.search(parts.path):
            picked.append(full)
    return picked[:limit]


class Fetcher:
    def __init__(self, delay: float = 1.0, timeout: float = 12.0, max_pages: int = 4) -> None:
        self.delay, self.timeout, self.max_pages = delay, timeout, max_pages
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _get(self, url: str) -> tuple[str, str]:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            if "html" not in response.headers.get("Content-Type", "text/html"):
                return response.geturl(), ""
            charset = response.headers.get_content_charset() or "utf-8"
            body = response.read(MAX_BYTES)
        try:
            return response.geturl(), body.decode(charset, "replace")
        except LookupError:  # the site named a charset that does not exist
            return response.geturl(), body.decode("utf-8", "replace")

    def _allowed(self, url: str) -> bool:
        parts = urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rules = urllib.robotparser.RobotFileParser()
            try:
                request = urllib.request.Request(origin + "/robots.txt", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    rules.parse(response.read(200_000).decode("utf-8", "replace").splitlines())
                self._robots[origin] = rules
            except urllib.error.HTTPError as error:
                # Same convention as Python's own parser: 401/403 means stay out,
                # any other 4xx means there are no rules, a 5xx means try later.
                if error.code in (401, 403) or error.code >= 500:
                    rules.disallow_all = True
                    self._robots[origin] = rules
                else:
                    self._robots[origin] = None
            except (OSError, ValueError):
                self._robots[origin] = None  # the page request will report the real error
        rules = self._robots[origin]
        return rules is None or rules.can_fetch(USER_AGENT, url)

    def fetch(self, website: str) -> Site:
        url = normalize(website)
        if not url:
            return Site("", "no_website")
        try:
            host = urlparse(url).netloc
        except ValueError:
            return Site(url, "error: bad address")
        if any(host_matches(host, social) for social in SOCIAL_HOSTS):
            return Site(url, "social_only")
        try:
            if not self._allowed(url):
                return Site(url, "blocked_by_robots")
            final, html = self._get(url)
        except Exception as error:  # one broken site must not end a 300-shop run
            return Site(url, f"error: {type(error).__name__}")
        site = Site(final, "ok", {final: html})
        for link in useful_links(html, final, self.max_pages - 1):
            time.sleep(self.delay)
            try:
                if self._allowed(link):
                    page_url, page = self._get(link)
                    site.pages[page_url] = page
            except Exception:
                continue  # the home page already loaded, so keep what we have
        return site
