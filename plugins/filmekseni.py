
"""ZeroIPTV — FilmMakinesi (SDK 3 / V30)."""

from urllib.parse import urljoin, urlsplit, urlunsplit, urlencode
from bs4 import BeautifulSoup
import json
import re

# ================================================================
# METADATA
# ================================================================

ID = "filmmakinesi"
NAME = "FilmMakinesi"
VERSION = 1
TYPE = "movie"
BASE_URL = "https://filmmakinesi.co"
PREVIOUS_HOSTS = ("filmmakinesi.co", "www.filmmakinesi.co")
ENABLED = True

# ================================================================
# HTTP
# ================================================================

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36"
)

SITE_HEADERS = {
    "User-Agent": UA,
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

EMBED_HOST = "https://oynatloload.top"
MAX_ALTERNATES = 3

CARD = ".posters-4-col a.poster"

# ================================================================
# URL / HTML HELPERS
# ================================================================

def absolute(raw, base):
    if not raw:
        return ""

    value = urljoin(base, str(raw).strip().replace(r"\/", "/"))
    u = urlsplit(value)

    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
    ):
        return ""

    return value


def site_path(raw, base=BASE_URL):
    """Site URL'sini domain bağımsız içeriğe dönüştür."""

    url = absolute(raw, base)
    if not url:
        return ""

    u = urlsplit(url)

    allowed = {
        h.removeprefix("www.").lower()
        for h in (*PREVIOUS_HOSTS, urlsplit(BASE_URL).hostname)
    }

    if u.hostname.removeprefix("www.").lower() not in allowed:
        return ""

    if u.path.startswith("//"):
        return ""

    return urlunsplit(("", "", u.path or "/", u.query, ""))


def site_url(path):
    if (
        not isinstance(path, str)
        or not path.startswith("/")
        or path.startswith("//")
    ):
        raise ValueError("Geçersiz FilmMakinesi içerik yolu")

    return BASE_URL.rstrip("/") + path


def document(ctx, path, operation="catalog"):
    response = ctx.get(
        site_url(path),
        headers=SITE_HEADERS,
        operation=operation,
    )

    return BeautifulSoup(response.body, "html.parser"), response.url


def node_text(node):
    return node.get_text(" ", strip=True) if node else ""


def image_url(node, base):
    if not node:
        return ""

    for attr in (
        "data-src",
        "data-lazy-src",
        "data-original",
        "src",
    ):
        value = absolute(node.get(attr), base)
        if value:
            return value

    return ""


def clean_title(raw):
    value = (raw or "").strip()

    value = re.sub(r"\s+Filmi\b.*$", "", value, flags=re.I)
    value = re.sub(r"\s+izle\b.*$", "", value, flags=re.I)
    value = re.sub(r"\s*\(\d{4}\)\s*$", "", value)

    return value.strip()


# ================================================================
# MOVIE CARDS
# ================================================================

def parse_card(card, base):
    href = card.get("href", "")
    path = site_path(href, base)

    if not path:
        return None

    title_node = card.select_one("strong.poster-title")

    title = (
        node_text(title_node)
        or card.get("title", "").strip()
    )

    if not title:
        return None

    img = card.select_one("img.wp-post-image")

    poster = image_url(img, base)

    return {
        "path": path,
        "title": title,
        "poster": poster,
        "label": "",
        "kind": "movie",
    }


def parse_cards(doc, base):
    result = []
    seen = set()

    for card in doc.select(CARD):
        item = parse_card(card, base)

        if not item:
            continue

        if item["path"] in seen:
            continue

        seen.add(item["path"])
        result.append(item)

    return result


# ================================================================
# FILMS
# ================================================================

def get_movies(ctx, page=1):
    if page < 1:
        raise ValueError("Geçersiz sayfa")

    # Kotlin sürümünde ana sayfa /page/N/ aynı kartları
    # döndürdüğü için burada sahte sayfalama yapılmaz.
    if page > 1:
        return {"items": [], "next": False}

    doc, base = document(ctx, "/", "catalog")
    items = parse_cards(doc, base)

    if not items:
        raise ValueError("FilmMakinesi ana sayfası içerik vermedi")

    return {
        "items": items,
        "next": False,
    }


# ================================================================
# SEARCH
# ================================================================

def search(ctx, query):
    query = str(query or "").strip()

    if len(query) < 2:
        return {"items": [], "next": False}

    url = BASE_URL + "/?" + urlencode({"s": query})

    response = ctx.get(
        url,
        headers=SITE_HEADERS,
        operation="search",
    )

    doc = BeautifulSoup(response.body, "html.parser")
    items = parse_cards(doc, response.url)

    return {
        "items": items,
        "next": False,
    }


# ================================================================
# DETAILS
# ================================================================


def get_details(ctx, path):
    doc, base = document(ctx, path, "details")

    title = clean_title(
        doc.select_one("meta[property='og:title']").get("content", "")
        if doc.select_one("meta[property='og:title']")
        else node_text(doc.select_one("h1"))
    )

    if not title:
        raise ValueError("FilmMakinesi: film başlığı bulunamadı")

    poster = ""

    poster_node = doc.select_one(".post-info-poster img")
    if poster_node:
        poster = image_url(poster_node, base)

    if not poster:
        og_image = doc.select_one("meta[property='og:image']")
        if og_image:
            poster = absolute(og_image.get("content"), base)

    plot = node_text(doc.select_one(".post-info-content"))

    if not plot:
        description = doc.select_one(
            "meta[property='og:description']"
        )
        if description:
            plot = description.get("content", "").strip()

    # Film içerikleri: episodes boş, oynatma yolu filmin kendi yolu.
    return {
        "path": path,
        "title": title,
        "poster": poster,
        "plot": plot,
        "episodes": [],
        "complete": True,
    }


# ================================================================
# SOURCE IDENTIFICATION
# ================================================================

VIDMOLY_HOSTS = {
    "vidmoly.net",
    "vidmoly.me",
    "vidmoly.to",
    "vidmoly.biz",
}

STREAMWISH_HOSTS = {
    "streamwish.to",
    "streamwish.site",
    "embedwish.com",
    "wishembed.pro",
    "cdnwish.com",
    "playerwish.com",
    "hlswish.com",
    "streamhls.to",
}


def identify(url):
    u = urlsplit(url)
    host = (u.hostname or "").lower()

    if host == "oynatloload.top":
        if re.search(r"/embed/\d+", u.path):
            return "oynatloload"

    if host == "dbx.molystream.org":
        return "dbx"

    if host in VIDMOLY_HOSTS:
        return "vidmoly"

    if host in STREAMWISH_HOSTS:
        return "streamwish"

    path = u.path.lower()

    if path.endswith(".m3u8"):
        return "direct"

    if path.endswith((".mp4", ".m4v")):
        return "direct"

    return ""


# ================================================================
# LANGUAGE
# ================================================================

def normalize_language(value):
    value = str(value or "").strip().casefold()

    if value in ("sub", "altyazı", "altyazi"):
        return "sub"

    if value in ("dub", "dublaj"):
        return "dub"

    if value in ("local", "yerel"):
        return "local"

    return "unknown"


def detect_language(node):
    if not node:
        return "unknown"

    for attr in ("data-language", "data-lang"):
        value = normalize_language(node.get(attr))
        if value != "unknown":
            return value

    return "unknown"


# ================================================================
# EMBED DISCOVERY
# ================================================================

def collect_iframes(doc, base):
    result = []

    selectors = (
        ".player-container iframe[src]",
        "iframe[src]",
    )

    seen = set()

    for selector in selectors:
        for frame in doc.select(selector):
            raw = (
                frame.get("src")
                or frame.get("data-src")
                or ""
            )

            url = absolute(raw, base)

            if not url or url in seen:
                continue

            seen.add(url)

            result.append({
                "url": url,
                "language": detect_language(frame),
            })

    return result


def source_key(provider, language):
    # Bölüm URL'sinden bağımsız, sağlayıcı/dil kimliği.
    return provider + ":" + language


def make_source(url, provider, language, referer):
    names = {
        "oynatloload": "Oynatıcı",
        "vidmoly": "Vidmoly",
        "streamwish": "StreamWish",
        "dbx": "DBX",
        "direct": "Doğrudan",
    }

    suffix = {
        "sub": "ALTYAZI",
        "dub": "DUBLAJ",
        "local": "YEREL",
    }.get(language, "")

    name = names.get(provider, provider)

    if suffix:
        name += " (" + suffix + ")"

    return {
        "name": name,
        "extractor": (
            "direct" if provider == "oynatloload"
            else provider
        ),
        "provider": provider,
        "url": url,
        "referer": referer,
        "language": language,
        "key": source_key(provider, language),
    }


# ================================================================
# SOURCE DISCOVERY — V30
# ================================================================

def get_sources(ctx, path):
    """
    Site ve alternatif detay sayfalarından embed adreslerini toplar.
    Embed sayfalarını veya video API'lerini burada çözümlemez.
    """

    doc, base = document(ctx, path, "sources")

    pages = [(doc, base)]

    # Alternatif sayfalar yalnızca metadata/iframe keşfi içindir.
    alternative_paths = []

    for link in doc.select("a.alternative-link[href]"):
        alt_path = site_path(link.get("href"), base)

        if not alt_path or alt_path == path:
            continue

        if alt_path not in alternative_paths:
            alternative_paths.append(alt_path)

    for alt_path in alternative_paths[:MAX_ALTERNATES]:
        try:
            alt_doc, alt_base = document(
                ctx,
                alt_path,
                "sources",
            )
            pages.append((alt_doc, alt_base))
        except Exception:
            # Bir alternatif sayfanın hatası diğer kaynakları silmez.
            continue

    result = []
    seen_keys = set()

    for page_doc, page_url in pages:
        for frame in collect_iframes(page_doc, page_url):
            url = frame["url"]
            provider = identify(url)

            if not provider:
                continue

            language = frame["language"]
            key = source_key(provider, language)

            # Aynı sağlayıcı/dil için farklı bölüm URL'lerinde
            # aynı anahtar korunur; tekrarlar eklenmez.
            if key in seen_keys:
                continue

            seen_keys.add(key)

            result.append(
                make_source(
                    url,
                    provider,
                    language,
                    page_url,
                )
            )

    return result


# ================================================================
# OYNATLOLOAD API
# ================================================================

EMBED_ID = re.compile(r"/embed/(\d+)")
EAUTH = re.compile(
    r"""__ULTRA_EAUTH\s*=\s*["']([^"']+)["']"""
)


def resolve_oynatloload(ctx, source):
    """
    Oynatloload:
    Embed HTML -> EAUTH -> video-bilgi API -> medya URL.
    """

    embed_url = source["url"]

    match = EMBED_ID.search(urlsplit(embed_url).path)

    if not match:
        raise ValueError("Oynatıcı embed kimliği bulunamadı")

    video_id = match.group(1)

    page = ctx.get(
        embed_url,
        headers=SITE_HEADERS,
        referer=source.get("referer") or BASE_URL + "/",
        operation="extractor",
    )

    token_match = EAUTH.search(page.text)

    if not token_match:
        raise ValueError(
            "Oynatıcı yetkilendirme bilgisi HTML içinde bulunamadı"
        )

    token = token_match.group(1)

    api_url = (
        EMBED_HOST
        + "/api/video-bilgi/"
        + video_id
        + "?"
        + urlencode({"eauth": token})
    )

    api_headers = dict(SITE_HEADERS)
    api_headers["Accept"] = "application/json"

    response = ctx.get(
        api_url,
        headers=api_headers,
        referer=embed_url,
        operation="extractor",
    )

    try:
        info = response.json()
    except Exception:
        raise ValueError("Video API geçerli JSON döndürmedi")

    if not isinstance(info, dict):
        raise ValueError("Video API yanıt biçimi geçersiz")

    master = str(info.get("src") or "").strip()

    audio_tracks = info.get("audio_tracks") or []
    sources = info.get("sources") or []

    media_url = ""

    # Ses kanalları varsa master manifest korunur.
    if master and audio_tracks:
        media_url = absolute(master, EMBED_HOST + "/")

    elif sources:
        candidates = []

        for item in sources:
            if not isinstance(item, dict):
                continue

            file_url = absolute(
                item.get("file"),
                EMBED_HOST + "/",
            )

            if not file_url:
                continue

            label = str(item.get("label") or "")

            quality = (
                int(re.search(r"\d+", label).group())
                if re.search(r"\d+", label)
                else 0
            )

            candidates.append((quality, file_url))

        if candidates:
            candidates.sort(
                key=lambda item: item[0],
                reverse=True,
            )
            media_url = candidates[0][1]

    elif master:
        media_url = absolute(master, EMBED_HOST + "/")

    if not media_url:
        raise ValueError("Video API oynatılabilir kaynak vermedi")

    # Yetkili doğrudan medya adresini ortak extractor'a aktar.
    result = ctx.extract(
        "direct",
        {
            **source,
            "url": media_url,
            "referer": EMBED_HOST + "/",
            "headers": {
                "Origin": EMBED_HOST,
                "Referer": EMBED_HOST + "/",
            },
        },
    )

    if not isinstance(result, dict) or not result.get("url"):
        raise ValueError("Direct extractor medya sonucu döndürmedi")

    # API altyazıları.
    subtitles = []

    for item in info.get("subtitles") or []:
        if not isinstance(item, dict):
            continue

        subtitle_url = absolute(
            item.get("file"),
            EMBED_HOST + "/",
        )

        if not subtitle_url:
            continue

        label = str(item.get("label") or "Altyazı")

        subtitles.append({
            "url": subtitle_url,
            "language": normalize_language(
                item.get("language")
            ),
            "label": label,
            "mimeType": "text/vtt",
        })

    result["subtitles"] = subtitles

    return result


# ================================================================
# V30 SOURCE RESOLUTION
# ================================================================

SUPPORTED_EXTRACTORS = {
    "dbx",
    "vidmoly",
    "streamwish",
    "direct",
}


def resolve_source(ctx, source):
    provider = source.get("provider", "")
    extractor = source.get("extractor", "")
    url = source.get("url", "")

    if not url or not absolute(url, url):
        raise ValueError("Geçersiz kaynak URL'si")

    actual_provider = identify(url)

    if actual_provider != provider:
        raise ValueError("Kaynak sağlayıcı kimliği eşleşmiyor")

    if provider == "oynatloload":
        if extractor != "direct":
            raise ValueError("Oynatıcı extractor eşleşmesi geçersiz")

        return resolve_oynatloload(ctx, source)

    if extractor not in SUPPORTED_EXTRACTORS:
        raise ValueError("Desteklenmeyen extractor: " + extractor)

    return ctx.extract(extractor, source)


# ================================================================
# LEGACY V29 COMPATIBILITY
# ================================================================

def resolve(ctx, path):
    """
    Eski Android istemcileri için resolve(ctx, path).
    İlk bulunan desteklenen kaynak kullanılır.
    """

    sources = get_sources(ctx, path)

    if not sources:
        raise ValueError("FilmMakinesi: oynatılabilir kaynak bulunamadı")

    return resolve_source(ctx, sources[0])

