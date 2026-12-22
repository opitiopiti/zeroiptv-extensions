import html
import re
from urllib.parse import parse_qs, urljoin, urlparse

ID = "dizisol"
NAME = "DiziSol"
VERSION = 3
TYPE = "series"
BASE_URL = "https://dizisol.com"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "beta"

PROVIDER_MAP = {
    "vidmixi": {"extractor": "vidmixi", "priority": 1},
    "dosyaload": {"extractor": "dosyaload", "priority": 2},
    "imagestoo": {"extractor": "imagestoo", "priority": 3},
    "hdplayersystem": {"extractor": "hdplayersystem", "priority": 4},
    "hlsmoly": {"extractor": "hdplayersystem", "priority": 4},
    "canlidizi": {"extractor": "hlszone", "priority": 5},
    "hlszone": {"extractor": "hlszone", "priority": 5},
    "cortina": {"extractor": "cortinaeaccoladed", "priority": 6},
    "cortinaeaccoladed": {"extractor": "cortinaeaccoladed", "priority": 6},
    "dizipod": {"extractor": "dizipod", "priority": 7},
    "diziyou": {"extractor": "diziyou", "priority": 9},
}

EMBED_TEMPLATES = {
    "dosyaload": "https://www.dosyaload.com/video/{id}",
    "vidmixi": "https://vidmixi.com/embed/{id}",
    "imagestoo": "https://imagestoo.com/embed/{id}",
    "hdplayersystem": "https://hdplayersystem.com/video/{id}",
    "hlsmoly": "https://hlsmoly.com/video/{id}",
    "canlidizi": "https://hlszone.com/video/{id}",
    "hlszone": "https://hlszone.com/video/{id}",
    "cortina": "https://cortinaeaccoladed.com/embed-{id}.html",
    "cortinaeaccoladed": "https://cortinaeaccoladed.com/embed-{id}.html",
    "dizipod": "https://dizipod.com/embed/{id}.mp4",
    "videoplays": "https://videoplays.net/player.html?video={id}",
}

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_PREFIX_RE = re.compile(r"^([a-zA-Z0-9_-]+):([^|]+)(?:\|(.*))?$")

_PAGE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/155.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.7",
}


def _to_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _resolve_target_languages(item: dict) -> list[str]:
    preferred = item.get("preferred_language")
    if preferred is None:
        return ["tr-sub", "tr-dub"]
    if preferred in ("tr-sub", "tr-dub"):
        return [preferred]
    raise ValueError(f"Geçersiz yayın dili: {preferred}")


def _is_valid_https_url(url) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parsed = urlparse(url.strip())
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


def _subtitle_mime(url: str) -> str:
    path = urlparse(url).path.lower()
    if path.endswith(".srt"):
        return "application/x-subrip"
    return "text/vtt"


def _extract_verified_subtitles(entry: dict) -> list[dict]:
    tracks = []
    seen = set()
    candidates = (
        ("subtitleTr", "tr", "Türkçe"),
        ("subtitleEn", "en", "English"),
    )
    for field, lang, label in candidates:
        raw_url = entry.get(field)
        if not isinstance(raw_url, str):
            continue
        url = html.unescape(raw_url.strip())
        if not _is_valid_https_url(url) or url in seen:
            continue
        seen.add(url)
        tracks.append({
            "url": url,
            "language": lang,
            "label": label,
            "mimeType": _subtitle_mime(url),
        })
    return tracks


def _extract_id_from_url(url: str, provider: str | None) -> str | None:
    parsed = urlparse(url)
    path = parsed.path or ""

    patterns_by_provider = {
        "dosyaload": (r"/video/([A-Za-z0-9_-]+)", r"/embed/([A-Za-z0-9_-]+)"),
        "vidmixi": (r"/embed/([A-Za-z0-9_-]+)", r"/video/([A-Za-z0-9_-]+)"),
        "imagestoo": (r"/embed/([A-Za-z0-9_-]+)",),
        "hdplayersystem": (r"/video/([A-Za-z0-9_-]+)", r"/embed/([A-Za-z0-9_-]+)"),
        "hlsmoly": (r"/video/([A-Za-z0-9_-]+)", r"/embed/([A-Za-z0-9_-]+)"),
        "canlidizi": (r"/video/([A-Za-z0-9_-]+)",),
        "hlszone": (r"/video/([A-Za-z0-9_-]+)",),
        "cortina": (r"/embed-([A-Za-z0-9_-]+)\.html",),
        "cortinaeaccoladed": (r"/embed-([A-Za-z0-9_-]+)\.html",),
        "dizipod": (r"/embed/([A-Za-z0-9_-]+)(?:\.mp4)?",),
        "diziyou": (r"/player/([A-Za-z0-9_-]+)\.html",),
        "rapidrame": (r"/rplayer/([A-Za-z0-9_-]+)",),
    }

    for pat in patterns_by_provider.get(provider or "", ()):
        m = re.search(pat, path, re.IGNORECASE)
        if m:
            return m.group(1)

    query = parse_qs(parsed.query)
    for key in ("id", "v", "video", "file", "hash"):
        val = (query.get(key) or [None])[0]
        if val and _ID_RE.fullmatch(val):
            return val

    parts = [p for p in path.split("/") if p]
    if parts:
        last = re.sub(r"\.(html|mp4|php)$", "", parts[-1], flags=re.IGNORECASE)
        if _ID_RE.fullmatch(last):
            return last
    return None


def _parse_source_entry(raw_source: str, explicit_provider: str | None = None):
    raw = html.unescape(raw_source.strip())
    provider = (explicit_provider or "").strip().lower() or None
    source_id = None
    tail_url = None

    match = _PREFIX_RE.match(raw)
    if match:
        prefix = match.group(1).strip().lower()
        cand_id = match.group(2).strip()
        tail = (match.group(3) or "").strip()

        if not provider and prefix in PROVIDER_MAP:
            provider = prefix

        if _ID_RE.fullmatch(cand_id):
            source_id = cand_id

        if tail:
            tail_url = urljoin(BASE_URL + "/", tail)
        elif _is_valid_https_url(cand_id):
            tail_url = cand_id
            source_id = None
    else:
        tail_url = urljoin(BASE_URL + "/", raw)

    if not provider or provider not in PROVIDER_MAP:
        return None, None, None

    if tail_url and _is_valid_https_url(tail_url) and not source_id:
        source_id = _extract_id_from_url(tail_url, provider)

    # 1. Sağlayıcıya özel embed şablonu (özellikle dosyaload -> /video/<id>)
    template = EMBED_TEMPLATES.get(provider)
    if template and source_id and _ID_RE.fullmatch(source_id):
        target_url = template.format(id=source_id)
        if _is_valid_https_url(target_url):
            return provider, source_id, target_url

    # 2. Şablon yoksa veya ID çıkarılamadıysa doğrulanmış tail/doğrudan URL
    if tail_url and _is_valid_https_url(tail_url):
        return provider, source_id, tail_url

    return None, None, None


def _get_episodes(ctx, host: str, tmdb_id: int) -> list[dict]:
    url = f"{host}/api/movies/by-tmdb/{tmdb_id}/episodes"
    headers = dict(_PAGE_HEADERS)
    headers["Referer"] = host + "/"
    headers["Origin"] = host

    resp = ctx.get(
        url,
        referer=host + "/",
        headers=headers,
        operation="sources",
        raise_for_status=False,
    )
    if resp.status_code in (404, 410):
        return []
    if resp.status_code != 200:
        raise ValueError(f"DiziSol API HTTP {resp.status_code}")

    data = resp.json()
    if not isinstance(data, list):
        raise ValueError("DiziSol geçersiz bölüm JSON verisi")
    return data


def _collect_candidates(rows: list[dict], tmdb_id: int, season: int, episode: int) -> list[dict]:
    candidates = []
    seen = set()

    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("isActive") is False:
            continue
        if _to_int(row.get("tmdbId")) != tmdb_id:
            continue
        if _to_int(row.get("season")) != season:
            continue
        if _to_int(row.get("episode")) != episode:
            continue

        entries = [(row, 0)]
        nested = row.get("sources")
        if isinstance(nested, list):
            for sub in nested:
                if isinstance(sub, dict):
                    entries.append((sub, _to_int(sub.get("priority"), 999)))

        for entry, api_priority in entries:
            if entry.get("isActive") is False:
                continue

            raw_source = (
                entry.get("sourceUrl")
                or entry.get("url")
                or entry.get("embedUrl")
            )
            if not isinstance(raw_source, str) or not raw_source.strip():
                continue

            provider, source_id, target_url = _parse_source_entry(
                raw_source,
                explicit_provider=entry.get("provider"),
            )
            if not provider or not target_url:
                continue

            cfg = PROVIDER_MAP[provider]
            entry_id = entry.get("id")
            if entry_id is None:
                entry_id = row.get("id")
            key_tail = source_id or entry_id or "main"
            dedup_key = (provider, str(key_tail), target_url)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            subtitles = _extract_verified_subtitles(entry) or _extract_verified_subtitles(row)
            has_tr_sub = any(t["language"] == "tr" for t in subtitles)

            candidates.append({
                "provider": provider,
                "extractor": cfg["extractor"],
                "priority": _to_int(cfg.get("priority"), 999),
                "api_priority": api_priority,
                "key_tail": str(key_tail),
                "url": target_url,
                "has_tr_sub": has_tr_sub,
                "subtitles": subtitles,
            })

    candidates.sort(key=lambda c: (c["priority"], c["api_priority"]))
    return candidates


def find_sources(ctx, item):
    if item.get("media_type") != "tv":
        return []

    tmdb_id = _to_int(item.get("tmdb_id") or item.get("tmdbId"))
    season = _to_int(item.get("season"), 1)
    episode = _to_int(item.get("episode"))

    if not tmdb_id or tmdb_id < 1:
        return []
    if season is None or season < 0 or episode is None or episode < 1:
        return []

    target_languages = _resolve_target_languages(item)
    hosts = [BASE_URL] + [f"https://{h}" for h in PREVIOUS_HOSTS if h]

    rows = []
    matched_host = BASE_URL
    for host in hosts:
        rows = _get_episodes(ctx, host, tmdb_id)
        if rows:
            matched_host = host
            break

    if not rows:
        return []

    candidates = _collect_candidates(rows, tmdb_id, season, episode)
    if not candidates:
        return []

    sources = []
    for cand in candidates:
        provider = cand["provider"]
        extractor = cand["extractor"]
        key_tail = cand["key_tail"]

        languages_for_cand = []
        for lang in target_languages:
            if (
                lang == "tr-sub"
                and not cand["has_tr_sub"]
                and item.get("preferred_language") is None
            ):
                continue
            languages_for_cand.append(lang)

        if not languages_for_cand:
            languages_for_cand = list(target_languages)

        for lang in languages_for_cand:
            sources.append({
                "name": f"DiziSol ({provider})",
                "extractor": extractor,
                "url": cand["url"],
                "language": lang,
                "key": f"dizisol:{tmdb_id}:{season}:{episode}:{provider}:{key_tail}:{lang}",
                "referer": matched_host + "/",
                "verified_subtitles": cand["subtitles"],
            })

    return sources[:100]


def resolve_source(ctx, source):
    media = ctx.extract(source["extractor"], source)
    if not isinstance(media, dict):
        return media

    verified = [
        t for t in (source.get("verified_subtitles") or [])
        if isinstance(t, dict) and _is_valid_https_url(t.get("url"))
    ]
    if verified:
        merged = list(media.get("subtitles") or []) + verified
        media["subtitles"] = list(
            {t["url"]: t for t in merged if isinstance(t, dict) and t.get("url")}.values()
        )[:50]

    return media
