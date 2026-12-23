"""Turn raw HTML into signals, and keep the evidence for each one.

No AI here on purpose. "Does this page link to that software?" has a right
answer, so plain code gives it for free, the same way every time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from finder.fetch import Site, host_matches


@dataclass(frozen=True)
class Signal:
    key: str
    label: str
    evidence: str
    page: str


class _Page(HTMLParser):
    """Collects every URL a page points to, plus its visible text."""

    SKIP = {"script", "style", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []
        self.text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._skip += tag in self.SKIP
        for name, value in attrs:
            # Booking widgets often hide the real address in a custom attribute.
            if value and (name in ("href", "src", "action") or value.startswith(("http://", "https://"))):
                self.urls.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.text.append(data.strip())


def read_page(html: str) -> tuple[list[str], str]:
    page = _Page()
    page.feed(html)
    return page.urls, re.sub(r"\s+", " ", " ".join(page.text))


def _host(base: str, url: str) -> str:
    try:
        return urlparse(urljoin(base, url)).netloc
    except ValueError:
        return ""


def find_software(site: Site, software: list[dict]) -> list[Signal]:
    """Match links by real domain, so 'notjobber.com' or a blog mention can't fool it.

    `ignore_hosts` is for a vendor's own marketing site. A shop linking to
    "www.vendor.com" may just be writing about it. A shop sending customers to
    "clienthub.vendor.com" is using it.
    """
    found: dict[str, Signal] = {}
    for page_url, html in site.pages.items():
        urls, _ = read_page(html)
        for url in urls:
            host = _host(page_url, url).lower()
            for tool in software:
                if tool["name"] in found or host in tool.get("ignore_hosts", []):
                    continue
                if any(host_matches(host, domain) for domain in tool["domains"]):
                    found[tool["name"]] = Signal("software", tool["name"], url[:160], page_url)
    return list(found.values())


def find_phrases(site: Site, rules: list[dict]) -> list[Signal]:
    found: dict[str, Signal] = {}
    for page_url, html in site.pages.items():
        _, text = read_page(html)
        for rule in rules:
            if rule["key"] in found:
                continue
            for pattern in rule["patterns"]:
                match = re.search(pattern, text, re.I)
                if match:
                    start, end = max(0, match.start() - 40), match.end() + 60
                    found[rule["key"]] = Signal(rule["key"], rule["label"], text[start:end].strip(), page_url)
                    break
    return list(found.values())
