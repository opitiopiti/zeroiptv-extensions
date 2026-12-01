CHANNEL = "stable"
"""ZeroIPTV — DiziBox (SDK 3). Tek dosyalık eklenti."""

from urllib.parse import urljoin, urlsplit, urlunsplit, quote_plus, unquote_to_bytes, parse_qsl, urlencode
import base64
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
import re

# ================================================================
# AYARLAR
# ================================================================
ID = "dizibox"
NAME = "DiziBox"
VERSION = 13
TYPE = "series"
BASE_URL = "https://www.dizibox.live"
PREVIOUS_HOSTS = ("dizibox.live", "www.dizibox.live")
ENABLED = True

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
    if 'dublaj' in value or value == 'dub': return 'dub'
    if 'altyaz' in value or value == 'sub': return 'sub'
    return 'unknown'


def episode_language(doc):
    flag = doc.select_one('.content-wrapper .title img.subtitle-flag, h1 img.subtitle-flag, h1 img.language-flag')
    return language_of(flag.get('src') if flag else '')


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
    episode = ctx.get(site_url(path), referer=site_url('/'), operation='sources')
    doc = BeautifulSoup(episode.body, 'html.parser')
    language = episode_language(doc)
    frames = list(iframe_urls(doc, episode.url))
    rows = []
    # DiziBox uses one iframe per source page. Read the option list without
    # opening any alternate page or player. Current option has no value.
    for option in doc.select('select.woca-linkpages-dd option'):
        label = text(option).casefold()
        ident = {'dbx pro':'dbx', 'dbx':'dbx', 'moly+':'vidmoly', 'moly':'vidmoly', 'vidmoly':'vidmoly', 'streamwish':'streamwish', 'odnok':'okru', 'ok.ru':'okru'}.get(label)
        if not ident: continue
        lang = language
        raw = option.get('value')
        if raw:
            alt = path_of(raw, episode.url)
            if not alt: continue
            rows.append(source_row(ident, site_url(alt), episode.url, lang, page=True))
        elif option.has_attr('selected') or 'woca-current-page' in option.get('class', []):
            for node, url in frames:
                if identify(url) == ident:
                    explicit = language_of(node.get('data-language') or node.get('data-lang'))
                    rows.append(source_row(ident, url, episode.url, explicit if explicit != 'unknown' else lang))
                    break
    # Also support actual iframe alternatives on a single page (SDK v30 fixtures).
    for node, url in frames:
        ident = identify(url)
        if not ident: continue
        explicit = language_of(node.get('data-language') or node.get('data-lang'))
        row = source_row(ident, url, episode.url, explicit if explicit != 'unknown' else language)
        if not any(r['key'] == row['key'] for r in rows): rows.append(row)
    return list({(r['key'],r['url']):r for r in rows}.values())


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
    if source.get('episode_page'):
        if not path_of(url, BASE_URL): raise ValueError('Geçersiz bölüm adresi')
        episode = ctx.get(url, referer=referer, operation='extractor')
        doc = BeautifulSoup(episode.body, 'html.parser')
        url = next((u for _, u in iframe_urls(doc, episode.url) if identify(u) == ident), '')
        if not url: raise ValueError('Seçilen kaynak bu bölümde bulunamadı')
        referer = episode.url
    if identify(url) != ident: raise ValueError('Kaynak türü eşleşmiyor')
    u = urlsplit(url)
    if path_of(url, BASE_URL) and u.path == '/player/king/king.php':
        url = url.replace('king.php?v=', 'king.php?wmode=opaque&v=', 1)
        player = ctx.get(url, referer=referer, operation='extractor')
        iframe = BeautifulSoup(player.body, 'html.parser').select_one('div#Player iframe[src]')
        if not iframe: raise ValueError('DBX iframe bulunamadı')
        url = absolute(iframe.get('src'), player.url)
    elif path_of(url, BASE_URL) and u.path == '/player/moly/moly.php':
        params = parse_qsl(u.query, keep_blank_values=True)
        if not any(k == 'wmode' for k, _ in params):
            params.insert(0, ('wmode', 'opaque'))
        wrapper = urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),''))
        player = ctx.get(wrapper, referer=referer, operation='extractor')
        url = moly_embed(player.body, player.url)
        referer = BASE_URL.rstrip('/') + '/'
    elif path_of(url, BASE_URL) and u.path == '/player/haydi.php':
        params = parse_qsl(u.query, keep_blank_values=True)
        if not any(k == 'wmode' for k, _ in params):
            params.insert(0, ('wmode', 'opaque'))
        wrapper = urlunsplit((u.scheme,u.netloc,u.path,urlencode(params),'') )
        player = ctx.get(wrapper, referer=referer, operation='extractor')
        frame = BeautifulSoup(player.body, 'html.parser').select_one('div#Player iframe[src]')
        if not frame: raise ValueError('Odnok iframe bulunamadı')
        url = absolute(frame.get('src'), player.url)
        if identify(url) != 'okru': raise ValueError('Odnok iframe adresi geçersiz')
        referer = '' if frame.get('referrerpolicy','').lower() == 'no-referrer' else player.url
    return ctx.extract(ident, dict(source, url=url, referer=referer))
