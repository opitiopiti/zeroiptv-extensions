"""JetFilmizle — ZeroIPTV SDK 4 (SDK 3 compatible). Authorized sources: subtitled, dubbed and domestic groups."""
import json
import unicodedata
import re
from urllib.parse import quote, urlencode, urljoin, urlsplit
from bs4 import BeautifulSoup

ID = "jetfilmizle"
NAME = "JetFilmizle"
VERSION = 10
TYPE = "movie"
BASE_URL = "https://jetfilmizle.uk"
PREVIOUS_HOSTS = ("jetfilmizle.eu", "jetfilmizle.app", "jetfilmizle.tv", "jetfilmizle.com", "jetfilmizle.now")
ENABLED = True
CHANNEL = "stable"

MOVIE_PATTERNS = ("/film/{slug}/", "/film/{slug}-{year}/")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
HOSTS = {urlsplit(BASE_URL).hostname, *PREVIOUS_HOSTS}
MAX_SOURCES = 100  # SDK 3 kaynak listesi sınırı
LEGACY_MAX_SOURCES = 6
ALLOWED_PLAYER_GROUPS = ("altyazili", "dublaj", "yerli")


def _language_label(value):
    """Classify explicit language labels, not movie names or descriptions."""
    text = str(value or "").casefold().translate(str.maketrans("ıüşöçğ", "iusocg"))
    text = text.replace("\u0307", "")
    text = re.sub(r"\s*\(\d+\)\s*$", "", text)
    text = re.sub(r"[-_]+", " ", text)
    text = " ".join(text.split())
    if text in ("yerli", "yerli film", "yerli yapim", "yerli filmler", "turkce orijinal"):
        return "yerli"
    if text in ("altyazili", "altyazi", "turkce altyazili", "turkce altyazi", "sub", "subbed", "subtitled"):
        return "altyazili"
    if text in ("dublaj", "turkce dublaj", "turkce dublajli", "dublajli", "dub", "dubbed"):
        return "dublaj"
    return ""


def _visible_labels(node, *, group=False):
    """Read standalone visible labels without mixing in source buttons or titles."""
    labels = set()
    for el in [node, *node.find_all(True)]:
        if el.name in ("script", "style", "input", "img", "svg", "button", "a", "h1"):
            continue
        if el is not node and el.find_parent(["button", "script", "style", "svg"]):
            continue
        if not group and (el.name in ("h2", "h3", "h4", "h5", "h6") or el.find_parent(["h2", "h3", "h4", "h5", "h6"])):
            continue
        for key in ("data-label", "data-player-label", "aria-label"):
            label = _language_label(el.get(key))
            if label:
                labels.add(label)
        # Direct text and text-only label elements (possibly nested spans).
        own = " ".join(str(t) for t in el.find_all(string=True, recursive=False))
        label = _language_label(own)
        if label:
            labels.add(label)
        if not el.select("button, script, style, h1, h3.fc-title"):
            label = _language_label(el.get_text(" ", strip=True))
            if label:
                labels.add(label)
    return labels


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


def _path(value):
    u = _https(value)
    p = urlsplit(u)
    if p.hostname in HOSTS and re.fullmatch(r"/film/[A-Za-z0-9_%-]+/?", p.path):
        return p.path.rstrip("/") + "/"
    return ""


def _film_url(path):
    if not isinstance(path, str) or not path.startswith("/film/") or not _path(path):
        raise ValueError("JetFilmizle: geçersiz film yolu")
    return BASE_URL + _path(path)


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


def _doc(ctx, url, operation):
    r = _get(ctx, url, operation)
    if urlsplit(r.url).hostname not in HOSTS:
        raise ValueError("JetFilmizle: beklenmeyen site yönlendirmesi")
    return BeautifulSoup(r.body, "html.parser"), r.url


def _year(value):
    m = re.search(r"\b(19\d{2}|20\d{2}|21\d{2})\b", str(value or ""))
    return int(m.group(1)) if m else None


def _meta(doc, selector):
    el = doc.select_one(selector)
    return str(el.get("content", "")).strip() if el else ""


def _poster(card, base):
    img = card.select_one("img")
    if img:
        for key in ("data-src", "data-lazy-src", "data-original", "src"):
            raw = img.get(key, "")
            if not raw or raw.startswith("data:") or "placeholder" in raw.lower():
                continue
            u = _https(raw, base)
            if u:
                return u
    return ""


def _cards(doc, base):
    items, seen = [], set()
    for card in doc.select("div.film-card"):
        a = card.select_one('a[href*="/film/"]')
        path = _path(_https(a.get("href", ""), base)) if a else ""
        h = card.select_one("h3.fc-title")
        title = h.get_text(" ", strip=True) if h else (a.get("title", "").split(" Full")[0].strip() if a else "")
        if not path or not title or path in seen:
            continue
        y = card.select_one("span.fc-year")
        items.append({"path": path, "title": title, "poster": _poster(card, base),
                      "kind": "movie", "year": _year(y.get_text(strip=True) if y else "")})
        seen.add(path)
    if not doc.select("div.film-card"):
        # Empty search and missing page can be real, but block pages are not.
        text = doc.get_text(" ", strip=True).lower()
        if not any(x in text for x in ("film bulunamadı", "sonuç bulunamadı", "kayıt bulunamadı", "arama sonucu")):
            raise ValueError("JetFilmizle: film kartları bulunamadı; site yanıtını kontrol edin")
    return items


def _catalog(ctx, page):
    page = int(page)
    if page < 1:
        raise ValueError("JetFilmizle: geçersiz sayfa")
    doc, base = _doc(ctx, f"{BASE_URL}/filmler/sayfa-{page}", "catalog")
    items = _cards(doc, base)
    return {"items": items, "next": bool(doc.select("div.film-card"))}


def get_home(ctx, page=1):
    return _catalog(ctx, page)


def get_movies(ctx, page=1):
    return _catalog(ctx, page)


def search(ctx, query):
    if not str(query).strip():
        return {"items": [], "next": False}
    doc, base = _doc(ctx, BASE_URL + "/arama?" + urlencode({"q": str(query).strip()}), "search")
    return {"items": _cards(doc, base), "next": False}


def _source_buttons(doc):
    """Keep the site's POST group code unchanged; classify display language separately."""
    seen = set()
    for group in doc.select("div.player-sources-group"):
        player_type = str(group.get("data-player-group", "")).strip()
        code = _language_label(player_type)
        if code not in ALLOWED_PLAYER_GROUPS:
            continue
        labels = _visible_labels(group, group=True)
        # The language tab is a sibling of the source group, not a child.
        # Match its transport code within the same player only. A domestic
        # tab may be labelled "Yerli Film" while its POST code is "dublaj".
        container = group.find_parent(class_="player-sources")
        if container is not None:
            for tab in container.select("button.player-type-btn[data-player-type]"):
                if str(tab.get("data-player-type", "")).strip().lower() != player_type.lower():
                    continue
                label = _language_label(tab.get_text(" ", strip=True))
                if label:
                    labels.add(label)
        # Domestic films can use the same transport code as dubbed movies.
        if code == "yerli" or "yerli" in labels:
            language = "local"
        elif code == "dublaj":
            language = "dub"
        else:
            language = "sub"
        for button in group.select("button.player-source-btn[data-source-index]"):
            index = str(button.get("data-source-index", "")).strip()
            if index and (player_type, index) not in seen:
                seen.add((player_type, index))
                yield player_type, index, language, button.get_text(" ", strip=True) or ("Kaynak " + index)


def _allowed_buttons(doc):
    for player_type, index, _, _ in _source_buttons(doc):
        yield player_type, index


def get_details(ctx, path):
    doc, base = _doc(ctx, _film_url(path), "details")
    h = doc.select_one("h1")
    title = " ".join(str(s).strip() for s in h.find_all(string=True, recursive=False) if str(s).strip()) if h else ""
    title = title or _meta(doc, 'meta[property="og:title"]').split(" (")[0].strip()
    if not title:
        raise ValueError("JetFilmizle: film başlığı bulunamadı")
    if not any(_allowed_buttons(doc)):
        raise ValueError("JetFilmizle: Altyazılı, dublajlı veya yerli kaynak bulunamadı")
    return {"path": _path(path), "title": title,
            "poster": _https(_meta(doc, 'meta[property="og:image"]'), base),
            "plot": _meta(doc, 'meta[name="description"]'), "episodes": [], "complete": True}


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


def _resolve_player(ctx, url, referer):
    direct = _media(url, referer)
    if direct:
        return direct
    host = urlsplit(url).hostname
    if host == "playerx.info":
        return _playerx(ctx, url, referer)
    if host == "videopark.top" and urlsplit(url).path.startswith("/vip/"):
        return _vip(ctx, url, referer)
    if host == "videopark.top" and urlsplit(url).path.startswith("/go/"):
        return _go(ctx, url, referer)
    # Other extractors may require separate authorization or undocumented APIs.
    # Do not substitute a different CDN or reuse a third-party player key.
    return None


def resolve(ctx, path):
    doc, film_url = _doc(ctx, _film_url(path), "resolve")
    fid = doc.select_one('input[name="film_id"]')
    film_id = str(fid.get("value", "")).strip() if fid else ""
    if not film_id:
        raise ValueError("JetFilmizle: film_id bulunamadı")
    sources = list(dict.fromkeys(_allowed_buttons(doc)))[:LEGACY_MAX_SOURCES]
    if not sources:
        raise ValueError("JetFilmizle: Altyazılı, dublajlı veya yerli kaynak bulunamadı")
    for player_type, index in sources:
        r = _get(ctx, BASE_URL + "/jetplayer", "resolve", film_url,
                 {"film_id": film_id, "source_index": index, "player_type": player_type})
        iframe = BeautifulSoup(r.body, "html.parser").select_one("iframe[src]")
        player = _https(iframe.get("src"), film_url) if iframe else ""
        if player:
            result = _resolve_player(ctx, player, film_url)
            if result:
                return result
    raise ValueError("JetFilmizle: desteklenen video kaynağı bulunamadı")


def get_sources(ctx,path):
    doc,film_url=_doc(ctx,_film_url(path),'sources')
    fid=doc.select_one('input[name="film_id"]')
    film_id=str(fid.get('value','')).strip() if fid else ''
    if not film_id: raise ValueError('JetFilmizle: film_id bulunamadı')
    rows=[]
    suffix={'local':'YERLİ','sub':'ALTYAZI','dub':'DUBLAJ'}
    for typ,index,lang,name in _source_buttons(doc):
        name=f"{name} ({suffix[lang]})"
        rows.append(dict(name=name,extractor='jetplayer',url=BASE_URL+'/jetplayer',referer=film_url,language=lang,key='jet:'+typ+':'+index,film_id=film_id,index=index,player_type=typ))
    return rows[:MAX_SOURCES]


def resolve_source(ctx,source):
    r=_get(ctx,BASE_URL+'/jetplayer','extractor',source['referer'],{'film_id':source['film_id'],'source_index':source['index'],'player_type':source['player_type']})
    iframe=BeautifulSoup(r.body,'html.parser').select_one('iframe[src]')
    url=_https(iframe.get('src'),source['referer']) if iframe else ''
    u=urlsplit(url)
    if u.hostname=='playerx.info': ident='playerx'
    elif u.hostname=='videopark.top': ident='videopark'
    elif u.hostname in {'vidmoly.net','vidmoly.me','vidmoly.to','vidmoly.biz'}: ident='vidmoly'
    elif u.hostname in {'streamwish.to','streamwish.site','embedwish.com','wishembed.pro','cdnwish.com','playerwish.com','hlswish.com','streamhls.to'}: ident='streamwish'
    elif u.path.lower().endswith(('.mp4','.m3u8','.mpd','.mkv','.webm')): ident='direct'
    else: raise ValueError('JetFilmizle: bu kaynak henüz desteklenmiyor')
    return ctx.extract(ident,dict(source,url=url))


def _catalogue_slug(value):
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.translate(str.maketrans({"ł":"l", "ø":"o", "æ":"ae", "œ":"oe", "đ":"d"}))
    if any(c.isalpha() and not c.isascii() for c in value):
        return ""
    return re.sub(r"[^a-z0-9]+", "-", value.replace("'", "").replace("’", "").replace("‘", "")).strip("-")[:180].strip("-")


def find_sources(ctx, item):
    """SDK4 film lookup; verify title and year before listing sources."""
    if not isinstance(item, dict) or item.get("media_type") != "movie":
        return []
    preferred = item.get("preferred_language")
    if preferred not in (None, "tr-sub", "tr-dub"):
        raise ValueError("JetFilmizle: geçersiz SDK4 yayın dili")
    year = item.get("year")
    year = year if type(year) is int and 1000 <= year <= 9999 else None
    raw = [item.get(k) for k in ("original_title", "title", "english_title", "turkish_title", "tmdb_original_title")]
    if isinstance(item.get("title_candidates"), (list, tuple)):
        raw.extend(item["title_candidates"][:32])
    titles = list(dict.fromkeys(t for v in raw if (t := _catalogue_slug(v))))
    if not titles:
        return []
    slugs = list(titles)
    if isinstance(item.get("slug_candidates"), (list, tuple)):
        slugs.extend(t for v in item["slug_candidates"][:32] if (t := _catalogue_slug(v)))
    slugs = list(dict.fromkeys(slugs))[:32]
    local = [pattern.format(slug=t, year=year) for pattern in MOVIE_PATTERNS
             if year or "{year}" not in pattern for t in slugs]
    allowed = set(local)
    supplied = item.get("candidate_paths")
    paths = [p for p in supplied[:192] if isinstance(p, str) and p in allowed] if isinstance(supplied, (list, tuple)) else []
    paths = list(dict.fromkeys(paths + local))
    errors = []
    for path in paths:
        url = _film_url(path)
        try:
            r = ctx.get(url, headers={"User-Agent": UA, "Accept": "text/html", "Referer": BASE_URL + "/"}, operation="sources", raise_for_status=False)
            if r.status_code in (404, 410):
                continue
            if r.status_code in (401, 403, 429):
                raise PermissionError(f"JetFilmizle: HTTP {r.status_code}")
            if r.status_code != 200:
                raise ValueError(f"JetFilmizle: HTTP {r.status_code}")
        except PermissionError:
            raise
        except Exception as exc:
            errors.append(exc)
            continue
        actual = _path(r.url)
        if actual not in allowed:
            continue
        doc = BeautifulSoup(r.body, "html.parser")
        canonical = doc.select_one('link[rel="canonical"][href]')
        if canonical and _path(urljoin(r.url, canonical["href"])) != actual:
            continue
        h = doc.select_one("h1")
        title = " ".join(str(t).strip() for t in h.find_all(string=True, recursive=False) if str(t).strip()) if h else ""
        if not title:
            continue
        normalized = _catalogue_slug(title)
        if normalized not in titles and not (year and normalized in {f"{t}-{year}" for t in titles}):
            continue
        # Only explicit film-level year metadata is evidence, not description text.
        years = [_year(n.get("content") or n.get_text(" ", strip=True)) for n in doc.select('meta[itemprop="datePublished"], meta[property="video:release_date"], h1 .fc-year, h1 [itemprop="datePublished"]')]
        if year and any(y is not None and y != year for y in years):
            continue
        fid = doc.select_one('input[name="film_id"]')
        film_id = str(fid.get("value", "")).strip() if fid else ""
        if not film_id:
            continue
        rows = []
        for typ, index, lang, name in _source_buttons(doc):
            language = {"sub": "tr-sub", "dub": "tr-dub", "local": "tr-dub"}[lang]
            if preferred and preferred != language:
                continue
            rows.append(dict(name=name, extractor="jetplayer", url=BASE_URL+"/jetplayer", referer=r.url,
                             language=language, key="jet:"+typ+":"+index, film_id=film_id, index=index, player_type=typ))
        return rows[:MAX_SOURCES]
    if errors:
        raise ValueError("JetFilmizle film araması tamamlanamadı") from errors[0]
    return []
