import json
import re
from urllib.parse import urljoin, urlsplit, urlunsplit

try:
    import jsbeautifier  # type: ignore
except ImportError:
    jsbeautifier = None

ID = "dizipod"
VERSION = 2
ENABLED = True
CHANNEL = "stable"

_IFRAME_PATTERNS = (
    re.compile(r'<iframe[^>]+src=["\']([^"\']+)["\']', re.I | re.S),
    re.compile(r'src=["\']([^"\']+)["\'][^>]*iframe', re.I | re.S),
)
_SCRIPT_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.I | re.S)
_EVAL_PACKED_RE = re.compile(
    r"eval\s*\(\s*function\s*\(\s*p\s*,\s*a\s*,\s*c\s*,\s*k\s*,\s*e\s*,\s*d\s*\)\s*\{.*?\}\s*\(\s*"
    r"(['\"])(.*?)\1\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(['\"])(.*?)\5\.split\s*\(\s*(['\"])(.*?)\7\s*\)",
    re.S,
)
_POST_ID_RE = re.compile(r'data-post-id=["\'](\d+)["\']', re.I)
_TURKISH_LABEL_RE = re.compile(r"(?<!\w)(?:türkçe|turkce|turkish)(?!\w)", re.I)
_TURKISH_LANG_CODES = {"tr", "tur", "tr-tr"}
_SUBTITLE_LIMIT = 50
_BASE36_CHARS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"

_M3U8_PATTERNS = tuple(
    re.compile(pattern, re.I | re.S)
    for pattern in (
        r'"file"\s*:\s*"([^"]+?\.m3u8(?:\?[^"]*)?)"',
        r"'file'\s*:\s*'([^']+?\.m3u8(?:\?[^']*)?)'",
        r'\bfile\s*:\s*"([^"]+?\.m3u8(?:\?[^"]*)?)"',
        r"\bfile\s*:\s*'([^']+?\.m3u8(?:\?[^']*)?)'",
        r'https?:\\?/\\?/[^"\'\s]+?\.m3u8(?:\?[^"\'\s]*)?',
        r'https?://[^"\'\s]+?\.m3u8(?:\?[^"\'\s]*)?',
    )
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/156.0.0.0 Safari/537.36"
)
_PAGE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "User-Agent": _USER_AGENT,
}
_EMBED_HEADERS = {
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Sec-CH-UA": '"Not:A-Brand";v="8", "Chromium";v="156", "Google Chrome";v="156"',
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
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Sec-CH-UA": '"Not:A-Brand";v="8", "Chromium";v="156", "Google Chrome";v="156"',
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


def _extract_iframe_src(html: str) -> str | None:
    for pattern in _IFRAME_PATTERNS:
        match = pattern.search(html)
        if match:
            return match.group(1).strip()
    return None


def _extract_direct_m3u8(text: str) -> str | None:
    if ".m3u8" not in text.lower():
        return None
    for pattern in _M3U8_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        raw = match.group(1) if match.lastindex else match.group(0)
        cleaned = (
            raw.replace(r"\/", "/")
            .replace(r"\u002F", "/")
            .replace(r"\u002f", "/")
            .replace("&amp;", "&")
            .strip("\"' ")
        )
        if cleaned.startswith("https://"):
            return _validate_https_url(cleaned)
    return None


def _int_to_base(num: int, base: int) -> str:
    if num == 0:
        return "0"
    digits = []
    while num > 0:
        digits.append(_BASE36_CHARS[num % base])
        num //= base
    return "".join(reversed(digits))


def _unpack_js_eval(script: str) -> str:
    match = _EVAL_PACKED_RE.search(script)
    if not match:
        return script
    payload = match.group(2).encode("utf-8").decode("unicode_escape", errors="ignore")
    radix = int(match.group(3))
    count = int(match.group(4))
    keywords = match.group(6).split(match.group(8))
    if radix <= 1 or radix > len(_BASE36_CHARS):
        return script

    table = {}
    for i in range(count):
        key = _int_to_base(i, radix)
        table[key] = keywords[i] if i < len(keywords) and keywords[i] else key

    return re.sub(r"\b[0-9A-Za-z]+\b", lambda m: table.get(m.group(0), m.group(0)), payload)


def _beautify_js(script: str) -> str:
    if jsbeautifier is None:
        return script
    try:
        opts = jsbeautifier.default_options()
        if hasattr(opts, "unescape_strings"):
            opts.unescape_strings = True
        return jsbeautifier.beautify(script, opts)
    except Exception:
        return script


def _extract_m3u8_from_html(html: str) -> str | None:
    direct = _extract_direct_m3u8(html)
    if direct:
        return direct

    scripts = [m.group(1) for m in _SCRIPT_RE.finditer(html) if m.group(1).strip()]
    if not scripts and html.strip():
        scripts = [html]

    for script in scripts:
        direct = _extract_direct_m3u8(script)
        if direct:
            return direct
        unpacked = _unpack_js_eval(script)
        direct = _extract_direct_m3u8(unpacked)
        if direct:
            return direct
        beautified = _beautify_js(unpacked)
        direct = _extract_direct_m3u8(beautified)
        if direct:
            return direct
    return None


def _is_direct_embed_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.path.lower().startswith("/embed/")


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


def _body_text(resp) -> str:
    body = resp.body
    return body if isinstance(body, str) else body.decode("utf-8-sig", errors="replace")


def _resolve_iframe_url(ctx, input_url: str, source_referer: str | None) -> tuple[str, str]:
    if _is_direct_embed_url(input_url):
        referer = _validate_https_url(source_referer) if source_referer else (_origin_of(input_url) + "/")
        return input_url, referer

    page_headers = dict(_PAGE_HEADERS)
    page_headers["Referer"] = _validate_https_url(source_referer) if source_referer else (_origin_of(input_url) + "/")

    page_resp = ctx.get(input_url, headers=page_headers, operation="page")
    effective_page_url = _validate_https_url(page_resp.url or input_url)
    page_html = _body_text(page_resp)

    post_match = _POST_ID_RE.search(page_html)
    if post_match:
        post_id = post_match.group(1)
        ajax_url = urlunsplit((
            urlsplit(effective_page_url).scheme,
            urlsplit(effective_page_url).netloc,
            "/wp/wp-admin/admin-ajax.php",
            f"action=get_episode_player&post_id={post_id}",
            "",
        ))
        ajax_headers = {**page_headers, "Referer": effective_page_url}
        ajax_resp = ctx.get(ajax_url, headers=ajax_headers, operation="ajax")
        ajax_data = json.loads(_body_text(ajax_resp))
        iframe_html = ajax_data.get("data", "") if isinstance(ajax_data, dict) else ""
        iframe_src = _extract_iframe_src(str(iframe_html))
        if not iframe_src:
            raise ValueError("AJAX iframe bulunamadı")
        iframe_url = _validate_https_url(urljoin(effective_page_url, iframe_src))
        return iframe_url, effective_page_url

    iframe_src = _extract_iframe_src(page_html)
    if not iframe_src:
        raise ValueError("iframe bulunamadı")
    iframe_url = _validate_https_url(urljoin(effective_page_url, iframe_src))
    return iframe_url, effective_page_url


def resolve(ctx, source: dict) -> dict:
    input_url = _validate_https_url(source.get("url", ""))
    iframe_url, referer_url = _resolve_iframe_url(ctx, input_url, source.get("referer"))

    embed_headers = dict(_EMBED_HEADERS)
    embed_headers["Referer"] = referer_url

    iframe_resp = ctx.get(iframe_url, headers=embed_headers, operation="embed")
    effective_embed_url = _validate_https_url(iframe_resp.url or iframe_url)
    iframe_html = _body_text(iframe_resp)

    extracted_m3u8 = _extract_m3u8_from_html(iframe_html)
    if not extracted_m3u8:
        raise ValueError("M3U8 bulunamadı")

    master_url = _validate_https_url(urljoin(effective_embed_url, extracted_m3u8))
    manifest_headers = _build_media_headers(master_url, effective_embed_url)

    master_resp = ctx.get(master_url, headers=manifest_headers, operation="extractor")
    master_text = _body_text(master_resp)
    if not master_text.lstrip("\ufeff \r\n\t").startswith("#EXTM3U"):
        raise ValueError("Geçersiz HLS manifest")

    final_master_url = _validate_https_url(master_resp.url or master_url)
    playback_headers = _build_media_headers(final_master_url, effective_embed_url)
    subtitles = _normalize_subtitles([], final_master_url)

    return {
        "url": final_master_url,
        "mimeType": "application/x-mpegURL",
        "headers": playback_headers,
        "manifestHeaders": manifest_headers,
        "subtitles": subtitles,
        "languages": ["tr-sub"],
    }
