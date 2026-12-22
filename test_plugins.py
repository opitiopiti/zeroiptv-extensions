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


class Sdk4Context(FakeContext):
    """Synthetic HTTP status and redirect fixtures. Never performs real HTTP."""
    def get(self, url, **kw):
        self.calls.append((url, kw))
        data = self.pages[url]
        if isinstance(data, Exception):
            raise data
        if isinstance(data, dict):
            return SimpleNamespace(url=data.get("url", url), body=data.get("body", ""),
                content_type="text/html", status_code=data.get("status", 200))
        return SimpleNamespace(url=url, body=data, content_type="text/html", status_code=200)


class DiziBoxSdk4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        PluginTests.setUpClass()
        cls.p = PluginTests.p

    def item(self, **changes):
        return dict({"tmdb_id": 111, "media_type": "tv", "title": "Örnek Dizi",
                     "original_title": "Sample: Series", "year": 2025,
                     "season": 2, "episode": 9, "is_anime": False, "language": "tr-TR"}, **changes)

    def root(self, slug="sample-series", season=2, episode=9):
        return BASE + f"/{slug}-{season}-sezon-{episode}-bolum-izle/"

    def page(self, url, title="Sample: Series", season=2, episode=9, year=2025, extra=""):
        return (f'<link rel="canonical" href="{url}"><h1>{title} {season}. Sezon {episode}. Bölüm</h1>'
                + (f'<span data-series-year="{year}"></span>' if year is not None else "")
                + extra + f'<div id="video-area"><iframe data-language="altyazı" src="{KING}"></iframe></div>')

    def test_direct_original_title_one_request(self):
        url = self.root()
        ctx = Sdk4Context({url: self.page(url)})
        rows = self.p.find_sources(ctx, self.item())
        self.assertEqual([(r["extractor"], r["language"]) for r in rows], [("dbx", "tr-sub")])
        self.assertEqual([u for u, _ in ctx.calls], [url])
        self.assertNotIn("111", url)
        self.assertFalse(any(call[1]["operation"] != "sources" for call in ctx.calls))

    def test_original_missing_localized_title(self):
        url = self.root("ornek-dizi")
        ctx = Sdk4Context({self.root(): {"status": 404}, url: self.page(url, title="Örnek Dizi")})
        self.assertEqual(len(self.p.find_sources(ctx, self.item())), 1)
        self.assertEqual([u for u, _ in ctx.calls], [self.root(), url])

    def test_wrong_year_then_versioned_slug(self):
        direct = self.root()
        year_url = self.root("sample-series-2025")
        ctx = Sdk4Context({direct: self.page(direct, year=2019),
            self.root("ornek-dizi"): {"status": 404}, year_url: self.page(year_url)})
        self.assertEqual(len(self.p.find_sources(ctx, self.item())), 1)
        self.assertEqual([u for u, _ in ctx.calls][-1], year_url)

    def missing_variants(self, url):
        return {url.replace("-bolum-izle/", suffix): {"status": 404}
                for suffix in ("-bolum-hd-izle/", "-bolum-full-izle/", "-bolum/")}

    def test_hd_candidate_from_android(self):
        url = self.root().replace("-bolum-izle/", "-bolum-hd-izle/")
        ctx = Sdk4Context({url: self.page(url)})
        item = self.item(candidate_paths=[url.removeprefix(BASE)])
        self.assertEqual(len(self.p.find_sources(ctx, item)), 1)
        self.assertEqual([u for u, _ in ctx.calls], [url])

    def test_empty_android_candidates_fallback(self):
        url = self.root()
        ctx = Sdk4Context({url: self.page(url)})
        self.assertEqual(len(self.p.find_sources(ctx, self.item(candidate_paths=[]))), 1)
        self.assertEqual([u for u, _ in ctx.calls], [url])

    def test_hd_fallback_after_standard_missing(self):
        url = self.root()
        hd = url.replace("-bolum-izle/", "-bolum-hd-izle/")
        ctx = Sdk4Context({url: {"status": 404}, hd: self.page(hd)})
        item = self.item(title="Sample: Series", year=None)
        self.assertEqual(len(self.p.find_sources(ctx, item)), 1)
        self.assertEqual([u for u, _ in ctx.calls], [url, hd])

    def test_wrong_episode_redirect_rejected(self):
        direct = self.root()
        wrong = self.root(episode=8)
        ctx = Sdk4Context({**self.missing_variants(direct), direct: {"url": wrong, "body": self.page(wrong, episode=8)}})
        self.assertEqual(self.p.find_sources(ctx, self.item(title="Sample: Series", year=None)), [])
        self.assertEqual(len(ctx.calls), 4)

    def test_wrong_title_or_heading_rejected(self):
        url = self.root()
        for body in (self.page(url, title="Unrelated programme"), self.page(url, episode=8)):
            ctx = Sdk4Context({**self.missing_variants(url), url: body})
            self.assertEqual(self.p.find_sources(ctx, self.item(title="Sample: Series", year=None)), [])

    def test_wrong_canonical_rejected(self):
        url = self.root()
        ctx = Sdk4Context({**self.missing_variants(url), url: self.page(self.root(episode=8))})
        self.assertEqual(self.p.find_sources(ctx, self.item(title="Sample: Series", year=None)), [])

    def test_soft404_without_episode_evidence(self):
        url = self.root()
        ctx = Sdk4Context({**self.missing_variants(url), url: '<h1>Sayfa bulunamadı</h1><div id="video-area"><iframe src="'+KING+'"></iframe></div>'})
        self.assertEqual(self.p.find_sources(ctx, self.item(title="Sample: Series", year=None)), [])

    def test_network_failure_not_empty_result(self):
        url = self.root()
        ctx = Sdk4Context({url: {"status": 503}})
        with self.assertRaises(ValueError):
            self.p.find_sources(ctx, self.item(title="Sample: Series", year=None))

    def test_movie_and_invalid_episode_skip_http(self):
        ctx = Sdk4Context({})
        for item in (self.item(media_type="movie"), self.item(episode=0), self.item(season=-1)):
            self.assertEqual(self.p.find_sources(ctx, item), [])
        self.assertEqual(ctx.calls, [])

    def test_slug_unicode_title_and_punctuation(self):
        self.assertEqual(self.p.catalogue_slug("  Dexter: Resurrection  "), "dexter-resurrection")
        self.assertEqual(self.p.catalogue_slug("Emily in Paris"), "emily-in-paris")
        self.assertEqual(self.p.catalogue_slug("Çukur: Işık & Öykü"), "cukur-isik-oyku")
        self.assertEqual(self.p.catalogue_slug("The Handmaid’s Tale"), "the-handmaids-tale")
        self.assertEqual(self.p.catalogue_slug("日本語 2"), "")

    def test_alt_source_language_and_wrong_episode_option(self):
        url = self.root()
        # Known options are listed, not opened. A link to another episode is excluded.
        options = (f'<select class="woca-linkpages-dd"><option selected>DBX Pro</option>'
                   f'<option data-language="dublaj" value="{url}2/">Moly+</option>'
                   f'<option value="{self.root(episode=8)}">Odnok</option></select>')
        ctx = Sdk4Context({url: self.page(url, extra=options)})
        rows = self.p.find_sources(ctx, self.item())
        self.assertEqual({(r["extractor"], r["language"]) for r in rows}, {("dbx","tr-sub"), ("vidmoly","tr-dub")})
        self.assertEqual(len(ctx.calls), 1)

    def test_preferred_language_filters_before_resolve(self):
        url = self.root()
        options = (f'<select class="woca-linkpages-dd"><option data-language="tr-dub" value="{url}2/">Moly+</option>'
                   f'<option data-language="en-sub" value="{url}3/">Odnok</option>'
                   f'<option value="{url}4/">StreamWish</option></select>')
        for choice, expected in (("tr-sub", "dbx"), ("tr-dub", "vidmoly")):
            ctx = Sdk4Context({url: self.page(url, extra=options)})
            rows = self.p.find_sources(ctx, self.item(preferred_language=choice))
            self.assertEqual([(r["extractor"], r["language"]) for r in rows], [(expected, choice)])
            self.assertEqual(len(ctx.calls), 1)

    def test_missing_preferred_language_and_unknown_are_not_guessed(self):
        url = self.root()
        ctx = Sdk4Context({url: self.page(url)})
        self.assertEqual(self.p.find_sources(ctx, self.item(preferred_language="tr-dub")), [])
        self.assertEqual(len(ctx.calls), 1)
        for label in ('', 'en-sub', 'english sub'):
            ctx = Sdk4Context({url: self.page(url).replace('data-language="altyazı"', f'data-language="{label}"')})
            self.assertEqual(self.p.find_sources(ctx, self.item()), [])

    def test_canonical_alone_not_sufficient(self):
        url = self.root()
        ctx = Sdk4Context({**self.missing_variants(url), url: f'<link rel="canonical" href="{url}"><div id="video-area"><iframe data-language="tr-sub" src="{KING}"></iframe></div>'})
        self.assertEqual(self.p.find_sources(ctx, self.item(title="Sample: Series", year=None)), [])

    def test_multiple_inline_same_language_have_distinct_keys(self):
        url = self.root()
        body = self.page(url).replace('</div>', '<iframe data-language="tr-sub" src="https://dbx.molystream.org/embed/alternative"></iframe></div>')
        rows = self.p.find_sources(Sdk4Context({url: body}), self.item(preferred_language="tr-sub"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({r["key"] for r in rows}), 2)

    def test_invalid_preference_no_http(self):
        ctx = Sdk4Context({})
        with self.assertRaises(ValueError):
            self.p.find_sources(ctx, self.item(preferred_language="dub"))
        self.assertEqual(ctx.calls, [])

    def test_duplicate_alternative_keys_are_stable(self):
        url = self.root()
        options = f'<select class="woca-linkpages-dd"><option data-language="tr-sub" value="{url}2/">Moly+</option><option data-language="tr-sub" value="{url}3/">Moly+</option></select>'
        ctx = Sdk4Context({url: self.page(url, extra=options)})
        rows = self.p.find_sources(ctx, self.item())
        keys = [r["key"] for r in rows if r["extractor"] == "vidmoly"]
        self.assertEqual(len(keys), 2)
        self.assertEqual(len(set(keys)), 2)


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
    def test_sdk4_catalogue_only_provider(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); folder = root / "plugins"; folder.mkdir()
            source = folder / "fixture.py"
            source.write_text('ID="fixture"\nNAME="Fixture"\nVERSION=1\nTYPE="mixed"\nBASE_URL="https://example.com"\nPREVIOUS_HOSTS=()\nENABLED=True\n'
                              'def find_sources(ctx, item): return []\n')
            self.assertEqual(build.inspect_source(source)[1], ["diziler", "filmler", "animeler"])
            with patch.object(build, "ROOT", root):
                build.build()
                self.assertTrue((root / "repo.tsv").read_text().startswith("ZEROIPTV-PYTHON-3\n"))
                self.assertTrue((root / "packages/fixture-1.zip").is_file())

    def test_build_does_not_execute_plugin(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'sample.py'
            source.write_text('ID="sample"\nNAME="Sample"\nVERSION=1\nTYPE="mixed"\nBASE_URL="https://example.com"\nPREVIOUS_HOSTS=()\nENABLED=True\nraise RuntimeError("must not execute")\n'+''.join(f'def {fn}(ctx, arg): return {{}}\n' for fn in ('search','get_details','resolve','get_movies')))
            self.assertEqual(build.inspect_source(source)[1], ['filmler'])
    def test_deterministic_packages(self):
        names = ('repo.tsv', 'repo_beta.tsv', 'extractors.tsv', 'extractors_beta.tsv')
        before = {name: (ROOT/name).read_bytes() for name in names}
        build.build_channels()
        self.assertEqual({name: (ROOT/name).read_bytes() for name in names}, before)


class AniarsivTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        cls.json = json
        fields = next((line.split('\t') for line in (ROOT/'repo.tsv').read_text().splitlines()[1:] if line.split('\t')[0] == 'aniarsiv'), None)
        if fields is None: raise unittest.SkipTest('AniArşiv disabled or removed')
        archive = ROOT/fields[7]
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == fields[8]
        sys.path.insert(0, str(archive))
        cls.p = importlib.import_module(f'zeroext_{fields[0]}_v{fields[1]}')

    def ctx(self, pages):
        return FakeContext({(k if k.startswith('https://') else self.p.BASE_URL+k):self.json.dumps(v) for k,v in pages.items()})

    def test_sdk4_episode(self):
        ctx = self.ctx({'/api/anime/sample': {'baslik':'Sample','yil':2025,'bolumler':[{'slug':'sample-12-bolum','index':12}]}, '/api/bolum/sample-12-bolum':{'links':[{'url':'https://example.com/test.mp4'}]}})
        rows = self.p.find_sources(ctx, dict(media_type='tv',season=1,episode=12,title='Sample',year=2025))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['language'],'unknown')

    def test_sdk4_wrong_identity(self):
        ctx = self.ctx({'/api/anime/sample': {'baslik':'Other','bolumler':[{'slug':'sample-12-bolum','index':12}]}})
        self.assertEqual(self.p.find_sources(ctx,dict(media_type='tv',season=1,episode=12,title='Sample')),[])
        self.assertEqual(len(ctx.calls),1)

    def test_sdk4_no_season_or_language_guess(self):
        ctx = self.ctx({})
        item = dict(media_type='tv',season=2,episode=12,title='Sample')
        self.assertEqual(self.p.find_sources(ctx,item),[])
        self.assertEqual(self.p.find_sources(ctx,dict(item,season=1,preferred_language='tr-dub')),[])
        self.assertFalse(ctx.calls)

    def test_catalog_only_anime(self):
        ctx = self.ctx({'/api/animes?sirala=yil_desc&page=1&limit=24':{'items':[{'baslik':'Sample','slug':'sample','cover_image':'https://example.com/a.jpg'}]}, '/api/animes?sirala=yil_desc&page=2&limit=24':{'items':[]}})
        self.assertEqual(build.inspect_source(ROOT/'plugins/aniarsiv.py')[1], ['sonbolumler', 'animeler'])
        result = self.p.get_animes(ctx)
        self.assertEqual(result['items'][0]['path'], '/anime/sample')
        self.assertEqual(result['items'][0]['poster'], 'https://example.com/a.jpg')
        self.assertTrue(result['next'])
        self.assertFalse(self.p.get_animes(ctx,2)['next'])
        self.assertEqual(ctx.calls[0][1]['operation'], 'catalog')

    def test_search_encoding(self):
        ctx = self.ctx({'/api/animes?q=A+B%26C':{'items':[{'baslik':'Sample','slug':'sample'}]}})
        self.assertEqual(self.p.search(ctx,'A B&C')['items'][0]['kind'],'series')
        self.assertFalse(self.p.search(ctx,'')['next'])

    def test_details(self):
        ctx = self.ctx({'/api/anime/sample':{'baslik':'Sample','bolumler':[{'slug':'sample-2','index':2},{'slug':'sample-1','index':1},{'slug':'sample-1','index':1}]}})
        result = self.p.get_details(ctx,'/anime/sample')
        self.assertEqual([e['number'] for e in result['episodes']],[1,2])
        self.assertEqual(result['episodes'][0]['path'],'/bolum/sample-1')
        self.assertEqual(result['episodes'][0]['season'],1)
        self.assertTrue(result['complete'])

    def test_cdn_preferred(self):
        ctx = self.ctx({'/api/bolum/sample-1':{'cdn_video':{'video_url':'https://example.com/video.mp4'},'links':[{'url':'https://tau-video.xyz/embed/sample'}]}})
        result = self.p.resolve(ctx,'/bolum/sample-1')
        self.assertEqual(result['mimeType'],'video/mp4')
        self.assertEqual(result['headers']['Referer'],self.p.BASE_URL+'/')
        self.assertEqual(result['headers'],result['manifestHeaders'])
        self.assertEqual(len(ctx.calls),1)

    def test_tau_quality_and_referer(self):
        ctx = self.ctx({'/api/bolum/sample-1':{'cdn_video':{'is_short':True,'video_url':'https://example.com/preview.mp4'},'links':[{'url':'https://tau-video.xyz/embed/sample'}]},'https://tau-video.xyz/api/video/sample':{'urls':[{'url':'https://example.com/720.mp4','label':'720p'},{'url':'https://example.com/1080.m3u8','label':'1080p'}]}})
        result = self.p.resolve(ctx,'/bolum/sample-1')
        self.assertEqual(result['url'],'https://example.com/1080.m3u8')
        self.assertEqual(result['mimeType'],'application/x-mpegURL')
        self.assertEqual(result['headers']['Referer'],'https://tau-video.xyz/embed/sample')

    def test_direct_hls_and_unsupported_embed(self):
        ctx = self.ctx({'/api/bolum/sample-1':{'links':[{'url':'https://example.com/embed/x'},{'url':'https://example.com/live.m3u8?token=fixture'}]}})
        self.assertEqual(self.p.resolve(ctx,'/bolum/sample-1')['mimeType'],'application/x-mpegURL')
        with self.assertRaises(ValueError):
            self.p.resolve(self.ctx({'/api/bolum/sample-1':{'links':[{'url':'https://example.com/embed/x'}]}}),'/bolum/sample-1')

    def test_401_stops(self):
        ctx = self.ctx({})
        def get(url, **kw):
            ctx.calls.append((url,kw))
            return SimpleNamespace(url=url,body='{}',status_code=401)
        ctx.get = get
        with self.assertRaisesRegex(ValueError,'401'):
            self.p.resolve(ctx,'/bolum/sample-1')
        self.assertEqual(len(ctx.calls),1)

    def test_bad_path(self):
        ctx=self.ctx({})
        with self.assertRaises(ValueError): self.p.resolve(ctx,'/bolum/../secret')
        self.assertFalse(ctx.calls)

class DiziYouSdk4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fields = next(line.split("\t") for line in (ROOT / "repo.tsv").read_text().splitlines()[1:] if line.startswith("diziyou\t"))
        path = ROOT / fields[7]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == fields[8]
        sys.path.insert(0, str(path))
        cls.p = importlib.import_module(f"zeroext_diziyou_v{fields[1]}")

    def item(self, **kw):
        return dict(dict(media_type="tv", original_title="Sample", title="Ornek", season=2, episode=9), **kw)

    def page(self, path, title="Sample", episode=9):
        url = self.p.BASE_URL + path
        return f'<link rel="canonical" href="{url}"><h1>{title} 2. Sezon {episode}. Bölüm</h1><iframe id="diziyouPlayer" src="/player/123.html"></iframe><div id="diziyouSelect"><button id="turkceAltyazili"></button></div>'

    def test_android_candidate_priority(self):
        path = "/alternate-2-sezon-9-bolum/"
        url = self.p.BASE_URL + path
        ctx = Sdk4Context({url: self.page(path, "Alternate")})
        rows = self.p.find_sources(ctx, self.item(title_candidates=["Alternate"], slug_candidates=["alternate"], candidate_paths=[path]))
        self.assertEqual([r["language"] for r in rows], ["tr-sub"])
        self.assertEqual([u for u, _ in ctx.calls], [url])

    def test_empty_or_invalid_candidates_fallback(self):
        path = "/sample-2-sezon-9-bolum/"
        url = self.p.BASE_URL + path
        for candidates in (None, [], ["https://example.com/", "/sample-2-sezon-8-bolum/"]):
            with self.subTest(candidates=candidates):
                ctx = Sdk4Context({url: self.page(path)})
                self.assertEqual(len(self.p.find_sources(ctx, self.item(candidate_paths=candidates))), 1)
                self.assertEqual([u for u, _ in ctx.calls], [url])

    def test_wrong_episode_rejected(self):
        path = "/sample-2-sezon-9-bolum/"
        ctx = Sdk4Context({self.p.BASE_URL + path: self.page(path, episode=8), self.p.BASE_URL + "/ornek-2-sezon-9-bolum/": {"status": 404}})
        self.assertEqual(self.p.find_sources(ctx, self.item(candidate_paths=[path])), [])


class JetFilmSdk4Tests(unittest.TestCase):
    def setUp(self):
        from plugins import jetfilmizle
        self.p = jetfilmizle
        self.path = "/film/sample/"
        self.url = self.p.BASE_URL + self.path
        self.item = dict(media_type="movie", tmdb_id=1, title="Sample", year=None)
        self.html = '<h1>Sample</h1><input name="film_id" value="123"><div class="player-sources-group" data-player-group="dublaj"><button class="player-source-btn" data-source-index="0">Fixture</button></div>'

    def test_sdk4_language_and_candidate(self):
        ctx = Sdk4Context({self.url: self.html})
        rows = self.p.find_sources(ctx, dict(self.item, candidate_paths=[self.path], preferred_language="tr-dub"))
        self.assertEqual([r["language"] for r in rows], ["tr-dub"])
        self.assertEqual(len(ctx.calls), 1)

    def test_sdk4_empty_candidates_fallback(self):
        ctx = Sdk4Context({self.url: self.html})
        self.assertEqual(len(self.p.find_sources(ctx, dict(self.item, candidate_paths=[]))), 1)

    def test_sdk4_wrong_title(self):
        ctx = Sdk4Context({self.url: self.html.replace("<h1>Sample", "<h1>Other")})
        self.assertEqual(self.p.find_sources(ctx, self.item), [])

    def test_sdk4_wrong_year(self):
        ctx = Sdk4Context({self.url: '<meta itemprop="datePublished" content="2020">'+self.html,
                           self.p.BASE_URL+"/film/sample-2025/": {"status":404}})
        self.assertEqual(self.p.find_sources(ctx, dict(self.item, year=2025)), [])

    def test_sdk4_wrong_language(self):
        ctx = Sdk4Context({self.url: self.html})
        self.assertEqual(self.p.find_sources(ctx, dict(self.item, preferred_language="tr-sub")), [])


if __name__ == '__main__':
    unittest.main()
