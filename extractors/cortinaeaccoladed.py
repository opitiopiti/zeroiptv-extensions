from urllib.parse import urlencode, urlsplit

ID = "cortinaeaccoladed"
VERSION = 2
ENABLED = True
CHANNEL = "stable"

_API_URL = (
    "https://zeroiptv-xtream.zeroipday.workers.dev"
    "/api/extractor/resolve"
)

_USER_AGENT = "Mozilla/5.0"


# ==================================================
# URL KONTROLÜ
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
            and parts.port in (None, 443)
        )

    except ValueError:
        return False


# ==================================================
# HEADER BİRLEŞTİRME
# ==================================================

def _merge_headers(*header_groups):
    merged = {}

    for group in header_groups:

        if not isinstance(group, dict):
            continue

        for key, value in group.items():

            if not isinstance(key, str):
                continue

            if not isinstance(value, str):
                continue

            key = key.strip()
            value = value.strip()

            if not key or not value:
                continue

            if any(c in key or c in value for c in ("\r", "\n", "\0")):
                continue

            merged[key.lower()] = (key, value)

    return {
        key: value
        for key, value in merged.values()
    }


# ==================================================
# ALTYAZI FORMAT
# ==================================================

def _subtitle_mime(url):
    path = urlsplit(url).path.lower()

    if path.endswith(".srt") or path.endswith("/srt"):
        return "application/x-subrip"

    if path.endswith(".m3u8"):
        return "application/x-mpegURL"

    if path.endswith(".ass") or path.endswith(".ssa"):
        return "text/x-ssa"

    return "text/vtt"


# ==================================================
# DİL NORMALİZASYONU
# ==================================================

def _normalize_language(language):
    language = str(language or "und").strip().lower()

    if language in ("", "unknown", "forced", "undefined"):
        return "und"

    return {
        "tur": "tr",
        "türkçe": "tr",
        "turkish": "tr",
        "eng": "en",
        "english": "en",
        "ingilizce": "en",
        "i̇ngilizce": "en",
        "kor": "ko",
        "jpn": "ja",
        "deu": "de",
        "ger": "de",
        "fra": "fr",
        "fre": "fr",
        "spa": "es",
        "rus": "ru",
        "ara": "ar",
    }.get(language, language)


# ==================================================
# RESOLVE
# ==================================================

def resolve(ctx, source):

    embed_url = source.get("url")

    if not _valid_url(embed_url):
        raise ValueError(
            "Gecersiz cortinaeaccoladed URL"
        )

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
        raise ValueError(
            "Cortinaeaccoladed extractor basarisiz"
        )

    # ==============================================
    # PLAYBACK HEADERS
    # ==============================================

    embed_parts = urlsplit(embed_url)

    embed_origin = (
        f"{embed_parts.scheme}://{embed_parts.netloc}"
    )

    default_headers = {
        "Accept": "*/*",
        "Accept-Language": (
            "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"
        ),
        "User-Agent": _USER_AGENT,
        "Referer": embed_url,
        "Origin": embed_origin,
    }

    # VPS headerları varsayılanlardan önceliklidir.

    media_headers = _merge_headers(
        default_headers,
        result.get("headers"),
    )

    # Manifest headerları genel headerlardan önceliklidir.

    manifest_headers = _merge_headers(
        media_headers,
        result.get("manifestHeaders"),
    )

    # ==============================================
    # VIDEO
    # ==============================================

    sources = []

    for item in result.get("sources") or []:

        if not isinstance(item, dict):
            continue

        if not _valid_url(item.get("url")):
            continue

        video_source = dict(item)

        if isinstance(item.get("headers"), dict):
            video_source["headers"] = _merge_headers(
                item["headers"]
            )

        sources.append(video_source)

    direct_url = result.get("url")

    if sources:
        video_url = sources[0]["url"]

    elif _valid_url(direct_url):
        video_url = direct_url

        sources = [{
            "quality": "Auto",
            "url": video_url,
        }]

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
        embedded = bool(item.get("embedded"))

        if not _valid_url(audio_url) and not embedded:
            continue

        track = {
            "language": _normalize_language(
                item.get("language")
            ),
            "label": item.get("name") or "Unknown",
            "group_id": item.get("group_id"),
            "default": bool(item.get("default")),
            "autoselect": bool(
                item.get("autoselect", True)
            ),
            "embedded": embedded,
        }

        if _valid_url(audio_url):
            track["url"] = audio_url

        if item.get("channels"):
            track["channels"] = item["channels"]

        if isinstance(item.get("headers"), dict):
            track["headers"] = _merge_headers(
                item["headers"]
            )

        audio.append(track)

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

        track = {
            "url": subtitle_url,
            "language": _normalize_language(
                item.get("language")
            ),
            "label": item.get("name") or "Unknown",
            "mimeType": (
                item.get("mimeType")
                or _subtitle_mime(subtitle_url)
            ),
            "group_id": item.get("group_id"),
            "default": bool(item.get("default")),
            "autoselect": bool(
                item.get("autoselect", True)
            ),
            "forced": bool(item.get("forced")),
        }

        if isinstance(item.get("headers"), dict):
            track["headers"] = _merge_headers(
                item["headers"]
            )

        subtitles.append(track)

    # ==============================================
    # PLAYBACK RESULT
    # ==============================================

    return {
        "url": video_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": manifest_headers,
        "headers": media_headers,
        "subtitles": subtitles,
        "audio": audio,
        "sources": sources,
    }
