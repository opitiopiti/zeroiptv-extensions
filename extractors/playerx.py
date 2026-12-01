CHANNEL = "stable"
ID = "playerx"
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


def _playerx(ctx, url, referer):
    r = _get(ctx, url, "extractor", referer)
    text = r.text
    m = re.search(r"\bvar\s+initialPlayback\s*=\s*", text)
    if not m:
        return None
    try:
        config, _ = json.JSONDecoder().raw_decode(text[m.end():].lstrip())
    except ValueError:
        return None
    if not isinstance(config, dict):
        return None
    rows = config.get("sources") or []
    root = "https://playerx.info/"
    tracks = _tracks(config.get("tracks"), root)
    for row in rows:
        if not isinstance(row, dict):
            continue
        file = row.get("file")
        mime = "video/mp4" if isinstance(file, str) and urlsplit(file).path.lower().endswith(".mp4") else "application/x-mpegURL"
        result = _media(file, root, tracks, mime)
        if result:
            return result
    return None



def resolve(ctx, source):
    if urlsplit(source['url']).hostname != 'playerx.info': raise ValueError('PlayerX host geçersiz')
    result = _playerx(ctx,source['url'],source.get('referer'))
    if not result: raise ValueError('PlayerX: video bulunamadı')
    return result
