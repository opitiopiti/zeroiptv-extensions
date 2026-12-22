from urllib.parse import urlencode, urlsplit

ID = "dizibal_player"
VERSION = 3
ENABLED = True
CHANNEL = "stable"

_API_URL = (
    "https://zeroiptv-xtream.zeroipday.workers.dev"
    "/api/extractor/resolve"
)


# ==================================================
# YARDIMCI FONKSIYONLAR
# ==================================================

def _valid_url(url):
    if not isinstance(url, str):
        return False

    try:
        parts = urlsplit(url)

        return (
            parts.scheme == "https"
            and bool(parts.hostname)
            and parts.username is None
            and parts.password is None
        )

    except ValueError:
        return False


def _subtitle_mime(url):
    path = urlsplit(url).path.lower()

    if path.endswith(".srt"):
        return "application/x-subrip"

    return "text/vtt"


def _normalize_language(language):
    return (
        str(language or "und")
        .strip()
        .lower()
        .replace("_", "-")
    ) or "und"


# ==================================================
# EXTRACTOR
# ==================================================

def resolve(ctx, source):

    player_url = source.get("url")

    if not _valid_url(player_url):
        raise ValueError("Gecersiz Dizibal Player URL")

    # ==============================================
    # VPS EXTRACTOR API
    # ==============================================

    query = urlencode({
        "extractor": "dizibal",
        "url": player_url,
    })

    api_url = f"{_API_URL}?{query}"

    response = ctx.get(
        api_url,
        headers={
            "Accept": "application/json",
        },
        operation="extractor",
        raise_for_status=False,
    )

    if response.status_code != 200:
        raise ValueError(
            f"Extractor API HTTP {response.status_code}"
        )

    try:
        result = response.json()

    except Exception as exc:
        raise ValueError(
            "Extractor API gecersiz JSON"
        ) from exc

    if not isinstance(result, dict):
        raise ValueError("Gecersiz extractor cevabi")

    if not result.get("success"):
        raise ValueError("Extractor basarisiz")

    # ==============================================
    # VIDEO
    # ==============================================

    sources = [
        item
        for item in (result.get("sources") or [])
        if isinstance(item, dict)
        and _valid_url(item.get("url"))
    ]

    if not sources:
        raise ValueError("Video kaynagi bulunamadi")

    video_url = sources[0]["url"]

    # ==============================================
    # AUDIO
    # ==============================================

    audio = []

    for item in result.get("audio") or []:

        if not isinstance(item, dict):
            continue

        audio_url = item.get("url")

        if not _valid_url(audio_url):
            continue

        audio.append({
            "url": audio_url,
            "language": _normalize_language(
                item.get("language")
            ),
            "label": (
                item.get("name")
                or item.get("label")
                or "Unknown"
            ),
            "group_id": item.get("group_id"),
            "default": bool(item.get("default")),
        })

    # ==============================================
    # SUBTITLES
    # ==============================================

    subtitles = []
    seen = set()

    for item in result.get("subtitles") or []:

        if not isinstance(item, dict):
            continue

        subtitle_url = item.get("url")

        if not _valid_url(subtitle_url):
            continue

        if subtitle_url in seen:
            continue

        seen.add(subtitle_url)

        mime_type = item.get("mimeType")

        if mime_type not in (
            "text/vtt",
            "application/x-subrip",
        ):
            mime_type = _subtitle_mime(subtitle_url)

        subtitles.append({
            "url": subtitle_url,
            "language": _normalize_language(
                item.get("language")
            ),
            "label": (
                item.get("name")
                or item.get("label")
                or "Unknown"
            ),
            "mimeType": mime_type,
        })

    # ==============================================
    # PLAYBACK HEADERS
    # ==============================================

    media_headers = result.get("headers")

    if not isinstance(media_headers, dict):
        media_headers = {}

    manifest_headers = result.get("manifestHeaders")

    if not isinstance(manifest_headers, dict):
        manifest_headers = dict(media_headers)

    # ==============================================
    # PLAYBACK RESULT
    # ==============================================

    return {
        "url": video_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": manifest_headers,
        "headers": media_headers,
        "subtitles": subtitles[:50],
        "audio": audio,
        "sources": sources,
    }
