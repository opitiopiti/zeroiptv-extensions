CHANNEL = "stable"
ID = "sinewix"
VERSION = 1
ENABLED = True

from urllib.parse import urlsplit


def resolve(ctx, source):
    url = source.get("url")
    if not isinstance(url, str):
        raise ValueError("Invalid media URL")
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or
            parts.username is not None or parts.password is not None):
        raise ValueError("Invalid HTTPS media URL")
    types = {
        ".m3u8": "application/x-mpegURL",
        ".mp4": "video/mp4",
        ".mkv": "video/x-matroska",
    }
    mime = next((v for k, v in types.items()
                 if parts.path.lower().endswith(k)), None)
    result = {
        "url": url,
        "language": source.get("language") if source.get("language") in ("tr-sub", "tr-dub") else "tr-sub",
        "headers": {},
        "manifestHeaders": {},
        "subtitles": [],
    }
    if mime:
        result["mimeType"] = mime
    return result
