CHANNEL = "stable"
"""OK.ru public player metadata; independent SDK 3 implementation."""
ID = 'okru'
VERSION = 1
ENABLED = True

import json
import re
from urllib.parse import urlsplit, urljoin, unquote
from bs4 import BeautifulSoup

HOSTS = {'ok.ru', 'www.ok.ru', 'odnoklassniki.ru', 'www.odnoklassniki.ru'}


def https_url(raw, base):
    if not isinstance(raw, str) or not raw.strip(): return ''
    url = urljoin(base, raw.strip())
    u = urlsplit(url)
    return url if u.scheme == 'https' and u.hostname and not u.username and not u.password else ''


def obj(value):
    if isinstance(value, str):
        try: value = json.loads(value)
        except (ValueError, TypeError): return {}
    return value if isinstance(value, dict) else {}


def resolve(ctx, source):
    u = urlsplit(source['url'])
    match = re.fullmatch(r'/video(?:embed)?/(\d+(?:-\d+)?)/?', u.path)
    if u.scheme != 'https' or u.hostname not in HOSTS or u.username or u.password or not match:
        raise ValueError('OK.ru video adresi geçersiz')
    page = 'https://ok.ru/videoembed/' + match.group(1)
    response = ctx.get(page, referer=source.get('referer') or None, operation='extractor')
    doc = BeautifulSoup(response.body, 'html.parser')
    for node in doc.select('[data-options]'):
        flash = obj(obj(node.get('data-options')).get('flashvars'))
        if not flash: continue
        metadata = obj(flash.get('metadata'))
        if not metadata and flash.get('metadataUrl'):
            address = https_url(unquote(str(flash['metadataUrl'])), response.url)
            if not address or urlsplit(address).hostname not in HOSTS: continue
            data = {'st.location': flash['location']} if flash.get('location') else {}
            reply = ctx.post(address, data=data, referer=response.url, operation='extractor')
            metadata = obj(reply.body)
        if not metadata: continue
        headers = {'Referer': response.url}
        hls = https_url(metadata.get('hlsManifestUrl'), response.url)
        if hls:
            return dict(url=hls, mimeType='application/x-mpegURL', headers=headers, manifestHeaders=headers, subtitles=[])
        videos = metadata.get('videos')
        if not isinstance(videos, list): continue
        ranks = {'mobile': 144, 'lowest': 240, 'low': 360, 'sd': 480, 'hd': 720, 'full': 1080, 'quad': 1440, 'ultra': 2160}
        candidates = []
        for video in videos:
            if not isinstance(video, dict): continue
            url = https_url(video.get('url'), response.url)
            if not url: continue
            name = str(video.get('name','')).lower()
            if name in ('hls','dash') or urlsplit(url).path.endswith('.mpd'): continue
            rank = ranks.get(name, 0)
            candidates.append((rank,url))
        if candidates:
            return dict(url=max(candidates)[1], mimeType='video/mp4', headers=headers, manifestHeaders=headers, subtitles=[])
    raise ValueError('OK.ru açık medya metadata bilgisi bulunamadı')
