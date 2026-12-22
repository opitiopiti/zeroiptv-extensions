import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

ID = "dizibal"
NAME = "DiziBal"
VERSION = 4
TYPE = "series"
BASE_URL = "https://dizibal.org"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "stable"

EPISODE_PATTERNS = (
    "/series/{slug}/season/{season}/episode/{episode}/",
    "/series/{slug}/season/{season}/episode/{episode}",
)

_PAGE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/143.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _resolve_target_languages(item: dict) -> list[str]:
    preferred = item.get("preferred_language")

    if preferred is None:
        return ["tr-sub", "tr-dub"]

    if preferred in ("tr-sub", "tr-dub"):
        return [preferred]

    raise ValueError(f"Geçersiz yayın dili: {preferred}")


def _slugify_candidates(item: dict) -> list[str]:
    candidates = []

    for raw in (
        *(item.get("slug_candidates") or []),
        *(item.get("title_candidates") or []),
        item.get("title"),
        item.get("original_title"),
    ):
        if not raw:
            continue

        s = str(raw).strip().lower()

        s = (
            s.replace("ç", "c")
            .replace("ğ", "g")
            .replace("ı", "i")
            .replace("ö", "o")
            .replace("ş", "s")
            .replace("ü", "u")
        )

        s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")

        if s and s not in candidates:
            candidates.append(s)

    return candidates[:12]


def _build_episode_paths(item: dict) -> list[str]:
    season = item.get("season")
    episode = item.get("episode")

    if season is None or episode is None:
        return []

    ordered: list[str] = []

    def _add(path: str) -> None:
        if (
            isinstance(path, str)
            and path.startswith("/")
            and not path.startswith("//")
            and path not in ordered
        ):
            ordered.append(path)

    for path in item.get("candidate_paths") or []:
        _add(path)

    for slug in _slugify_candidates(item):
        for pattern in EPISODE_PATTERNS:
            _add(
                pattern.format(
                    slug=slug,
                    season=season,
                    episode=episode,
                )
            )

    return ordered[:64]


def _build_stream_url(
    script_src: str | None,
    player_id: str,
    base_url: str,
) -> str | None:
    if not script_src:
        return None

    abs_script_url = urljoin(base_url, script_src.strip())
    stream_endpoint = urljoin(abs_script_url, "s.php")
    sep = "&" if "?" in stream_endpoint else "?"

    return f"{stream_endpoint}{sep}s={player_id}"


def _extract_player_entries(
    html: str,
    base_url: str,
) -> list[dict[str, str | None]]:
    soup = BeautifulSoup(html, "html.parser")

    entries: list[dict[str, str | None]] = []
    seen: set[str] = set()

    for template in soup.select("template[data-tbx-defer]"):
        fragment = BeautifulSoup(
            template.decode_contents(),
            "html.parser",
        )

        script_tag = fragment.select_one("script[src]")
        script_src = (
            str(script_tag.get("src") or "").strip()
            if script_tag
            else ""
        )

        for player in fragment.select("[data-pv]"):
            data_pv = str(
                player.get("data-pv") or ""
            ).strip()

            if not data_pv or data_pv in seen:
                continue

            seen.add(data_pv)
            entries.append({
                "player_id": data_pv,
                "script_src": script_src or None,
                "stream_url": _build_stream_url(
                    script_src,
                    data_pv,
                    base_url,
                ),
            })

    return entries


def _page_headers_for(referer: str) -> dict[str, str]:
    headers = dict(_PAGE_HEADERS)
    headers["Referer"] = referer

    return headers


def find_sources(ctx, item):
    if item.get("media_type") != "tv":
        return []

    target_languages = _resolve_target_languages(item)
    candidate_paths = _build_episode_paths(item)

    if not candidate_paths:
        return []

    hosts = [BASE_URL] + [
        f"https://{h}"
        for h in PREVIOUS_HOSTS
        if h
    ]

    matched_url = None
    player_entries: list[dict[str, str | None]] = []

    for host in hosts:
        home_ref = host.rstrip("/") + "/"

        for path in candidate_paths:
            page_url = urljoin(
                home_ref,
                path.lstrip("/"),
            )

            resp = ctx.get(
                page_url,
                referer=home_ref,
                headers=_page_headers_for(home_ref),
                operation="sources",
                raise_for_status=False,
            )

            if resp.status_code in (404, 410):
                continue

            if resp.status_code != 200:
                raise ValueError(
                    f"Bölüm sayfası HTTP {resp.status_code}"
                )

            found = _extract_player_entries(
                resp.text,
                resp.url or page_url,
            )

            if found:
                matched_url = resp.url
                player_entries = found
                break

        if matched_url:
            break

    if not matched_url or not player_entries:
        return []

    sources = []

    for idx, entry in enumerate(player_entries):
        player_id = entry["player_id"]
        stream_url = entry["stream_url"] or matched_url

        for lang in target_languages:
            sources.append({
                "name": f"DiziBal (dizibal_player) #{idx + 1}",
                "extractor": "dizibal_player",
                "url": stream_url,
                "page_url": matched_url,
                "script_src": entry["script_src"],
                "player_id": player_id,
                "language": lang,
                "key": (
                    f"dizibal:dizibal_player:{lang}:{player_id}"
                ),
                "referer": matched_url,
            })

    return sources[:100]


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
