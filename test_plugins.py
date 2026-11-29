"""Offline fixtures: python -m unittest -v test_plugins (no real network)."""
import hashlib
import importlib
from pathlib import Path
import sys
import unittest
import tempfile
from unittest.mock import patch
import build
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
BASE = 'https://www.dizibox.live'
# Synthetic IDs and fixture documents (not real streams).
EP = '/sample-1-sezon-5-bolum-izle/'
KING = BASE + '/player/king/king.php?v=fixture'
KING_REQUEST = KING.replace('king.php?v=', 'king.php?wmode=opaque&v=')
EMBED = 'https://dbx.molystream.org/embed/fixture'
MANIFEST = EMBED + '/q/1'

class FakeContext:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []
    def get(self, url, **kw):
        self.calls.append((url, kw))
        data = self.pages[url]
        if isinstance(data, Exception): raise data
        return SimpleNamespace(url=url, body=data, content_type='text/html', status_code=200)

class PluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fields = next((line.split('\t') for line in (ROOT / 'repo.tsv').read_text().splitlines()[1:] if line.split('\t')[0] == 'dizibox'), None)
        if fields is None: raise unittest.SkipTest('DiziBox disabled or removed')
        path = ROOT / fields[7]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == fields[8]
        sys.path.insert(0, str(path))
        cls.p = importlib.import_module(f'zeroext_{fields[0]}_v{fields[1]}')

    def test_home_relative_path_and_poster(self):
        ctx = FakeContext({BASE+'/tum-bolumler/': f'''<article class="article-episode-card"><a class="episode-card-title" href="{EP}"><b class="series-name">Sample</b></a><span class="season">1. Sezon</span><b class="episode">5. Bölüm</b><img class="afis" data-src="/poster.jpg"></article><a href="/tum-bolumler/page/2/">Next</a>'''})
        result = self.p.get_home(ctx, 1)
        self.assertEqual(result['items'][0]['path'], EP)
        self.assertEqual(result['items'][0]['poster'], BASE+'/poster.jpg')
        self.assertTrue(result['next'])
    def test_episode_flag_is_not_poster(self):
        html = f'<article class="article-episode-card"><figure><figcaption><img class="language-flag" src="/altyazi.png"><a class="episode-card-title" href="{EP}"><b class="series-name">Sample</b></a></figcaption><a class="figure-link"><img class="afis wp-post-image" src="/afisler/sample-220x140.jpg"></a></figure></article>'
        ctx = FakeContext({BASE+'/tum-bolumler/': html})
        self.assertEqual(self.p.get_home(ctx)['items'][0]['poster'], BASE+'/afisler/sample-220x140.jpg')
    def test_archive_main_cover_without_outer_wrapper(self):
        html = '<div class="col-1"><article class="detailed-article"><figure class="big-cover"><img src="/other.jpg"><img class="main-cover" src="/afisler/sample-200x290.jpg"></figure><h3><a href="/diziler/sample/">Sample</a></h3></article><div class="woca-pagination"><a href="/dizi-arsivi/page/2/">2</a></div></div>'
        result = self.p.get_series(FakeContext({BASE+'/dizi-arsivi/':html}))
        self.assertEqual(result['items'][0]['poster'], BASE+'/afisler/sample-200x290.jpg')
        self.assertTrue(result['next'])
    def test_series_tab(self):
        html = '<div id="page-archive"><article class="detailed-article"><figure><img src="/series.jpg"></figure><h3><a href="/diziler/sample/">Sample</a></h3></article><a href="/dizi-arsivi/page/2/">2</a></div><ul class="alphabetical-category-list"><li><a href="/diziler/other/">Other</a></li></ul>'
        ctx = FakeContext({BASE+'/dizi-arsivi/':html, BASE+'/dizi-arsivi/page/2/':html.replace('/sample/', '/second/').replace('/page/2/', '/page/1/')})
        first = self.p.get_series(ctx, 1)
        self.assertEqual(first['items'][0]['path'], '/diziler/sample/')
        self.assertEqual(first['items'][0]['poster'], BASE+'/series.jpg')
        self.assertEqual(len(first['items']),1)
        self.assertTrue(first['next'])
        self.assertEqual(len(ctx.calls),1)
        second = self.p.get_series(ctx, 2)
        self.assertEqual(second['items'][0]['path'], '/diziler/second/')
        self.assertFalse(second['next'])
        self.assertEqual(len(ctx.calls),2)
    def test_search(self):
        ctx = FakeContext({BASE+'/search/A+B/':'<article class="detailed-article"><h3><a href="/sample/">Sample</a></h3></article>'})
        self.assertEqual(self.p.search(ctx, 'A B')['items'][0]['title'], 'Sample')
    def test_detail_and_seasons(self):
        ctx = FakeContext({BASE+EP:f'<div class="tv-overview"><h1><a href="/sample/">Sample</a></h1></div><a class="season-episode" href="{EP}">1. Sezon 5. Bölüm</a><div id="seasons-list"><a href="/sample-season-2/">2</a></div>', BASE+'/sample-season-2/':'<a class="season-episode" href="/sample-2-sezon-1-bolum-izle/">2. Sezon 1. Bölüm</a>'})
        result = self.p.get_details(ctx, EP)
        self.assertEqual(result['path'], '/sample/')
        self.assertEqual([e['season'] for e in result['episodes']], [1,2])
        self.assertTrue(result['complete'])
        ctx.pages[BASE+'/sample-season-2/'] = OSError('fixture failure')
        self.assertFalse(self.p.get_details(ctx, EP)['complete'])
    def playback_ctx(self, body):
        return FakeContext({BASE+EP:f'<div id="video-area"><iframe src="{KING}"></iframe></div>',KING_REQUEST:f'<div id="Player"><iframe src="{EMBED}"></iframe></div>',MANIFEST:body})
    def test_hls_headers(self):
        ctx=self.playback_ctx('#EXTM3U\n#EXT-X-VERSION:3\n')
        result=self.p.resolve(ctx,EP)
        self.assertEqual(result['url'],MANIFEST)
        self.assertEqual(result['manifestHeaders']['Referer'],EMBED)
        self.assertEqual(result['headers']['Origin'],'https://dbx.molystream.org')
        self.assertEqual(result['headers']['Referer'],'https://dbx.molystream.org/')
        self.assertEqual(ctx.calls[-1][1]['headers'],result['manifestHeaders'])
        self.assertEqual(len(ctx.calls),3)
    def test_reject_html(self):
        with self.assertRaises(ValueError): self.p.resolve(self.playback_ctx('<html>not a manifest</html>'),EP)
    def test_only_dbx(self):
        ctx=FakeContext({BASE+EP:'<div id="video-area"><iframe src="https://example.com/other"></iframe></div>'})
        with self.assertRaises(ValueError): self.p.resolve(ctx,EP)
        self.assertEqual(len(ctx.calls),1)
    def test_old_domain_relative_path(self):
        common=self.p
        self.assertEqual(common.path_of('https://dizibox.live/sample/?x=1',BASE),'/sample/?x=1')
        self.assertEqual(common.path_of('https://example.com/sample/',BASE),'')

class BuildTests(unittest.TestCase):
    def test_function_driven_sections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); folder = root/'plugins'; folder.mkdir()
            source = folder/'sample.py'
            metadata = 'ID="sample"\nNAME="Sample"\nVERSION=1\nTYPE="mixed"\nBASE_URL="https://example.com"\nPREVIOUS_HOSTS=()\nENABLED=True\n'
            mandatory = ''.join(f'def {fn}(ctx, arg): return {{}}\n' for fn in ('search','get_details','resolve'))
            movies = 'def get_movies(ctx, page=1): return {}\n'
            animes = 'def get_animes(ctx, page=1): return {}\n'
            unrelated = 'def get_popular(ctx, page=1): return {}\n'
            with patch.object(build, 'ROOT',root):
                source.write_text(metadata+mandatory+movies+animes+unrelated)
                build.build()
                self.assertEqual((root/'repo.tsv').read_text().splitlines()[1].split('\t')[6], 'filmler,animeler')
                source.write_text(metadata+mandatory+movies+unrelated)
                build.build()
                self.assertEqual((root/'repo.tsv').read_text().splitlines()[1].split('\t')[6], 'filmler')
                source.write_text(metadata+mandatory+unrelated)
                with self.assertRaises(ValueError): build.build()
    def test_build_does_not_execute_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'sample.py'
            source.write_text('ID="sample"\nNAME="Sample"\nVERSION=1\nTYPE="mixed"\nBASE_URL="https://example.com"\nPREVIOUS_HOSTS=()\nENABLED=True\nraise RuntimeError("must not execute")\n'+''.join(f'def {fn}(ctx, arg): return {{}}\n' for fn in ('search','get_details','resolve','get_movies')))
            self.assertEqual(build.inspect_source(source)[1], ['filmler'])
    def test_deterministic_packages(self):
        before=(ROOT/'repo.tsv').read_bytes()
        build.build()
        self.assertEqual((ROOT/'repo.tsv').read_bytes(),before)


class AniziumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        cls.json = json
        fields = next((line.split('\t') for line in (ROOT/'repo.tsv').read_text().splitlines()[1:] if line.split('\t')[0] == 'anizium'), None)
        if fields is None:
            raise unittest.SkipTest('Anizium disabled or removed')
        path = ROOT/fields[7]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == fields[8]
        sys.path.insert(0, str(path))
        cls.p = importlib.import_module(f'zeroext_{fields[0]}_v{fields[1]}')

    def ctx(self, pages):
        return FakeContext({self.p.API_URL+k:self.json.dumps(v) for k,v in pages.items()})

    def test_catalog_and_api_bridge(self):
        ctx = self.ctx({'/page/top?platform=all&page=2':{'page':{'data':[{'ID':'sample','name':'Sample','poster':'https://example.com/poster.jpg'},{'ID':'film','name':'Film','type':'movie'}], 'next_page':3}}})
        result = self.p.get_animes(ctx,2)
        self.assertEqual([c['kind'] for c in result['items']], ['series','movie'])
        self.assertTrue(result['next'])
        self.assertEqual(ctx.calls[0][1]['operation'],'catalog')
        headers = ctx.calls[0][1]['headers']
        self.assertEqual(headers['language'],'tr')
        self.assertEqual(headers['site'],'main')
        self.assertRegex(headers['Cf-Control'], r'^[0-9a-f]+$')

    def test_search_encoding(self):
        ctx = self.ctx({'/page/search?value=A+B&page=1':{'page':{'data':[{'ID':'a','name':'A B'}],'next_page':2}}})
        self.assertEqual(self.p.search(ctx,'A B')['items'][0]['path'],'/anime/a')
        self.assertEqual(ctx.calls[0][1]['operation'],'search')
        self.assertFalse(self.p.search(ctx,'')['items'])

    def test_details_and_seasons(self):
        ctx = self.ctx({'/anime/get?id=sample':{'data':{'name':'Sample','seasons':[{'number':2,'episodes':[{'number':8,'name':'Eight'}]},{'number':1,'episodes':[{'number':1}]}]}}})
        result=self.p.get_details(ctx,'/anime/sample')
        self.assertEqual([e['season'] for e in result['episodes']],[1,2])
        self.assertEqual(result['episodes'][1]['path'],'/watch/sample?season=2&episode=8')
        self.assertEqual(ctx.calls[0][1]['operation'],'details')

    def test_movie_details(self):
        ctx = self.ctx({'/anime/get?id=film':{'data':{'name':'Film','type':'movie'}}})
        self.assertEqual(self.p.get_details(ctx,'/anime/film')['path'],'/watch/film')

    def test_resolve_best_and_subtitles(self):
        ctx = self.ctx({'/anime/source?id=sample&site=main&season=2&episode=8':{'success':True,'groups':[{'items':[{'link':'https://example.com/low.m3u8','quality':480},{'link':'https://example.com/high.m3u8','quality':1080}]}],'subtitles':[{'name':'Türkçe','link':'https://example.com/sub.vtt'}]}})
        result=self.p.resolve(ctx,'/watch/sample?season=2&episode=8')
        self.assertEqual(result['url'],'https://example.com/high.m3u8')
        self.assertEqual(result['mimeType'],'application/x-mpegURL')
        self.assertEqual(result['subtitles'][0]['language'],'tr')
        self.assertEqual(result['headers']['Referer'],'https://x.anizium.co/')
        self.assertNotIn('Cf-Control',result['headers'])
        self.assertEqual(ctx.calls[0][1]['operation'],'resolve')

    def test_401_reports_safe_category_and_no_retry(self):
        calls = []
        def get(url, **kw):
            calls.append((url, kw))
            return SimpleNamespace(url=url, status_code=401, body=self.json.dumps({"message": "Invalid token: PRIVATE_VALUE"}))
        with self.assertRaisesRegex(ValueError, r"/anime/source: HTTP 401.*kimlik doğrulama") as error:
            self.p.resolve(SimpleNamespace(get=get), '/watch/sample?season=2&episode=8')
        self.assertNotIn("PRIVATE_VALUE", str(error.exception))
        self.assertEqual(len(calls), 1)
        self.assertIs(calls[0][1]['raise_for_status'], False)

    def test_401_non_json(self):
        ctx = SimpleNamespace(get=lambda url, **kw: SimpleNamespace(url=url, status_code=401, body='<html>denied</html>'))
        with self.assertRaisesRegex(ValueError, r"HTTP 401.*JSON"):
            self.p.resolve(ctx, '/watch/sample?season=1&episode=1')

    def test_api_denial_even_with_200(self):
        ctx = self.ctx({'/anime/source?id=sample&site=main&season=1&episode=1':{'success':False,'error':{'message':'login required'}}})
        with self.assertRaisesRegex(ValueError, 'HTTP 200.*Oturum'):
            self.p.resolve(ctx, '/watch/sample?season=1&episode=1')

    def test_invalid_episode_rejected(self):
        ctx=self.ctx({})
        with self.assertRaises(ValueError): self.p.resolve(ctx,'/watch/sample?season=2')
        self.assertEqual(ctx.calls,[])

    def test_redirect_rejected(self):
        ctx=SimpleNamespace(get=lambda *a,**kw:SimpleNamespace(url='https://example.com/',body='{}'))
        with self.assertRaises(ValueError): self.p.get_animes(ctx)

    def test_invalid_api_json_rejected(self):
        ctx=FakeContext({self.p.API_URL+'/page/top?platform=all&page=1':'<html>no access</html>'})
        with self.assertRaises(ValueError): self.p.get_animes(ctx)

    def test_no_unverified_latest_feed(self):
        self.assertFalse(hasattr(self.p,'get_home'))
        self.assertEqual(build.inspect_source(ROOT/'plugins/anizium.py')[1], ['animeler'])

if __name__=='__main__': unittest.main()

