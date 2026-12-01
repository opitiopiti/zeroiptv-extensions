CHANNEL = "stable"
ID = "direct"
VERSION = 1
ENABLED = True
from urllib.parse import urlsplit

def resolve(ctx, source):
    url = source['url']; u = urlsplit(url)
    if u.scheme != 'https' or not u.hostname or u.username or u.password:
        raise ValueError('Geçersiz HTTPS video adresi')
    types = {'.mp4':'video/mp4','.m3u8':'application/x-mpegURL','.mpd':'application/dash+xml','.webm':'video/webm','.mkv':'video/x-matroska'}
    mime = next((v for k,v in types.items() if u.path.lower().endswith(k)), None)
    if not mime: raise ValueError('Desteklenmeyen medya biçimi')
    headers = dict(source.get('headers') or {})
    if source.get('referer'): headers['Referer'] = source['referer']
    return dict(url=url,mimeType=mime,headers=headers,manifestHeaders=headers,subtitles=[])
