import base64
import binascii
import json
import re
from urllib.parse import urljoin, urlsplit

ID = "canlidizi_player"
VERSION = 2
ENABLED = True
CHANNEL = "stable"

_KEY_RE = re.compile(r"""(?:var|let|const)\s+_k\s*=\s*["']([^"']+)["']""")
_DATA_RE = re.compile(r"""(?:var|let|const)\s+_d\s*=\s*["']([^"']+)["']""")
_M3U8_RE = re.compile(r"""https?://[^\s"'<>\\]+\.m3u8(?:\?[^\s"'<>\\]*)?""", re.I)

_BASE_MEDIA_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "cross-site",
}


def _decode_d_payload(html: str) -> dict | None:
    key_m = _KEY_RE.search(html)
    data_m = _DATA_RE.search(html)
    if not key_m or not data_m:
        return None

    key = key_m.group(1)
    if not key:
        return None

    cleaned = re.sub(r"\s+", "", data_m.group(1).strip())
    std = cleaned.replace("-", "+").replace("_", "/")
    pad = (-len(std)) % 4
    if pad:
        std += "=" * pad

    try:
        raw = base64.b64decode(std, validate=False)
    except (binascii.Error, ValueError):
        if re.fullmatch(r"[0-9a-fA-F]+", cleaned) and len(cleaned) % 2 == 0:
            raw = bytes.fromhex(cleaned)
        else:
            return None

    decoded = bytes(v ^ ord(key[i % len(key)]) for i, v in enumerate(raw))
    payload = json.loads(decoded.decode("utf-8", errors="replace"))
    return payload if isinstance(payload, dict) else None


def _guess_subtitle_mime(url: str) -> str:
    if urlsplit(url).path.lower().endswith(".srt"):
        return "application/x-subrip"
    return "text/vtt"


def _map_lang(label: str | None) -> str:
    low = (label or "").strip().lower()
    if low.startswith(("tr", "turkish", "türkçe")):
        return "tr"
    if low.startswith(("en", "english")):
        return "en"
    return low[:2] if len(low) >= 2 else "und"


def _build_media_headers(video_url: str, page_url: str) -> dict[str, str]:
    headers = dict(_BASE_MEDIA_HEADERS)
    video_host = (urlsplit(video_url).hostname or "").lower()
    page_parts = urlsplit(page_url)

    # twimg CDN'de site Referer/Origin 403 üretebildiği için yalnızca aynı origin'de ekle.
    if "twimg.com" not in video_host and page_parts.scheme == "https" and page_parts.hostname:
        headers["Referer"] = page_url
        headers["Origin"] = f"{page_parts.scheme}://{page_parts.hostname}"
    return headers


def resolve(ctx, source):
    player_url = source.get("url")
    if not player_url:
        raise ValueError("Eksik player URL")

    referer = source.get("referer") or player_url
    resp = ctx.get(
        player_url,
        referer=referer,
        headers={
            "User-Agent": _BASE_MEDIA_HEADERS["User-Agent"],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": _BASE_MEDIA_HEADERS["Accept-Language"],
        },
        operation="extractor",
        raise_for_status=False,
    )
    if resp.status_code != 200:
        raise ValueError(f"Player HTTP {resp.status_code}")

    html = resp.text
    video_urls: list[str] = []
    subtitles: list[dict] = []
    seen_subs: set[str] = set()

    payload = _decode_d_payload(html)
    if payload:
        for group in ("d", "m"):
            for entry in payload.get(group) or []:
                if not isinstance(entry, dict):
                    continue
                raw_file = entry.get("file") or entry.get("url")
                if not raw_file:
                    continue
                link = urljoin(resp.url, str(raw_file).replace("\\/", "/").strip())
                if ".m3u8" in link.lower() and link not in video_urls:
                    video_urls.append(link)

        for entry in payload.get("t") or []:
            if not isinstance(entry, dict):
                continue
            raw_file = entry.get("file") or entry.get("url")
            if not raw_file:
                continue
            link = urljoin(resp.url, str(raw_file).replace("\\/", "/").strip())
            parts = urlsplit(link)
            if parts.scheme != "https" or not parts.hostname:
                continue
            if not parts.path.lower().endswith((".vtt", ".srt")) or link in seen_subs:
                continue
            seen_subs.add(link)
            label = str(entry.get("label") or "Türkçe").strip()
            subtitles.append({
                "url": link,
                "language": _map_lang(label),
                "label": label,
                "mimeType": _guess_subtitle_mime(link),
            })

    if not video_urls:
        for match in _M3U8_RE.findall(html.replace("\\/", "/")):
            if match not in video_urls:
                video_urls.append(match)

    if not video_urls:
        raise ValueError("Çözümlenmiş .m3u8 akışı bulunamadı")

    video_url = video_urls[0]
    media_headers = _build_media_headers(video_url, resp.url)

    return {
        "url": video_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": dict(media_headers),
        "headers": dict(media_headers),
        "subtitles": subtitles[:50],
    }
