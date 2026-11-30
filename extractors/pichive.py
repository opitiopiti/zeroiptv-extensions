
import json
import re
from urllib.parse import urlparse

ID = "pichive"
VERSION = 4
ENABLED = True

HOST = "four.pichive.online"

HEADERS = {
    "User-Agent": "ZeroIPTV/2.1.0",
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": (
        "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"
    ),
}


def _valid_host(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()

        return (
            parsed.scheme == "https"
            and not parsed.username
            and not parsed.password
            and (
                host == HOST
                or host.endswith(".pichive.online")
            )
        )

    except Exception:
        return False


def _extract_config(html):
    match = re.search(
        r"window\.NP_CONFIG\s*=\s*",
        html,
    )

    if not match:
        return None

    try:
        config, _ = json.JSONDecoder().raw_decode(
            html[match.end():].lstrip()
        )

        return config if isinstance(config, dict) else None

    except (ValueError, TypeError):
        return None


def resolve(ctx, source):
    url = source.get("url")
    referer = source.get("referer")

    if not url:
        raise ValueError("Pichive: URL missing")

    if not _valid_host(url):
        raise ValueError("Pichive: unsupported host")

    response = ctx.get(
        url,
        headers=HEADERS,
        referer=referer,
        operation="extractor",
        raise_for_status=False,
    )

    status = response.status_code

    if status in (401, 403):
        raise RuntimeError(
            f"Pichive: iframe HTTP {status}; "
            "authorized access required"
        )

    if status == 429:
        raise RuntimeError(
            "Pichive: HTTP 429; rate limit exceeded"
        )

    if not 200 <= status < 300:
        raise RuntimeError(
            f"Pichive: iframe HTTP {status}"
        )

    config = _extract_config(response.text)

    if not config:
        raise ValueError(
            "Pichive: NP_CONFIG not found"
        )

    if config.get("gate"):
        raise RuntimeError(
            "Pichive: protected player gate detected; "
            "authorized playback token is required"
        )

    sources = config.get("sources") or []
    subtitles_data = config.get("subtitles") or []

    if not sources:
        raise ValueError("Pichive: no sources found")

    selected = None

    for item in sources:
        if not isinstance(item, dict):
            continue

        master = item.get("master")

        if isinstance(master, str) and master.startswith(
            "https://"
        ):
            selected = item
            break

    if not selected:
        raise ValueError(
            "Pichive: no usable master playlist"
        )

    media_url = selected["master"]

    media_headers = {
        "User-Agent": HEADERS["User-Agent"],
        "Accept": "*/*",
        "Accept-Language": HEADERS["Accept-Language"],
        "Referer": response.url,
    }

    subtitles = []

    for item in subtitles_data:
        if not isinstance(item, dict):
            continue

        subtitle_url = item.get("url")

        if not isinstance(subtitle_url, str):
            continue

        if not subtitle_url.startswith("https://"):
            continue

        subtitles.append({
            "url": subtitle_url,
            "lang": item.get("lang") or "unknown",
            "label": item.get("label") or "Subtitle",
        })

    return {
        "url": media_url,
        "mimeType": "application/vnd.apple.mpegurl",
        "headers": media_headers,
        "manifestHeaders": media_headers,
        "subtitles": subtitles,
    }
