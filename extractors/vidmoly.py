CHANNEL = "stable"
ID = "vidmoly"
VERSION = 1
ENABLED = True

from urllib.parse import urlsplit, urlunsplit

HOSTS={'vidmoly.net','vidmoly.me','vidmoly.to','vidmoly.biz'}

def resolve(ctx, source):
    u=urlsplit(source['url'])
    if u.scheme!='https' or u.hostname not in HOSTS: raise ValueError('Vidmoly host geçersiz')
    path=u.path
    if path.startswith('/w/'):
        ident=path[3:].strip('/')
        if not ident or '/' in ident: raise ValueError('Vidmoly video kimliği geçersiz')
        path='/embed-'+ident+'.html'
    return ctx.extract('jwplayer',dict(source,url=urlunsplit((u.scheme,u.netloc,path,u.query,''))))
