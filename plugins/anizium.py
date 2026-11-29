"""ZeroIPTV SDK 3: Anizium JSON API (authorized access only).
Port of the supplied Kotlin provider (F0Rextasy/bigbullapp-cs). Requires V23 generic HTTP response support.
"""
import json
import re
import secrets
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode, urlsplit, parse_qs, urljoin

ID = "anizium"
NAME = "Anizium"
VERSION = 2
TYPE = "mixed"
BASE_URL = "https://anizium.co"
PREVIOUS_HOSTS = ()
ENABLED = True

API_URL = "https://api.anizium.co"
PLAYER_ORIGIN = "https://x.anizium.co"
TOKEN_KEY = "hlxjl1c2w281ax473rt1ofgrvhyjvi"
ALPHANUM = "abcdefghijklmnopqrstuvwxyz0123456789"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
M3U8_HEADERS = {"User-Agent": USER_AGENT, "Referer": PLAYER_ORIGIN + "/", "Accept": "*/*"}
SEGMENT_HEADERS = dict(M3U8_HEADERS)
ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
ISTANBUL = timezone(timedelta(hours=3))
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _text(value):
    return str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def _positive(value, default=0):
    try:
        n = int(value) if not isinstance(value, (bool, float)) else 0
        return n if 0 < n <= 2147483647 else default
    except (TypeError, ValueError):
        return default


def _objects(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _https(value, base=None):
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        url = urljoin(base, value.strip()) if base else value.strip()
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.port not in (None, 443) or any(ord(c) < 32 for c in url)):
            return ""
        return url
    except ValueError:
        return ""


def _cf_control(now_ms=None, nonce=None):
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    nonce = ''.join(secrets.choice(ALPHANUM) for _ in range(6)) if nonce is None else nonce
    weekday = WEEKDAYS[datetime.fromtimestamp(now_ms / 1000, ISTANBUL).weekday()]
    message = json.dumps({nonce: now_ms}, separators=(",", ":")).encode("utf-8")
    key = (TOKEN_KEY + "_" + weekday).encode("utf-8")
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(message)).hex()


def _api_error_hint(data):
    """Report only fixed diagnostic categories; never expose response secrets."""
    if not isinstance(data, dict):
        return "JSON hata açıklaması bulunamadı"
    values = []
    for field in ("message", "error", "code", "detail", "reason", "error_description"):
        value = data.get(field)
        if isinstance(value, str):
            values.append(value[:1000])
        elif isinstance(value, dict):
            values.extend(v[:1000] for k, v in value.items()
                          if k in ("message", "code", "detail", "reason") and isinstance(v, str))
    text = " ".join(values).casefold().replace("_", " ").replace("-", " ")
    categories = (
        (("premium", "subscription", "membership", "abonelik", "üyelik"), "Abonelik veya erişim izni gerekiyor olabilir"),
        (("login", "sign in", "unauthenticated", "oturum aç", "giriş yap"), "Oturum veya kullanıcı girişi gerekli olabilir"),
        (("expired", "timestamp", "nonce", "clock", "süresi dol", "zaman damgası"), "Sunucu zaman veya geçerlilik hatası bildiriyor"),
        (("cf control", "invalid token", "invalid signature", "invalid key", "authentication", "token", "signature"), "Sunucu kimlik doğrulama hatası bildiriyor"),
        (("forbidden", "permission", "access denied", "yetki", "erişim"), "Sunucu erişim iznini reddetti"),
        (("unauthorized", "not authorized"), "Sunucu yetkilendirmeyi reddetti"),
        (("not found", "bulunamadı"), "Sunucu kaynağı bulamadı"),
        (("rate limit", "too many requests"), "Sunucu istek sınırı bildiriyor"),
    )
    for needles, hint in categories:
        if any(needle in text for needle in needles):
            return hint
    return "Sunucu hata açıklaması döndürdü (güvenli kategori belirlenemedi)" if text else "JSON hata açıklaması bulunamadı"


def _api(ctx, route, **params):
    if route not in ("/page/top", "/page/search", "/anime/get", "/anime/source"):
        raise ValueError("Geçersiz Anizium API yolu")
    url = API_URL + route + "?" + urlencode(params)
    headers = {"Cf-Control": _cf_control(), "language": "tr", "site": "main",
               "User-Agent": USER_AGENT, "Accept": "application/json"}
    operation = {"/page/top": "catalog", "/page/search": "search",
                 "/anime/get": "details", "/anime/source": "resolve"}[route]
    response = ctx.get(url, headers=headers, operation=operation, raise_for_status=False)
    # Do not consume unexpected redirect targets as API data.
    final = urlsplit(response.url)
    if final.scheme != "https" or final.hostname != "api.anizium.co" or final.port not in (None, 443):
        raise ValueError("Anizium API yönlendirmesi geçersiz")
    status = int(response.status_code)
    try:
        data = json.loads(response.body)
    except (TypeError, ValueError):
        raise ValueError(f"Anizium {route}: HTTP {status} — JSON yanıtı okunamadı") from None
    if not 200 <= status < 300 or (isinstance(data, dict) and data.get("success") is False):
        raise ValueError(f"Anizium {route}: HTTP {status} — {_api_error_hint(data)}")
    if not isinstance(data, dict):
        raise ValueError(f"Anizium {route}: geçersiz JSON yanıtı")
    return data


def _identifier(path):
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        raise ValueError("Geçersiz Anizium yolu")
    u = urlsplit(path)
    parts = u.path.strip('/').split('/')
    if len(parts) != 2 or parts[0] not in ("anime", "watch") or not ID_RE.fullmatch(parts[1]):
        raise ValueError("Geçersiz Anizium kimliği")
    return parts[1], parts[0], parse_qs(u.query)


def _card(item):
    ident, title = _text(item.get("ID")), _text(item.get("name"))
    if not ID_RE.fullmatch(ident) or not title:
        return None
    return {"path": "/anime/" + ident, "title": title,
            "poster": _https(item.get("poster"), BASE_URL), "label": _text(item.get("release_year")),
            "kind": "movie" if item.get("type") == "movie" else "series"}


def _page(ctx, route, **params):
    page = _api(ctx, route, **params).get("page")
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise ValueError("Anizium katalog yanıtı eksik")
    items = {}
    for obj in _objects(page["data"]):
        card = _card(obj)
        if card:
            items.setdefault(card["path"], card)
    if page["data"] and not items:
        raise ValueError("Anizium katalog kartları ayrıştırılamadı")
    return {"items": list(items.values()), "next": bool(items and _positive(page.get("next_page")))}


def get_animes(ctx, page=1):
    if not _positive(page):
        raise ValueError("Geçersiz sayfa")
    return _page(ctx, "/page/top", platform="all", page=page)


def search(ctx, query):
    query = query.strip()
    if not query:
        return {"items": [], "next": False}
    result = _page(ctx, "/page/search", value=query, page=1)
    result["next"] = False  # SDK 3 search has no pagination.
    return result


def get_details(ctx, path):
    ident, _, _ = _identifier(path)
    data = _api(ctx, "/anime/get", id=ident).get("data")
    if not isinstance(data, dict) or not _text(data.get("name")):
        raise ValueError("Anizium detay bilgisi bulunamadı")
    movie = data.get("type") == "movie"
    result = {"path": ("/watch/" if movie else "/anime/") + ident,
              "title": _text(data.get("name")), "poster": _https(data.get("poster"), BASE_URL),
              "plot": _text(data.get("overview")), "episodes": [], "complete": True}
    if movie:
        return result
    episodes = {}
    seasons = data.get("seasons")
    if not isinstance(seasons, list):
        raise ValueError("Anizium sezon listesi eksik")
    for season in _objects(seasons):
        sn = _positive(season.get("number"), 1)
        if not isinstance(season.get("episodes"), list):
            result["complete"] = False
            continue
        for episode in _objects(season["episodes"]):
            en = _positive(episode.get("number"))
            if en:
                episodes[(sn, en)] = {"path": f"/watch/{ident}?season={sn}&episode={en}",
                    "title": _text(episode.get("name")) or f"{en}. Bölüm", "season": sn, "number": en}
    result["episodes"] = [episodes[k] for k in sorted(episodes)]
    if not result["episodes"]:
        raise ValueError("Anizium bölüm listesi bulunamadı")
    return result


def _subtitle_mime(url):
    path = urlsplit(url).path.lower()
    if path.endswith(".vtt"):
        return "text/vtt"
    if path.endswith(".srt"):
        return "application/x-subrip"
    if path.endswith((".ass", ".ssa")):
        return "text/x-ssa"
    return ""  # Unknown format is not mislabeled.


def _mime(url):
    path = urlsplit(url).path.lower()
    if path.endswith(".m3u8"):
        return "application/x-mpegURL"
    if path.endswith(".mp4"):
        return "video/mp4"
    if path.endswith(".mpd"):
        return "application/dash+xml"
    return ""


def resolve(ctx, path):
    ident, route, query = _identifier(path)
    if route != "watch":
        # Movies may be opened from their catalog path. Never guess a series episode.
        detail = get_details(ctx, path)
        if detail["episodes"]:
            raise ValueError("Önce anime bölümü seçilmeli")
    params = {"id": ident, "site": "main"}
    if "season" in query or "episode" in query:
        season = _positive(query.get("season", [0])[0])
        episode = _positive(query.get("episode", [0])[0])
        if not season or not episode:
            raise ValueError("Geçersiz sezon veya bölüm")
        params.update(season=season, episode=episode)
    body = _api(ctx, "/anime/source", **params)
    if body.get("success") is not True:
        raise ValueError("Anizium kaynak bulunamadı")
    links = {}
    for group in _objects(body.get("groups")):
        for item in _objects(group.get("items")):
            url = _https(item.get("link"))
            if url:
                quality = _positive(item.get("quality"))
                links[url] = max(quality, links.get(url, 0))
    if not links:
        raise ValueError("Anizium oynatılabilir kaynak yok")
    # SDK accepts one stream, not a list of alternate audio/quality sources.
    # Prefer the highest declared quality; HLS wins a tie.
    url = max(links, key=lambda u: (links[u], _mime(u) == "application/x-mpegURL"))
    subtitles = {}
    for item in _objects(body.get("subtitles")):
        sub = _https(item.get("link"))
        mime = _subtitle_mime(sub) if sub else ""
        if mime:
            label = _text(item.get("name"))
            language = "tr" if label.casefold() in ("tr", "türkçe", "turkish") else ""
            subtitles.setdefault(sub, {"url": sub, "label": label, "language": language, "mimeType": mime})
    return {"url": url, "mimeType": _mime(url), "headers": dict(SEGMENT_HEADERS),
            "manifestHeaders": dict(M3U8_HEADERS), "subtitles": list(subtitles.values())}
