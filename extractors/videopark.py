CHANNEL = "stable"
ID = "videopark"
VERSION = 1
ENABLED = True
"""JetFilmizle — ZeroIPTV SDK 3. Authorized sources, subtitled and domestic groups only."""
import json
import re
from urllib.parse import quote, urlencode, urljoin, urlsplit
from bs4 import BeautifulSoup

BASE_URL = "https://jetfilmizle.app"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
MAX_SOURCES = 6
ALLOWED_PLAYER_GROUPS = ("altyazili", "yerli")


def _https(value, base=BASE_URL + "/"):
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        u = urljoin(base, value.strip())
        p = urlsplit(u)
        if (p.scheme == "https" and p.hostname and not p.username and not p.password
                and p.port in (None, 443) and not any(ord(c) < 32 for c in u)):
            return u
    except ValueError:
        pass
    return ""


def _get(ctx, url, operation, referer=None, data=None):
    headers = {"User-Agent": UA, "Accept": "text/html,application/json,*/*",
               "Referer": referer or BASE_URL + "/"}
    if data is None:
        r = ctx.get(url, headers=headers, operation=operation, raise_for_status=False)
    else:
        headers["X-Requested-With"] = "XMLHttpRequest"
        r = ctx.post(url, data=data, headers=headers, operation=operation, raise_for_status=False)
    status = int(r.status_code)
    if status in (401, 403, 429):
        raise PermissionError(f"JetFilmizle: HTTP {status} — kaynak erişimi reddedildi veya sınırlandı")
    if not 200 <= status < 300:
        raise ValueError(f"JetFilmizle: HTTP {status}")
    return r


def _media(url, referer, subtitles=None, mime=None, playback_headers=None):
    url = _https(url, referer)
    if not url:
        return None
    path = urlsplit(url).path.lower()
    mime = mime or ("application/x-mpegURL" if path.endswith(".m3u8") else
                    "video/mp4" if path.endswith(".mp4") else None)
    if not mime:
        return None
    headers = {"User-Agent": UA, "Referer": referer, "Accept": "*/*"}
    if playback_headers:
        headers.update(playback_headers)
    return {"url": url, "mimeType": mime, "headers": dict(headers),
            "manifestHeaders": dict(headers), "subtitles": subtitles or []}


def _tracks(rows, base):
    out, seen = [], set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or str(row.get("kind", "captions")).lower() not in ("captions", "subtitles"):
            continue
        url = _https(row.get("file") or row.get("url"), base)
        label = str(row.get("label") or row.get("language") or "").strip()
        if not url or url in seen:
            continue
        path = urlsplit(url).path.lower()
        mime = "text/vtt" if path.endswith(".vtt") else "application/x-subrip" if path.endswith(".srt") else None
        if not mime:
            continue
        seen.add(url)
        lang = "tr" if label.lower() in ("türkçe", "turkish", "tr", "tur") else "en" if label.lower() in ("english", "en", "ingilizce", "eng") else "und"
        out.append({"url": url, "label": label or "Altyazı", "language": lang, "mimeType": mime})
    return out


def _script_value(text, name):
    match = re.search(r"\b" + re.escape(name) + r"\s*=\s*(['\"])(.*?)\1", text)
    return match.group(2).replace("\\/", "/") if match else ""


def _json_response(response):
    try:
        value = json.loads(response.body)
    except (ValueError, TypeError):
        raise ValueError("JetFilmizle: oynatıcı JSON yanıtı okunamadı") from None
    if not isinstance(value, dict):
        raise ValueError("JetFilmizle: oynatıcı yanıtı geçersiz")
    return value


def _vip(ctx, url, referer):
    html = _get(ctx, url, "extractor", referer).text
    base = _https(_script_value(html, "WORKER_URL"), url).rstrip("/") if _script_value(html, "WORKER_URL") else ""
    video_id = _script_value(html, "VIDEO_ID")
    pub_id = _script_value(html, "PUB_ID")
    publisher_id = _script_value(html, "PUBLISHER_ID")
    if not base or not (pub_id or video_id):
        return None
    if pub_id:
        route = "/api/stream?" + urlencode({"pubId": pub_id, "title": video_id or pub_id, "publisherId": publisher_id})
    else:
        route = "/api/video?" + urlencode({"id": video_id})
    data = _json_response(_get(ctx, base + route, "extractor", url))
    # The media URL may be relative to the worker, but the requesting
    # player document is the VideoPark embed, not the worker itself.
    player = urlsplit(url)
    player_origin = f"{player.scheme}://{player.netloc}"
    playback_headers = {
        "Referer": player_origin + "/",
        "Origin": player_origin,
        "Accept-Language": "tr-TR,tr;q=0.9,en-GB;q=0.8,en;q=0.7,en-US;q=0.6",
    }
    hls = data.get("hlsSource")
    if isinstance(hls, dict):
        result = _media(hls.get("file"), base + "/", mime="application/x-mpegURL",
                        playback_headers=playback_headers)
        if result:
            return result
    for row in data.get("mp4Sources") or []:
        if isinstance(row, dict):
            result = _media(row.get("file"), base + "/", mime="video/mp4",
                            playback_headers=playback_headers)
            if result:
                return result
    return None


def _go(ctx, url, referer):
    html = _get(ctx, url, "extractor", referer).text
    worker = _script_value(html, "WORKER_BASE")
    base = _https(worker, url).rstrip("/") if worker else ""
    match = re.search(r"\bVIDEO_ID\s*=\s*(\d+)", html)
    if not base or not match:
        return None
    video = base + "/v/" + quote(match.group(1), safe="")
    data = _json_response(_get(ctx, video + "/info", "extractor", url))
    values = data.get("qualities") or []
    qualities = sorted({int(x) for x in values if str(x).isdigit() and 0 < int(x) <= 4320}, reverse=True)
    return _media(video + ("?" + urlencode({"q": qualities[0]}) if qualities else ""), base + "/", mime="video/mp4")



def resolve(ctx, source):
    u=urlsplit(source['url'])
    if u.hostname != 'videopark.top': raise ValueError('VideoPark host geçersiz')
    fn = _vip if u.path.startswith('/vip/') else _go if u.path.startswith('/go/') else None
    result=fn(ctx,source['url'],source.get('referer')) if fn else None
    if not result: raise ValueError('VideoPark: video bulunamadı')
    return result
