
import json
import re
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup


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


def _get(ctx, url, referer=None):
    return ctx.get(
        url,
        headers=HEADERS,
        referer=referer,
        operation="catalog",
    )


def _absolute(url, base=BASE_URL):
    if not url:
        return None
    return urljoin(base, url.strip())


def _image_url(img):
    if not img:
        return None

    for attr in (
        "data-src",
        "data-lazy-src",
        "data-original",
        "src",
    ):
        value = img.get(attr)
        if value and not value.startswith("data:image"):
            return _absolute(value)

    return None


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
            title = element.get("aria-label", "").split(",")[0].strip()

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


def _slice_balanced(text, start, opening, closing):
    if start < 0 or start >= len(text) or text[start] != opening:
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
        raw = _slice_balanced(text, start, "[", "]")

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

    raw = _slice_balanced(text, start, "{", "}")
    if not raw:
        return None

    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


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

        objects = data if isinstance(data, list) else [data]

        for obj in objects:
            if not isinstance(obj, dict):
                continue

            if obj.get("@type") == "TVSeries":
                candidates.append(obj)

            graph = obj.get("@graph")
            if isinstance(graph, list):
                candidates.extend(
                    item for item in graph
                    if isinstance(item, dict)
                    and item.get("@type") == "TVSeries"
                )

    if not candidates:
        return None

    def episode_count(item):
        total = 0
        for season in _seasons(item):
            episodes = season.get("episode") or []
            if isinstance(episodes, list):
                total += len(episodes)
        return total

    return max(candidates, key=episode_count)


def _seasons(series):
    seasons = series.get("containsSeason")

    if isinstance(seasons, dict):
        return [seasons]

    if isinstance(seasons, list):
        return [item for item in seasons if isinstance(item, dict)]

    return []


def _episode_list(series):
    result = []
    seen = set()

    for season in _seasons(series):
        season_number = season.get("seasonNumber", 1)
        season_episodes = season.get("episode") or []

        if isinstance(season_episodes, dict):
            season_episodes = [season_episodes]

        if not isinstance(season_episodes, list):
            continue

        for index, item in enumerate(season_episodes, 1):
            if not isinstance(item, dict):
                continue

            episode_url = _absolute(item.get("url"))
            if not episode_url or episode_url in seen:
                continue

            episode_number = item.get("episodeNumber", index)
            title = item.get("name") or (
                f"{season_number}. Sezon {episode_number}. Bölüm"
            )

            result.append({
                "path": episode_url,
                "title": title,
                "season": season_number,
                "episode": episode_number,
                "description": item.get("description"),
                "poster": _absolute(item.get("thumbnailUrl")),
            })
            seen.add(episode_url)

    result.sort(
        key=lambda item: (
            item.get("season") or 0,
            item.get("episode") or 0,
        )
    )
    return result


def get_home(ctx):
    """Dizilla ana sayfa kategorileri."""
    return [
        {
            "title": title,
            "path": _absolute(path),
            "poster": None,
            "label": None,
            "kind": "category",
        }
        for title, path in ROWS
    ]


def get_series(ctx, path):
    """Kategori sayfasındaki diziler."""
    page = 1
    if isinstance(path, dict):
        page = int(path.get("page", 1))
        path = path.get("path", BASE_URL)

    url = str(path)

    if "SAYFA" in url:
        url = url.replace("SAYFA", str(page))
    elif "page=" not in url:
        separator = "&" if "?" in url else "?"
        url += f"{separator}page={page}"

    response = _get(ctx, url)

    return {
        "items": _cards(response.text),
        "has_next": _has_next(response.text),
    }


def search(ctx, query):
    """Dizilla araması."""
    encoded = quote(str(query), safe="")
    url = f"{BASE_URL}/ara?q={encoded}&page=1"

    response = _get(ctx, url)

    return _cards(response.text)


def get_details(ctx, path):
    """Dizi detayları ve JSON-LD bölüm listesi."""
    response = _get(ctx, path)
    html = response.text
    soup = BeautifulSoup(html, "html.parser")

    series = _jsonld_series(html)
    if not series:
        raise ValueError("Dizilla: TVSeries JSON-LD bulunamadı")

    title = series.get("name")
    if not title:
        raise ValueError("Dizilla: dizi başlığı bulunamadı")

    poster = None

    poster_element = soup.select_one(
        "img[src*='/images/tv/poster/']"
    )
    if poster_element:
        poster = _image_url(poster_element)

    if not poster:
        image = series.get("image")
        if isinstance(image, dict):
            image = image.get("url")
        if isinstance(image, str):
            poster = _absolute(image)

    description = series.get("description")

    year = None
    for dt in soup.select("dl.frows dt"):
        if "İlk yayın" in dt.get_text(" ", strip=True):
            sibling = dt.find_next_sibling()
            if sibling:
                match = re.search(
                    r"\b(19\d{2}|20\d{2})\b",
                    sibling.get_text(" ", strip=True),
                )
                if match:
                    year = int(match.group(1))
            break

    rating = None
    aggregate = series.get("aggregateRating")
    if isinstance(aggregate, dict):
        try:
            rating = float(aggregate.get("ratingValue"))
        except (ValueError, TypeError):
            pass

    duration = None
    time_required = series.get("timeRequired", "")
    if isinstance(time_required, str):
        match = re.fullmatch(
            r"PT(?:(\d+)H)?(?:(\d+)M)?",
            time_required,
        )
        if match:
            duration = (
                int(match.group(1) or 0) * 60
                + int(match.group(2) or 0)
            )

    actors = []
    actor_data = series.get("actor") or []

    if isinstance(actor_data, dict):
        actor_data = [actor_data]

    for actor in actor_data:
        if isinstance(actor, dict) and actor.get("name"):
            actors.append(actor["name"])

    # Recommendations and trailers are optional RSC metadata.
    rsc = html.replace('\\"', '"')

    similar = _json_array_after(rsc, '"similar":[')
    recommendations = []

    if similar:
        for item in similar:
            if not isinstance(item, dict):
                continue
            related_path = _absolute(item.get("url"))
            if not related_path or not item.get("title"):
                continue

            recommendations.append({
                "path": related_path,
                "title": item["title"],
                "poster": _absolute(item.get("poster")),
                "kind": "series",
            })

    episodes = _episode_list(series)

    return {
        "path": path,
        "title": title,
        "poster": poster,
        "plot": description,
        "year": year,
        "rating": rating,
        "duration": duration,
        "actors": actors,
        "episodes": episodes,
        "recommendations": recommendations,
        "complete": True,
    }



def get_sources(ctx, path):
    response = ctx.get(
        path,
        headers=HEADERS,
        referer=BASE_URL,
        operation="extract",
    )

    page = response.text.replace('\\"', '"')
    players = _json_array_after(page, '"sources":[')

    if not players:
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

        if not player_url.startswith(("https://", "http://")):
            continue

        host = (urlparse(player_url).hostname or "").lower()

        if not (
            host == "four.pichive.online"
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

        results.append({
            "name": item.get("name") or "Pichive",
            "language": language,
            "key": "pichive-" + language.lower().replace(" ", "-"),
            "extractor": "pichive",
            "url": player_url,
            "referer": PLAYER_REFERER,
        })

    return results

