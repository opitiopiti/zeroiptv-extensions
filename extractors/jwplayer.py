CHANNEL = "stable"
ID = "jwplayer"
VERSION = 1
ENABLED = True

import re
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup


def resolve(ctx, source):
    page=source['url']; response=ctx.get(page, referer=source.get('referer'), operation='extractor')
    if int(response.status_code)!=200: raise ValueError('JWPlayer: erişim hatası')
    doc=BeautifulSoup(response.body,'html.parser')
    candidates=[]; tracks=[]
    def absolute(value):
        url=urljoin(response.url,value.replace(r'\/', '/')); u=urlsplit(url)
        return url if u.scheme=='https' and u.hostname and not u.username and not u.password else ''
    for node in doc.select('video[src], video source[src]'):
        url=absolute(node.get('src',''))
        if url: candidates.append(url)
    for node in doc.select('video track[src]'):
        url=absolute(node.get('src',''))
        if url and urlsplit(url).path.lower().endswith(('.vtt','.srt')):
            tracks.append(dict(url=url,language=node.get('srclang','und'),label=node.get('label','Altyazı'),mimeType='text/vtt' if urlsplit(url).path.lower().endswith('.vtt') else 'application/x-subrip'))
    for script in doc.find_all('script'):
        body=script.string or script.get_text()
        if len(body)>500_000 or 'sources' not in body: continue
        # Parse literal file fields inside an explicit sources array, never eval arbitrary script.
        for group in re.finditer(r"[\"']?sources[\"']?\s*:\s*\[([^\]]{0,100000})\]",body,re.S):
            for item in re.finditer(r"[\"']?file[\"']?\s*:\s*(['\"])(.*?)\1",group.group(1),re.S):
                url=absolute(item.group(2))
                if url: candidates.append(url)
    mime_types={'.m3u8':'application/x-mpegURL','.mp4':'video/mp4','.mpd':'application/dash+xml','.webm':'video/webm'}
    for url in sorted(dict.fromkeys(candidates),key=lambda u: not urlsplit(u).path.lower().endswith('.m3u8')):
        mime=next((v for k,v in mime_types.items() if urlsplit(url).path.lower().endswith(k)),None)
        if mime:
            headers={'Referer':response.url}
            return dict(url=url,mimeType=mime,headers=headers,manifestHeaders=headers,subtitles=tracks)
    raise ValueError('JWPlayer: açık medya bağlantısı bulunamadı; WebView/kapalı oynatıcı desteklenmiyor')
