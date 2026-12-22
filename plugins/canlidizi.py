import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

ID = "canlidizi"
NAME = "CanlıDizi"
VERSION = 2
TYPE = "series"
BASE_URL = "https://www.canlidizi14.org"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "stable"

EPISODE_PATTERNS = (
    "/{slug}-{episode}-bolum-izle-full.html",
    "/{slug}-{season}-sezon-{episode}-bolum-izle-full.html",
    "/{slug}-{season}-sezon-{episode}-bolum-izle.html",
)

_PLAYER_URL_RE = re.compile(
    r"https?://(?:www\.)?hlszone\.com/video/[A-Za-z0-9_-]+|/player/video/[A-Za-z0-9_-]+"
)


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
    return candidates[:16]


def _build_episode_paths(item: dict) -> list[str]:
    paths = list(item.get("candidate_paths") or [])
    if paths:
        return [p for p in paths if isinstance(p, str) and p.startswith("/")][:64]

    season = item.get("season", 1)
    episode = item.get("episode")
    if episode is None:
        return []

    generated = []
    for slug in _slugify_candidates(item):
        for pattern in EPISODE_PATTERNS:
            path = pattern.format(slug=slug, season=season, episode=episode)
            if path not in generated:
                generated.append(path)
    return generated[:48]


def _is_player_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path
    if "hlszone.com" in host and "/video/" in path:
        return True
    return "/player/video/" in path


def _extract_player_urls(html: str, page_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    urls = []

    for iframe in soup.find_all("iframe"):
        src = iframe.get("src") or iframe.get("data-src")
        if not src:
            continue
        full = urljoin(page_url, src.strip())
        if _is_player_url(full) and full not in urls:
            urls.append(full)

    for match in _PLAYER_URL_RE.findall(html):
        full = urljoin(page_url, match)
        if _is_player_url(full) and full not in urls:
            urls.append(full)

    return urls


def _extractor_for_player_url(player_url: str) -> str:
    host = (urlparse(player_url).hostname or "").lower()
    if "hlszone" in host:
        return "hlszone"
    return "canlidizi_player"


def find_sources(ctx, item):
    if item.get("media_type") != "tv":
        return []

    target_languages = _resolve_target_languages(item)
    candidate_paths = _build_episode_paths(item)
    if not candidate_paths:
        return []

    hosts = [BASE_URL] + [f"https://{h}" for h in PREVIOUS_HOSTS if h]
    matched_page_url = None
    player_urls = []

    for host in hosts:
        for path in candidate_paths:
            page_url = urljoin(host + "/", path.lstrip("/"))
            resp = ctx.get(
                page_url,
                referer=host + "/",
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
                "name": f"CanlıDizi ({extractor_id}) #{idx + 1}",
                "extractor": extractor_id,
                "url": player_url,
                "language": lang,
                "key": f"canlidizi:{extractor_id}:{lang}:{path_id}",
                "referer": matched_page_url,
            })

    return sources[:100]


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
