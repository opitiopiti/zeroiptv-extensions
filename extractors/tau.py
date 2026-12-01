CHANNEL = "stable"
ID = "tau"
VERSION = 1
ENABLED = True
"""AniArşiv — ZeroIPTV SDK 3. JSON API, authorized media only."""
import json
import re
from urllib.parse import quote, urlencode, urlsplit
BASE_URL = "https://aniarsiv.com"


USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
API_HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*",
               "Referer": BASE_URL + "/"}
MAX_LINKS = 12
SLUG = re.compile(r"[A-Za-z0-9_-]{1,512}")


def _text(value):
    return value.strip() if isinstance(value, str) else str(value) if type(value) is int else ""


def _objects(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _positive(value):
    try:
        n = int(value) if not isinstance(value, (bool, float)) else 0
        return n if 0 < n <= 2147483647 else 0
    except (ValueError, TypeError):
        return 0


def _year(*values):
    for value in values:
        n = _positive(value)
        if 1900 <= n <= 2199:
            return n
    return None


def _episode_number_from_slug(slug):
    match = re.search(r"(?:^|[-_])(?:(\d+)[-_]bolum|bolum[-_](\d+))(?:[-_]|$)", slug, re.I)
    return _positive(next((v for v in match.groups() if v), "")) if match else 0


def _https(value):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    try:
        p = urlsplit(value)
        if (p.scheme == "https" and p.hostname and not p.username and not p.password
                and p.port in (None, 443) and not any(ord(c) < 32 for c in value)):
            return value
    except ValueError:
        pass
    return ""


def _json(ctx, url, operation):
    response = ctx.get(url, headers=dict(API_HEADERS), operation=operation, raise_for_status=False)
    final = urlsplit(response.url)
    expected = urlsplit(url)
    if final.scheme != "https" or final.hostname != expected.hostname or final.port not in (None, 443):
        raise ValueError("AniArşiv: beklenmeyen API yönlendirmesi")
    status = int(response.status_code)
    if status in (401, 403):
        raise ValueError(f"AniArşiv: HTTP {status} — erişim yetkisi gerekli veya reddedildi")
    if not 200 <= status < 300:
        raise ValueError(f"AniArşiv: API HTTP {status}")
    try:
        data = json.loads(response.body)
    except (ValueError, TypeError):
        raise ValueError("AniArşiv: JSON yanıtı okunamadı") from None
    if isinstance(data, dict) and (data.get("isError") is True or data.get("success") is False):
        raise ValueError("AniArşiv: API isteği reddedildi")
    return data


def _mime(url):
    path = urlsplit(url).path.lower()
    if path.endswith(".m3u8"):
        return "application/x-mpegURL"
    if path.endswith(".mp4"):
        return "video/mp4"
    return ""


def _media(url, referer, mime=""):
    headers = {"User-Agent": USER_AGENT, "Referer": referer}
    return {"url": url, "mimeType": _mime(url) or mime, "headers": dict(headers),
            "manifestHeaders": dict(headers), "subtitles": []}


def _quality(label):
    match = re.search(r"(?<!\d)(2160|1440|1080|720|480|360|240)(?!\d)", _text(label))
    return int(match.group(1)) if match else 0


def _tau(ctx, embed):
    parsed = urlsplit(embed)
    if parsed.hostname not in ("tau-video.xyz", "www.tau-video.xyz"):
        return None
    match = re.fullmatch(r"/embed/([A-Za-z0-9_-]{1,512})/?", parsed.path)
    if not match:
        return None
    data = _json(ctx, "https://tau-video.xyz/api/video/" + quote(match.group(1), safe=""), "extractor")
    if not isinstance(data, dict):
        return None
    links = [(_https(item.get("url")), _quality(item.get("label"))) for item in _objects(data.get("urls"))]
    links = [(url, quality) for url, quality in links if url]
    if not links:
        return None
    url, _ = max(links, key=lambda item: (item[1], _mime(item[0]) == "application/x-mpegURL"))
    return _media(url, embed)



def resolve(ctx, source):
    result = _tau(ctx,source['url'])
    if not result: raise ValueError('Tau: video bulunamadı')
    return result
