"""ZeroIPTV SDK 3 — Anizm. Katalog/detay: ctx.get; player POST: doğrulanan form alanları."""
import json
import re
from urllib.parse import urljoin, urlsplit, urlunsplit, urlencode, parse_qs
from urllib.request import Request, build_opener, HTTPCookieProcessor, HTTPRedirectHandler
from http.cookiejar import CookieJar
from bs4 import BeautifulSoup

ID = "anizm"
NAME = "Anizm"
VERSION = 2
TYPE = "series"
BASE_URL = "https://anizm.net"
PREVIOUS_HOSTS = ()
ENABLED = True

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
PAGE_HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7", "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
# SDK 3 HTTP köprüsünün izin verdiği sayfa başlıkları.
# Referer site içi gezinme olduğundan Sec-Fetch-Site same-origin.
NAVIGATION_HEADERS = {
    **PAGE_HEADERS,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Sec-CH-UA": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
}
M3U8_HEADERS = {"User-Agent": USER_AGENT, "Accept": "*/*", "Referer": "https://anizmplayer.com/", "Origin": "https://anizmplayer.com"}
SEGMENT_HEADERS = dict(M3U8_HEADERS)
PLAYER_ORIGIN = "https://anizmplayer.com"
EPISODE = re.compile(r"-(\d+)-bolum-izle/?$", re.I)


def text(node):
    return node.get_text(" ", strip=True) if node else ""


def absolute(value, base=BASE_URL):
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        u = urlsplit(urljoin(base, value.strip()))
        port = u.port
    except ValueError:
        return ""
    if u.scheme != "https" or not u.hostname or u.username or u.password or port not in (None, 443):
        return ""
    return urlunsplit((u.scheme, u.netloc, u.path, u.query, ""))


def path_of(value, base=BASE_URL):
    u = urlsplit(absolute(value, base))
    if u.hostname not in ("anizm.net", "www.anizm.net") or u.path.startswith("//"):
        return ""
    return urlunsplit(("", "", u.path or "/", u.query, ""))


def site_url(path):
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        raise ValueError("Geçersiz Anizm yolu")
    return BASE_URL + path


def document(ctx, path, operation="catalog"):
    response = ctx.get(site_url(path), headers=NAVIGATION_HEADERS, referer=BASE_URL + "/", operation=operation)
    return BeautifulSoup(response.body, "html.parser"), response.url


def image(node, base):
    if node:
        for name in ("data-src", "data-lazy-src", "src"):
            u = absolute(node.get(name), base)
            if u and "/storage/pcovers/" in urlsplit(u).path:
                return u
    return ""


def next_page(doc, base, page, route):
    for a in doc.select("a[href]"):
        u = urlsplit(path_of(a.get("href"), base))
        if u.path == route and parse_qs(u.query).get("sayfa") == [str(page + 1)]:
            return True
    return False


def get_home(ctx, page=1):
    if page < 1:
        raise ValueError("Geçersiz sayfa")
    doc, base = document(ctx, "/yeniler" + ("?sayfa=" + str(page) if page > 1 else ""))
    items = {}
    for card in doc.select("article.v3-episode-card"):
        a = card.select_one("a[href]")
        path = path_of(a.get("href"), base) if a else ""
        title = text(card.select_one(".v3-card-copy h3"))
        match = EPISODE.search(urlsplit(path).path)
        if path and title and match:
            label = "1. Sezon " + (text(card.select_one(".v3-card-copy span")) or f"{match[1]}. Bölüm")
            items[path] = dict(path=path, title=title, poster=image(card.select_one(".v3-poster-frame img"), base), label=label, kind="episode")
    if not items and page == 1:
        raise ValueError("Anizm son bölüm kartları bulunamadı")
    return dict(items=list(items.values()), next=bool(items and next_page(doc, base, page, "/yeniler")))


def anime_cards(doc, base):
    # /arama sonuçlarında başlık h2 bağlantısı; poster için yalnız aynı karta bak.
    items = {}
    for a in doc.select("h2 a[href]"):
        path = path_of(a.get("href"), base)
        title = text(a)
        if not re.fullmatch(r"/[a-z0-9][a-z0-9-]*/?", path) or not title or EPISODE.search(path):
            continue
        poster = ""
        for parent in list(a.parents)[:5]:
            if parent.name in ("body", "html", "main", "section"):
                break
            links = {path_of(x.get("href"), base) for x in parent.select("h2 a[href]")}
            if len(links) > 1:
                break
            for img in parent.select("img"):
                poster = image(img, base)
                if poster:
                    break
            if poster:
                break
        items.setdefault(path, dict(path=path, title=title, poster=poster, label="", kind="series"))
    return list(items.values())


def get_animes(ctx, page=1):
    if page < 1:
        raise ValueError("Geçersiz sayfa")
    doc, base = document(ctx, "/arama" + ("?sayfa=" + str(page) if page > 1 else ""))
    items = anime_cards(doc, base)
    if not items and page == 1:
        raise ValueError("Anizm anime arşivi kartları bulunamadı")
    return dict(items=items, next=bool(items and next_page(doc, base, page, "/arama")))


def search(ctx, query):
    query = query.strip()
    if not query:
        return dict(items=[], next=False)
    doc, base = document(ctx, "/arama?" + urlencode({"q": query}), "search")
    return dict(items=anime_cards(doc, base), next=False)


def schema(doc, kind):
    for node in doc.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(node.string or node.get_text())
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get("@type") == kind:
            return data
    return {}


def meta(doc, key):
    node = doc.select_one(f'meta[property="{key}"]')
    return node.get("content", "") if node else ""


def get_details(ctx, path):
    doc, base = document(ctx, path, "details")
    episode = schema(doc, "TVEpisode")
    series = schema(doc, "TVSeries")
    part = episode.get("partOfSeries") or {}
    series_path = path_of(part.get("url"), base) or path_of(series.get("url"), base) or path
    title = part.get("name") or series.get("name") or text(doc.select_one("h1 .v3-watch-series-button")) or re.sub(r"\s+izle$", "", text(doc.select_one("h1")), flags=re.I)
    poster = absolute(meta(doc, "og:image"), base)
    plot = series.get("description") or episode.get("description") or meta(doc, "og:description")
    episodes = {}
    # Her Anizm seri kaydı bağımsızdır. Part/season başlıkları ayrı katalog girdileri.
    for a in doc.select("a[href]"):
        ep = path_of(a.get("href"), base)
        m = EPISODE.search(urlsplit(ep).path)
        if not m or urlsplit(ep).path[:m.start()].rstrip("/") != urlsplit(series_path).path.rstrip("/"):
            continue
        n = int(m[1])
        episodes[ep] = dict(path=ep, title=f"{n}. Bölüm", season=1, number=n)
    if not title or not episodes:
        raise ValueError("Anizm seri veya bölüm listesi bulunamadı")
    return dict(path=series_path, title=title, poster=poster, plot=plot, episodes=sorted(episodes.values(), key=lambda x:x["number"]), complete=not bool(episode))


def _media_result(data):
    # Yetkili API'nin verdiği adresi değiştirmeden kullan. İmzalı URL varsa onu koru.
    if not isinstance(data, dict):
        raise ValueError("Geçersiz player yanıtı")
    url = absolute(data.get("securedLink") or data.get("videoSource"), PLAYER_ORIGIN)
    if not url:
        raise ValueError("Player medya adresi vermedi")
    return dict(url=url, mimeType="application/x-mpegURL" if data.get("hls") else "", manifestHeaders=dict(M3U8_HEADERS), headers=dict(SEGMENT_HEADERS), subtitles=[])


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _player_request(opener, url, data=None, referer=None):
    # SDK 3 yalnız GET sunar. Player oturumu için sınırlı stdlib istemcisi.
    # CookieJar yalnız sunucunun bu oturuma verdiği cookie'leri saklar.
    if urlsplit(url).hostname != "anizmplayer.com" or not absolute(url):
        raise ValueError("Player origin uyuşmuyor")
    headers = dict(PAGE_HEADERS)
    if referer:
        headers["Referer"] = referer
    if data is not None:
        headers.update({
            "Accept": "*/*",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": PLAYER_ORIGIN,
            "X-Requested-With": "XMLHttpRequest",
            "Sec-CH-UA": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
            "Sec-CH-UA-Mobile": "?0",
            "Sec-CH-UA-Platform": '"Windows"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        })
    with opener.open(Request(url, data=data, headers=headers), timeout=8) as response:
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError("Player yanıtı çok büyük")
        return body.decode("utf-8", errors="replace")


def _player_form(player):
    # Network > Payload: hash=video kimliği, r=Anizm ana adresi.
    u = urlsplit(absolute(player))
    match = re.fullmatch(r"/video/([a-fA-F0-9]{32})/?", u.path)
    if u.hostname != "anizmplayer.com" or not match:
        raise ValueError("Geçersiz Anizm video kimliği")
    video_hash = match[1]
    action = PLAYER_ORIGIN + "/player/index.php?" + urlencode({"data": video_hash, "do": "getVideo"})
    payload = urlencode({"hash": video_hash, "r": BASE_URL + "/"}).encode("ascii")
    return action, payload


def _player_links(body, base):
    # Kaynak cevabında açıkça verilen player adresleri. Sabit video ID yok.
    urls = []
    def add(value):
        u = absolute(value, base)
        p = urlsplit(u)
        if (p.hostname == "anizm.net" and re.fullmatch(r"/player/\d+/?", p.path)) or (p.hostname == "anizmplayer.com" and re.fullmatch(r"/video/[a-zA-Z0-9]+/?", p.path)):
            if u not in urls:
                urls.append(u)
    def walk(value):
        if isinstance(value, str):
            add(value)
            if "<" in value:
                for n in BeautifulSoup(value, "html.parser").select("a[href], iframe[src]"):
                    add(n.get("href") or n.get("src"))
        elif isinstance(value, list):
            for v in value: walk(v)
        elif isinstance(value, dict):
            for v in value.values(): walk(v)
    try: walk(json.loads(body))
    except ValueError: walk(body)
    return urls


def resolve(ctx, path):
    if not EPISODE.search(urlsplit(path).path):
        raise ValueError("Oynatmak için anime bölümü seçilmeli")
    doc, base = document(ctx, path, "resolve")
    candidates = _player_links(str(doc), base)
    if not candidates:
        for node in doc.select("button[data-v3-translator][data-sources]")[:3]:
            source = path_of(node.get("data-sources"), base)
            if not source: continue
            r = ctx.get(site_url(source), referer=base, headers={**PAGE_HEADERS,"Accept":"application/json, text/html, */*"}, operation="extractor")
            candidates.extend(_player_links(r.body, r.url))
            if candidates: break
    if not candidates:
        raise ValueError("Anizm çevirmen kaynak cevabında player bağlantısı bulunamadı")
    player = candidates[0]
    if urlsplit(player).hostname == "anizm.net":
        r = ctx.get(player, referer=base, headers=PAGE_HEADERS, operation="extractor")
        if urlsplit(r.url).hostname == "anizmplayer.com":
            player = r.url
        else:
            soup = BeautifulSoup(r.body, "html.parser")
            refresh = soup.select_one('meta[http-equiv="refresh"]')
            match = re.search(r"url\s*=\s*(.+)$", refresh.get("content", ""), re.I) if refresh else None
            links = _player_links(r.body, r.url)
            player = absolute(match[1].strip(" '\""), r.url) if match else next((x for x in links if urlsplit(x).hostname == "anizmplayer.com"), "")
    if urlsplit(player).hostname != "anizmplayer.com" or not urlsplit(player).path.startswith("/video/"):
        raise ValueError("Anizm player yönlendirmesi bulunamadı")
    opener = build_opener(_NoRedirect(), HTTPCookieProcessor(CookieJar()))
    action, data = _player_form(player)
    _player_request(opener, player, referer=BASE_URL + "/")
    return _media_result(json.loads(_player_request(opener, action, data)))
