import json
import re
from urllib.parse import urljoin, urlsplit

ID = "hlszone"
VERSION = 1
ENABLED = True
CHANNEL = "stable"

_DEFAULT_ORIGIN = "https://hlszone.com"
_VIDEO_ID_RE = re.compile(r"/video/([A-Za-z0-9_-]+)")
_PACKED_RE = re.compile(r"(eval\(function\(p,a,c,k,e,d\).*?\))</script>", re.S)
_TRACK_PATTERNS = (
    re.compile(
        r'"kind"\s*:\s*"captions".*?'
        r'"file"\s*:\s*"([^"]+)".*?'
        r'"label"\s*:\s*"([^"]*)".*?'
        r'"language"\s*:\s*"([^"]*)"',
        re.S,
    ),
    re.compile(
        r'"label"\s*:\s*"([^"]*)".*?'
        r'"file"\s*:\s*"([^"]+)".*?'
        r'"language"\s*:\s*"([^"]*)".*?'
        r'"kind"\s*:\s*"captions"',
        re.S,
    ),
)

_BROWSER_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _extract_video_id(url: str) -> str:
    path = urlsplit(url).path
    match = _VIDEO_ID_RE.search(path)
    if match:
        return match.group(1)
    tail = path.rstrip("/").split("/")[-1].split("?")[0]
    if not tail:
        raise ValueError("hlszone video_id bulunamadı")
    return tail


def _origin_from_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.hostname:
        return f"{parts.scheme}://{parts.hostname}"
    return _DEFAULT_ORIGIN


def _guess_subtitle_mime(url: str) -> str:
    if urlsplit(url).path.lower().endswith(".srt"):
        return "application/x-subrip"
    return "text/vtt"


def _extract_subtitles(html: str, base_url: str) -> list[dict]:
    texts = [html]
    for packed in _PACKED_RE.findall(html):
        texts.append(packed)

    subtitles = []
    seen = set()

    for text in texts:
        for pattern in _TRACK_PATTERNS:
            for raw_file, raw_label, raw_lang in pattern.findall(text):
                clean_url = raw_file.replace("\\/", "/").replace("\\\\", "").strip()
                if not clean_url:
                    continue
                full_url = urljoin(base_url, clean_url)
                parts = urlsplit(full_url)
                if parts.scheme != "https" or not parts.hostname:
                    continue
                if not parts.path.lower().endswith((".vtt", ".srt")):
                    continue
                if full_url in seen:
                    continue
                seen.add(full_url)

                lang = (raw_lang or "tr").strip().lower()
                if lang.startswith("tr"):
                    lang = "tr"
                label = (raw_label or "Türkçe").strip()

                subtitles.append({
                    "url": full_url,
                    "language": lang,
                    "label": label,
                    "mimeType": _guess_subtitle_mime(full_url),
                })

    return subtitles[:50]


def resolve(ctx, source):
    embed_url = source.get("url")
    if not embed_url:
        raise ValueError("Eksik hlszone embed URL")

    video_id = _extract_video_id(embed_url)
    origin = _origin_from_url(embed_url)
    referer = source.get("referer") or embed_url

    api_url = f"{origin}/player/index.php?data={video_id}&do=getVideo"
    api_resp = ctx.post(
        api_url,
        data={"hash": video_id, "r": embed_url},
        referer=embed_url,
        headers={
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Origin": origin,
        },
        operation="extractor",
        raise_for_status=False,
    )
    if api_resp.status_code != 200:
        raise ValueError(f"hlszone API HTTP {api_resp.status_code}")

    try:
        api_json = api_resp.json()
    except Exception as exc:
        raise ValueError("hlszone API geçersiz JSON döndürdü") from exc

    master_url = api_json.get("videoSource") or api_json.get("securedLink")
    if not master_url:
        raise ValueError("hlszone videoSource bulunamadı")

    master_url = urljoin(embed_url, str(master_url))
    parts = urlsplit(master_url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Geçersiz hlszone manifest URL")

    subtitles = []
    html_resp = ctx.get(
        embed_url,
        referer=referer,
        headers=_BROWSER_HEADERS,
        operation="extractor",
        raise_for_status=False,
    )
    if html_resp.status_code == 200:
        subtitles = _extract_subtitles(html_resp.text, html_resp.url)

    media_headers = {
        "Accept": "*/*",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": embed_url,
        "Origin": origin,
    }

    return {
        "url": master_url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": dict(media_headers),
        "headers": dict(media_headers),
        "subtitles": subtitles,
    }
