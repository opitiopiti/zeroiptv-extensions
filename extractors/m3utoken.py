CHANNEL = "stable"
ID = "m3utoken"
VERSION = 1
ENABLED = True

from urllib.parse import urlsplit


def resolve(ctx, source):
    # Leave HTTP redirects to the media client; no preliminary download.
    url = source.get("url")
    if not isinstance(url, str):
        raise ValueError("Invalid media URL")
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or
            parts.username is not None or parts.password is not None or
            parts.port not in (None, 443)):
        raise ValueError("Invalid HTTPS media URL")
    mime = next((v for k, v in {
        ".m3u8": "application/x-mpegURL", ".mpd": "application/dash+xml",
        ".mp4": "video/mp4", ".mkv": "video/x-matroska",
        ".webm": "video/webm",
    }.items() if parts.path.lower().endswith(k)), None)
    result = dict(url=url, headers={}, manifestHeaders={}, subtitles=[])
    if mime:
        result["mimeType"] = mime
    return result
