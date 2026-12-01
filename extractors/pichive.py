CHANNEL = "stable"

import hashlib
import json
import re
import struct
from urllib.parse import urlparse

ID = "pichive"
VERSION = 6
ENABLED = True

HOST = "four.pichive.online"
BASE36_CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": (
        "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"
    ),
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


def _extract_config(html):
    match = re.search(
        r"window\.NP_CONFIG\s*=\s*",
        html,
    )

    if not match:
        return None

    try:
        config, _ = json.JSONDecoder().raw_decode(html[match.end():].lstrip())
        return config if isinstance(config, dict) else None
    except (ValueError, TypeError):
        return None


def _to_base36(num):
    if num == 0:
        return "0"

    chars = []
    while num > 0:
        num, rem = divmod(num, 36)
        chars.append(BASE36_CHARS[rem])
    return "".join(reversed(chars))


def _sha256_words(text):
    digest = hashlib.sha256(text.encode("utf-8")).digest()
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


def resolve(ctx, source):
    url = source.get("url")
    referer = source.get("referer")

    if not url:
        raise ValueError("Pichive: URL missing")

    if not _valid_host(url):
        raise ValueError("Pichive: unsupported host")

    response = ctx.get(
        url,
        headers=HEADERS,
        referer=referer,
        operation="extractor",
        raise_for_status=False,
    )

    status = response.status_code
    if status in (401, 403):
        raise RuntimeError(f"Pichive: iframe HTTP {status}; authorized access required")
    if status == 429:
        raise RuntimeError("Pichive: HTTP 429; rate limit exceeded")
    if not 200 <= status < 300:
        raise RuntimeError(f"Pichive: iframe HTTP {status}")

    html = response.text
    config = _extract_config(html)

    if not config:
        raise ValueError("Pichive: NP_CONFIG not found")

    gate_prefix = _extract_gate_prefix(html)
    gate_token = _solve_gate(config.get("gate"), gate_prefix)

    sources = config.get("sources") or []
    subtitles_data = config.get("subtitles") or []

    if not sources:
        raise ValueError("Pichive: no sources found")

    selected = None

    for item in sources:
        if not isinstance(item, dict):
            continue

        master = item.get("master")

        if isinstance(master, str) and master.startswith("https://"):
            selected = item
            break

    if not selected:
        raise ValueError("Pichive: no usable master playlist")

    media_url = _append_gate_param(selected["master"], gate_token)

    media_headers = {
        "User-Agent": HEADERS["User-Agent"],
        "Referer": response.url,
        "Accept": "*/*",
        "Accept-Language": HEADERS["Accept-Language"],
    }

    subtitles = []

    for item in subtitles_data:
        if not isinstance(item, dict):
            continue

        subtitle_url = item.get("url")

        if not isinstance(subtitle_url, str):
            continue

        if not subtitle_url.startswith("https://"):
            continue

        subtitles.append({
            "url": _append_gate_param(subtitle_url, gate_token),
            "lang": item.get("lang") or "unknown",
            "label": item.get("label") or "Subtitle",
        })

    return {
        "url": media_url,
        "mimeType": "application/vnd.apple.mpegurl",
        "headers": media_headers,
        "manifestHeaders": media_headers,
        "subtitles": subtitles,
    }
