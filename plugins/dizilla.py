import json
import re
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup


# ============================================================
# METADATA
# ============================================================

ID = "dizilla"
NAME = "Dizilla"
VERSION = 6
TYPE = "series"
BASE_URL = "https://dizilla.la"

PREVIOUS_HOSTS = [
    "dizilla.nl",
    "dizilla.club",
    "dizilla.la",
]

ENABLED = False
CHANNEL = "beta"


# ============================================================
# SETTINGS
# ============================================================

PLAYER_REFERER = BASE_URL + "/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

POSTER_HEADERS = {
    "Referer": BASE_URL + "/",
    "User-Agent": HEADERS["User-Agent"],
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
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
# HTTP HELPERS
# ============================================================

def _get(ctx, url, referer=None, operation="catalog"):
    return ctx.get(
        url,
        headers=HEADERS,
        referer=referer or BASE_URL,
        operation=operation,
    )


def _absolute(url, base=BASE_URL):
    if not url:
        return None
    return urljoin(base, str(url).strip())


def _text(element):
    if not element:
        return ""
    return element.get_text(" ", strip=True)


def _image_url(element):
    if not element:
        return None

    for attr in (
        "data-src",
        "data-lazy-src",
        "data-original",
        "data-original-src",
        "src",
    ):
        value = element.get(attr)
        if value and not value.startswith("data:image"):
            return _absolute(value)

    return None


# ============================================================
# CARD PARSER
# ============================================================

def _cards(html):
    soup = BeautifulSoup(html, "html.parser")
    results = []
    seen = set()

    for card in soup.select("a.pcard"):
        path = _absolute(card.get("href"))

        if not path or path in seen:
            continue

        title = _text(card.select_one("span.mvk-t"))

        if not title:
            title = card.get("title", "").strip()

        if not title:
            continue

        poster = _image_url(card.select_one("img"))

        year = None
        metadata = card.select_one(".mvk-m")
        if metadata:
            match = re.match(r"\s*((?:19|20)\d{2})\b", _text(metadata))
            if match:
                year = match.group(1)

        if not year:
            label = card.get("aria-label", "")
            match = re.search(r",\s*((?:19|20)\d{2})\s*(?:,|$)", label)
            if match:
                year = match.group(1)

        results.append({"poster_headers": dict(POSTER_HEADERS), 
            "title": title,
            "path": path,
            "url": path,
            "poster": poster,
            "year": year,
            "kind": "series",
        })

        seen.add(path)

    return results


# ============================================================
# BALANCED JSON PARSER
# ============================================================

def _balanced(text, start, opening, closing):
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
        raw = _balanced(text, start, "[", "]")

        if raw:
            try:
                return json.loads(raw)
            except (ValueError, TypeError):
                pass

        position = start + 1


# ============================================================
# JSON-LD
# ============================================================

def _find_tvseries(value):
    found = []

    if isinstance(value, list):
        for item in value:
            found.extend(_find_tvseries(item))

    elif isinstance(value, dict):
        item_type = value.get("@type")

        if item_type == "TVSeries" or (
            isinstance(item_type, list) and "TVSeries" in item_type
        ):
            found.append(value)

        graph = value.get("@graph")
        if graph:
            found.extend(_find_tvseries(graph))

    return found


def _jsonld_series(html):
    soup = BeautifulSoup(html, "html.parser")
    candidates = []

    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text()

        if not raw.strip():
            continue

        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue

        candidates.extend(_find_tvseries(data))

    return candidates[0] if candidates else None


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _season_items(series):
    return _as_list(series.get("containsSeason"))


def _episodes(series):
    result = []
    seen = set()

    for season_index, season in enumerate(_season_items(series), 1):
        if not isinstance(season, dict):
            continue

        season_number = season.get("seasonNumber", season_index)

        for episode_index, episode in enumerate(
            _as_list(season.get("episode")), 1
        ):
            if not isinstance(episode, dict):
                continue

            path = _absolute(episode.get("url"))

            if not path or path in seen:
                continue

            episode_number = episode.get(
                "episodeNumber",
                episode_index,
            )

            title = episode.get("name") or (
                f"{season_number}. Sezon "
                f"{episode_number}. Bölüm"
            )

            result.append({
                "title": title,
                "name": title,
                "path": path,
                "url": path,
                "season": int(season_number),
                "episode": episode_number,
                "number": int(episode_number),
                "kind": "episode",
            })

            seen.add(path)

    return result


# ============================================================
# HOME
# ============================================================

def get_home(ctx, page=1):
    if page != 1:
        return {"items": [], "next": False}
    soup = BeautifulSoup(_get(ctx, BASE_URL + "/").text, "html.parser")
    items = []
    for card in soup.select('section[aria-labelledby="h-week"] li a[href]'):
        path = _absolute(card.get("href"))
        label = card.get("aria-label", "").split(", ")
        if len(label) < 2 or not path:
            continue
        items.append({"poster_headers": dict(POSTER_HEADERS), "title": label[0], "label": label[1], "path": path,
                      "poster": _image_url(card.select_one("img")), "kind": "episode"})
    if not items:
        raise ValueError("Dizilla: Güncel bölümler bulunamadı")
    return {"items": items, "next": False}


def _catalog(ctx, route, page):
    url = BASE_URL + route + (f"?page={page}" if page > 1 else "")
    html = _get(ctx, url).text
    items = _cards(html)
    if not items:
        raise ValueError(f"Dizilla: katalog kartları bulunamadı: {route}, page={page}")
    soup = BeautifulSoup(html, "html.parser")
    return {"items": items, "next": bool(soup.select_one('a[rel="next"]'))}


def get_series(ctx, page=1):
    return _catalog(ctx, "/yabanci-dizi-izle", page)


def get_animes(ctx, page=1):
    return _catalog(ctx, "/anime-izle", page)


def search(ctx, query):
    query = str(query or "").strip()
    if not query:
        return {"items": [], "next": False}
    return {"items": _cards(_get(ctx, BASE_URL + "/ara?q=" + quote(query)).text), "next": False}


# ============================================================
# DETAILS
# ============================================================

def get_details(ctx, path):
    url = _absolute(path)
    response = _get(ctx, url)
    html = response.text

    soup = BeautifulSoup(html, "html.parser")
    data = _jsonld_series(html) or {}
    if not data:
        series_link = soup.select_one('a.pvr-show[href], a[href^="/dizi/"]')
        if series_link and re.search(r"-sezon-\d+-bolum", url):
            return get_details(ctx, _absolute(series_link.get("href")))
        raise ValueError("Dizilla: dizi detay verisi bulunamadı")

    title = (
        data.get("name")
        or _text(soup.select_one("h1"))
        or _text(soup.select_one(".entry-title"))
    )

    description = (
        data.get("description")
        or _text(soup.select_one(".description"))
        or _text(soup.select_one(".entry-content"))
    )

    image = data.get("image")

    if isinstance(image, dict):
        image = image.get("url")
    elif isinstance(image, list):
        image = image[0] if image else None
        if isinstance(image, dict):
            image = image.get("url")

    if not image:
        image = _image_url(soup.select_one("img"))

    image = _absolute(image) if image else None

    year = None
    rating = None
    duration = None

    for row in soup.select("dl.frows"):
        for dt in row.select("dt"):
            label = _text(dt).lower()
            dd = dt.find_next_sibling("dd")
            value = _text(dd)

            if "ilk yayın" in label or "yıl" in label:
                match = re.search(r"\b(19|20)\d{2}\b", value)
                if match:
                    year = match.group(0)

            elif "puan" in label or "imdb" in label:
                rating = value

            elif "süre" in label or "dakika" in label:
                duration = value

    if not year:
        date = data.get("startDate", "")
        match = re.search(r"\b(19|20)\d{2}\b", str(date))
        if match:
            year = match.group(0)

    if not rating:
        rating = data.get("aggregateRating", {})
        if isinstance(rating, dict):
            rating = rating.get("ratingValue")

    if not duration:
        duration = data.get("duration")

    actors = []

    for actor in _as_list(data.get("actor")):
        if isinstance(actor, dict) and actor.get("name"):
            actors.append(actor["name"])

    if not actors:
        for actor in soup.select(
            ".cast a, .actors a, [itemprop='actor']"
        ):
            name = _text(actor)
            if name and name not in actors:
                actors.append(name)

    episodes = _episodes(data)

    seasons = []
    for episode in episodes:
        season_number = episode.get("season")

        if season_number not in seasons:
            seasons.append(season_number)

    similar = _cards_from_similar(html)
    trailers = _trailer_items(html)

    return {"poster_headers": dict(POSTER_HEADERS), 
        "title": title,
        "name": title,
        "path": url,
        "url": url,
        "poster": image,
        "image": image,
        "description": description,
        "plot": description,
        "year": year,
        "rating": rating,
        "duration": duration,
        "actors": actors,
        "seasons": seasons,
        "episodes": episodes,
        "complete": bool(episodes),
        "similar": similar,
        "trailers": trailers,
    }


# ============================================================
# SIMILAR SERIES
# ============================================================

def _cards_from_similar(html):
    marker = '"similar":'
    data = _json_array_after(html, marker)

    if not isinstance(data, list):
        return []

    results = []

    for item in data:
        if not isinstance(item, dict):
            continue

        path = _absolute(
            item.get("url")
            or item.get("href")
            or item.get("link")
        )

        title = (
            item.get("title")
            or item.get("name")
            or ""
        )

        if not path or not title:
            continue

        results.append({"poster_headers": dict(POSTER_HEADERS), 
            "title": title,
            "name": title,
            "path": path,
            "url": path,
            "poster": _absolute(
                item.get("image")
                or item.get("poster")
            ),
            "kind": "series",
        })

    return results


# ============================================================
# TRAILERS
# ============================================================

def _trailer_items(html):
    data = _json_array_after(html, '"trailers":')

    if not isinstance(data, list):
        return []

    results = []

    for item in data:
        if not isinstance(item, dict):
            continue

        url = item.get("url") or item.get("src")

        if not url:
            continue

        results.append({
            "title": item.get("title") or "Fragman",
            "name": item.get("title") or "Fragman",
            "url": _absolute(url),
            "path": _absolute(url),
            "kind": "trailer",
        })

    return results


# ============================================================
# EPISODE SOURCES
# ============================================================

def get_sources(ctx, path):
    url = _absolute(path)

    response = _get(
        ctx,
        url,
        referer=BASE_URL,
        operation="sources",
    )

    # RSC içeriğindeki kaçışları normalize et.
    html = response.text.replace('\\"', '"')

    players = _json_array_after(
        html,
        '"sources":[',
    )

    if not isinstance(players, list):
        return []

    results = []
    seen = set()

    for item in players:
        if not isinstance(item, dict):
            continue

        if item.get("trailer"):
            continue

        player_url = item.get("src")

        if not isinstance(player_url, str):
            continue

        player_url = player_url.strip()

        if not player_url.startswith(("https://", "http://")):
            continue

        host = (urlparse(player_url).hostname or "").lower()

        if not (
            host == "pichive.online"
            or host.endswith(".pichive.online")
        ):
            continue

        if player_url in seen:
            continue

        seen.add(player_url)

        language = (
            item.get("langLabel")
            or item.get("lang")
            or "unknown"
        )

        language = str(language).strip()

        key_language = re.sub(
            r"[^a-z0-9]+",
            "-",
            language.lower(),
        ).strip("-")

        results.append({
            "name": item.get("name") or "Pichive",
            "language": language,
            "key": "pichive-" + (key_language or "unknown"),
            "extractor": "pichive",
            "url": player_url,
            "referer": PLAYER_REFERER,
        })

    return results


# ============================================================
# LEGACY RESOLVE
# ============================================================

def resolve(ctx, path):
    """
    Eski SDK çağrıları için uyumluluk.
    Yeni sistemde get_sources ve extractor kullanılır.
    """

    return get_sources(ctx, path)
