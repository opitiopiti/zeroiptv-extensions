import re
from urllib.parse import urljoin, urlsplit
import json
import unicodedata

from bs4 import BeautifulSoup

ID = "dizifilmizle"
NAME = "DiziFilmİzle"
VERSION = 1
TYPE = "series"
BASE_URL = "https://dizifilmizle.cc"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "stable"

_BASE_PATTERNS = (
    "/dizi/{slug}/sezon-{season}/bolum-{episode}",
    "/dizi/{slug}/sezon-{season}/bolum{episode}",
    "/dizi/{slug}/sezon{season}/bolum{episode}",
    "/dizi/{slug}/sezon{season}/bolum-{episode}",
    "/dizi/{slug}/sezon-{season:02d}/bolum{episode:02d}",
    "/dizi/{slug}/sezon-{season}/bolum{episode:02d}",
    "/dizi/{slug}/{season}-sezon/{episode}-bolum",
    "/dizi/{slug}/season-{season}/episode-{episode}",
    "/dizi/{slug}/s{season}e{episode}",
    "/dizi/{slug}/sezon-{season}/{episode}-bolum",
    "/{slug}-{season}-sezon-{episode}-bolum",
)
_ENDINGS = ("", "/", "-izle", "-izle/", ".html", "-izle.html", "-izle-full", "-izle-full.html")
EPISODE_PATTERNS = tuple(base + ending for ending in _ENDINGS for base in _BASE_PATTERNS)
_SEASONLESS_PATTERNS = tuple(base + ending for ending in _ENDINGS for base in (
    "/dizi/{slug}/bolum{episode}", "/dizi/{slug}/bolum-{episode}", "/{slug}-{episode}-bolum"))

_PAGE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/143.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _slugify_candidates(item):
    out = []
    for raw in (*(item.get("slug_candidates") or []), *(item.get("title_candidates") or []), item.get("title"), item.get("original_title")):
        if not raw:
            continue
        value = unicodedata.normalize("NFKD", str(raw).lower().replace("ı", "i"))
        value = "".join(c for c in value if not unicodedata.combining(c))
        for variant in (value, re.sub(r"['’]", "", value), re.sub(r"^the\s+", "", value)):
            slug = re.sub(r"[^a-z0-9]+", "-", variant).strip("-")
            if slug and slug not in out:
                out.append(slug)
    return out[:12]


def _build_episode_paths(item):
    season, episode = int(item["season"]), int(item["episode"])
    patterns = EPISODE_PATTERNS + (_SEASONLESS_PATTERNS if season == 1 else ())
    paths = [p for p in (item.get("candidate_paths") or []) if isinstance(p, str) and p.startswith("/") and not p.startswith("//") and not urlsplit(p).netloc]
    slugs = _slugify_candidates(item)
    paths.extend(p.format(slug=slug, season=season, episode=episode) for p in patterns for slug in slugs)
    return list(dict.fromkeys(paths))[:128]


def _episode_matches(soup, item):
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except (ValueError, TypeError):
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for node in nodes:
            if isinstance(node, dict) and node.get("@type") == "TVEpisode":
                season = node.get("partOfSeason") or {}
                series = node.get("partOfSeries") or {}
                if str(node.get("episodeNumber")) != str(int(item["episode"])) or str(season.get("seasonNumber")) != str(int(item["season"])):
                    return False
                return bool(set(_slugify_candidates({"title": series.get("name")})) & set(_slugify_candidates(item)))
    return False


def _extract_sources(html, page_url, item):
    soup = BeautifulSoup(html, "html.parser")
    if not _episode_matches(soup, item):
        return []
    urls = [node.get("data-src") for node in soup.select(".player--area [data-src]")]
    if not any(_valid_embed(url) for url in urls):
        for tag in soup.select('script[type="application/ld+json"]'):
            try:
                data = json.loads(tag.get_text())
            except (ValueError, TypeError):
                continue
            nodes = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
            for node in nodes:
                if isinstance(node, dict) and node.get("@type") == "TVEpisode":
                    video = node.get("video") or {}
                    if isinstance(video, dict):
                        urls.append(video.get("embedUrl"))
    out = []
    for url in dict.fromkeys(u for u in urls if _valid_embed(u)):
        out.append({"name": "DiziFilmİzle - Vidmixi", "extractor": "vidmixi", "url": url,
                    "page_url": page_url, "referer": page_url, "language": "unknown",
                    "key": "dizifilmizle:vidmixi:" + url})
    return out


def _valid_embed(url):
    if not isinstance(url, str):
        return False
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc in ("vidmixi.com", "www.vidmixi.com")
            and bool(re.fullmatch(r"/embed/[A-Za-z0-9_-]+/?", parsed.path)))


def find_sources(ctx, item):
    if item.get("media_type") != "tv" or item.get("season") is None or item.get("episode") is None:
        return []
    home = BASE_URL + "/"
    for path in _build_episode_paths(item):
        url = urljoin(home, path)
        if urlsplit(url).netloc != urlsplit(home).netloc:
            continue
        resp = ctx.get(url, referer=home, headers={**_PAGE_HEADERS, "Referer": home}, operation="sources", raise_for_status=False)
        if resp.status_code in (404, 410):
            continue
        if resp.status_code != 200:
            raise ValueError(f"Bölüm sayfası HTTP {resp.status_code}")
        found = _extract_sources(resp.text, resp.url or url, item)
        if found:
            return found
    return []


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
