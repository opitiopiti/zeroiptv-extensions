import json
import re
from urllib.parse import urljoin, urlsplit

ID = "dizibal_player"
VERSION = 1
ENABLED = True
CHANNEL = "stable"

_PLAYER_RE = re.compile(r"window\s*\.\s*__PLAYER__\s*=\s*")

_PAGE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Sec-Fetch-Dest": "iframe",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "cross-site",
}


def _origin_from_url(raw_url: str) -> str:
    parsed = urlsplit(raw_url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return ""


def _guess_subtitle_mime(url: str) -> str:
    path = urlsplit(url).path.lower()
    if path.endswith(".srt"):
        return "application/x-subrip"
    return "text/vtt"


def _normalize_lang(raw_lang: str, label: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]", "", (raw_lang or "").strip().lower())
    if cleaned and cleaned != "und":
        return cleaned.split("-", 1)[0]
    low = (label or "").strip().lower()
    if low.startswith(("tr", "turkish", "türkçe")):
        return "tr"
    if low.startswith(("en", "english")):
        return "en"
    return "und"


def _extract_player_payload(html: str, base_url: str) -> tuple[str, list[dict]]:
    match = _PLAYER_RE.search(html)
    if not match:
        raise ValueError("window.__PLAYER__ bulunamadı")

    tail = html[match.end():].lstrip()
    player, _ = json.JSONDecoder().raw_decode(tail)
    if not isinstance(player, dict):
        raise ValueError("Geçersiz __PLAYER__ verisi")

    raw_stream = player.get("stream")
    if not isinstance(raw_stream, str) or not raw_stream.strip():
        raise ValueError("Stream bağlantısı bulunamadı")

    stream_url = urljoin(base_url, raw_stream.strip())

    subtitles: list[dict] = []
    seen: set[str] = set()
    for idx, sub in enumerate(player.get("subs") or [], 1):
        if not isinstance(sub, dict):
            continue
        raw_src = sub.get("src")
        if not isinstance(raw_src, str) or not raw_src.strip():
            continue
        src = urljoin(base_url, raw_src.strip())
        if src in seen:
            continue
        seen.add(src)

        label = str(sub.get("label") or f"Sub {idx}").strip()
        lang = _normalize_lang(str(sub.get("lang") or ""), label)
        subtitles.append({
            "url": src,
            "language": lang,
            "label": label,
            "mimeType": _guess_subtitle_mime(src),
        })

    return stream_url, subtitles


def resolve(ctx, source):
    player_url = source.get("url")
    if not player_url:
        raise ValueError("Eksik player URL")

    referer = source.get("referer") or (_origin_from_url(player_url) + "/")
    origin = _origin_from_url(referer) or _origin_from_url(player_url)

    page_headers = dict(_PAGE_HEADERS)
    if origin:
        page_headers["Origin"] = origin

    resp = ctx.get(
        player_url,
        referer=referer,
        headers=page_headers,
        operation="extractor",
        raise_for_status=False,
    )
    if resp.status_code != 200:
        raise ValueError(f"Player HTTP {resp.status_code}")

    final_url = getattr(resp, "url", None) or player_url
    stream_url, subtitles = _extract_player_payload(resp.text, final_url)

    stream_origin = _origin_from_url(final_url)
    media_headers = {
        "User-Agent": _PAGE_HEADERS["User-Agent"],
        "Accept": "*/*",
        "Accept-Language": _PAGE_HEADERS["Accept-Language"],
        "Referer": final_url,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    if stream_origin:
        media_headers["Origin"] = stream_origin

    return {
        "url": stream_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": dict(media_headers),
        "headers": dict(media_headers),
        "subtitles": subtitles[:50],
    }
