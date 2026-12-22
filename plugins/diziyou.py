"""ZeroIPTV SDK 4 — DiziYou.

TMDB katalog verisi Android'den gelir. Yalnız istenen bölüm ve yayın dili
aranır. Oynatıcı HTML'sinden HLS ve harici VTT/SRT bilgileri alınır.
"""
import json
import re
import unicodedata
from html import unescape
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

ID = "diziyou"
NAME = "DiziYou"
VERSION = 2
TYPE = "series"
BASE_URL = "https://www.diziyou.love"
PREVIOUS_HOSTS = ("diziyou.love",)
ENABLED = True
CHANNEL = "stable"

EPISODE_PATTERNS = (
    "/{slug}-{season}-sezon-{episode}-bolum/",
)

STORAGE = "https://storage.diziyou.love"
SITE_HOSTS = {"www.diziyou.love", "diziyou.love"}
STORAGE_HOSTS = {"storage.diziyou.love"}
HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
}
LANGUAGES = {
    "tr-sub": ("turkceAltyazili", "", "Türkçe Altyazı"),
    "tr-dub": ("turkceDublaj", "_tr", "Türkçe Dublaj"),
}


def slug(value):
    """DiziYou'nun URL düzeni; başlığı tahmin ederek kısmi eşleştirme yapmaz."""
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.translate(str.maketrans({"ł": "l", "ø": "o", "æ": "ae", "œ": "oe", "đ": "d"}))
    if any(c.isalpha() and not c.isascii() for c in value):
        return ""
    value = value.replace("'", "").replace("’", "").replace("‘", "")
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:180].strip("-")


def checked_url(raw, base, hosts):
    if not isinstance(raw, str) or not raw.strip():
        return ""
    try:
        u = urlsplit(urljoin(base, unescape(raw.strip()).replace(r"\/", "/")))
        if (u.scheme != "https" or u.hostname not in hosts or u.username is not None
                or u.password is not None or u.port not in (None, 443)):
            return ""
        return urlunsplit((u.scheme, u.netloc, u.path, u.query, ""))
    except ValueError:
        return ""


def site_url(raw, base=BASE_URL + "/"):
    return checked_url(raw, base, SITE_HOSTS)


def storage_url(raw, base=STORAGE + "/"):
    return checked_url(raw, base, STORAGE_HOSTS)


def episode_path(url):
    u = site_url(url)
    if not u:
        return ""
    m = re.fullmatch(r"/[a-z0-9-]+-\d+-sezon-\d+-bolum/?", urlsplit(u).path)
    return m.group(0).rstrip("/") + "/" if m else ""


def number(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d+", value.strip()):
        return int(value)
    return None


def get(ctx, url, operation, referer=None):
    return ctx.get(url, referer=referer, headers=dict(HEADERS),
                   operation=operation, raise_for_status=False)


def json_objects(value):
    """JSON-LD tek nesne, liste veya @graph biçiminde olabilir."""
    if isinstance(value, list):
        for row in value:
            yield from json_objects(row)
    elif isinstance(value, dict):
        yield value
        if "@graph" in value:
            yield from json_objects(value["@graph"])


def episode_identity(doc, page_url, expected, titles, season, episode, year):
    """HTTP 200 tek başına eşleşme değildir. Gerçek TVEpisode kanıtı gerekir."""
    path = episode_path(page_url)
    if path not in expected:
        return False
    canonical = doc.select_one('link[rel="canonical"][href]')
    if canonical and episode_path(urljoin(page_url, canonical["href"])) != path:
        return False

    title_ok = lambda value: slug(value) in titles or bool(
        year and slug(value) in {f"{t}-{year}" for t in titles})
    # Kullanıcının verdiği bölüm HTML'sinde kesin TVEpisode, partOfSeries ve
    # partOfSeason bilgileri var. Bölümün datePublished yılı dizi yılı değildir.
    found = False
    for script in doc.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text() or script.string or "")
        except (TypeError, ValueError):
            continue
        for obj in json_objects(data):
            kind = obj.get("@type")
            if not (kind == "TVEpisode" or isinstance(kind, list) and "TVEpisode" in kind):
                continue
            series = obj.get("partOfSeries") or {}
            part = obj.get("partOfSeason") or {}
            if not isinstance(series, dict) or not isinstance(part, dict):
                return False
            if (not title_ok(series.get("name"))
                    or number(part.get("seasonNumber")) != season
                    or number(obj.get("episodeNumber")) != episode):
                return False
            if obj.get("url") and episode_path(urljoin(page_url, obj["url"])) != path:
                return False
            if year:
                for field in ("datePublished", "startDate"):
                    m = re.match(r"(\d{4})(?:-|$)", str(series.get(field) or ""))
                    if m and int(m.group(1)) != year:
                        return False
            found = True
    if found:
        return True
    # Aynı sitedeki eski sayfalarda JSON-LD olmayabilir. Yalnız tam bölüm
    # başlığını kabul et; benzer isim veya salt URL ile eşleşme yapma.
    if canonical is None:
        return False
    for node in doc.select("h1, title"):
        m = re.search(r"^\s*(.+?)\s+(\d+)\s*\.?\s*sezon\s+(\d+)\s*\.?\s*b[öo]l[üu]m\b",
                      node.get_text(" ", strip=True), re.I)
        if m and title_ok(m.group(1)) and number(m.group(2)) == season and number(m.group(3)) == episode:
            return True
    return False


def find_sources(ctx, item):
    """SDK4 — tek bölüm sayfası; henüz player/manifest istekleri yapılmaz."""
    if not isinstance(item, dict) or item.get("media_type") != "tv":
        return []
    season, episode = item.get("season"), item.get("episode")
    if type(season) is not int or type(episode) is not int or season < 0 or episode < 1:
        return []
    preferred = item.get("preferred_language")
    if preferred is not None and preferred not in LANGUAGES:
        raise ValueError("DiziYou: geçersiz SDK4 yayın dili")
    year = item.get("year")
    year = year if type(year) is int and 1000 <= year <= 9999 else None
    raw_titles = [item.get("original_title"), item.get("title")]
    extra_titles = item.get("title_candidates")
    if isinstance(extra_titles, (list, tuple)):
        raw_titles.extend(extra_titles[:32])
    titles = list(dict.fromkeys(t for value in raw_titles if (t := slug(value))))
    if not titles:
        return []
    slugs = list(titles)
    extra_slugs = item.get("slug_candidates")
    if isinstance(extra_slugs, (list, tuple)):
        slugs.extend(t for value in extra_slugs[:32] if (t := slug(value)))
    if year:
        slugs.extend(f"{t}-{year}" for t in titles if not t.endswith(f"-{year}"))
    local_paths = [pattern.format(slug=t, season=season, episode=episode)
                   for t in dict.fromkeys(slugs) for pattern in EPISODE_PATTERNS]
    allowed_paths = set(local_paths)
    supplied = item.get("candidate_paths")
    paths = []
    if isinstance(supplied, (list, tuple)):
        paths = [path for path in supplied[:192]
                 if isinstance(path, str) and path in allowed_paths]
    paths = list(dict.fromkeys(paths + local_paths))[:192]
    expected_paths = set(paths)
    errors = []
    for path in paths:
        try:
            r = get(ctx, BASE_URL + path, "sources", BASE_URL + "/")
            if r.status_code in (404, 410):
                continue
            if r.status_code != 200:
                raise ValueError(f"DiziYou bölüm HTTP {r.status_code}")
        except Exception as exc:
            errors.append(exc)
            continue
        page = site_url(r.url)
        if not page:
            continue
        doc = BeautifulSoup(r.body, "html.parser")
        if not episode_identity(doc, page, expected_paths, titles, season, episode, year):
            continue
        frame = doc.select_one("#diziyouPlayer[src]")
        frame_url = site_url(frame["src"], page) if frame else ""
        pid = re.fullmatch(r"/player/(\d+)\.html", urlsplit(frame_url).path)
        if not pid:
            return []
        pid = pid.group(1)
        result = []
        for language, (button, suffix, label) in LANGUAGES.items():
            if preferred is not None and language != preferred:
                continue
            # Yalnız sayfanın açıkça sunduğu Türkçe dil seçeneğini bildir.
            if not doc.select_one(f"#diziyouSelect #{button}"):
                continue
            player_url = site_url(f"/player/{pid}{suffix}.html", frame_url)
            result.append({
                "name": "HLS",
                "extractor": "direct",
                "language": language,
                "key": f"direct:{language}",
                "url": player_url,
                "referer": page,
                "player_id": pid,
                "english_subtitle": bool(doc.select_one("#diziyouSelect #ingilizceAltyazili")),
            })
        # Kesin bölüm bulundu; yalnız tercih edilen dil yoksa diğer bölümleri tarama.
        return result
    if errors:
        raise ValueError("DiziYou bölüm araması tamamlanamadı") from errors[0]
    return []


def media_url(raw, base, pid, suffix):
    url = storage_url(raw, base)
    if not url:
        return ""
    path = urlsplit(url).path
    return url if re.fullmatch(
        rf"/episodes/{re.escape(pid + suffix)}/[a-zA-Z0-9_.-]+\.m3u8", path, re.I) else ""


def media_candidates(doc, body, base, pid, suffix):
    """Yalnız aynı player ID'sine ve doğru dil klasörüne ait HLS kabul edilir."""
    urls = [n.get("src") for n in doc.select("video[src], source[src]")]
    # Bazı player'lar kaynak adresini literal JS değeri olarak taşır.
    urls += re.findall(
        r"""['"]((?:https://storage\.diziyou\.love)?/episodes/[^'"\s]+\.m3u8(?:\?[^'"\s]*)?)['"]""",
        body.replace(r"\/", "/"), re.I)
    candidates = list(dict.fromkeys(u for raw in urls if (u := media_url(raw, base, pid, suffix))))
    def score(u):
        filename = urlsplit(u).path.rsplit("/", 1)[-1].lower()
        if filename in ("play.m3u8", "master.m3u8"):
            return 10000
        match = re.fullmatch(r"(\d+)p\.m3u8", filename)
        return int(match.group(1)) if match else 0
    return sorted(candidates, key=score, reverse=True)


def subtitle_record(raw, base, pid, language=None, label=None):
    url = storage_url(raw, base)
    if not url:
        return None
    m = re.fullmatch(
        rf"/subtitles/{re.escape(pid)}/([a-zA-Z0-9_.-]+)\.(vtt|srt)", urlsplit(url).path, re.I)
    if not m:
        return None
    code = str(language or "").strip().casefold().replace("_", "-").split("-")[0]
    code = {"tur": "tr", "eng": "en", "turkish": "tr", "english": "en"}.get(code, code)
    name = m.group(1).casefold()
    filename_code = {"tr": "tr", "tur": "tr", "en": "en", "eng": "en"}.get(name)
    if code not in ("tr", "en"):
        if code and code not in ("und", "unknown"):
            return None
        code = filename_code or {"turkce": "tr", "turkish": "tr", "english": "en",
                               "ingilizce": "en"}.get(slug(label))
    if code not in ("tr", "en") or filename_code and code != filename_code:
        return None
    return {
        "url": url,
        "language": code,
        "label": "Türkçe" if code == "tr" else "English",
        "mimeType": "text/vtt" if m.group(2).lower() == "vtt" else "application/x-subrip",
    }


def subtitles_from_player(doc, body, base, pid):
    tracks = []
    for node in doc.select("track[src]"):
        if node.get("kind", "subtitles").lower() not in ("subtitles", "captions"):
            continue
        row = subtitle_record(node["src"], base, pid, node.get("srclang"), node.get("label"))
        if row:
            tracks.append(row)
    for code in ("tr", "en"):
        for m in re.finditer(rf"""\b{code}Url['"]?\s*:\s*['"]([^'"]+)['"]""", body, re.I):
            row = subtitle_record(m.group(1), base, pid, code)
            if row:
                tracks.append(row)
    return list({track["url"]: track for track in tracks}.values())


def checked_subtitle(ctx, row, referer, pid):
    """Tahmin edilen veya bozuk altyazıyı Android'e verme."""
    r = get(ctx, row["url"], "extractor", referer)
    if r.status_code != 200:
        return None
    final = subtitle_record(r.url, row["url"], pid, row["language"], row["label"])
    if final is None or final["mimeType"] != row["mimeType"]:
        return None
    body = r.body.lstrip("\ufeff \r\n\t")
    if row["mimeType"] == "text/vtt":
        if not re.match(r"WEBVTT(?:\s|$)", body):
            return None
    elif not re.search(r"\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}", body):
        return None
    return final


def resolve_source(ctx, source):
    """Yalnız seçilmiş dildeki player ve manifesti çöz; harici altyazıları ekle."""
    language = source.get("language")
    if language not in LANGUAGES or source.get("extractor") != "direct":
        raise ValueError("DiziYou: geçersiz yayın seçimi")
    _, suffix, _ = LANGUAGES[language]
    pid = str(source.get("player_id") or "")
    if not re.fullmatch(r"\d+", pid):
        raise ValueError("DiziYou: geçersiz player kimliği")
    episode = site_url(source.get("referer"))
    player = site_url(source.get("url"))
    expected_player = f"/player/{pid}{suffix}.html"
    if not episode_path(episode) or not player or urlsplit(player).path != expected_player:
        raise ValueError("DiziYou: bölüm/player kimliği uyuşmuyor")

    r = get(ctx, player, "extractor", episode)
    final_player = site_url(r.url)
    if r.status_code != 200 or not final_player or urlsplit(final_player).path != expected_player:
        raise ValueError(f"DiziYou: seçilen player açılamadı (HTTP {r.status_code})")
    doc = BeautifulSoup(r.body, "html.parser")
    candidates = media_candidates(doc, r.body, final_player, pid, suffix)
    # Kullanıcının sağladığı açık URL düzeni yalnız doğrulanmış player için
    # kullanılabilir. HTTP 200 + gerçek #EXTM3U doğrulanmadan sonuç döndürülmez.
    if not candidates:
        filename = "720p.m3u8" if suffix else "play.m3u8"
        candidates = [f"{STORAGE}/episodes/{pid}{suffix}/{filename}"]
    media = None
    for url in candidates[:3]:
        response = get(ctx, url, "extractor", final_player)
        if (response.status_code == 200
                and response.body.lstrip("\ufeff \r\n\t").startswith("#EXTM3U")
                and media_url(response.url, url, pid, suffix)):
            media = response.url
            break
        if response.status_code in (401, 403, 429):
            raise ValueError(f"DiziYou: medya erişimi başarısız (HTTP {response.status_code})")
    if media is None:
        raise ValueError("DiziYou: geçerli HLS manifesti bulunamadı")

    subtitles = []
    if language == "tr-sub":
        tracks = subtitles_from_player(doc, r.body, final_player, pid)
        # VTT URL düzeni kullanıcı tarafından sağlandı. Player açıkça bir
        # altyazı adresi vermiyorsa yalnız aynı bölümün bilinen URL'sini doğrula.
        for code in ("tr", "en"):
            known = [t for t in tracks if t["language"] == code]
            if not known and (code == "tr" or source.get("english_subtitle")):
                known = [subtitle_record(f"{STORAGE}/subtitles/{pid}/{code}.vtt",
                                          final_player, pid, code)]
            for track in known[:2]:
                if track is None:
                    continue
                try:
                    confirmed = checked_subtitle(ctx, track, final_player, pid)
                except Exception:
                    confirmed = None
                if confirmed:
                    subtitles.append(confirmed)
                    break
        if not any(t["language"] == "tr" for t in subtitles):
            raise ValueError("DiziYou: Türkçe altyazı doğrulanamadı")
    # direct extractor gerçek medya URL'sini alır. Altyazı sözleşmesi doğrudan
    # bu eklenti tarafından tamamlanır; yeni extractor dosyası gerekmiyor.
    result = ctx.extract("direct", {"url": media, "headers": dict(HEADERS), "referer": final_player})
    result["subtitles"] = subtitles
    return result
