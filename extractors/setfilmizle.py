"""Fastplay / Setfilmizle: direct HLS resolver for ZeroIPTV SDK runtime."""
import html
import random
import re
import time
from urllib.parse import urljoin, urlsplit

ID = "setfilmizle"
VERSION = 2
ENABLED = True
CHANNEL = "stable"

_HEADER = {
    "Accept": "*/*",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
    "Sec-CH-UA": '"Chromium";v="154", "Google Chrome";v="154", "Not A(Brand";v="99"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
}


def _url(value, base=None):
    if not isinstance(value, str):
        raise ValueError("Invalid HTTPS URL")
    value = html.unescape(value.strip().replace("\\/", "/").replace("\\u0026", "&").replace("\\x26", "&"))
    value = urljoin(base, value) if base else value
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.port not in (None, 443)
            or len(value) > 8192 or any(ord(c) < 32 for c in value)):
        raise ValueError("Invalid HTTPS URL")
    return value


def _origin(url):
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


def _token(seed, timestamp):
    n = max(timestamp, int(time.time()))
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    value = random.randrange(36 ** 6)
    nonce = ""
    while value:
        value, digit = divmod(value, 36)
        nonce = chars[digit] + nonce
    nonce = nonce or "0"
    # JavaScript charCodeAt uses UTF-16 code units, not Unicode code points.
    raw = f"{seed}|{n}|{nonce}".encode("utf-16-le", "surrogatepass")
    h = 2166136261
    for i in range(0, len(raw), 2):
        h = ((h ^ (raw[i] | raw[i+1] << 8)) * 16777619) & 0xffffffff
    return f"{n}.{nonce}.{h:x}"


def _get(ctx, url, headers, referer=None):
    response = ctx.get(url, referer=referer, headers=headers,
                       operation="extractor", raise_for_status=False)
    if response.status_code != 200:
        raise ValueError(f"Setfilmizle HTTP {response.status_code}")
    return response


def _config(body, page):
    spg = re.search(r'(?:window\s*\.\s*)?SPG_A\s*=\s*\{([^{}]{1,12000})\}', body, re.S)
    if not spg:
        raise ValueError("SPG_A bulunamadi")
    seed = re.search(r'''["']?sp["']?\s*:\s*["']([^"']+)["']''', spg.group(1))
    stamp = re.search(r'''["']?spT["']?\s*:\s*["']?(\d+)''', spg.group(1))
    if not seed or not stamp:
        raise ValueError("SPG_A fields missing")
    seed, stamp = seed.group(1), int(stamp.group(1))
    if not 1 <= len(seed) <= 512 or not 0 < stamp <= 9999999999:
        raise ValueError("Invalid SPG_A data")
    stream = re.search(r'''(?:window\s*\.\s*)?FSP\s*=\s*\{.*?["']?stream["']?\s*:\s*["']([^"']+)["']''', body, re.S)
    if not stream:
        raise ValueError("FSP.stream bulunamadi")
    return seed, stamp, _url(stream.group(1), page)


def _attrs(text):
    return {m.group(1): (m.group(2) if m.group(2) is not None else m.group(3))
            for m in re.finditer(r'([A-Z0-9-]+)=(?:"([^"]*)"|([^,]*))', text)}


def _int(v):
    try:
        return max(0, int(v))
    except (ValueError, TypeError):
        return 0


def _lang(code, label=""):
    code = (code or "").strip().lower().replace("_", "-")
    aliases = {"tur":"tr", "eng":"en", "deu":"de", "ger":"de", "fra":"fr", "fre":"fr",
               "spa":"es", "rus":"ru", "ara":"ar", "ita":"it", "jpn":"ja", "kor":"ko"}
    if code:
        return aliases.get(code, code)
    label = label.lower()
    if "türk" in label or "turkish" in label:
        return "tr"
    if "ingiliz" in label or "english" in label or "i̇ngiliz" in label:
        return "en"
    return "und"


def _subtitle(url, label, language, forced=False, **extra):
    return dict(url=url, label=label or language, language=language,
                forced=forced, mimeType="application/x-subrip" if urlsplit(url).path.lower().endswith(".srt") else "text/vtt", **extra)


def _page_tracks(body, page):
    tracks = []
    block = re.search(r'''["']?tracks["']?\s*:\s*\[(.*?)\]''', body, re.S)
    if not block:
        return tracks
    for obj in re.findall(r'\{([^{}]*)\}', block.group(1), re.S)[:50]:
        def field(name):
            m = re.search(r'''["']?''' + name + r'''["']?\s*:\s*["']([^"']*)["']''', obj)
            return m.group(1) if m else ""
        kind = field("kind").lower()
        file = field("file")
        if not file or kind not in ("", "captions", "subtitles"):
            continue
        try:
            url = _url(file, page)
        except ValueError:
            continue
        label = field("label")
        track = _subtitle(url, label, _lang(field("lang"), label),
            bool(re.search(r'''["']?forced["']?\s*:\s*true''', obj, re.I)))
        if urlsplit(url).path.lower().endswith(".m3u8"):
            track["mimeType"] = "application/x-mpegURL"
        tracks.append(track)
    return tracks


def _parse_master(text, base):
    text = text.lstrip("\ufeff \r\n\t")
    if not text.startswith("#EXTM3U"):
        raise ValueError("Fastplay master M3U8 bulunamadi")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sources, audio, subtitles = [], [], []
    pending = None
    for line in lines:
        if line.startswith("#EXT-X-MEDIA:"):
            a = _attrs(line.split(":", 1)[1])
            kind = a.get("TYPE")
            if kind not in ("AUDIO", "SUBTITLES"):
                continue
            uri = a.get("URI")
            if kind == "SUBTITLES" and not uri:
                continue
            label = a.get("NAME") or kind.title()
            row = {"language": _lang(a.get("LANGUAGE"), label), "label": label,
                   "group_id": a.get("GROUP-ID"), "default": a.get("DEFAULT") == "YES",
                   "autoselect": a.get("AUTOSELECT") == "YES"}
            if uri:
                row["url"] = _url(uri, base)
            if kind == "AUDIO":
                row.update(embedded=not bool(uri), channels=a.get("CHANNELS"))
                audio.append(row)
            else:
                row.update(forced=a.get("FORCED") == "YES", mimeType="application/x-mpegURL")
                subtitles.append(row)
        elif line.startswith("#EXT-X-STREAM-INF:"):
            pending = _attrs(line.split(":", 1)[1])
        elif not line.startswith("#") and pending is not None:
            a, pending = pending, None
            variant = {"url": _url(line, base), "bandwidth": _int(a.get("BANDWIDTH"))}
            if a.get("AVERAGE-BANDWIDTH"):
                variant["average_bandwidth"] = _int(a["AVERAGE-BANDWIDTH"])
            size = re.fullmatch(r"(\d+)x(\d+)", a.get("RESOLUTION", ""))
            if size:
                variant.update(width=int(size.group(1)), height=int(size.group(2)), quality=size.group(2) + "p")
            for field, key in (("CODECS", "codecs"), ("FRAME-RATE", "frame_rate"), ("AUDIO", "audio_group"), ("SUBTITLES", "subtitle_group")):
                if a.get(field):
                    variant[key] = a[field]
            # Same URI may appear with distinct audio groups; preserve that distinction.
            sources.append(variant)
    # A real media playlist can also be played directly.
    if not sources and not any(line.startswith(("#EXTINF:", "#EXT-X-PART:")) for line in lines):
        raise ValueError("Video stream bulunamadi")
    sources.sort(key=lambda x: (x.get("height", 0), x.get("bandwidth", 0)), reverse=True)
    return sources[:50], audio[:50], subtitles[:50]


def resolve(ctx, source):
    embed = _url(source.get("url"))
    page = _get(ctx, embed, {**_HEADER, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
    page_url = _url(page.url or embed)
    seed, stamp, master = _config(page.text, page_url)
    headers = {**_HEADER, "Referer": page_url, "Origin": _origin(page_url),
               "Sec-Fetch-Site": "same-origin" if _origin(master) == _origin(page_url) else "cross-site"}
    response = _get(ctx, master, {**headers, "X-Sp": _token(seed, stamp)}, page_url)
    master_url = _url(response.url or master)
    sources, audio, subtitles = _parse_master(response.text, master_url)
    seen = {s["url"] for s in subtitles}
    for s in _page_tracks(page.text, page_url):
        if s["url"] not in seen:
            seen.add(s["url"])
            subtitles.append(s)
    languages = []
    if any(a["language"].split("-")[0] == "tr" for a in audio):
        languages.append("tr-dub")
    if any(s["language"].split("-")[0] == "tr" for s in subtitles):
        languages.append("tr-sub")
    if any(s["language"].split("-")[0] == "en" for s in subtitles):
        languages.append("en-sub")
    # The Android transport renews X-Sp per request; do not cache a signed value.
    return {"url": master_url, "mimeType": "application/x-mpegURL",
            "manifestHeaders": dict(headers), "headers": dict(headers),
            "sources": sources, "audio": audio, "subtitles": subtitles[:50],
            "languages": languages,
            "fastplayRequest": {"seed": seed, "timestamp": stamp}}
