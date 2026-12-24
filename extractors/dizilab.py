import json
import re
from urllib.parse import urljoin, urlsplit

ID = "dizilab"
VERSION = 5
ENABLED = True
CHANNEL = "stable"

_NP_CONFIG_RE = re.compile(r"window\s*\.\s*NP_CONFIG\s*=\s*")
_ATTR_RE = re.compile(r'([A-Z0-9-]+)\s*=\s*("[^"]*"|[^,]*)', re.I)
_TURKISH_LABEL_RE = re.compile(r"(?<!\w)(?:türkçe|turkce|turkish)(?!\w)", re.I)
_SUBTITLE_LIMIT = 50
_TURKISH_LANG_CODES = {"tr", "tur", "tr-tr"}

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/156.0.0.0 Safari/537.36"
)
_COMMON_HEADERS = {
    "Accept-Language": "tr-TR,tr;q=0.9,en-GB;q=0.8,en;q=0.7,en-US;q=0.6",
    "User-Agent": _USER_AGENT,
    "Sec-CH-UA": '"Not:A-Brand";v="8", "Chromium";v="156", "Google Chrome";v="156"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
}
_EMBED_HEADERS = {
    **_COMMON_HEADERS,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "Sec-Fetch-Dest": "iframe",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "cross-site",
    "Upgrade-Insecure-Requests": "1",
}
_MEDIA_HEADERS = {
    **_COMMON_HEADERS,
    "Accept": "*/*",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
}


def _validate_https_url(url: str) -> str:
    value = (url or "").strip()
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Geçersiz HTTPS URL")
    if parts.username or parts.password or "\\" in value:
        raise ValueError("Güvensiz URL")
    return parts.geturl()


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


def _extract_np_config(html: str) -> dict:
    match = _NP_CONFIG_RE.search(html)
    if not match:
        raise ValueError("NP_CONFIG bulunamadı")
    decoder = json.JSONDecoder()
    config, _ = decoder.raw_decode(html[match.end():].lstrip())
    if not isinstance(config, dict):
        raise ValueError("Geçersiz NP_CONFIG")
    return config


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


def _detect_languages(master_text: str, subtitles: list[dict]) -> list[str]:
    langs = set()

    if any(_is_turkish_entry(sub.get("language", ""), sub.get("label", "")) for sub in subtitles):
        langs.add("tr-sub")

    for line in master_text.splitlines():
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
    embed_url = _validate_https_url(source.get("url", ""))
    if not urlsplit(embed_url).path.endswith("/dzembed.php"):
        raise ValueError("Geçersiz embed URL")

    embed_headers = dict(_EMBED_HEADERS)
    if source.get("referer"):
        embed_headers["Referer"] = _validate_https_url(source["referer"])
    else:
        embed_headers["Referer"] = _origin_of(embed_url) + "/"

    html_resp = ctx.get(embed_url, headers=embed_headers, operation="embed")
    effective_embed_url = _validate_https_url(html_resp.url or embed_url)
    html = (
        html_resp.body
        if isinstance(html_resp.body, str)
        else html_resp.body.decode("utf-8", errors="replace")
    )
    config = _extract_np_config(html)

    sources = config.get("sources") or []
    chosen = next((s for s in sources if isinstance(s, dict) and s.get("master")), None)
    if not chosen:
        raise ValueError("Master M3U8 bulunamadı")

    master_url = _validate_https_url(urljoin(effective_embed_url, str(chosen["master"]).strip()))
    manifest_headers = _build_media_headers(master_url, effective_embed_url)

    master_resp = ctx.get(master_url, headers=manifest_headers, operation="extractor")
    master_text = (
        master_resp.body
        if isinstance(master_resp.body, str)
        else master_resp.body.decode("utf-8-sig", errors="replace")
    )
    if not master_text.lstrip("\ufeff \r\n\t").startswith("#EXTM3U"):
        raise ValueError("Geçersiz HLS manifest")

    final_master_url = _validate_https_url(master_resp.url or master_url)
    playback_headers = _build_media_headers(final_master_url, effective_embed_url)
    subtitles = _normalize_subtitles(config.get("subtitles"), final_master_url)
    languages = _detect_languages(master_text, subtitles)

    return {
        "url": final_master_url,
        "mimeType": "application/x-mpegURL",
        "headers": playback_headers,
        "manifestHeaders": manifest_headers,
        "subtitles": subtitles,
        "languages": languages,
    }
