import re
from urllib.parse import urlencode, urljoin, urlparse

from bs4 import BeautifulSoup

ID = "dizibal"
NAME = "DiziBal"
VERSION = 2
TYPE = "series"
BASE_URL = "https://dizibal.org"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "stable"

EPISODE_PATTERNS = (
    "/series/{slug}/season/{season}/episode/{episode}/",
    "/series/{slug}/season/{season}/episode/{episode}",
)

_IFRAME_URL_RE = re.compile(
    r"""https?://[^\s"'<>\\)]*(?:pilavyerplay|s\.php\?s=|/embed/|/player/)[^\s"'<>\\)]*""",
    re.I,
)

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
    season = item.get("season")
    episode = item.get("episode")
    if season is None or episode is None:
        return []

    ordered: list[str] = []

    def _add(path: str) -> None:
        if isinstance(path, str) and path.startswith("/") and path not in ordered:
            ordered.append(path)

    for path in item.get("candidate_paths") or []:
        _add(path)

    for slug in _slugify_candidates(item):
        for pattern in EPISODE_PATTERNS:
            _add(pattern.format(slug=slug, season=season, episode=episode))

    return ordered[:64]


def _is_player_iframe(url: str, page_host: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    full_lower = url.lower()
    if any(
        skip in host
        for skip in (
            "google",
            "facebook",
            "twitter",
            "x.com",
            "instagram",
            "tiktok",
            "googletagmanager",
            "histats",
        )
    ):
        return False
    if "pilavyerplay" in host or "s.php?s=" in full_lower:
        return True
    if host != page_host:
        return True
    return any(tok in parsed.path.lower() for tok in ("/embed", "/player", "/video/"))


def _extract_deferred_player_urls(soup: BeautifulSoup, page_url: str) -> list[str]:
    urls: list[str] = []

    for template in soup.select("template[data-tbx-defer]"):
        # Bazı parser'larda template içeriği inner HTML yerine string/fragment olarak gelebilir
        fragment_html = template.decode_contents()
        frag_soup = BeautifulSoup(fragment_html, "html.parser")

        player = frag_soup.select_one("[data-pv]")
        script = frag_soup.select_one("script[src]")
        if not player or not script:
            continue

        data_pv = (player.get("data-pv") or "").strip()
        script_src = (script.get("src") or "").strip()
        if not data_pv or not script_src:
            continue

        script_url = urljoin(page_url, script_src)
        player_url = urljoin(script_url, "s.php") + "?" + urlencode({"s": data_pv})
        if player_url not in urls:
            urls.append(player_url)

    return urls


def _extract_iframe_urls(html: str, page_url: str) -> list[str]:
    page_host = (urlparse(page_url).hostname or "").lower()
    soup = BeautifulSoup(html, "html.parser")
    urls: list[str] = []

    # 1. Öncelik: DiziBal'ın asıl oynatıcı yapısı (<template data-tbx-defer>)
    for deferred_url in _extract_deferred_player_urls(soup, page_url):
        if deferred_url not in urls:
            urls.append(deferred_url)

    # 2. Yedek: Doğrudan iframe / embed etiketleri
    for tag in soup.find_all(["iframe", "embed"]):
        for attr in ("src", "data-src", "data-lazy-src", "data-url"):
            raw = tag.get(attr)
            if not raw:
                continue
            full = urljoin(page_url, str(raw).strip())
            if _is_player_iframe(full, page_host) and full not in urls:
                urls.append(full)

    # 3. Son yedek: Regex ile gömülü oynatıcı URL'leri
    for match in _IFRAME_URL_RE.findall(html.replace("\\/", "/")):
        full = urljoin(page_url, match.strip())
        if _is_player_iframe(full, page_host) and full not in urls:
            urls.append(full)

    return urls


def _page_headers_for(referer: str) -> dict[str, str]:
    headers = dict(_PAGE_HEADERS)
    headers["Referer"] = referer
    return headers


def _source_key_id(embed_url: str, idx: int) -> str:
    parsed = urlparse(embed_url)
    if "s=" in parsed.query:
        for part in parsed.query.split("&"):
            if part.startswith("s=") and len(part) > 2:
                return part[2:]
    tail = parsed.path.rstrip("/").split("/")[-1]
    return tail or str(idx)


def find_sources(ctx, item):
    if item.get("media_type") != "tv":
        return []

    target_languages = _resolve_target_languages(item)
    candidate_paths = _build_episode_paths(item)
    if not candidate_paths:
        return []

    hosts = [BASE_URL] + [f"https://{h}" for h in PREVIOUS_HOSTS if h]
    matched_url = None
    embeds: list[str] = []

    for host in hosts:
        home_ref = host + "/"
        for path in candidate_paths:
            page_url = urljoin(home_ref, path.lstrip("/"))
            resp = ctx.get(
                page_url,
                referer=home_ref,
                headers=_page_headers_for(home_ref),
                operation="sources",
                raise_for_status=False,
            )
            if resp.status_code in (404, 410):
                continue
            if resp.status_code != 200:
                raise ValueError(f"Bölüm sayfası HTTP {resp.status_code}")

            found = _extract_iframe_urls(resp.text, resp.url)
            if found:
                matched_url = resp.url
                embeds = found
                break
        if matched_url:
            break

    if not matched_url or not embeds:
        return []

    sources = []
    for idx, embed_url in enumerate(embeds):
        key_id = _source_key_id(embed_url, idx)
        for lang in target_languages:
            sources.append({
                "name": f"DiziBal (dizibal_player) #{idx + 1}",
                "extractor": "dizibal_player",
                "url": embed_url,
                "language": lang,
                "key": f"dizibal:dizibal_player:{lang}:{key_id}",
                "referer": matched_url,
            })

    return sources[:100]


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
