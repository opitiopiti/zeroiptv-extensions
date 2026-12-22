import base64
import json
import re
from urllib.parse import urljoin, urlsplit

ID = "canlidizi_player"
VERSION = 1
ENABLED = True
CHANNEL = "stable"

_KEY_RE = re.compile(r"""var\s+_k\s*=\s*["']([^"']+)["']""")
_DATA_RE = re.compile(r"""var\s+_d\s*=\s*["']([^"']+)["']""")

_MEDIA_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _decode_payload(html: str) -> dict:
    key_match = _KEY_RE.search(html)
    data_match = _DATA_RE.search(html)
    if not key_match or not data_match:
        raise ValueError("Player payload bulunamadı (_k / _d)")

    key = key_match.group(1)
    if not key:
        raise ValueError("Boş _k anahtarı")

    raw = base64.b64decode(data_match.group(1).strip(), validate=True)
    decoded = bytes(
        value ^ ord(key[i % len(key)])
        for i, value in enumerate(raw)
    )
    payload = json.loads(decoded.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Geçersiz player JSON yapısı")
    return payload


def _guess_subtitle_mime(url: str) -> str:
    path = urlsplit(url).path.lower()
    if path.endswith(".srt"):
        return "application/x-subrip"
    return "text/vtt"


def resolve(ctx, source):
    player_url = source.get("url")
    if not player_url:
        raise ValueError("Eksik player URL")

    referer = source.get("referer") or player_url
    headers = {
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    response = ctx.get(
        player_url,
        referer=referer,
        headers=headers,
        operation="extractor",
        raise_for_status=False,
    )
    if response.status_code != 200:
        raise ValueError(f"Player HTTP {response.status_code}")

    payload = _decode_payload(response.text)

    video_url = None
    subtitles = []
    seen_subs = set()

    for group in ("d", "m", "t"):
        items = payload.get(group) or []
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            raw_file = item.get("file")
            if not raw_file:
                continue

            link = urljoin(response.url, str(raw_file))
            parts = urlsplit(link)
            if parts.scheme != "https" or not parts.hostname:
                continue

            lower_path = parts.path.lower()
            if lower_path.endswith(".m3u8") and video_url is None:
                video_url = link
            elif lower_path.endswith((".vtt", ".srt")) and link not in seen_subs:
                seen_subs.add(link)
                subtitles.append({
                    "url": link,
                    "language": "tr",
                    "label": "Türkçe",
                    "mimeType": _guess_subtitle_mime(link),
                })

    if not video_url:
        raise ValueError("Çözümlenmiş .m3u8 akışı bulunamadı")

    media_headers = dict(_MEDIA_HEADERS)
    media_headers["Referer"] = response.url

    return {
        "url": video_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": media_headers,
        "headers": dict(media_headers),
        "subtitles": subtitles[:50],
    }
