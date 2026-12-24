import json
import re
from urllib.parse import urljoin, urlsplit, urlunsplit

ID = "dizilab2"
VERSION = 1
ENABLED = True
CHANNEL = "stable"

_PSOURCE_PATH_RE = re.compile(r"^/psource/[A-Za-z0-9_-]+/?$")
_PSOURCE_CONFIG_RE = re.compile(r"\bwindow\s*\.\s*PSOURCE_CONFIG\s*=\s*")
_ATTR_RE = re.compile(r'([A-Z0-9-]+)\s*=\s*("[^"]*"|[^,]*)', re.I)
_TURKISH_LABEL_RE = re.compile(r"(?<!\w)(?:türkçe|turkce|turkish)(?!\w)", re.I)
_TURKISH_LANG_CODES = {"tr", "tur", "tr-tr"}
_SUBTITLE_LIMIT = 50

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/157.0.0.0 Safari/537.36"
)
_EMBED_HEADERS = {
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-GB;q=0.8,en;q=0.7,en-US;q=0.6",
    "Sec-CH-UA": '"Not-A.Brand";v="99", "Google Chrome";v="157", "Chromium";v="157"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Dest": "iframe",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "cross-site",
    "Upgrade-Insecure-Requests": "1",
    "User-Agent": _USER_AGENT,
}
_MEDIA_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "tr-TR,tr;q=0.9,en-GB;q=0.8,en;q=0.7,en-US;q=0.6",
    "Sec-CH-UA": '"Not-A.Brand";v="99", "Google Chrome";v="157", "Chromium";v="157"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "User-Agent": _USER_AGENT,
}


def _validate_https_url(url: str) -> str:
    value = (url or "").strip()
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Geçersiz HTTPS URL")
    if parts.username or parts.password or "\\" in value or any(ord(ch) < 32 for ch in value):
        raise ValueError("Güvensiz URL")
    return parts.geturl()


def _normalize_psource_url(url: str, configured_host: str | None) -> str:
    target = urlsplit(_validate_https_url(url))
    if target.fragment or not _PSOURCE_PATH_RE.fullmatch(target.path):
        raise ValueError("Geçersiz psource URL")

    if configured_host:
        host_value = configured_host.strip()
        if "://" not in host_value:
            host_value = "https://" + host_value
        allowed = urlsplit(host_value)
        if (
            allowed.scheme != "https"
            or not allowed.hostname
            or allowed.username
            or allowed.password
            or allowed.path not in ("", "/")
            or allowed.query
            or allowed.fragment
        ):
            raise ValueError("Geçersiz dizilab2 host")
        return urlunsplit((allowed.scheme, allowed.netloc, target.path, target.query, ""))

    return urlunsplit((target.scheme, target.netloc, target.path, target.query, ""))


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _build_media_headers(target_url: str, referer_url: str) -> dict:
    target = urlsplit(target_url)
    ref = urlsplit(referer_url)
    same_origin = (target.scheme, target.netloc) == (ref.scheme, ref.netloc)
    return {
        **_MEDIA_HEADERS,
        "Origin": _origin_of(referer_url),
        "Referer": referer_url,
        "Sec-Fetch-Site": "same-origin" if same_origin else "cross-site",
    }


def _extract_psource_config(html: str) -> dict:
    match = _PSOURCE_CONFIG_RE.search(html)
    if not match:
        raise ValueError("PSOURCE_CONFIG bulunamadı")
    decoder = json.JSONDecoder()
    config, _ = decoder.raw_decode(html[match.end():].lstrip())
    if not isinstance(config, dict) or not isinstance(config.get("parts"), list):
        raise ValueError("Geçersiz PSOURCE_CONFIG")
    return config


def _detect_mime_type(url: str) -> str:
    path = urlsplit(url).path.lower()
    if path.endswith(".m3u8"):
        return "application/x-mpegURL"
    if path.endswith(".mpd"):
        return "application/dash+xml"
    return "video/mp4"


def _subtitle_mime(url: str) -> str | None:
    path = urlsplit(url).path.lower()
    if path.endswith(".vtt"):
        return "text/vtt"
    if path.endswith(".srt"):
        return "application/x-subrip"
    return None


def _normalize_lang_code(raw_lang: object) -> str:
    value = str(raw_lang or "").strip().lower().replace("_", "-")
    return value or "und"


def _has_turkish_label(label: object) -> bool:
    return bool(_TURKISH_LABEL_RE.search(str(label or "")))


def _is_turkish_entry(code: str, label: object = "") -> bool:
    normalized = _normalize_lang_code(code)
    if normalized in _TURKISH_LANG_CODES or normalized.startswith("tr-"):
        return True
    if normalized == "und":
        return _has_turkish_label(label)
    return False


def _normalize_subtitles(raw_subs: object, base_url: str) -> list[dict]:
    if not isinstance(raw_subs, list):
        return []
    result = []
    seen = set()
    for index, item in enumerate(raw_subs):
        if not isinstance(item, dict) or not item.get("url"):
            continue
        sub_url = _validate_https_url(urljoin(base_url, str(item["url"]).strip()))
        mime_type = _subtitle_mime(sub_url)
        if not mime_type or sub_url in seen:
            continue
        seen.add(sub_url)
        lang = _normalize_lang_code(item.get("lang"))
        raw_label = str(item.get("label") or "").strip()
        if lang == "und" and _has_turkish_label(raw_label):
            lang = "tr"
        default_label = "Türkçe" if _is_turkish_entry(lang, raw_label) else f"Altyazı {index + 1}"
        label = raw_label or default_label
        result.append({
            "url": sub_url,
            "language": lang,
            "label": label,
            "mimeType": mime_type,
        })
        if len(result) >= _SUBTITLE_LIMIT:
            break
    return result


def _parse_hls_attrs(line: str) -> dict[str, str]:
    return {
        name.upper(): value.strip().strip('"')
        for name, value in _ATTR_RE.findall(line)
    }


def _detect_languages(manifest_text: str, subtitles: list[dict]) -> list[str]:
    langs = set()
    if any(_is_turkish_entry(sub.get("language", ""), sub.get("label", "")) for sub in subtitles):
        langs.add("tr-sub")

    for line in manifest_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("#EXT-X-MEDIA:"):
            continue
        fields = _parse_hls_attrs(stripped)
        media_type = fields.get("TYPE", "").upper()
        lang_code = fields.get("LANGUAGE", "")
        name = fields.get("NAME", "")
        if media_type == "AUDIO" and _is_turkish_entry(lang_code, name):
            langs.add("tr-dub")
        elif media_type == "SUBTITLES" and _is_turkish_entry(lang_code, name):
            langs.add("tr-sub")

    return [code for code in ("tr-sub", "tr-dub") if code in langs]


def resolve(ctx, source: dict) -> dict:
    embed_url = _normalize_psource_url(source.get("url", ""), source.get("host"))

    embed_headers = dict(_EMBED_HEADERS)
    if source.get("referer"):
        embed_headers["Referer"] = _validate_https_url(source["referer"]).rstrip("/") + "/"
    else:
        embed_headers["Referer"] = _origin_of(embed_url) + "/"

    resp = ctx.get(embed_url, headers=embed_headers, operation="embed")
    effective_embed_url = _validate_https_url(resp.url or embed_url)
    html = resp.body if isinstance(resp.body, str) else resp.body.decode("utf-8", errors="replace")

    config = _extract_psource_config(html)
    media_url = None
    for part in config["parts"]:
        if isinstance(part, dict) and part.get("url"):
            candidate = _validate_https_url(urljoin(effective_embed_url, str(part["url"]).strip()))
            media_url = candidate
            break
    if not media_url:
        raise ValueError("Oynatılabilir kaynak bulunamadı")

    mime_type = _detect_mime_type(media_url)
    manifest_headers = _build_media_headers(media_url, effective_embed_url)
    subtitles = _normalize_subtitles(config.get("subtitles"), media_url)

    manifest_text = ""
    final_url = media_url
    playback_headers = manifest_headers

    if mime_type == "application/x-mpegURL":
        manifest_resp = ctx.get(media_url, headers=manifest_headers, operation="extractor")
        manifest_text = (
            manifest_resp.body
            if isinstance(manifest_resp.body, str)
            else manifest_resp.body.decode("utf-8-sig", errors="replace")
        )
        if not manifest_text.lstrip("\ufeff \r\n\t").startswith("#EXTM3U"):
            raise ValueError("Geçersiz HLS manifest")
        final_url = _validate_https_url(manifest_resp.url or media_url)
        playback_headers = _build_media_headers(final_url, effective_embed_url)
        subtitles = _normalize_subtitles(config.get("subtitles"), final_url)

    languages = _detect_languages(manifest_text, subtitles)
    return {
        "url": final_url,
        "mimeType": mime_type,
        "headers": playback_headers,
        "manifestHeaders": manifest_headers,
        "subtitles": subtitles,
        "languages": languages,
    }
