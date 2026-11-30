
import json
import re
from urllib.parse import urlparse

ID = "pichive"
VERSION = 3
ENABLED = True

HOST = "four.pichive.online"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/156.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}


def _valid_host(url):
    try:
        host = (urlparse(url).hostname or "").lower()
        return host == HOST or host.endswith(".pichive.online")
    except Exception:
        return False


def _extract_config(html):
    match = re.search(
        r"window\.NP_CONFIG\s*=\s*(\{.*?\});",
        html,
        re.S,
    )

    if not match:
        return None

    try:
        return json.loads(match.group(1))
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

    if not 200 <= response.status_code < 300:
        raise RuntimeError(f"Pichive: iframe HTTP {response.status_code}; authorized access required")

    config = _extract_config(response.text)

    if not config:
        raise ValueError("Pichive: NP_CONFIG not found")

    # Do not attempt to bypass a protected player gate.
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

        if master and master.startswith(("https://", "http://")):
            selected = item
            break

    if not selected:
        raise ValueError("Pichive: no usable master playlist")

    media_url = selected["master"]

    media_headers = {
        "User-Agent": HEADERS["User-Agent"],
        "Referer": response.url,
        "Origin": "https://four.pichive.online",
    }

    subtitles = []

    for item in subtitles_data:
        if not isinstance(item, dict):
            continue

        subtitle_url = item.get("url")

        if not subtitle_url:
            continue

        if not subtitle_url.startswith(("https://", "http://")):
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
