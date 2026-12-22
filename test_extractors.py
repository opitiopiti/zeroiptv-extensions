import hashlib, importlib, json, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from test_plugins import FakeContext, BASE, EP, KING, KING_REQUEST, EMBED, MANIFEST
ROOT=Path(__file__).resolve().parent

class Context(FakeContext):
    def __init__(self,pages): super().__init__(pages); self.resolvers=[]
    def extract(self,ident,source):
        self.resolvers.append(ident)
        return importlib.import_module('extractors.'+ident).resolve(self,source)

class ExtractorTests(unittest.TestCase):
    def test_index_and_modules(self):
        lines=(ROOT/'extractors.tsv').read_text().splitlines()
        self.assertEqual(lines[0],'ZEROIPTV-EXTRACTORS-1')
        for line in lines[1:]:
            ident,ver,rel,sha=line.split('\t'); path=ROOT/rel
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),sha)
            with zipfile.ZipFile(path) as z: self.assertEqual(z.namelist(),[f'zeroextract_{ident}_v{ver}/__init__.py'])
            mod=importlib.import_module('extractors.'+ident)
            self.assertEqual(mod.ID,ident); self.assertEqual(mod.VERSION,int(ver)); self.assertTrue(callable(mod.resolve))
    def test_list_then_only_chosen(self):
        from plugins import dizibox
        other='https://vidmoly.net/embed-fixture.html'
        ctx=Context({BASE+EP:f'<div id="video-area"><iframe data-language="altyazı" src="{KING}"></iframe><iframe data-language="dublaj" src="{other}"></iframe></div>',KING_REQUEST:f'<div id="Player"><iframe src="{EMBED}"></iframe></div>',MANIFEST:'#EXTM3U\n'})
        rows=dizibox.get_sources(ctx,EP)
        self.assertEqual([r['name'] for r in rows],['DBX (ALTYAZI)','Vidmoly (DUBLAJ)'])
        self.assertEqual(len(ctx.calls),1); self.assertEqual(ctx.resolvers,[])
        self.assertEqual(dizibox.resolve_source(ctx,rows[0])['url'],MANIFEST)
        self.assertEqual(ctx.resolvers,['dbx']); self.assertNotIn(other,[c[0] for c in ctx.calls])
    def test_sdk4_discover_then_resolve_only_selected(self):
        from plugins import dizibox
        url = BASE + EP
        other = "https://vidmoly.net/embed-fixture.html"
        html = (f'<link rel="canonical" href="{url}"><h1>Sample 1. Sezon 5. Bölüm</h1>'
                f'<div id="video-area"><iframe data-language="altyazı" src="{KING}"></iframe>'
                f'<iframe data-language="dublaj" src="{other}"></iframe></div>')
        ctx = Context({url:html, KING_REQUEST:f'<div id="Player"><iframe src="{EMBED}"></iframe></div>',
                       MANIFEST:"#EXTM3U\n"})
        rows = dizibox.find_sources(ctx, dict(tmdb_id=1,media_type="tv",title="Sample",
                                         original_title="Sample",season=1,episode=5))
        self.assertEqual({r["language"] for r in rows},{"tr-sub","tr-dub"})
        self.assertEqual(ctx.resolvers,[])
        self.assertEqual(len(ctx.calls),1)
        selected = next(r for r in rows if r["extractor"] == "dbx")
        self.assertEqual(dizibox.resolve_source(ctx,selected)["url"], MANIFEST)
        self.assertEqual(ctx.resolvers,["dbx"])
        self.assertNotIn(other,[u for u,_ in ctx.calls])

    def test_sdk4_alternate_wrong_episode_rejected_before_extraction(self):
        from plugins import dizibox
        wrong = BASE + "/sample-1-sezon-6-bolum-izle/2/"
        ctx=Context({})
        source=dict(url=wrong, referer=BASE+EP, extractor="dbx", episode_page=True,
                    sdk4_episode_root=EP, key="dbx:tr-sub:2", language="tr-sub")
        with self.assertRaises(ValueError):
            dizibox.resolve_source(ctx,source)
        self.assertEqual(ctx.calls,[])
        self.assertEqual(ctx.resolvers,[])

    def test_sdk4_alternate_opposite_language_rejected(self):
        from plugins import dizibox
        alt = BASE + EP + "2/"
        ctx = Context({alt: f'<div id="video-area"><iframe data-language="tr-dub" src="{KING}"></iframe></div>'})
        source = dict(url=alt, referer=BASE+EP, extractor="dbx", episode_page=True,
                      sdk4_episode_root=EP, key="dbx:tr-sub:2", language="tr-sub")
        with self.assertRaises(ValueError):
            dizibox.resolve_source(ctx, source)
        self.assertEqual(ctx.resolvers, [])

    def test_sdk4_wrapper_explicit_subtitles_vtt_srt(self):
        from plugins import dizibox
        url = BASE + EP
        page = (f'<h1>Sample 1. Sezon 5. Bölüm</h1><div id="video-area"><iframe data-language="tr-sub" src="{KING}"></iframe></div>')
        wrapper = (f'<div id="Player"><iframe src="{EMBED}"></iframe><video>'
                   '<track src="/test/tr.vtt" srclang="tr" kind="subtitles" label="Türkçe">'
                   '<track src="https://example.com/test/tr.srt" srclang="tur" label="Türkçe">'
                   '<track src="/test/en.vtt" srclang="en" label="English">'
                   '<track src="/test/unknown.vtt"><track src="/test/chapters.vtt" srclang="tr" kind="chapters">'
                   '</video></div>')
        ctx = Context({url: page, KING_REQUEST: wrapper, MANIFEST: "#EXTM3U\n"})
        rows = dizibox.find_sources(ctx, dict(tmdb_id=1, media_type="tv", title="Sample",
            original_title="Sample", season=1, episode=5, preferred_language="tr-sub"))
        result = dizibox.resolve_source(ctx, rows[0])
        self.assertEqual(result["subtitles"], [
            dict(url=BASE+"/test/tr.vtt", language="tr", label="Türkçe", mimeType="text/vtt"),
            dict(url="https://example.com/test/tr.srt", language="tr", label="Türkçe", mimeType="application/x-subrip")])
        self.assertEqual(ctx.resolvers, ["dbx"])
        self.assertEqual(len(ctx.calls), 3)  # does not download subtitle files in Python

    def test_dizibox_source_pages_and_moly_wrapper(self):
        import base64
        from plugins import dizibox
        alt=BASE+EP+'2/'
        wrapper=BASE+'/player/moly/moly.php?h=fixture'
        wrapper_request=BASE+'/player/moly/moly.php?wmode=opaque&h=fixture'
        embed='https://vidmoly.biz/embed-fixture.html'
        stream='https://example.com/master.m3u8?token=fixture'
        selector='<select class="woca-linkpages-dd"><option class="woca-current-page" selected>DBX Pro</option><option value="'+alt+'">Moly+</option><option value="'+BASE+EP+'3/">Odnok</option></select>'
        flag='<h1><img class="subtitle-flag" src="/altyazi.png"></h1>'
        initial=flag+selector+'<div id="video-area"><iframe src="'+KING+'"></iframe></div>'
        encoded=''.join('%%%02x'%b for b in base64.b64encode(('<iframe src="'+embed+'"></iframe>').encode()))
        ctx=Context({BASE+EP:initial,alt:'<div id="video-area"><iframe src="'+wrapper+'"></iframe></div>',wrapper_request:'<script>document.write(atob(unescape("'+encoded+'")))</script>',embed:'<script>player.setup({sources:[{file:"'+stream+'"}]})</script>'})
        rows=dizibox.get_sources(ctx,EP)
        self.assertEqual([r['name'] for r in rows],['DBX (ALTYAZI)','Vidmoly (ALTYAZI)','Odnok (ALTYAZI)'])
        self.assertEqual(len(ctx.calls),1)
        self.assertEqual(dizibox.resolve_source(ctx,rows[1])['url'],stream)
        self.assertEqual([c[0] for c in ctx.calls],[BASE+EP,alt,wrapper_request,embed])
        self.assertEqual(ctx.calls[-1][1]['referer'],BASE+'/')
        self.assertEqual(ctx.resolvers,['vidmoly','jwplayer'])
    def test_dizibox_current_moly_option(self):
        from plugins import dizibox
        alt=BASE+EP+'2/'
        html='<h1><img class="subtitle-flag" src="/altyazi.png"></h1><select class="woca-linkpages-dd"><option value="'+BASE+EP+'">DBX Pro</option><option selected class="woca-current-page">Moly+</option></select><div id="video-area"><iframe src="/player/moly/moly.php?h=fixture"></iframe></div>'
        ctx=Context({alt:html})
        rows=dizibox.get_sources(ctx,EP+'2/')
        self.assertEqual([r['extractor'] for r in rows],['dbx','vidmoly'])
        self.assertTrue(rows[0]['episode_page']); self.assertFalse(rows[1]['episode_page'])
        self.assertEqual(len(ctx.calls),1)
    def test_dizibox_odnok_selected(self):
        import html
        from plugins import dizibox
        alt=BASE+EP+'3/'
        wrapper=BASE+'/player/haydi.php?v=fixture'
        request=BASE+'/player/haydi.php?wmode=opaque&v=fixture'
        embed='https://ok.ru/videoembed/123456'
        stream='https://example.com/ok/master.m3u8'
        metadata={'hlsManifestUrl':stream}
        options=html.escape(json.dumps({'flashvars':{'metadata':json.dumps(metadata)}}),quote=True)
        ctx=Context({BASE+EP:'<h1><img class="subtitle-flag" src="/altyazi.png"></h1><select class="woca-linkpages-dd"><option selected>DBX Pro</option><option value="'+alt+'">Odnok</option></select><div id="video-area"><iframe src="'+KING+'"></iframe></div>',alt:'<div id="video-area"><iframe src="'+wrapper+'"></iframe></div>',request:'<div id="Player"><iframe referrerpolicy="no-referrer" src="'+embed+'"></iframe></div>',embed:'<div data-options="'+options+'"></div>'})
        rows=dizibox.get_sources(ctx,EP)
        self.assertEqual([r['name'] for r in rows],['DBX (ALTYAZI)','Odnok (ALTYAZI)'])
        self.assertEqual(len(ctx.calls),1)
        self.assertEqual(dizibox.resolve_source(ctx,rows[1])['url'],stream)
        self.assertEqual([c[0] for c in ctx.calls],[BASE+EP,alt,request,embed])
        self.assertEqual(ctx.resolvers,['okru'])
    def test_okru_mp4_fallback(self):
        import html
        embed='https://ok.ru/videoembed/123456'
        metadata={'videos':[{'name':'low','url':'https://example.com/low.mp4'},{'name':'hd','url':'https://example.com/hd.mp4'}]}
        options=html.escape(json.dumps({'flashvars':{'metadata':json.dumps(metadata)}}),quote=True)
        ctx=Context({embed:'<div data-options="'+options+'"></div>'})
        self.assertEqual(ctx.extract('okru',{'url':embed})['url'],'https://example.com/hd.mp4')
    def test_aniarsiv_selection(self):
        from plugins import aniarsiv
        url='https://example.com/video.mp4'; endpoint=aniarsiv.BASE_URL+'/api/bolum/sample'
        ctx=Context({endpoint:json.dumps({'cdn_video':{'video_url':url},'links':[{'url':'https://tau-video.xyz/embed/sample','player':'Tau'}]})})
        rows=aniarsiv.get_sources(ctx,'/bolum/sample'); self.assertEqual(len(rows),2); self.assertEqual(ctx.resolvers,[])
        self.assertEqual(aniarsiv.resolve_source(ctx,rows[0])['url'],url); self.assertEqual(ctx.resolvers,['direct'])
    def test_vidmoly_clear_sources(self):
        ctx=Context({'https://vidmoly.net/embed-sample.html':'<script>jwplayer("a").setup({sources:[{file:"https://example.com/stream.m3u8"}]})</script>'})
        result=ctx.extract('vidmoly',{'url':'https://vidmoly.net/w/sample','referer':'https://example.com/'})
        self.assertEqual(result['mimeType'],'application/x-mpegURL'); self.assertEqual(ctx.resolvers,['vidmoly','jwplayer'])
    def test_no_unsupported_format(self):
        ctx=Context({}); self.assertRaises(ValueError,ctx.extract,'direct',{'url':'https://example.com/a.torrent'})
    def test_streamwish_clear_video(self):
        ctx=Context({'https://streamwish.to/sample':'<video src="https://example.com/a.mp4"></video>'})
        self.assertEqual(ctx.extract('streamwish',{'url':'https://streamwish.to/e/sample'})['url'],'https://example.com/a.mp4')


class JetFilmizleDubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from plugins import jetfilmizle
        cls.plugin = jetfilmizle
        cls.base = jetfilmizle.BASE_URL
        cls.path = '/film/fixture/'
        cls.film = cls.base + cls.path

    def group(self, code, label, indexes):
        buttons = ''.join(f'<button class="player-source-btn" data-source-index="{i}">PlayerX</button>' for i in indexes)
        return f'<div class="player-sources-group" data-player-group="{code}"><h3>{label}</h3>{buttons}</div>'

    def html(self, *groups):
        return '<h1>Fixture Film</h1><input name="film_id" value="123">' + ''.join(groups)

    def test_dub_only_catalog_and_search(self):
        p = self.plugin
        html = '<div class="film-card"><a href="/film/fixture/"><h3 class="fc-title">Fixture</h3></a><span>Türkçe Dublaj</span></div>'
        ctx = Context({self.base+'/filmler/sayfa-1':html, self.base+'/arama?q=Fixture':html})
        self.assertEqual(p.get_movies(ctx)['items'][0]['path'], self.path)
        self.assertEqual(p.search(ctx,'Fixture')['items'][0]['path'], self.path)

    def test_dub_only_details_and_sources(self):
        p = self.plugin
        ctx = Context({self.film:self.html(self.group('dublaj','Türkçe Dublaj',[0]))})
        self.assertEqual(p.get_details(ctx,self.path)['title'],'Fixture Film')
        rows = p.get_sources(ctx,self.path)
        self.assertEqual([(x['name'],x['language'],x['player_type']) for x in rows],[('PlayerX (DUBLAJ)','dub','dublaj')])

    def test_both_languages_and_domestic(self):
        p = self.plugin
        ctx = Context({self.film:self.html(self.group('altyazili','Türkçe Altyazılı',range(8)),self.group('dublaj','Türkçe Dublaj',[0]), self.group('dublaj','Yerli Film',[1]),self.group('unknown','Bilinmiyor',[0]))})
        rows = p.get_sources(ctx,self.path)
        self.assertEqual(len(rows),10)
        self.assertEqual([r['language'] for r in rows],['sub']*8+['dub','local'])
        self.assertEqual([r['name'] for r in rows[-2:]],['PlayerX (DUBLAJ)','PlayerX (YERLİ)'])
        self.assertEqual(len(ctx.calls),1)
        self.assertEqual(ctx.resolvers,[])

    def test_domestic_sibling_tab_uses_dub_transport(self):
        p = self.plugin
        html = self.html('<div class="player-sources"><div class="player-type-row"><button class="player-type-btn" data-player-type="dublaj"><i></i> Yerli Film </button></div><div class="player-sources-group" data-player-group="dublaj"><button class="player-source-btn" data-source-index="0">Vip</button></div></div>')
        ctx = Context({self.film:html})
        rows = p.get_sources(ctx,self.path)
        self.assertEqual([(r['name'],r['language'],r['player_type'],r['key']) for r in rows], [('Vip (YERLİ)','local','dublaj','jet:dublaj:0')])
        self.assertEqual(len(ctx.calls),1)

    def test_sibling_tabs_keep_dub_and_sub_separate(self):
        p = self.plugin
        html = self.html('<nav>Yerli Film</nav><div class="player-sources"><div class="player-type-row"><button class="player-type-btn" data-player-type="dublaj">Türkçe Dublaj</button><button class="player-type-btn" data-player-type="altyazili">Türkçe Altyazılı</button></div>' + self.group('dublaj','',[0]) + self.group('altyazili','',[0]) + '</div>')
        ctx = Context({self.film:html})
        self.assertEqual([(r['language'],r['player_type']) for r in p.get_sources(ctx,self.path)], [('dub','dublaj'),('sub','altyazili')])

    def test_selected_dub_only_posts_one_source(self):
        p = self.plugin
        ctx = Context({self.film:self.html(self.group('altyazili','Altyazılı',[0]),self.group('dublaj','Dublaj',[0]))})
        rows = p.get_sources(ctx,self.path)
        def post(url, **kwargs):
            ctx.calls.append((url,kwargs))
            return SimpleNamespace(url=url,body='<iframe src="https://playerx.info/embed/fixture"></iframe>',status_code=200)
        ctx.post = post
        def extract(ident,source):
            ctx.resolvers.append(ident)
            return {'url':'https://example.com/fixture.m3u8'}
        ctx.extract = extract
        self.assertEqual(p.resolve_source(ctx,rows[1])['url'],'https://example.com/fixture.m3u8')
        self.assertEqual(len(ctx.calls),2)
        self.assertEqual(ctx.calls[-1][1]['data'],{'film_id':'123','source_index':'0','player_type':'dublaj'})
        self.assertEqual(ctx.resolvers,['playerx'])
        self.assertNotEqual(rows[0]['key'],rows[1]['key'])

if __name__=='__main__': unittest.main()
