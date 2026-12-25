CHANNEL = "stable"
ID = "rectv"
VERSION = 2
ENABLED = True

from urllib.parse import urlsplit


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/158.0.0.0 Safari/537.36"
)

COMMON_HEADERS = {
    "User-Agent": UA,
    "Accept-Language": "tr-TR,tr;q=0.9,en-GB;q=0.8,en;q=0.7,en-US;q=0.6",
    "Sec-CH-UA": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
}

PLAYLIST_HEADERS = {
    **COMMON_HEADERS,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "Cache-Control": "max-age=0",
    "Priority": "u=0, i",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

MEDIA_HEADERS = {
    **COMMON_HEADERS,
    "Accept": "*/*",
    "Accept-Encoding": "identity",
    "Priority": "i",
    "Sec-Fetch-Dest": "video",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}


def resolve(ctx, source):
    url = source.get("url")

    if not isinstance(url, str):
        raise ValueError("Invalid media URL")

    parts = urlsplit(url)

    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
    ):
        raise ValueError("Invalid HTTPS media URL")

    types = {
        ".m3u8": "application/x-mpegURL",
        ".mp4": "video/mp4",
        ".mkv": "video/x-matroska",
    }

    mime = next(
        (
            v for k, v in types.items()
            if parts.path.lower().endswith(k)
        ),
        None,
    )

    result = {
        "url": url,
        "language": "tr-sub",
        "headers": {
            **MEDIA_HEADERS,
            "Referer": url,
        },
        "manifestHeaders": dict(PLAYLIST_HEADERS),
        "subtitles": [],
    }

    if mime:
        result["mimeType"] = mime

    return result
