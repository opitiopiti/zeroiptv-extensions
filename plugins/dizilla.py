
import json
import re
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup


# ============================================================
# PLUGIN METADATA
# ============================================================

ID = "dizilla"
NAME = "Dizilla"
VERSION = 1
TYPE = "series"
BASE_URL = "https://dizilla.la"

PREVIOUS_HOSTS = [
    "dizilla.nl",
    "dizilla.club",
    "dizilla.la",
]

ENABLED = True


# ============================================================
# SETTINGS
# ============================================================

PLAYER_REFERER = "https://dizilla.now/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/156.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}


ROWS = [
    ("Yabancı Diziler", "/yabanci-dizi-izle"),
    ("Yerli Diziler", "/yerli-dizi-izle"),
    ("K-Drama", "/kdrama-izle"),
    ("Tüm Diziler", "/dizi-izle"),
    ("Anime", "/anime-izle"),
    ("Türkçe Dublaj", "/turkce-dublaj-dizi-izle"),
]


# ============================================================
# HTTP
# ============================================================

def _get(ctx, url, referer=None, operation="catalog"):
    return ctx.get(
        url,
        headers=HEADERS,
        referer=referer,
        operation=operation,
    )


# ============================================================
# URL AND IMAGE HELPERS
# ============================================================

def _absolute(url, base=BASE_URL):
    if not url:
        return None

    return urljoin(base, str(url).strip())


def _image_url(img):
    if not img:
        return None

    for attr in (
        "data-src",
        "data-lazy-src",
        "data-original",
        "data-original-src",
        "src",
    ):
        value = img.get(attr)

        if value and not value.startswith("data:image"):
            return _absolute(value)

    return None


# ============================================================
# CATALOG PARSING
# ============================================================

def _cards(html):
    soup = BeautifulSoup(html, "html.parser")

    results = []
    seen = set()

    for element in soup.select("a.pcard"):
        href = _absolute(element.get("href"))

        if not href or href in seen:
            continue

        title_element = element.select_one("span.mvk-t")

        title = (
            title_element.get_text(" ", strip=True)
            if title_element else ""
        )

        if not title:
            title = (
                element.get("aria-label", "")
                .split(",")[0]
                .strip()
            )

        if not title:
            continue

        poster = _image_url(element.select_one("img"))

        results.append({
            "path": href,
            "title": title,
            "poster": poster,
            "label": None,
            "kind": "series",
        })

        seen.add(href)

    return results


def _has_next(html):
    soup = BeautifulSoup(html, "html.parser")
    return soup.select_one('a[rel="next"]') is not None


# ============================================================
# JSON PARSING HELPERS
# ============================================================

def _slice_balanced(text, start, opening, closing):
    if start < 0 or start >= len(text):
        return None

    if text[start] != opening:
        return None

    depth = 0
    in_string = False
    escaped = False

    for index in range(start, len(text)):
        char = text[index]

        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False

            continue

        if char == '"':
            in_string = True

        elif char == opening:
            depth += 1

        elif char == closing:
            depth -= 1

            if depth == 0:
                return text[start:index + 1]

    return None


def _json_array_after(text, marker):
    position = 0

    while True:
        found = text.find(marker, position)

        if found < 0:
            return None

        start = found + len(marker) - 1

        raw = _slice_balanced(
            text,
            start,
            "[",
            "]",
        )

        if raw:
            try:
                return json.loads(raw)
            except (ValueError, TypeError):
                pass

        position = start + 1


def _json_object_after(text, marker):
    found = text.find(marker)

    if found < 0:
        return None

    start = text.find("{", found + len(marker))

    if start < 0:
        return None

    raw = _slice_balanced(
        text,
        start,
        "{",
        "}",
    )

    if not raw:
        return None

    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


# ============================================================
# JSON-LD
# ============================================================

def _jsonld_series(html):
    soup = BeautifulSoup(html, "html.parser")
    candidates = []

    for script in soup.select(
        'script[type="application/ld+json"]'
    ):
        raw = script.string or script.get_text()

        if not raw.strip():
            continue

        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue

        objects = data if isinstance(data, list) else [data]

        for obj in objects:
            if not isinstance(obj, dict):
                continue

            if obj.get("@type") == "TVSeries":
                candidates.append(obj)

            graph = obj.get("@graph")

            if isinstance(graph, list):
                for item in graph:
                    if (
                        isinstance(item, dict)
                        and item.get("@type") == "TVSeries"
                    ):
                        candidates.append(item)

    if not candidates:
        return None

    return max(
        candidates,
        key=lambda item: sum(
            len(season.get("episode") or [])
            for season in _seasons(item)
        ),
    )


def _seasons(series):
    seasons = series.get("containsSeason")

    if isinstance(seasons, dict):
        return [seasons]

    if isinstance(seasons, list):
        return [
            item for item in seasons
            if isinstance(item, dict)
        ]

    return []


def _episode_list(series):
    result = []
    seen = set()

    for season in _seasons(series):
        season_number = season.get("seasonNumber", 1)
        episodes = season.get("episode") or []

        if isinstance(episodes, dict):
            episodes = [episodes]

        if not isinstance(episodes, list):
            continue

        for index, item in enumerate(episodes, 1):
            if not isinstance(item, dict):
                continue

            episode_url = _absolute(item.get("url"))

            if not episode_url or episode_url in seen:
                continue

            episode_number = item.get(
                "episodeNumber",
                index,
            )

            title = item.get("name") or (
                f"{season_number}. Sezon "
                f"{episode_number}. Bölüm"
            )

            result.append({
                "path": episode_url,
                "title": title
