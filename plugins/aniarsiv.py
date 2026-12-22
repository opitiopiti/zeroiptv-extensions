"""AniArşiv — ZeroIPTV SDK 3/4. JSON API, authorized media only."""
import json
import re
import unicodedata
from urllib.parse import quote, urlencode, urlsplit

ID = "aniarsiv"
NAME = "AniArşiv"
VERSION = 7
TYPE = "series"
BASE_URL = "https://aniarsiv.com"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "stable"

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


def _api(ctx, route, operation, **params):
    return _json(ctx, BASE_URL + route + ("?" + urlencode(params) if params else ""), operation)


def _poster(item):
    for key in ("cover_image", "banner_image", "resim"):
        url = _https(item.get(key))
        if url:
            return url
    return ""


def _slug(path, route):
    if not isinstance(path, str) or not path.startswith("/" + route + "/"):
        raise ValueError("AniArşiv: geçersiz içerik yolu")
    slug = path[len(route)+2:]
    if not SLUG.fullmatch(slug):
        raise ValueError("AniArşiv: geçersiz içerik kimliği")
    return slug


def _cards(data):
    raw = data if isinstance(data, list) else data.get("items") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        raise ValueError("AniArşiv: katalog yanıtı eksik")
    cards = {}
    for item in _objects(raw):
        slug, title = _text(item.get("slug")), _text(item.get("baslik"))
        if SLUG.fullmatch(slug) and title:
            path = "/anime/" + slug
            cards.setdefault(path, {"path": path, "title": title, "poster": _poster(item),
                                    "label": _text(item.get("yil")), "year": _year(item.get("yil")), "kind": "series"})
    if raw and not cards:
        raise ValueError("AniArşiv: katalog kartları okunamadı")
    return list(cards.values())


# Latest episodes are a bounded feed (not a paginated anime catalogue).
LATEST_LIMIT = 48


def _first_text(*values):
    return next((text for value in values if (text := _text(value))), "")


def _latest_rows(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "episodes", "bolumler", "latest", "latest_episodes", "results", "data"):
            value = data.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                for child in ("items", "episodes", "bolumler", "results"):
                    if isinstance(value.get(child), list):
                        return value[child]
    raise ValueError("AniArşiv: son bölümler JSON liste biçimi tanınmadı")


def _latest_cards(data):
    raw = _latest_rows(data)
    cards = {}
    for row in _objects(raw):
        anime = row.get("anime") if isinstance(row.get("anime"), dict) else {}
        episode = next((row[key] for key in ("episode", "bolum")
                        if isinstance(row.get(key), dict)), {})
        anime_slug = _first_text(anime.get("slug"), row.get("anime_slug"))
        slug = _first_text(episode.get("slug"), row.get("bolum_slug"),
                           row.get("episode_slug"), row.get("slug"))
        if not SLUG.fullmatch(slug) or slug == anime_slug:
            continue
        title = _first_text(anime.get("baslik"), anime.get("title"), anime.get("name"),
                            row.get("anime_baslik"), row.get("anime_adi"), row.get("anime_ad"),
                            row.get("anime_title"), row.get("anime_name"), row.get("anime"),
                            row.get("baslik"), row.get("title"))
        if not title:
            continue
        number = next((n for value in (episode.get("index"), episode.get("number"),
                      row.get("bolum_index"), row.get("episode_index"), row.get("bolum_no"),
                      row.get("episode_number"), row.get("bolum_numarasi"), row.get("index"),
                      row.get("number"), row.get("bolum_numara"), row.get("bolum_number"),
                      row.get("episode_no"), row.get("bolum"), episode.get("bolum_no"),
                      episode.get("bolum_numarasi"), row.get("episodeNumber"), row.get("episode_num"),
                      row.get("bolumIndex"), episode.get("episode_number"), row.get("bolum_sira"),
                      row.get("episode"), row.get("bolum_num"), row.get("episodeNumber"),
                      episode.get("bolum"), episode.get("episode_no"), episode.get("bolum_numara"),
                      episode.get("bolum_index"), row.get("bolumNo"), row.get("episodeIndex"))
                      if (n := _positive(value))), 0) or _episode_number_from_slug(slug)
        if not number:
            # Some API rows expose the number only in a human-readable episode label.
            label_text = _first_text(episode.get("ad"), row.get("bolum_ad"), row.get("episode_title"), row.get("ad"))
            match = re.search(r"(?:\bE(\d+)\b|\b(\d+)\s*\.?\s*b[oö]l[uü]m\b|\bb[oö]l[uü]m\s*(\d+)\b)", label_text, re.I)
            if match:
                number = _positive(next((v for v in match.groups() if v), ""))
        if not number and anime_slug and slug.startswith(anime_slug + "-"):
            suffix = slug[len(anime_slug) + 1:]
            if suffix.isdecimal():
                number = _positive(suffix)
        season = next((n for value in (episode.get("season"), episode.get("season_number"),
                       row.get("season"), row.get("season_number"), row.get("sezon"), row.get("sezon_no"))
                       if (n := _positive(value))), 1)
        year = _year(anime.get("yil"), anime.get("year"), row.get("anime_yil"), row.get("anime_year"), row.get("yil"))
        poster = _poster(anime) or next((url for key in ("anime_cover_image", "anime_poster",
                     "anime_resim", "anime_banner_image", "anime_image", "anime_cover", "poster")
                     if (url := _https(row.get(key)))), "") or _poster(row)
        path = "/bolum/" + slug
        label = f"{season}. Sezon {number}. Bölüm" if number else _first_text(
            episode.get("ad"), row.get("bolum_ad"), row.get("episode_title"), row.get("ad"), "Bölüm")
        cards.setdefault(path, {"path": path, "title": title, "poster": poster,
                                "label": label, "kind": "episode", "year": year,
                                "season": season, "number": number or None})
    if raw and not cards:
        raise ValueError("AniArşiv: son bölümler alanları tanınmadı")
    return list(cards.values())[:LATEST_LIMIT]


def get_home(ctx, page=1):
    page = _positive(page)
    if not page:
        raise ValueError("Geçersiz sayfa")
    if page != 1:
        return {"items": [], "next": False}
    data = _api(ctx, "/api/episodes/latest", "catalog", limit=LATEST_LIMIT)
    return {"items": _latest_cards(data), "next": False}


def get_animes(ctx, page=1):
    page = _positive(page)
    if not page:
        raise ValueError("Geçersiz sayfa")
    data = _api(ctx, "/api/animes", "catalog", sirala="yil_desc", page=page, limit=24)
    items = _cards(data)
    # Supplied Kotlin provider stops on the first empty page.
    return {"items": items, "next": bool(items)}


def search(ctx, query):
    query = query.strip()
    if not query:
        return {"items": [], "next": False}
    return {"items": _cards(_api(ctx, "/api/animes", "search", q=query)), "next": False}


def get_details(ctx, path):
    slug = _slug(path, "anime")
    data = _api(ctx, "/api/anime/" + quote(slug, safe=""), "details")
    if not isinstance(data, dict):
        raise ValueError("AniArşiv: detay yanıtı geçersiz")
    title = _text(data.get("baslik")) or _text(data.get("ingilizce"))
    if not title or not isinstance(data.get("bolumler"), list):
        raise ValueError("AniArşiv: detay veya bölüm listesi eksik")
    episodes = {}
    for index, item in enumerate(_objects(data["bolumler"]), 1):
        ep = _text(item.get("slug"))
        if not SLUG.fullmatch(ep):
            continue
        number = _positive(item.get("index")) or index
        ep_path = "/bolum/" + ep
        episodes.setdefault(ep_path, {"path": ep_path, "title": _text(item.get("ad")) or f"Bölüm {number}",
                                      "season": 1, "number": number})
    if not episodes:
        raise ValueError("AniArşiv: oynatılabilir bölüm listesi bulunamadı")
    return {"path": path, "title": title, "poster": _poster(data), "plot": _text(data.get("ozet")),
            "episodes": sorted(episodes.values(), key=lambda x: x["number"]), "complete": True}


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


def resolve(ctx, path):
    slug = _slug(path, "bolum")
    data = _api(ctx, "/api/bolum/" + quote(slug, safe=""), "resolve")
    if not isinstance(data, dict):
        raise ValueError("AniArşiv: bölüm yanıtı geçersiz")
    cdn = data.get("cdn_video")
    if isinstance(cdn, dict) and not cdn.get("is_short", False):
        url = _https(cdn.get("video_url"))
        if url:
            return _media(url, BASE_URL + "/", "video/mp4")
    seen = set()
    direct = []
    tau_error = None
    for item in _objects(data.get("links"))[:MAX_LINKS]:
        url = _https(item.get("url"))
        if not url or url in seen:
            continue
        seen.add(url)
        if _mime(url):
            direct.append((url, _quality(item.get("player"))))
        elif urlsplit(url).hostname in ("tau-video.xyz", "www.tau-video.xyz"):
            try:
                result = _tau(ctx, url)
                if result:
                    return result
            except (ValueError, OSError) as error:
                tau_error = error
    if direct:
        url, _ = max(direct, key=lambda item: item[1])
        return _media(url, BASE_URL + "/")
    if tau_error:
        raise tau_error
    raise ValueError("AniArşiv: desteklenen oynatılabilir HTTPS kaynak bulunamadı")


def get_sources(ctx, path):
    data = _api(ctx, '/api/bolum/' + quote(_slug(path,'bolum'), safe=''), 'sources')
    if not isinstance(data,dict): raise ValueError('AniArşiv: geçersiz bölüm')
    rows=[]; seen=set()
    def add(url, name, extractor, key):
        if url and url not in seen:
            seen.add(url); rows.append(dict(name=name, extractor=extractor, url=url, referer=BASE_URL+'/', language='unknown', key=key, headers={'User-Agent':USER_AGENT}))
    cdn=data.get('cdn_video')
    if isinstance(cdn,dict) and not cdn.get('is_short',False):
        url=_https(cdn.get('video_url'))
        if url and _mime(url): add(url,'CDN','direct','cdn')
    for item in _objects(data.get('links'))[:MAX_LINKS]:
        url=_https(item.get('url'))
        if not url: continue
        label=_text(item.get('player'))
        if _mime(url): add(url,label or 'Doğrudan video','direct','direct:'+label.casefold())
        elif urlsplit(url).hostname in ('tau-video.xyz','www.tau-video.xyz'): add(url,label or 'Tau','tau','tau:'+label.casefold())
    return rows


def resolve_source(ctx, source):
    return ctx.extract(source['extractor'], source)

def _catalogue_slug(value):
    value = unicodedata.normalize("NFKD", _text(value).casefold().replace("ı", "i"))
    value = "".join(c for c in value if not unicodedata.combining(c))
    if any(c.isalpha() and not c.isascii() for c in value):
        return ""
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:250].rstrip("-")


def find_sources(ctx, item):
    """SDK4: verify anime identity and episode against the existing JSON catalogue."""
    if not isinstance(item, dict) or item.get("media_type") != "tv":
        return []
    season, episode = item.get("season"), item.get("episode")
    # The existing provider exposes only season 1. Never guess season offsets.
    if type(season) is not int or season != 1 or type(episode) is not int or episode < 1:
        return []
    preferred = item.get("preferred_language")
    if preferred not in (None, "tr-sub", "tr-dub"):
        raise ValueError("AniArşiv: geçersiz yayın dili")
    # API source metadata does not establish a language. Do not guess.
    if preferred is not None:
        return []
    titles = [item.get("original_title"), item.get("title")]
    extra = item.get("title_candidates")
    if isinstance(extra, (list, tuple)):
        titles.extend(extra[:32])
    names = {v for t in titles if (v := _catalogue_slug(t))}
    if not names:
        return []
    slugs = list(dict.fromkeys(v for t in titles if (v := _catalogue_slug(t))))
    extra = item.get("slug_candidates")
    if isinstance(extra, (list, tuple)):
        slugs.extend(v for t in extra[:32] if (v := _catalogue_slug(t)))
    year = _year(item.get("year"))
    for slug in list(dict.fromkeys(slugs))[:32]:
        try:
            data = _api(ctx, "/api/anime/" + quote(slug, safe=""), "sources")
        except ValueError as exc:
            if str(exc) in ("AniArşiv: API HTTP 404", "AniArşiv: API HTTP 410"):
                continue
            raise
        if not isinstance(data, dict):
            continue
        actual = {_catalogue_slug(data.get(k)) for k in ("baslik", "ingilizce")}
        if not names.intersection(actual):
            continue
        actual_year = _year(data.get("yil"), data.get("year"))
        if year and actual_year and year != actual_year:
            continue
        for row in _objects(data.get("bolumler")):
            ep = _text(row.get("slug"))
            if not SLUG.fullmatch(ep):
                continue
            number = _positive(row.get("index")) or _episode_number_from_slug(ep)
            if number != episode:
                continue
            if _episode_number_from_slug(ep) not in (0, episode):
                continue
            if _positive(row.get("season") or row.get("season_number")) not in (0, season):
                continue
            return get_sources(ctx, "/bolum/" + ep)
    return []
