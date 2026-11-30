
import json
import re

ID = "pichive"
VERSION = 1
ENABLED = True


def resolve(ctx, source):
    """
    Pichive embed extractor.

    source:
        {
            "url": "https://four.pichive.online/iframe.php?v=...",
            "referer": "https://dizilla.la/"
        }
    """

    url = source.get("url")
    referer = source.get("referer")

    if not url:
        raise ValueError("Pichive: source URL is missing")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/156.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "*/*;q=0.8"
        ),
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
    }

    response = ctx.get(
        url,
        referer=referer,
        headers=headers,
        operation="extract",
    )

    html = response.text

    match = re.search(
        r"window\.NP_CONFIG\s*=\s*(\{.*?\});",
        html,
        re.S,
    )

    if not match:
        raise ValueError("Pichive: NP_CONFIG not found")

    try:
        config = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Pichive: invalid NP_CONFIG JSON"
        ) from exc

    # Protected gate: do not attempt to generate or bypass its token.
    if config.get("gate"):
        raise RuntimeError(
            "Pichive: this embed requires a protected gate "
            "that this extractor does not bypass"
        )

    sources = config.get("sources") or []

    if not sources:
        raise ValueError("Pichive: no media sources found")

    selected = sources[0]
    media_url = selected.get("master")

    if not media_url:
        raise ValueError("Pichive: master URL is missing")

    subtitles = []

    for item in config.get("subtitles") or []:
        subtitle_url = item.get("url")

        if not subtitle_url:
            continue

        subtitles.append({
            "url": subtitle_url,
            "lang": item.get("lang") or "unknown",
            "label": item.get("label") or "Subtitle",
        })

    media_headers = {
        "Referer": response.url,
        "Origin": "https://four.pichive.online",
        "User-Agent": headers["User-Agent"],
    }

    return {
        "url": media_url,
        "mimeType": "application/vnd.apple.mpegurl",
        "headers": media_headers,
        "manifestHeaders": media_headers,
        "subtitles": subtitles,
    }
