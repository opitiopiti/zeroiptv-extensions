CHANNEL = "stable"

import hashlib
import json
import re
import struct
from urllib.parse import urljoin, urlparse

ID = "pichive"
VERSION = 10
ENABLED = True

HOST = "four.pichive.online"
DEFAULT_REFERER = "https://dizilla.now/"
BASE36_CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"


def _build_page_headers(referer):
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/137.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": referer,
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "iframe",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "cross-site",
    }


def _build_manifest_headers(user_agent, accept_language, referer, origin):
    return {
        "User-Agent": user_agent,
        "Accept": "*/*",
        "Accept-Language": accept_language,
        "Origin": origin,
        "Referer": referer,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }


def _valid_host(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return (
            parsed.scheme == "https"
            and not parsed.username
            and not parsed.password
            and (host == HOST or host.endswith(".pichive.online"))
        )
    except Exception:
        return False


def _slice_balanced(text, open_idx, open_ch="{", close_ch="}"):
    if open_idx < 0 or open_idx >= len(text) or text[open_idx] != open_ch:
        return None

    depth = 0
    in_str = False
    escaped = False

    for i in range(open_idx, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return text[open_idx : i + 1]

    return None


def _extract_config(html, marker="window.NP_CONFIG"):
    at = html.find(marker)
    if at < 0:
        return None

    open_idx = html.find("{", at)
    if open_idx < 0:
        return None

    raw_obj = _slice_balanced(html, open_idx, "{", "}")
    if not raw_obj:
        return None

    try:
        config = json.loads(raw_obj)
        return config if isinstance(config, dict) else None
    except (ValueError, TypeError):
        return None


def _to_base36(num):
    if num == 0:
        return "0"

    out = []
    while num > 0:
        num, rem = divmod(num, 36)
        out.append(BASE36_CHARS[rem])
    return "".join(reversed(out))


def _sha256_words(msg):
    digest = hashlib.sha256(msg.encode("utf-8")).digest()
    return list(struct.unpack(">8I", digest))


def _extract_gate_prefix(html):
    match = re.search(
        r"window\.NP_GATE\s*=.*?String\.fromCharCode\s*\(\s*([0-9,\s]+)\s*\)",
        html,
        re.DOTALL,
    )
    if not match:
        return None

    try:
        codes = [
            int(part.strip())
            for part in match.group(1).split(",")
            if part.strip()
        ]
        return bytes(codes).decode("latin1") if codes else None
    except ValueError:
        return None


def _solve_gate(gate, prefix, max_iter=100_000_000):
    if not prefix or not isinstance(gate, dict):
        return ""

    node = gate.get("n")
    if not node:
        return ""

    bits = int(gate.get("b") or 12)
    mask = (1 << bits) - 1
    node_str = str(node)

    for counter in range(max_iter):
        token = _to_base36(counter)
        words = _sha256_words(f"{prefix}{node_str}.{token}")
        if (words[6] & mask) == 0:
            return token

    return ""


def _append_gate_param(url, token):
    if not token:
        return url
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}p={token}"


def _extract_origin(url, fallback):
    match = re.match(r"^(https?://[^/]+)", url or "")
    return match.group(1) if match else fallback


def resolve(ctx, source):
    url = source.get("url")
    referer = source.get("referer") or DEFAULT_REFERER

    if not url:
        raise ValueError("Pichive: URL missing")

    if not _valid_host(url):
        raise ValueError("Pichive: unsupported host")

    page_headers = _build_page_headers(referer)

    response = ctx.get(
        url,
        headers=page_headers,
        referer=referer,
        operation="extractor",
        raise_for_status=False,
    )

    status = response.status_code
    print(f"[PICHIVE] iframe status={status} url={getattr(response, 'url', None) or url}")
    if status in (401, 403):
        detail = "Cloudflare access blocked" if "Sorry, you have been blocked" in response.text else "authorized access required"
        raise RuntimeError(f"Pichive: iframe HTTP {status}; {detail}")
    if status == 429:
        raise RuntimeError("Pichive: HTTP 429; rate limit exceeded")
    if not 200 <= status < 300:
        raise RuntimeError(f"Pichive: iframe HTTP {status}")

    html = response.text
    config = _extract_config(html)

    if not config:
        raise ValueError("Pichive: NP_CONFIG not found")

    gate_prefix = _extract_gate_prefix(html)
    gate_token = _solve_gate(config.get("gate"), prefix=gate_prefix)

    sources = config.get("sources") or []
    subtitles_data = config.get("subtitles") or []

    if not sources:
        raise ValueError("Pichive: no sources found")

    effective_url = getattr(response, "url", None) or url
    selected_url = None

    for item in sources:
        if not isinstance(item, dict):
            continue

        master = item.get("master")
        if not isinstance(master, str) or not master.strip():
            continue

        resolved_master = urljoin(effective_url, master.strip())
        if resolved_master.startswith("https://"):
            selected_url = resolved_master
            break

    if not selected_url:
        raise ValueError("Pichive: no usable master playlist")

    media_url = _append_gate_param(selected_url, gate_token)

    media_headers = _build_manifest_headers(
        user_agent=page_headers["User-Agent"],
        accept_language=page_headers["Accept-Language"],
        referer=effective_url,
        origin=_extract_origin(effective_url, url),
    )

    subtitles = []
    seen_subtitles = set()

    for item in subtitles_data:
        if not isinstance(item, dict):
            continue

        subtitle_url = item.get("url")
        if not isinstance(subtitle_url, str) or not subtitle_url.strip():
            continue

        resolved_sub = urljoin(effective_url, subtitle_url.strip())
        if not resolved_sub.startswith("https://"):
            continue

        signed_sub_url = _append_gate_param(resolved_sub, gate_token)
        if signed_sub_url in seen_subtitles:
            continue
        seen_subtitles.add(signed_sub_url)

        subtitles.append({
            "url": signed_sub_url,
            "language": item.get("language") or item.get("lang") or "unknown",
            "mimeType": (
                "application/x-subrip"
                if urlparse(signed_sub_url).path.lower().endswith(".srt")
                else "text/vtt"
            ),
            "label": item.get("label") or "Subtitle",
        })

    print(f"[PICHIVE] resolved media; subtitles={len(subtitles)}; mimeType=application/x-mpegURL")

    return {
        "url": media_url,
        "mimeType": "application/x-mpegURL",
        "headers": dict(media_headers),
        "manifestHeaders": dict(media_headers),
        "subtitles": subtitles,
    }
