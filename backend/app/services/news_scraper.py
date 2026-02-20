from __future__ import annotations

import csv
import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from app.models.news import NewsItem, ScrapeNewsResponse

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

BBC_RSS_URL = "https://feeds.bbci.co.uk/news/rss.xml"
SEZNAM_RSS_URL = "https://www.seznamzpravy.cz/rss"


def scrape_and_export_news(limit_per_source: int = 5) -> ScrapeNewsResponse:
    items: list[NewsItem] = []
    items.extend(_scrape_source("bbc", BBC_RSS_URL, limit_per_source))
    items.extend(_scrape_source("seznamzpravy", SEZNAM_RSS_URL, limit_per_source))

    deduped = _dedupe_by_url(items)
    csv_file = _write_csv(deduped)

    return ScrapeNewsResponse(csv_file=str(csv_file), total_items=len(deduped), items=deduped)


def _scrape_source(source_key: str, rss_url: str, limit: int) -> list[NewsItem]:
    rss_xml = _fetch_text(rss_url)
    if not rss_xml:
        return []

    rss_entries = _parse_rss_items(rss_xml)
    if not rss_entries:
        return []

    result: list[NewsItem] = []
    for entry in rss_entries[:limit]:
        article = _scrape_article(
            source_key=source_key,
            url=entry.get("url", ""),
            fallback_title=entry.get("title", ""),
            fallback_category=entry.get("category", ""),
            fallback_date=entry.get("date", ""),
        )
        if article:
            result.append(article)
    return result


def _fetch_text(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )
    }
    try:
        with httpx.Client(timeout=12.0, follow_redirects=True, headers=headers) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.text
    except Exception:
        return ""


def _parse_rss_items(rss_xml: str) -> list[dict[str, str]]:
    try:
        root = ET.fromstring(rss_xml)
    except ET.ParseError:
        return []

    entries: list[dict[str, str]] = []
    for item in root.findall("./channel/item"):
        title = _xml_text(item.find("title"))
        link = _xml_text(item.find("link"))
        pub_date = _xml_text(item.find("pubDate"))
        category = _xml_text(item.find("category"))
        if link:
            entries.append({"title": title, "url": link, "date": pub_date, "category": category})
    return entries


def _xml_text(node: ET.Element | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def _scrape_article(
    source_key: str,
    url: str,
    fallback_title: str,
    fallback_category: str,
    fallback_date: str,
) -> NewsItem | None:
    if not url:
        return None

    html = _fetch_text(url)
    if not html:
        return None

    soup = BeautifulSoup(html, "html.parser")

    title = _first_non_empty(
        _meta_content(soup, "property", "og:title"),
        _meta_content(soup, "name", "twitter:title"),
        fallback_title,
    )

    category = _first_non_empty(
        _meta_content(soup, "property", "article:section"),
        _meta_content(soup, "name", "article:section"),
        fallback_category,
        "general",
    )

    publisher = _first_non_empty(
        _meta_content(soup, "property", "og:site_name"),
        _publisher_from_domain(url),
    )

    date_of_publish = _first_non_empty(
        _meta_content(soup, "property", "article:published_time"),
        _meta_content(soup, "name", "article:published_time"),
        _meta_content(soup, "name", "pubdate"),
        fallback_date,
    )

    body = _extract_article_body(soup, source_key)

    if not body:
        return None

    normalized_date = _normalize_date(date_of_publish)

    return NewsItem(
        id=_make_id(url),
        news_title=_normalize_whitespace(title),
        news_category=_normalize_whitespace(category),
        news_body=_normalize_whitespace(body),
        news_url=url,
        publisher=_normalize_whitespace(publisher),
        date_of_publish=normalized_date,
    )


def _extract_article_body(soup: BeautifulSoup, source_key: str) -> str:
    if source_key == "bbc":
        blocks = soup.select("main [data-component='text-block'] p")
        if not blocks:
            blocks = soup.select("article p")
    elif source_key == "seznamzpravy":
        blocks = soup.select("[data-dot='articleBody'] p")
        if not blocks:
            blocks = soup.select("article p")
    else:
        blocks = soup.select("article p")

    paragraphs = [_normalize_whitespace(block.get_text(" ", strip=True)) for block in blocks]
    paragraphs = [p for p in paragraphs if p]
    return "\n".join(paragraphs)


def _meta_content(soup: BeautifulSoup, attr_name: str, attr_value: str) -> str:
    tag = soup.find("meta", attrs={attr_name: attr_value})
    if not tag:
        return ""
    return _normalize_whitespace(tag.get("content", ""))


def _publisher_from_domain(url: str) -> str:
    domain = urlparse(url).netloc.lower()
    if "bbc" in domain:
        return "BBC"
    if "seznamzpravy" in domain:
        return "Seznam Zpravy"
    return domain


def _normalize_date(raw_date: str) -> str:
    if not raw_date:
        return ""

    for date_format in (
        "%a, %d %b %Y %H:%M:%S %Z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%d %H:%M:%S",
    ):
        try:
            parsed = datetime.strptime(raw_date, date_format)
            return parsed.date().isoformat()
        except ValueError:
            continue

    try:
        parsed = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        return parsed.date().isoformat()
    except ValueError:
        return raw_date


def _make_id(url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return digest[:12]


def _normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _first_non_empty(*values: str) -> str:
    for value in values:
        if value and value.strip():
            return value.strip()
    return ""


def _dedupe_by_url(items: Iterable[NewsItem]) -> list[NewsItem]:
    seen_urls: set[str] = set()
    deduped: list[NewsItem] = []
    for item in items:
        if item.news_url in seen_urls:
            continue
        seen_urls.add(item.news_url)
        deduped.append(item)
    return deduped


def _write_csv(items: list[NewsItem]) -> Path:
    date_stamp = datetime.now().strftime("%y%m%d")
    output_path = DATA_DIR / f"news_{date_stamp}.csv"

    with output_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "id",
                "news_title",
                "news_category",
                "news_body",
                "news_url",
                "publisher",
                "date_of_publish",
            ],
        )
        writer.writeheader()
        for item in items:
            writer.writerow(item.model_dump())

    return output_path
