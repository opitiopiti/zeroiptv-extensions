import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

ID = "dizidad"
NAME = "DiziDAD"
VERSION = 1
TYPE = "series"
BASE_URL = "https://www.dizidad.com"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "stable"

EPISODE_PATTERNS = (
    "/{slug}-{season}-sezon-{episode}-bolum-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum-izle",
    "/{slug}-{episode}-bolum-izle/",
    "/{slug}-{episode}-bolum-izle",
)

_SEASONLESS_PATTERNS = (
    "/{slug}-{episode}-bolum-izle/",
    "/{slug}-{episode}-bolum-izle",
)

_EMBED_URL_RE = re.compile(
    r"""https?://(?:www\.)?(?:hlsmoly\.com|hlszone\.com|hdplayersystem\.com)/video/[A-Za-z0-9_-]+""",
    re.I,
)

_PAGE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Sec-CH-UA": '"Google Chrome";v="137", "Chromium";v="137", "Not/A)Brand";v="24"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
}


def _resolve_target_languages(item: dict) -> list[str]:
    preferred = item.get("preferred_language")
    if preferred is None:
        return ["tr-sub", "tr-dub"]
    if preferred in ("tr-sub", "tr-dub"):
        return [preferred]
    raise ValueError(f"Geçersiz yayın dili: {preferred}")


def _slugify_candidates(item: dict) -> list[str]:
    candidates = []
    for raw in (
        *(item.get("slug_candidates") or []),
        *(item.get("title_candidates") or []),
        item.get("title"),
        item.get("original_title"),
    ):
        if not raw:
            continue
        s = str(raw).strip().lower()
        s = (
            s.replace("ç", "c")
            .replace("ğ", "g")
            .replace("ı", "i")
            .replace("ö", "o")
            .replace("ş", "s")
            .replace("ü", "u")
        )
        s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
        if s and s not in candidates:
            candidates.append(s)
    return candidates[:12]


def _build_episode_paths(item: dict) -> list[str]:
    season = item.get("season", 1)
    episode = item.get("episode")
    if episode is None:
        return []

    slugs = _slugify_candidates(item)
    ordered: list[str] = []

    def _add(path: str) -> None:
        if isinstance(path, str) and path.startswith("/") and path not in ordered:
            ordered.append(path)

    # 1) Tek sezon / sezon-sız kalıplar
    if season in (None, 1):
        for slug in slugs:
            for pattern in _SEASONLESS_PATTERNS:
                _add(pattern.format(slug=slug, episode=episode))

    # 2) Runtime'ın gönderdiği candidate_paths
    for path in item.get("candidate_paths") or []:
        _add(path)

    # 3) Sezonlu kalıplar
    for slug in slugs:
        for pattern in EPISODE_PATTERNS:
            _add(pattern.format(slug=slug, season=season, episode=episode))

    return ordered[:64]


def _is_player_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    path = parsed.path.lower()
    if any(k in host for k in ("hlsmoly", "hlszone", "hdplayersystem")):
        return True
    return any(tok in path for tok in ("/video/", "/embed/", "/player/"))


def _collect_jsonld_embed_urls(node, page_url: str, out: list[str]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect_jsonld_embed_urls(item, page_url, out)
        return
    if not isinstance(node, dict):
        return

    embed_url = node.get("embedUrl")
    if isinstance(embed_url, str) and embed_url.strip():
        full = urljoin(page_url, embed_url.strip())
        if _is_player_url(full) and full not in out:
            out.append(full)

    for key in ("@graph", "video", "itemListElement"):
        if key in node:
            _collect_jsonld_embed_urls(node[key], page_url, out)


def _extract_player_urls(html: str, page_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    urls: list[str] = []

    # 1. Öncelik: JSON-LD VideoObject / TVEpisode içindeki embedUrl
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        _collect_jsonld_embed_urls(data, page_url, urls)

    # 2. Yedek: iframe / embed etiketleri
    for tag in soup.find_all(["iframe", "embed"]):
        for attr in ("src", "data-src", "data-lazy-src", "data-url"):
            raw = tag.get(attr)
            if not raw:
                continue
            full = urljoin(page_url, str(raw).strip())
            if _is_player_url(full) and full not in urls:
                urls.append(full)

    # 3. Son yedek: HTML içi regex
    for match in _EMBED_URL_RE.findall(html.replace("\\/", "/")):
        full = urljoin(page_url, match.strip())
        if _is_player_url(full) and full not in urls:
            urls.append(full)

    return urls


def _extractor_for_player_url(player_url: str) -> str:
    host = (urlparse(player_url).hostname or "").lower()
    if "hlszone" in host:
        return "hlszone"
    if any(k in host for k in ("hlsmoly", "hdplayersystem")):
        return "hdplayersystem"
    return "hdplayersystem"


def _page_headers_for(host: str, referer: str) -> dict[str, str]:
    headers = dict(_PAGE_HEADERS)
    headers["Referer"] = referer
    headers["Origin"] = host
    return headers


def find_sources(ctx, item):
    if item.get("media_type") != "tv":
        return []

    target_languages = _resolve_target_languages(item)
    candidate_paths = _build_episode_paths(item)
    if not candidate_paths:
        return []

    hosts = [BASE_URL] + [f"https://{h}" for h in PREVIOUS_HOSTS if h]
    matched_page_url = None
    player_urls: list[str] = []

    for host in hosts:
        home_referer = host + "/"
        for path in candidate_paths:
            page_url = urljoin(home_referer, path.lstrip("/"))
            resp = ctx.get(
                page_url,
                referer=home_referer,
                headers=_page_headers_for(host, home_referer),
                operation="sources",
                raise_for_status=False,
            )
            if resp.status_code in (404, 410):
                continue
            if resp.status_code != 200:
                raise ValueError(f"Bölüm sayfası HTTP {resp.status_code}")

            found = _extract_player_urls(resp.text, resp.url)
            if found:
                matched_page_url = resp.url
                player_urls = found
                break
        if matched_page_url:
            break

    if not matched_page_url or not player_urls:
        return []

    sources = []

    for idx, player_url in enumerate(player_urls):
        extractor_id = _extractor_for_player_url(player_url)
        path_id = urlparse(player_url).path.rstrip("/").split("/")[-1] or str(idx)
        for lang in target_languages:
            sources.append({
                "name": f"DiziDAD ({extractor_id}) #{idx + 1}",
                "extractor": extractor_id,
                "url": player_url,
                "language": lang,
                "key": f"dizidad:{extractor_id}:{lang}:{path_id}",
                "referer": matched_page_url,
            })

    return sources[:100]


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
