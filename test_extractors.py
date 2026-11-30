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

if __name__=='__main__': unittest.main()
