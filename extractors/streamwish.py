CHANNEL = "stable"
ID = "streamwish"
VERSION = 1
ENABLED = True

from urllib.parse import urlsplit, urlunsplit

HOSTS={'streamwish.to','streamwish.site','embedwish.com','wishembed.pro','cdnwish.com','playerwish.com','hlswish.com','streamhls.to'}

def resolve(ctx, source):
    u=urlsplit(source['url'])
    if u.scheme!='https' or u.hostname not in HOSTS: raise ValueError('StreamWish host geçersiz')
    path=u.path
    if path.startswith(('/f/','/e/')): path='/'+path[3:]
    return ctx.extract('jwplayer',dict(source,url=urlunsplit((u.scheme,u.netloc,path,u.query,''))))
