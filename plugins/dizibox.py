"""ZeroIPTV — DiziBox (SDK 4; SDK 3 uyumlu). Tek dosyalık eklenti."""

from urllib.parse import urljoin, urlsplit, urlunsplit, quote_plus, unquote_to_bytes, parse_qsl, urlencode
import base64
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
import re
import unicodedata

# ================================================================
# AYARLAR
# ================================================================
ID = "dizibox"
NAME = "DiziBox"
VERSION = 18
TYPE = "series"
BASE_URL = "https://www.dizibox.live"
PREVIOUS_HOSTS = ("dizibox.live", "www.dizibox.live")
ENABLED = True
CHANNEL = "stable"

EPISODE_PATTERNS = (
    "/{slug}-{season}-sezon-{episode}-bolum-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum-hd-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum-full-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum/",
)

# ================================================================
# HTTP BAŞLIKLARI
# ================================================================
# Bu iki sözlüğü gerektiğinde doğrudan Python ile düzenle.
M3U8_HEADERS = {'Accept': '*/*',
 'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
               'Chrome/158.0.0.0 Safari/537.36',
 'Sec-CH-UA': '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
 'Sec-CH-UA-Mobile': '?0',
 'Sec-CH-UA-Platform': '"Windows"',
 'Sec-Fetch-Dest': 'empty',
 'Sec-Fetch-Mode': 'cors',
 'Referer': '{sourceBaseUrl}',
 'Sec-Fetch-Site': 'same-origin'}

SEGMENT_HEADERS = {'Accept': '*/*',
 'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
               'Chrome/158.0.0.0 Safari/537.36',
 'Sec-CH-UA': '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
 'Sec-CH-UA-Mobile': '?0',
 'Sec-CH-UA-Platform': '"Windows"',
 'Sec-Fetch-Dest': 'empty',
 'Sec-Fetch-Mode': 'cors',
 'Origin': '{sourceOrigin}',
 'Referer': '{sourceOrigin}/',
 'Sec-Fetch-Site': 'cross-site'}


def headers_for(url):
    u = urlsplit(url)
    if u.hostname != "dbx.molystream.org" or not u.path.startswith("/embed/") or not u.path.endswith("/q/1"):
        return {}, {}
    origin = f"{u.scheme}://{u.netloc}"
    base = urlunsplit((u.scheme, u.netloc, u.path.removesuffix("/q/1"), u.query, ""))
    def render(values):
        return {k:v.replace("{sourceUrl}",url).replace("{sourceBaseUrl}",base).replace("{sourceOrigin}",origin) for k,v in values.items()}
    return render(M3U8_HEADERS), render(SEGMENT_HEADERS)

# ================================================================
# YARDIMCI FONKSİYONLAR
# ================================================================
def absolute(raw, base):
    if not raw: return ""
    value = urljoin(base, raw.strip().replace(r"\/", "/"))
    u = urlsplit(value)
    return value if u.scheme == "https" and u.hostname and not u.username and not u.password else ""


def path_of(raw, base):
    url = absolute(raw, base)
    if not url: return ""
    u = urlsplit(url)
    hosts = {h.removeprefix("www.").lower() for h in (*PREVIOUS_HOSTS, urlsplit(BASE_URL).hostname)}
    if u.hostname.removeprefix("www.").lower() not in hosts: return ""
    path = u.path or "/"
    if path.startswith("//"): return ""
    return urlunsplit(("", "", path, u.query, ""))


def site_url(path):
    if not path.startswith("/") or path.startswith("//"): raise ValueError("Geçersiz içerik yolu")
    return BASE_URL.rstrip("/") + path


def document(ctx, path, operation="catalog"):
    response = ctx.get(site_url(path), operation=operation)
    return BeautifulSoup(response.body, "html.parser"), response.url


def text(node):
    return node.get_text(" ", strip=True) if node else ""


def image(node, base):
    if not node: return ""
    for attr in ("data-src", "data-lazy-src", "data-original", "src"):
        result = absolute(node.get(attr), base)
        if result: return result
    return ""


def poster(card, base, kind="series"):
    # Site kartının kendi görseli: altyazı/dil bayraklarını asla poster olarak alma.
    selectors = ("a.figure-link img.afis.wp-post-image", "img.afis", "a.figure-link img", "img.wp-post-image") if kind == "episode" else ("figure.big-cover img.main-cover", "img.main-cover", "figure img.afis", "figure img")
    for selector in selectors:
        for node in card.select(selector):
            result = image(node, base)
            if result: return result
    return ""


def cards(doc, base, card_selector, link_selector, title_selector, kind, label_selector=None):
    result = {}
    for card in doc.select(card_selector)[:200]:
        a = card.select_one(link_selector)
        if not a: continue
        path = path_of(a.get("href"), base)
        title = text(card.select_one(title_selector)) or text(a) or a.get("title", "")
        if not path or not title: continue
        label = " ".join(text(n) for n in card.select(label_selector)) if label_selector else ""
        # Arşiv ve arama kartlarında ülke/yıl aynı custom-field içinde.
        year = None
        for icon in card.select(".custom-field .icon-globe"):
            match = re.search(r"\b(?:19|20|21)\d{2}\b", text(icon.parent))
            if match:
                year = int(match.group())
                break
        item = dict(path=path, title=title, poster=poster(card, base, kind), label=label, kind=kind, year=year)
        if kind == "episode":
            item["season"] = number(r"(\d+)\.\s*Sezon", label) or number(r"(\d+)-sezon", path)
            item["number"] = number(r"(\d+)\.\s*Bölüm", label) or number(r"(\d+)-bolum", path)
        result.setdefault(path, item)
    return list(result.values())

# ================================================================
# SON BÖLÜMLER
# ================================================================
def get_home(ctx, page=1):
    path = "/tum-bolumler/" if page == 1 else f"/tum-bolumler/page/{page}/"
    doc, url = document(ctx, path)
    items = cards(doc, url, "article.article-episode-card", "a.episode-card-title", "b.series-name", "episode", "span.season, b.episode")
    if page == 1 and not items: raise ValueError("Kaynak içerik vermedi")
    return dict(items=items, next=bool(items and doc.select_one(f'a[href*="/page/{page+1}/"]')))

# ================================================================
# DİZİLER — gerçek arşiv, her sayfada kendi dizi posterleri
# ================================================================
def get_series(ctx, page=1):
    if page < 1:
        raise ValueError("Sayfa numarası geçersiz")
    path = "/dizi-arsivi/" if page == 1 else f"/dizi-arsivi/page/{page}/"
    doc, url = document(ctx, path)
    items = cards(doc, url, "#page-archive article.detailed-article, .col-1 article.detailed-article", "h3 a", "h3 a", "series")
    items = [item for item in items if urlsplit(item["path"]).path.startswith("/diziler/")]
    if page == 1 and not items:
        raise ValueError("Dizi arşivi içerik vermedi")
    expected = f"/dizi-arsivi/page/{page + 1}/"
    has_next = any(urlsplit(path_of(a.get("href"), url)).path == expected for a in doc.select("#page-archive a[href], .col-1 .woca-pagination a[href]"))
    return dict(items=items, next=bool(items and has_next))

# ================================================================
# ARAMA
# ================================================================
def search(ctx, query):
    doc, url = document(ctx, "/search/" + quote_plus(query.strip()) + "/", "search")
    return dict(items=cards(doc, url, "article.detailed-article", "h3 a", "h3 a", "series"), next=False)

# ================================================================
# BÖLÜMLER
# ================================================================
def number(pattern, value):
    match = re.search(pattern, value, re.I)
    return int(match.group(1)) if match else None

def collect(doc, base):
    items = []
    for a in doc.select("a.season-episode"):
        path = path_of(a.get("href"), base)
        if not path: continue
        label = text(a)
        season = number(r"(\d+)\.\s*Sezon", label) or number(r"(\d+)-sezon", path) or 1
        episode = number(r"(\d+)\.\s*Bölüm", label) or number(r"(\d+)-bolum", path)
        if episode is not None: items.append(dict(path=path, title=label or f"{episode}. Bölüm", season=season, number=episode))
    return items

# ================================================================
# SEZONLAR
# ================================================================
def get_seasons(ctx, doc, url, original_path):
    paths = list(dict.fromkeys(path_of(a.get("href"), url) for a in doc.select("div#seasons-list a")))
    paths = [p for p in paths if p and p != original_path]
    complete = len(paths) <= 30
    def load(path):
        try:
            page, base = document(ctx, path, "season")
            return collect(page, base) or None
        except Exception:
            return None
    # Calls are bounded globally by Android's HTTP bridge as well.
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(load, paths[:30]))
    return [e for result in results if result for e in result], complete and all(result is not None for result in results)

# ================================================================
# DETAY
# ================================================================
def get_details(ctx, path):
    doc, url = document(ctx, path, "details")
    title = text(doc.select_one("div.tv-overview h1 a, h1 span.tv-title-archive span[itemprop=name], h1 a"))
    if not title: raise ValueError("İçerik bilgisi bulunamadı")
    anchor = doc.select_one("div.tv-overview h1 a, h1 a")
    canonical = path_of(anchor.get("href"), url) if anchor else ""
    episodes = collect(doc, url)
    additional, complete = get_seasons(ctx, doc, url, path)
    episodes.extend(additional)
    if not episodes:
        n = number(r"(\d+)-bolum", path)
        if n is None: raise ValueError("Bölüm listesi bulunamadı")
        episodes.append(dict(path=path, title=f"{n}. Bölüm", season=number(r"(\d+)-sezon", path) or 1, number=n))
        complete = False
    episodes = sorted({e["path"]: e for e in episodes}.values(), key=lambda e:(e["season"], e["number"]))
    return dict(path=canonical or path, title=title, poster=absolute((doc.select_one('meta[property="og:image"]') or {}).get("content"), url) or image(doc.select_one("div.tv-overview figure img"),url), plot=text(doc.select_one("div.tv-story p")), episodes=episodes, complete=complete)

# ================================================================
# OYnatma / EXTRACTOR
# ================================================================
def resolve(ctx, path):
    """DiziBox'ın çalışan DBX Pro akışı. Video dosyasını indirmez."""
    episode = ctx.get(site_url(path), referer=site_url("/"), operation="resolve")
    doc = BeautifulSoup(episode.body, "html.parser")
    iframe = doc.select_one("div#video-area iframe[src]")
    if not iframe: raise ValueError("Video iframe bulunamadı")
    player_url = absolute(iframe.get("src"), episode.url)
    if not player_url: raise ValueError("Geçersiz iframe")
    # DBX Pro öncelikli; kullanılmayan Vidmoly vb. kaynaklara istek gönderilmez.
    if "/player/king/king.php" not in urlsplit(player_url).path:
        raise ValueError("DBX Pro kaynağı bulunamadı")
    player_url = player_url.replace("king.php?v=", "king.php?wmode=opaque&v=", 1)
    player = ctx.get(player_url, referer=episode.url, operation="resolve")
    iframe = BeautifulSoup(player.body, "html.parser").select_one("div#Player iframe[src]")
    if not iframe: raise ValueError("DBX Pro iframe bulunamadı")
    embed = absolute(iframe.get("src"), player.url)
    u = urlsplit(embed)
    if u.hostname != "dbx.molystream.org" or not u.path.startswith("/embed/"):
        raise ValueError("Desteklenmeyen kaynak")
    endpoint = urlunsplit((u.scheme,u.netloc,u.path.rstrip("/").removesuffix("/q/1")+"/q/1",u.query,""))
    manifest_headers, segment_headers = headers_for(endpoint)
    if not manifest_headers: raise ValueError("Manifest başlıkları tanımlı değil")
    response = ctx.get(endpoint, headers=manifest_headers, operation="resolve")
    # Bir HTML hata sayfasını medya olarak kabul etmiyoruz.
    if not response.body.lstrip("\ufeff \r\n\t").startswith("#EXTM3U"):
        raise ValueError("Kaynak geçerli HLS manifesti döndürmedi")
    return dict(url=response.url, mimeType="application/x-mpegURL", headers=segment_headers,
                manifestHeaders=manifest_headers, subtitles=[])


VIDMOLY_HOSTS = {'vidmoly.net', 'vidmoly.me', 'vidmoly.to', 'vidmoly.biz'}
STREAMWISH_HOSTS = {'streamwish.to','streamwish.site','embedwish.com','wishembed.pro','cdnwish.com','playerwish.com','hlswish.com','streamhls.to'}


def identify(url):
    parsed = urlsplit(url)
    if path_of(url, BASE_URL):
        if parsed.path == '/player/king/king.php': return 'dbx'
        if parsed.path == '/player/moly/moly.php': return 'vidmoly'
        if parsed.path == '/player/haydi.php': return 'okru'
    if parsed.hostname == 'dbx.molystream.org': return 'dbx'
    if parsed.hostname in {'ok.ru','www.ok.ru','odnoklassniki.ru','www.odnoklassniki.ru'}: return 'okru'
    if parsed.hostname in VIDMOLY_HOSTS: return 'vidmoly'
    if parsed.hostname in STREAMWISH_HOSTS: return 'streamwish'
    return ''


def language_of(value):
    value = str(value or '').casefold()
    if 'dublaj' in value or re.search(r'\b(?:tr-)?dub\b', value): return 'dub'
    if 'altyaz' in value or re.search(r'\b(?:tr-)?sub\b', value): return 'sub'
    return 'unknown'


def sdk4_language(value):
    # DiziBox's own Turkish subtitle/dub badges are site-specific evidence.
    # Explicitly foreign-language labels must not inherit the episode's flag.
    raw = str(value or "").strip().casefold()
    if re.search(r"(?:^|[^a-z])(?:[a-z]{2,3})[-_](?:sub|dub)(?:$|[^a-z])", raw):
        if any(code not in ("tr", "tur") for code in re.findall(r"(?:^|[^a-z])([a-z]{2,3})[-_](?:sub|dub)(?:$|[^a-z])", raw)):
            return "other"
    if raw.replace("_", "-") in ("tr-sub", "tur-sub"):
        return "sub"
    if raw.replace("_", "-") in ("tr-dub", "tur-dub"):
        return "dub"
    normalized = catalogue_slug(raw)
    if normalized in ("en", "eng", "de", "deu", "fr", "fra", "es", "spa", "ja", "jpn") or re.search(
            r"\b(?:english|ingilizce|german|almanca|french|fransizca|spanish|ispanyolca|japanese|japonca)\b", normalized.replace("-", " ")):
        return "other"
    return language_of(raw)


def episode_language(doc, sdk4=False):
    flag = doc.select_one('.content-wrapper .title img.subtitle-flag, h1 img.subtitle-flag, h1 img.language-flag')
    classify = sdk4_language if sdk4 else language_of
    return classify(flag.get('src') if flag else '')


def iframe_urls(doc, base):
    for node in doc.select('div#video-area iframe[src], div#video-area iframe[data-src], div#video-area [data-embed-url]'):
        url = absolute(node.get('data-embed-url') or node.get('data-src') or node.get('src'), base)
        if url:
            yield node, url


def source_row(ident, url, referer, lang, page=False):
    label = {'dbx':'DBX', 'vidmoly':'Vidmoly', 'streamwish':'StreamWish', 'okru':'Odnok'}[ident]
    name = label + (' (DUBLAJ)' if lang == 'dub' else ' (ALTYAZI)' if lang == 'sub' else '')
    return dict(name=name, extractor=ident, url=url, referer=referer, language=lang, key=ident+':'+lang, episode_page=page)


def get_sources(ctx, path):
    """SDK 3 uyumlu eski giriş: aynı kaynak ayrıştırıcıyı kullanır."""
    episode = ctx.get(site_url(path), referer=site_url('/'), operation='sources')
    return sources_from_document(BeautifulSoup(episode.body, 'html.parser'), episode.url)


def sources_from_document(doc, base, sdk4=False):
    """Sadece kaynak seçeneklerini okur; hiçbir extractor veya alternatif oynatıcı açmaz."""
    language = episode_language(doc, sdk4)
    classify = sdk4_language if sdk4 else language_of
    frames = list(iframe_urls(doc, base))
    rows = []
    # DiziBox uses one iframe per source page. Read the option list without
    # opening any alternate page or player. Current option has no value.
    for option in doc.select('select.woca-linkpages-dd option'):
        raw_label = text(option).casefold()
        label = re.sub(r"\s*[(–—-]?\s*(?:türkçe\s+)?(?:dublaj|altyazılı|altyazı|dub|sub)\s*\)?\s*$", "", raw_label).strip()
        ident = {'dbx pro':'dbx', 'dbx':'dbx', 'moly+':'vidmoly', 'moly':'vidmoly', 'vidmoly':'vidmoly', 'streamwish':'streamwish', 'odnok':'okru', 'ok.ru':'okru'}.get(label)
        if not ident: continue
        explicit = classify(option.get('data-language') or option.get('data-lang'))
        if explicit == 'unknown': explicit = classify(raw_label)
        lang = explicit if explicit != 'unknown' else language
        raw = option.get('value')
        if raw:
            alt = path_of(raw, base)
            if not alt: continue
            rows.append(source_row(ident, site_url(alt), base, lang, page=True))
        elif option.has_attr('selected') or 'woca-current-page' in option.get('class', []):
            for node, url in frames:
                if identify(url) == ident:
                    explicit = classify(node.get('data-language') or node.get('data-lang'))
                    rows.append(source_row(ident, url, base, explicit if explicit != 'unknown' else lang))
                    break
    # Also support actual iframe alternatives on a single page (SDK v30 fixtures).
    for node, url in frames:
        ident = identify(url)
        if not ident: continue
        explicit = classify(node.get('data-language') or node.get('data-lang'))
        row = source_row(ident, url, base, explicit if explicit != 'unknown' else language)
        if not any(r['url'] == url or (not sdk4 and r['key'] == row['key']) for r in rows): rows.append(row)
    if sdk4 and len(frames) == 1:
        for row in rows:
            if not row.get("episode_page") and row["url"] == frames[0][1]:
                row["sdk4_subtitles"] = page_subtitles(doc, base)
    return list({(r['key'],r['url']):r for r in rows}.values())



# ================================================================
# SDK 4 — TMDB kimliği yalnız uygulama kataloğunda kullanılmaktadır.
# ================================================================
def catalogue_slug(value):
    """WordPress tarzı, sınırlı ve deterministik başlık normalizasyonu."""
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.translate(str.maketrans({"ł": "l", "ø": "o", "æ": "ae", "œ": "oe", "đ": "d"}))
    if any(c.isalpha() and not c.isascii() for c in value):
        return ""  # Do not guess a partial slug from an unsupported alphabet.
    value = value.replace("'", "").replace("’", "").replace("‘", "")
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:180].strip("-")


def catalogue_candidates(item):
    """Android merkezi URL motoru ve eski SDK4 uyumluluğu."""
    if not isinstance(item, dict) or item.get("media_type") != "tv":
        return [], [], None

    season = item.get("season")
    episode = item.get("episode")

    if (
        type(season) is not int
        or type(episode) is not int
        or season < 0
        or episode < 1
    ):
        return [], [], None

    year = item.get("year")
    year = year if type(year) is int and 1000 <= year <= 9999 else None

    raw_titles = [
        item.get("original_title"),
        item.get("title"),
    ]

    extra_titles = item.get("title_candidates")

    if isinstance(extra_titles, (list, tuple)):
        raw_titles.extend(extra_titles)

    titles = list(dict.fromkeys(
        slug for slug in
        (catalogue_slug(value) for value in raw_titles)
        if slug
    ))

    slugs = list(titles)

    extra_slugs = item.get("slug_candidates")

    if isinstance(extra_slugs, (list, tuple)):
        slugs.extend(
            slug for slug in
            (catalogue_slug(value) for value in extra_slugs)
            if slug
        )

    if year:
        slugs.extend(
            f"{slug}-{year}"
            for slug in titles
            if not slug.endswith(f"-{year}")
        )

    slugs = list(dict.fromkeys(slugs))

    # İzin verilen bölüm adresleri.
    allowed_paths = {
        pattern.format(
            slug=slug,
            season=season,
            episode=episode,
        )
        for slug in slugs
        for pattern in EPISODE_PATTERNS
    }

    # Yeni Android: merkezi motorun ürettiği adresler.
    supplied_paths = item.get("candidate_paths")

    if isinstance(supplied_paths, (list, tuple)):
        paths = [
            path for path in supplied_paths
            if isinstance(path, str)
            and path in allowed_paths
        ]

        if paths:
            return list(dict.fromkeys(paths)), titles, year

    # Eski Android: yerel URL üretimi.
    paths = [
        pattern.format(
            slug=slug,
            season=season,
            episode=episode,
        )
        for pattern in EPISODE_PATTERNS
        for slug in slugs
    ]

    return list(dict.fromkeys(paths)), titles, year


def episode_root(raw, base=BASE_URL):
    """Desteklenen URL biçimleri ve alternatif kaynak sayfaları."""
    relative = path_of(raw, base)

    if not relative:
        return ""

    path = urlsplit(relative).path

    m = re.fullmatch(
        r"(/[a-z0-9-]+-\d+-sezon-\d+-bolum"
        r"(?:-(?:hd-|full-)?izle)?)"
        r"(?:/\d+)?/?",
        path,
        re.I,
    )

    return m.group(1).lower() + "/" if m else ""


def _title_matches(value, titles, year):
    slug = catalogue_slug(value)
    return slug in titles or bool(year and any(slug == f"{title}-{year}" for title in titles))


def _page_matches(doc, url, expected_roots, titles, year, season, episode):
    """Soft-404, farklı bölüm redirect'i ve açıkça yanlış başlık/yılı reddet."""
    root = episode_root(url)
    if root not in expected_roots:
        return False
    identity_evidence = False
    canonical = doc.select_one('link[rel="canonical"][href]')
    if canonical:
        if episode_root(canonical.get("href"), url) != root:
            return False
    og = doc.select_one('meta[property="og:url"][content]')
    if og:
        og_root = episode_root(og.get("content"), url)
        if og_root and og_root != root:
            return False

    anchors = doc.select("div.tv-overview h1 a, h1 a[href*='/diziler/'], .content-wrapper .title a[href*='/diziler/']")
    for anchor in anchors:
        label = text(anchor)
        if label:
            if not _title_matches(label, titles, year):
                return False
            identity_evidence = True

    # Only headings that actually state the season and episode are evidence.
    # Other generic page or player titles are not interpreted as programme titles.
    heading_pattern = re.compile(r"^\s*(.+?)\s+(\d+)\s*\.?\s*sezon\s+(\d+)\s*\.?\s*b[öo]l[üu]m\b", re.I)
    headings = [text(doc.title)] + [text(node) for node in doc.select("h1, .content-wrapper .title")[:4]]
    og_title = doc.select_one('meta[property="og:title"][content]')
    if og_title:
        headings.append(og_title.get("content", ""))
    for heading in headings:
        m = heading_pattern.search(heading)
        if m:
            if (int(m.group(2)), int(m.group(3))) != (season, episode) or not _title_matches(m.group(1), titles, year):
                return False
            identity_evidence = True

    # Only series-level date metadata counts; episode publication dates would
    # give the wrong year for long-running programmes.
    if year:
        years = []
        for node in doc.select("[data-series-year], meta[name='series_year']"):
            value = node.get("data-series-year") or node.get("content", "")
            if re.fullmatch(r"\d{4}", str(value).strip()):
                years.append(int(value))
        for icon in doc.select("div.tv-overview .custom-field .icon-globe"):
            match = re.search(r"\b(?:19|20|21)\d{2}\b", text(icon.parent))
            if match:
                years.append(int(match.group()))
        if any(actual != year for actual in years):
            return False
    return identity_evidence


def find_sources(ctx, item):
    """SDK 4: yalnız seçili bölüm, doğrulanmış aday yol ve kaynak seçenekleri.

    TMDB ID siteye gönderilmez. İlk aşamada sadece bölüm sayfası okunur;
    extractor ve alternatif sayfalar Android tarafından seçilen adaya bırakılır.
    """
    candidates, titles, year = catalogue_candidates(item)
    if not candidates:
        return []
    preferred = item.get("preferred_language")
    if preferred is not None and preferred not in ("tr-sub", "tr-dub"):
        raise ValueError("SDK4: geçersiz yayın dili")
    expected_roots = {
        root
        for path in candidates
        if (root := episode_root(path))
    }
    errors = []
    for path in candidates:
        try:
            response = ctx.get(site_url(path), referer=site_url("/"), operation="sources", raise_for_status=False)
            status = response.status_code
            if status in (404, 410):
                continue
            if status != 200:
                raise ValueError(f"DiziBox bölüm HTTP {status}")
        except Exception as exc:
            errors.append(exc)
            continue
        doc = BeautifulSoup(response.body, "html.parser")
        if not _page_matches(doc, response.url, expected_roots, titles, year, item["season"], item["episode"]):
            continue
        root = episode_root(response.url)
        rows = []
        for row in sources_from_document(doc, response.url, sdk4=True):
            if row.get("episode_page") and episode_root(row["url"]) != root:
                continue
            row = dict(row)
            language = {
                "sub": "tr-sub",
                "unknown": "tr-sub",
                "dub": "tr-dub",
            }.get(row["language"], "other")
            
            if language != "tr-sub":
                continue
            
            row["language"] = language
            # The app already knows which language was selected.
            row["name"] = row["name"].split(" (", 1)[0]
            row["key"] = row["extractor"] + ":" + language
            if row.get("episode_page"):
                # Stable variant identifier for two options with the same extractor/language.
                suffix = urlsplit(row["url"]).path.rstrip("/").removeprefix(root.rstrip("/"))
                if suffix:
                    row["key"] += ":" + suffix.strip("/")
            row["sdk4_episode_root"] = root
            # Multiple explicit inline sources of the same extractor and language
            # need independent keys even when only one option is normally present.
            base_key = row["key"]
            variant = 2
            while any(r["key"] == row["key"] for r in rows):
                row["key"] = f"{base_key}:inline-{variant}"
                variant += 1
            rows.append(row)
        # This is the exact matched episode. A missing language is a clean
        # empty result, not a reason to scan the rest of the site's catalogue.
        return rows[:100]
    if errors:
        raise ValueError("DiziBox bölüm araması tamamlanamadı") from errors[0]
    return []


def is_turkish_subtitle(language, label=""):
    code = str(language or "").strip().casefold().replace("_", "-")
    if code and code not in ("und", "unknown"):
        if code.split("-", 1)[0] not in ("tr", "tur") and code not in ("turkish", "türkçe", "turkce"):
            return False
        return True
    return catalogue_slug(label) in ("turkce", "turkish", "tr", "tur", "turkce-altyazi", "turkish-subtitles")


def subtitle_record(raw, base, language, label, mime=None):
    if not is_turkish_subtitle(language, label):
        return None
    url = absolute(str(raw or ""), base)
    if not url:
        return None
    path = urlsplit(url).path.lower()
    mime = mime if mime in ("text/vtt", "application/x-subrip") else (
        "text/vtt" if path.endswith(".vtt") else "application/x-subrip" if path.endswith(".srt") else None)
    if mime is None:
        return None
    return dict(url=url, language="tr", label=str(label or "Türkçe"), mimeType=mime)


def page_subtitles(doc, base):
    rows = []
    for node in doc.select("#video-area video track[src], #Player video track[src]"):
        if node.get("kind", "subtitles").lower() not in ("subtitles", "captions"):
            continue
        row = subtitle_record(node.get("src"), base, node.get("srclang"), node.get("label"), node.get("type"))
        if row:
            rows.append(row)
    return rows


def sdk4_media_subtitles(result, tracks):
    # Use only the selected player's documented subtitle tracks, including
    # those explicitly returned by its extractor. Empty is valid for muxed
    # or hardcoded subtitles; no guessed VTT/SRT URL is ever emitted.
    if not isinstance(result, dict) or not result.get("url"):
        raise ValueError("SDK4: medya sonucu bulunamadı")
    subtitles = {}
    for track in [*(result.get("subtitles") or []), *tracks]:
        if not isinstance(track, dict):
            continue
        row = subtitle_record(track.get("url"), result["url"], track.get("language"), track.get("label"), track.get("mimeType"))
        if row:
            subtitles.setdefault(row["url"], row)
    return dict(result, subtitles=list(subtitles.values())[:50])


def moly_embed(body, base):
    # Read literal HTML encoded by the wrapper; never execute JavaScript.
    documents = [body]
    for match in re.finditer(r"""atob\s*\(\s*unescape\s*\(\s*(['"])([A-Za-z0-9%+/=]+)\1\s*\)\s*\)""", body):
        try:
            encoded = unquote_to_bytes(match.group(2))
            if len(encoded) <= 500_000:
                documents.append(base64.b64decode(encoded, validate=True).decode('utf-8', errors='replace'))
        except (ValueError, UnicodeError):
            continue
    for html in documents:
        for node in BeautifulSoup(html, 'html.parser').select('iframe[src]'):
            url = absolute(node.get('src'), base)
            if url and urlsplit(url).hostname in VIDMOLY_HOSTS: return url
    raise ValueError('Vidmoly iframe bulunamadı')


def resolve_source(ctx, source):
    url = source['url']
    referer = source['referer']
    ident = source['extractor']
    sdk4 = bool(source.get("sdk4_episode_root"))
    tracks = list(source.get("sdk4_subtitles") or []) if sdk4 else []
    if source.get('episode_page'):
        if not path_of(url, BASE_URL): raise ValueError('Geçersiz bölüm adresi')
        expected = source.get('sdk4_episode_root')
        if expected and episode_root(url) != expected:
            raise ValueError('Kaynak farklı bölüme ait')
        episode = ctx.get(url, referer=referer, operation='extractor')
        if expected and episode_root(episode.url) != expected:
            raise ValueError('Kaynak farklı bölüme yönlendirildi')
        doc = BeautifulSoup(episode.body, 'html.parser')
        frames = [(node, u) for node, u in iframe_urls(doc, episode.url) if identify(u) == ident]
        if expected:
            wanted = language_of(source.get("language"))
            page_language = episode_language(doc, sdk4=True)
            def matches(node):
                marked = sdk4_language(node.get("data-language") or node.get("data-lang"))
                actual = marked if marked != "unknown" else page_language
                return actual == wanted or actual == "unknown"
            frames = [(node, u) for node, u in frames if matches(node)]
            if not frames:
                raise ValueError("Seçilen kaynak dili veya oynatıcı uyuşmuyor")
            if len(list(iframe_urls(doc, episode.url))) == 1:
                tracks.extend(page_subtitles(doc, episode.url))
        url = frames[0][1] if frames else ""
        if not url: raise ValueError('Seçilen kaynak bu bölümde bulunamadı')
        referer = episode.url
    if identify(url) != ident: raise ValueError('Kaynak türü eşleşmiyor')
    u = urlsplit(url)
    if path_of(url, BASE_URL) and u.path == '/player/king/king.php':
        url = url.replace('king.php?v=', 'king.php?wmode=opaque&v=', 1)
        player = ctx.get(url, referer=referer, operation='extractor')
        doc = BeautifulSoup(player.body, "html.parser")
        if sdk4: tracks.extend(page_subtitles(doc, player.url))
        iframe = doc.select_one('div#Player iframe[src]')
        if not iframe: raise ValueError('DBX iframe bulunamadı')
        url = absolute(iframe.get('src'), player.url)
    elif path_of(url, BASE_URL) and u.path == '/player/moly/moly.php':
        params = parse_qsl(u.query, keep_blank_values=True)
        if not any(k == 'wmode' for k, _ in params):
            params.insert(0, ('wmode', 'opaque'))
        wrapper = urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),''))
        player = ctx.get(wrapper, referer=referer, operation='extractor')
        if sdk4: tracks.extend(page_subtitles(BeautifulSoup(player.body, "html.parser"), player.url))
        url = moly_embed(player.body, player.url)
        referer = BASE_URL.rstrip('/') + '/'
    elif path_of(url, BASE_URL) and u.path == '/player/haydi.php':
        params = parse_qsl(u.query, keep_blank_values=True)
        if not any(k == 'wmode' for k, _ in params):
            params.insert(0, ('wmode', 'opaque'))
        wrapper = urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),'') )
        player = ctx.get(wrapper, referer=referer, operation='extractor')
        doc = BeautifulSoup(player.body, "html.parser")
        if sdk4: tracks.extend(page_subtitles(doc, player.url))
        frame = doc.select_one('div#Player iframe[src]')
        if not frame: raise ValueError('Odnok iframe bulunamadı')
        url = absolute(frame.get('src'), player.url)
        if identify(url) != 'okru': raise ValueError('Odnok iframe adresi geçersiz')
        referer = '' if frame.get('referrerpolicy','').lower() == 'no-referrer' else player.url
    result = ctx.extract(ident, dict(source, url=url, referer=referer))
    return sdk4_media_subtitles(result, tracks) if sdk4 else result
