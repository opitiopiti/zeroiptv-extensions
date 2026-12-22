from urllib.parse import urlencode, urlsplit

ID = "hdplayersystem"
VERSION = 1
ENABLED = True
CHANNEL = "stable"

_API_URL = (
    "https://zeroiptv-xtream.zeroipday.workers.dev"
    "/api/extractor/resolve"
)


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
    language = (language or "und").lower()

    return {
        "tur": "tr",
        "eng": "en",
        "kor": "ko",
        "jpn": "ja",
        "deu": "de",
        "fra": "fr",
        "spa": "es",
        "rus": "ru",
        "ara": "ar",
    }.get(language, language)


def resolve(ctx, source):

    embed_url = source.get("url")

    if not _valid_url(embed_url):
        raise ValueError("Gecersiz hdplayersystem URL")

    parts = urlsplit(embed_url)
    origin = f"{parts.scheme}://{parts.netloc}"

    # ==============================================
    # VPS EXTRACTOR API
    # ==============================================

    query = urlencode({
        "extractor": ID,
        "url": embed_url,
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

    direct_url = result.get("url")

    if sources:
        video = sources[0]
        video_url = video["url"]
    elif _valid_url(direct_url):
        video_url = direct_url
        sources = [{"quality": "Auto", "url": video_url}]
    else:
        raise ValueError("Video kaynagi bulunamadi")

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
            "label": item.get("name") or "Unknown",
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

        subtitles.append({
            "url": subtitle_url,
            "language": _normalize_language(
                item.get("language")
            ),
            "label": item.get("name") or "Unknown",
            "mimeType": _subtitle_mime(subtitle_url),
        })

    # ==============================================
    # PLAYBACK HEADERS
    # ==============================================

    referer = source.get("referer") or embed_url

    media_headers = {
        "Accept": "*/*",
        "Accept-Language": (
            "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"
        ),
        "Referer": referer,
        "Origin": origin,
    }

    # ==============================================
    # PLAYBACK RESULT
    # ==============================================

    return {
        "url": video_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": dict(media_headers),
        "headers": dict(media_headers),
        "subtitles": subtitles,
        "audio": audio,
        "sources": sources,
    }
