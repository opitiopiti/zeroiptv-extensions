# ZeroIPTV — Python SDK 4 Geliştirici Rehberi

Bu depo ZeroIPTV Android uygulamasının Python eklentilerini ve bağımsız medya çözücülerini (extractor) içerir. SDK 4 ile **katalog TMDB'ye, yayın bulma ve çözümleme Python eklentilerine aittir.** Android tarafında mevcut Xtream tarzı film/dizi/anime arayüzü ve Media3 oynatıcı kullanılır.

Python 3.11 ve BeautifulSoup 4.13.4 hedeflenir. Yalnız erişim ve dağıtım hakkınız bulunan medya kaynaklarını kullanın.

## 1. SDK 4 mimarisi

```text
TMDB → film/dizi/anime kartı, arama, filtreler, detay, sezon, bölüm
     → kullanıcı oynat/indir der
     → Türkçe Altyazı / Türkçe Dublaj seçimi
     → uygun, etkin sağlayıcılara find_sources(ctx, item)
     → seçilen dilde ilk hazır aday + diğer alternatifler
     → resolve_source(ctx, source) / ctx.extract(extractor, source)
     → video URL + mimeType + headers + manifestHeaders + sources + audio + subtitles
     → Android Media3 oynatma veya mevcut indirme kuyruğu
```

- Eklentiler yeni TMDB kataloğu için poster, kategori, film/dizi listesi, sayfa numarası, sezon/bölüm listesi, puan veya açıklama üretmez. Bunlar TMDB'den gelir.
- TMDB ID yalnız uygulamanın katalog/izleme/indirme kimliğidir. Site TMDB ID sunmuyorsa ID'yi URL'ye koymayın. Sitenin başlık, yıl, sezon ve bölüm eşlemesini Python'da yapın.
- Eklenti, kullanıcının açtığı **tek film veya tek bölüm** için kaynak adayları döndürür. Bütün sezonları, bütün dizileri veya site kataloğunu taramayın. Dizi/Anime aynı TV bölüm sözleşmesini kullanır; anime filmi `media_type="movie"` olur.
- Android kaynak keşfini uygun sağlayıcılarda paralel başlatır (HTTP motorunda sınırlı eşzamanlılık vardır). Seçilen dilde ilk aday hazır olduğunda çözümlemesi başlayabilir. Diğer sağlayıcılardan gelen alternatifler kullanılabilir kalır.
- Oynatma başarısız olur veya sürekli/tekrarlayan donma oluşursa Android aynı dilde sıradaki adayı dener. Uygun olduğunda son izleme konumundan devam eder. Diğer dil **otomatik seçilmez**.
- Gerçek medya isteğinde başarılı bir HTTP yanıtı ve oynatılabilir video gerekir. HTML hata sayfasının HTTP 200 dönmesi yeterli değildir. İndirme işlemi de Android'e aittir.
- Katalog görüntüleme ile Premium yayın/indirme yetkileri Android tarafından yönetilir. Eklenti içinde üyelik bilgisi veya Xtream kimlik bilgisi istemeyin.
- TMDB katalog dilinin (örneğin `tr-TR`, `en-US`) yayın diliyle ilgisi yoktur.

## 2. Depo düzeni

```text
zeroiptv-extensions/
├── plugins/             # Her sağlayıcı için tek .py dosyası
│   ├── dizibox.py       # SDK 4 + geçiş dönemi SDK 3 uyumu
│   └── ...
├── extractors/          # Her bağımsız çözücü için tek .py
├── common/              # İsteğe bağlı ortak Python yardımcıları
├── packages/            # build.py tarafından üretilen ZIP paketleri
├── repo.tsv             # Stable eklenti indeksi
├── repo_beta.tsv        # Beta eklenti indeksi
├── extractors.tsv       # Stable extractor indeksi
├── extractors_beta.tsv  # Beta extractor indeksi
├── build.py
├── requirements.txt
└── .github/workflows/
```

Güncel SDK4 geçiş paketleri (yayımlama durumu GitHub indeksinden doğrulanmalıdır):

| Sağlayıcı | Sürüm | Tür | Eşleşme yöntemi |
|---|---:|---|---|
| DiziBox | 16 | Dizi | Merkezi bölüm URL şablonları |
| DiziYou | 2 | Dizi | Merkezi bölüm URL şablonu |
| JetFilmizle | 10 | Film | Merkezi film URL şablonları |
| AniArşiv | 7 | Anime | JSON API, anime ve bölüm kimliği |

Eski SDK3 fonksiyonları mevcut oldukları yerlerde korunur. Diğer sağlayıcıların indekste görünmesi SDK4 desteği anlamına gelmez. Extractor sözleşmesi değişmemiştir.

## 3. Metadata ve fonksiyon sözleşmesi

Her sağlayıcı için `plugins/<id>.py` dosyası açın. Üst düzey literal metadata:

```python
ID = "ornek_site"                 # dosya adıyla aynı, kalıcı
NAME = "Örnek Site"
VERSION = 1                       # her paket değişiminde artır
TYPE = "series"                   # series / movie / mixed
BASE_URL = "https://example.com"  # HTTPS origin; yol veya sonda / yok
PREVIOUS_HOSTS = ()                # eski hostlar, protokolsüz
ENABLED = True
CHANNEL = "beta"                   # isteğe bağlı: beta veya stable
```

- ID küçük ASCII harfle başlar, küçük harf/rakam/alt çizgi kullanır; en fazla 50 karakter. VERSION pozitif tam sayı, 2147483647'den küçüktür. NAME 1–100 karakterdir. BASE_URL kullanıcı bilgisi, port, yol, sorgu veya fragment içermemelidir.
- TYPE içerik türünü ifade eder, medya formatını değil. `series`: dizi/bölümlü anime; `movie`: film; `mixed`: ikisi. Yalnız gerçekten desteklenen içerikleri işleyin; örneğin sağlayıcı anime sunmuyorsa anime isteğine `[]` dönebilir.
- SDK 4 için zorunlu giriş `find_sources(ctx, item)` fonksiyonudur. `resolve_source(ctx, source)` isteğe bağlıdır. Yoksa runtime doğrudan `ctx.extract(source["extractor"], source)` çağırır.
- İki fonksiyon da üst düzey normal `def` ve iki konumsal parametre almalıdır. `async def`, dinamik alias, decorator ile değiştirme veya import sırasında ağ isteği kullanmayın.
- Yeni SDK 4 eklentisinde `get_home`, `get_series`, `get_movies`, `get_animes`, `search`, `get_details`, `get_sources`, `resolve` zorunlu değildir. Geçiş döneminde bunlar yalnız gerçek SDK 3 uyumu gerekiyorsa tutulabilir (bkz. bölüm 11).
- Domain değişiminde ID sabit kalır; BASE_URL ve PREVIOUS_HOSTS değişir, VERSION artırılır.
- Eklentinin yardımcı fonksiyonları aynı dosyada veya `common/` içinde bulunabilir. Örneğin `from .common.utils import absolute_https`. Diğer eklentileri doğrudan import etmeyin. Common kodu değişirse etkilenen tüm eklenti sürümlerini artırın.

## 4. Android'den gelen istek — `find_sources(ctx, item)`

Python'da `item` bir sözlüktür. Bir film veya bir bölüm bilgisi taşır. Aşağıdaki kimlik ve değerler temsili test verileridir.

```python
# Dizi isteği:
item = {
    "tmdb_id": 12345,
    "media_type": "tv",
    "title": "Örnek Dizi",           # uygulamanın katalog dilindeki ad
    "original_title": "Sample Series",
    "year": 2025,                    # dizinin ilk yayın yılı
    "is_anime": False,
    "language": "tr-TR",             # katalog dili
    "preferred_language": "tr-sub",  # seçilen yayın dili
    "season": 2,
    "episode": 9,
    "episode_title": "9. Bölüm",
}

# Film isteği:
movie = {
    "tmdb_id": 67890, "media_type": "movie",
    "title": "Örnek Film", "original_title": "Sample Film",
    "year": 2024, "is_anime": False,
    "language": "en-US", "preferred_language": "tr-dub",
}
```

| Alan | Tip | Anlamı |
|---|---|---|
| `tmdb_id` | int | Pozitif TMDB katalog kimliği |
| `media_type` | str | `tv` veya `movie` |
| `title`, `original_title` | str | Yerelleştirilmiş/orijinal başlık |
| `title_candidates` | list[str], isteğe bağlı | Android başlık adayları |
| `slug_candidates` | list[str], isteğe bağlı | Android URL kimliği adayları |
| `candidate_paths` | list[str], isteğe bağlı | Runtime tarafından üretilen relatif yollar |
| `year` | int veya None | Varsa filmin veya dizinin başlangıç yılı |
| `is_anime` | bool | Anime olup olmadığı |
| `language` | str | TMDB katalog dili |
| `preferred_language` | str, isteğe bağlı | `tr-sub` veya `tr-dub` |
| `season`, `episode` | int | TV için zorunlu; sezon ≥ 0, bölüm ≥ 1 |
| `episode_title` | str | TV bölümü başlığı |

Film isteğinde sezon/bölüm alanları yoktur. TMDB ID'yi siteye zorla göndermeyin; doğrulanmış bir eşleme tablosu varsa yerel kimlik olarak kullanabilirsiniz. Tercih alanı verilmediyse her iki doğrulanmış Türkçe yayın türü döndürülebilir. Geçerli olmayan bir tercih varsa açık hata verin.

### 4.1. Android merkezi URL motoru

Yeni Android sürümü başlık ve slug adaylarını merkezi olarak üretir. Python runtime, eklentinin bildirdiği şablonları genişletir ve `candidate_paths` alanını `find_sources` fonksiyonuna iletir. Eklenti kendi sitesinin URL biçimini tanımlar; gerçek içerik doğrulaması yine eklentiye aittir.

```python
# DiziBox v16
EPISODE_PATTERNS = (
    "/{slug}-{season}-sezon-{episode}-bolum-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum-hd-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum-full-izle/",
    "/{slug}-{season}-sezon-{episode}-bolum/",
)

# DiziYou v2 (ayrı eklenti dosyasında)
EPISODE_PATTERNS = (
    "/{slug}-{season}-sezon-{episode}-bolum/",
)

# JetFilmizle v10 (ayrı eklenti dosyasında)
MOVIE_PATTERNS = ("/film/{slug}/", "/film/{slug}-{year}/")
```

- Şablonlar üst düzey list veya tuple olmalıdır. TV şablonunda `{slug}`, `{season}`, `{episode}` zorunludur; film şablonunda `{slug}` zorunlu, sezon ve bölüm yasaktır. `{year}` isteğe bağlıdır.
- Sayısal alanlarda `:02d`, `:03d`, `:04d` desteklenir. Yıl bilinmiyorsa yıl gerektiren şablon atlanır.
- Şablonlar siteye göre relatif yollardır; tam URL, query, fragment ve üst dizine geçiş kullanılmaz. Şablon uzunluğu en fazla 240 karakterdir.
- Runtime en fazla 12 şablon, 32 slug ve 192 benzersiz yol üretir. Slug önceliğini korur ve her slug için şablonları sırayla genişletir. Bu sınırlar HTTP isteklerinin otomatik olarak 192 olması gerektiği anlamına gelmez.
- Geçerli adaylar üretildiğinde runtime `template_aware=True` bildirir. Android eski başlık başına tekrar çağrı akışına güvenmez; eklenti gereken adayları tek `find_sources` çağrısında değerlendirmelidir.
- `candidate_paths` yoksa, boşsa veya geçersizse eski Android sürümleri için sınırlı yerel aday üretimi korunmalıdır. Adayları siteye özgü izinli yollarla doğrulayın. İlk kesin eşleşmede durun.
- HTTP 200 tek başına yeterli değildir. Başlık, sezon, bölüm, mevcut yıl kanıtı, canonical/OG ve yönlendirme kontrollerini sağlayıcıya göre uygulayın. Orijinal oynatma URL'sini normalleştirme uğruna değiştirmeyin.

### 4.2. AniArşiv v7 — sezon içermeyen anime yolları

AniArşiv'in kullanıcı arayüzündeki bölüm adresi `/#/izle/<anime-slug>-<episode>-bolum` biçimindedir. Fragment HTTP isteğinde sunucuya gönderilmez. Mevcut JSON API akışı korunur: `/api/anime/<slug>` ile anime kimliği ve bölüm listesi doğrulanır, yalnız eşleşen bölüm için `/api/bolum/<episode-slug>` kullanılır.

Android TV şablonu sezon alanını zorunlu tuttuğundan AniArşiv `EPISODE_PATTERNS` tanımlamaz; başlık ve slug adaylarını doğrudan işler. v7 yalnız sezon 1'i destekler; sezon ofseti tahmin edilmez. API kaynak dilini doğrulamadığı için açık `tr-sub` veya `tr-dub` tercihinde boş liste döner. Tercih yoksa eski `unknown` kaynakları dönebilir; bu kaynaklar SDK4 Türkçe dil seçimi için uygun değildir. Dolayısıyla SDK4 fonksiyonunun bulunması, AniArşiv'in mevcut iki dil seçeneğiyle oynatılabildiğini garanti etmez.

### 4.3. Sağlayıcıya özgü kurallar

DiziBox ve DiziYou bölüm kimliğini doğrular. JetFilmizle film başlığı ve mevcut açık yıl bilgilerini kontrol eder; yerli Türkçe kaynaklar v10'da `tr-dub` kategorisine eşlenir, SDK3 yerli kategorisi korunur. Yıl kanıtı bulunmadığında aynı adlı yapımların kesin ayrımı garanti edilmez. Şüpheli eşleşmeleri reddedin; doğrulanmamış site yolları veya dil bilgisi uydurmayın.

## 5. Kaynak keşfi ve kesin yayın dili

`find_sources(ctx, item)` en fazla 100 kaynak içeren Python `list[dict]` döndürür. Kaynak bulunamadıysa `[]`; ağ/erişim hatasıysa açık istisna. Tek kaynağa çözümlemeden önce bütün embed seçeneklerini açmayın.

| Alan | Görevi |
|---|---|
| `name` | Kısa kaynak adı |
| `extractor` | Depodaki geçerli extractor ID'si |
| `url` | Çözülecek embed/kaynak veya gerçek HTTPS medya adresi |
| `language` | Kesin olarak `tr-sub` (Türkçe Altyazı) / `tr-dub` (Türkçe Dublaj) |
| `key` | Sağlayıcı içindeki benzersiz, sürümler/bölümler arasında mümkün olduğunca sabit alternatif kimliği |
| `referer` | Gerekiyorsa gerçek kaynak sayfası |
| diğer alanlar | Eklentinin resolve_source için ihtiyaç duyduğu doğrulanmış payload |

Genel `sub`, `dub`, `local`, `unknown` SDK 4 Türkçe katalog sonuçlarında yeterli değildir. Türkçe olduğu kesinleşmeyen adayları döndürmeyin. Farklı dil kaynakları tek kayda birleştirilmez. Dil tercihi varsa eklentide erken filtreleyin; Android de aynı kurala göre filtre uygular.

Örnek, yalnız sözleşmeyi gösteren **sentetik** bir SDK4 eklentisi:

```python
ID = "ornek_site"
NAME = "Örnek Site"
VERSION = 1
TYPE = "series"
BASE_URL = "https://example.com"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "beta"

def find_sources(ctx, item):
    if item["media_type"] != "tv":
        return []
    # Yetkili sisteminizden tam başlık/yıl/sezon/bölüm eşleşmesi alın.
    # Aşağıdaki örnek kaynaksız bir fixture; gerçek URL uydurmayın.
    matched_sources = []
    preferred = item.get("preferred_language")
    if preferred is not None and preferred not in ("tr-sub", "tr-dub"):
        raise ValueError("Geçersiz yayın dili")
    candidates = []
    for source in matched_sources:
        language = source["language"]
        if language not in ("tr-sub", "tr-dub"):
            continue
        if preferred is not None and language != preferred:
            continue
        candidates.append({
            "name": source["name"],
            "extractor": source["extractor"],
            "url": source["url"],
            "language": language,
            "key": source["key"],
            "referer": source["referer"],
        })
    return candidates[:100]

def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
```

Bir kaynak kaydı şu biçimde olabilir (örnek URL gerçek medya değildir):

```python
{
    "name": "Örnek Kaynak",
    "extractor": "direct",
    "url": "https://example.com/authorized/master.m3u8",
    "language": "tr-sub",
    "key": "direct:tr-sub:main",
    "referer": "https://example.com/authorized/",
}
```

Aynı sağlayıcı ve dil için iki alternatifin key'i farklı olmalıdır. Key içine geçici token, sorgu imzası, zaman damgası veya rastgele değer koymayın. Android sağlayıcı ID'si, extractor, dil ve key birleşimiyle tekilleştirir. Oynatıcı hatasında denenmiş kaynağı tekrar döngüye sokmaz.

`resolve_source` yalnız verilen adayı çözer; kendi içinde farklı dile veya başka bölüme geçmez. Kaynak sayfası başka bir bölüme yönlendirildiyse veya dil kanıtı seçilen dille çelişiyorsa hata üretir. Geçici medya URL'leri kalıcı katalog cache'ine yazılmaz.

## 6. Extractor sözleşmesi (SDK 3 ile aynı)

Bağımsız çözücü: `extractors/<id>.py`. Zorunlu üst düzey literal metadata: ID, VERSION, ENABLED. CHANNEL isteğe bağlıdır. TYPE/NAME/BASE_URL extractor için zorunlu değildir.

```python
ID = "ornek_medya"
VERSION = 1
ENABLED = True
CHANNEL = "beta"

from urllib.parse import urlsplit

def resolve(ctx, source):
    url = source["url"]
    # Bu örnek yalnız izinli doğrudan HLS URL'sini kabul eder.
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("Geçersiz medya adresi")
    if not parts.path.lower().endswith(".m3u8"):
        raise ValueError("HLS kaynağı gerekli")
    headers = {"Accept": "*/*"}
    if source.get("referer"):
        headers["Referer"] = source["referer"]
    response = ctx.get(url, headers=headers, operation="extractor")
    if not response.body.lstrip("\ufeff \r\n\t").startswith("#EXTM3U"):
        raise ValueError("Geçerli HLS manifesti değil")
    return {
        "url": response.url,
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": dict(headers),
        "headers": dict(headers),
        "subtitles": [],
    }
```

Gerçek sitede gerekli olan, yetkili HTML/API'den doğrulanmış oynatılabilir medya adresini ve gerçek başlıkları almaktır. Geçerli erişim yoksa açık hata verin; Android'e HTML, login veya hata sayfası URL'si döndürmeyin. Yeni extractor kimliği Android koduna sabit olarak eklenmez. Uygulama gerektiğinde ilgili ZIP paketini indirir ve SHA-256 doğrular.

### 6.1. Worker üzerinden merkezi extractor çözümleme

Yetkili medya kaynakları için mevcut Worker API kullanılır:

`https://zeroiptv-xtream.zeroipday.workers.dev/api/extractor/resolve`

Akış: Android Python extractor → Worker → Xtream (8081) → mevcut VPS çözümleme katmanı → JSON. Medya trafiği yalnız kaynak doğrudan istemci erişimine izin veriyorsa Android üzerinden yürür. IP veya oturuma bağlı erişim belirteçleri varsa doğrudan oynatma garanti edilmez; kaynak erişim kurallarını koruyun.

| Python extractor ID | API extractor parametresi |
|---|---|
| `hlszone` | `hlszone` |
| `dizibal_player` | `dizibal` |

Plugin içindeki `extractor` alanı Python ID'sini kullanır. API adı farklı olabilir; ID değiştirilmez. DiziBal için `plugins/dizibal.py` yönlendirmesi aynı kalır. `extractors/dizibal_player.py` Worker geçişi için VERSION 2 (önceden yayımlandıysa daha büyük sürüm) kullanır.

```python
from urllib.parse import urlencode

# API_NAME, sunucuda kayıtlı ve doğrulanmış extractor adıdır.
query = urlencode({"extractor": API_NAME, "url": player_url})
response = ctx.get(
    API_URL + "?" + query,
    headers={"Accept": "application/json"},
    operation="extractor",
    raise_for_status=False,
)
```

`API_URL` yukarıdaki sabit Worker adresidir. Üretimde uygulamanın mevcut yetkilendirmesi kullanılır; test amaçlı `zero_iptv` parametresi eklenmez. HTTP 200, geçerli JSON, `success=true` ve en az bir geçerli HTTPS video kaynağı zorunludur. Yeni API adı uydurulmaz. VPS desteği önce doğrulanır.

JSON sözleşmesi (temsili, yetkili örnek):

```json
{
  "success": true,
  "extractor": "dizibal",
  "type": "hls",
  "sources": [{"url": "https://example.com/video.m3u8", "quality": "720p", "audio_group": "group_aud"}],
  "audio": [{"url": "https://example.com/audio.m3u8", "language": "tr", "name": "Türkçe", "group_id": "group_aud", "default": true}],
  "subtitles": [],
  "headers": {},
  "manifestHeaders": {}
}
```

Python sonucu `url`, `mimeType`, `headers`, `manifestHeaders`, `sources`, `audio`, `subtitles` alanlarını taşır. Video URL ilk geçerli kaynaktan alınır; varyant metadata ve ses grup kimlikleri korunur. Ses/altyazı etiketi `name` veya `label` üzerinden alınır. Altyazı MIME bilgisi varsa korunur; SRT/VTT biçimi doğrulanır. Boş altyazı listesi geçerlidir. Başlıklar API'den alınır; eksik başlıkların gerçek oynatma için yeterli olduğu varsayılmaz. Token ve hassas URL'ler loglanmaz.

### 6.2. Merkezi dil normalizasyonu — planlanan Android güncellemesi

Her extractor içinde uzun ISO dil sözlüğü yazılmayacak. Python dil kodunu kaybetmeden aktarır:

```python
def _normalize_language(language):
    return str(language or "und").strip().lower().replace("_", "-") or "und"
```

Android tarafında ISO 639 dönüşümü merkezi olarak yapılacaktır (`tur` → `tr`, `eng` → `en`, `kor` → `ko`); bölge ve yazı sistemi bilgileri korunmalıdır. İki harfli karşılığı olmayan geçerli kodlar silinmez. Bilinmeyen dil `und` olarak kalır. Bu güncelleme henüz doğrulanmış değildir; eski Android sürümlerinde üç harfli kodların doğru seçildiği varsayılmaz. Kaynak keşfindeki `tr-sub` / `tr-dub` kategorileri ile gerçek ses/altyazı dil kodları farklı alanlardır.

## 7. Medya, VTT ve SRT sözleşmesi

Extractor veya eklenti oynatılabilir bir Python sözlüğü döndürür. Video ya da altyazı dosyalarını Python'da indirmeyin; bunları Android oynatma/indirme motoruna teslim edin.

```python
return {
    "url": "https://example.com/authorized/master.m3u8",
    "mimeType": "application/x-mpegURL",
    "manifestHeaders": {"Accept": "*/*"},
    "headers": {"Accept": "*/*"},
    "subtitles": [
        {
            "url": "https://example.com/authorized/tr.vtt",
            "language": "tr",
            "label": "Türkçe",
            "mimeType": "text/vtt",
        },
        {
            "url": "https://example.com/authorized/tr.srt",
            "language": "tr",
            "label": "Türkçe",
            "mimeType": "application/x-subrip",
        },
    ],
}
```

Bu örnekteki iki altyazı yalnız formatları gösterir; gerçek kaynakta mevcut olan, seçilen videoya ait doğrulanmış altyazılar döndürülür.

| Alan | Açıklama |
|---|---|
| `url` | Oynatılabilir tam HTTPS URL; zorunlu |
| `mimeType` | HLS: `application/x-mpegURL`, MP4: `video/mp4`, DASH: `application/dash+xml`; bilinmiyorsa Android otomatik algılayabilir |
| `manifestHeaders` | İlk manifest isteği için başlıklar |
| `headers` | Alt manifest, segment ve diğer medya isteklerinin başlıkları |
| `subtitles` | En fazla 50 altyazı kaydı; yoksa `[]` |
| altyazı `url` | Gerçek VTT/SRT HTTPS adresi |
| altyazı `language` | Türkçe için `tr` |
| altyazı `label` | Örneğin Türkçe |
| altyazı `mimeType` | VTT: `text/vtt`, SRT: `application/x-subrip` |

Eğer altyazı bilgisi sağlayıcının kendi API'sinden keşfedilmiş ve kullanılan extractor harici altyazı döndürmüyorsa, seçilen kaynağın doğrulanmış altyazı listesini `resolve_source` içinde medya sonucuyla birleştirin. Var olan `direct` extractor payload'daki altyazıyı otomatik kopyalamaz.

```python
def resolve_source(ctx, source):
    media = ctx.extract(source["extractor"], source)
    # verified_subtitles: aynı videoya ait, Python tarafında önceden
    # doğrulanmış tam URL, tr dil etiketi ve MIME bilgisine sahip kayıtlar.
    tracks = list(media.get("subtitles") or []) + list(source.get("verified_subtitles") or [])
    media["subtitles"] = list({t["url"]: t for t in tracks}.values())[:50]
    return media
```

- Altyazı adresini bulma, relatif URL'yi tam URL'ye çevirme ve biçim/dil doğrulaması **Python eklentisi veya extractor** sorumluluğundadır. Android başka sitede altyazı aramaz.
- HLS içine gömülü veya videoya işlenmiş altyazı varsa dış adres gerekmez; `subtitles=[]` dönebilir. Gömülü çoklu ses/altyazı izlerini Media3 işler.
- DiziBox SDK4 seçilen sayfa/oynatıcının açıkça sunduğu Türkçe VTT/SRT track bilgilerini ve extractor'dan gelen Türkçe altyazıları birleştirir; aynı adresi iki kere döndürmez. Bilinmeyen URL veya dil uydurmaz.
- Ayrı ses listesi (`audio`) ve video varyantları (`sources`) yeni oynatma sözleşmesinde kullanılır; kurulu Android sürümünün bunları desteklediği cihaz testiyle doğrulanmalıdır. Ayrı altyazı HTTP başlık alanı için destek varsaymayın.
- `tr-sub` seçimi yabancı ses/Türkçe altyazıyı, `tr-dub` Türkçe ses/altyazı kapalı tercihini oynatıcıya iletir. Başlangıç iz tercihleri kaynağın gerçek etiketlerine bağlıdır; dil doğruluğu eklentinin sorumluluğundadır.
- Sezonu indirmede dil bir kez seçilir; Android yayınlanmış her bölüm için ayrı `find_sources` çağrısı yapar. Gerektiğinde farklı sağlayıcının aynı dildeki kaynağı denenir. Henüz yayınlanmamış bölüm kilidi TMDB tarihine göre Android'dedir.

## 8. HTTP ve çalışma kuralları

Ağ erişimi için yalnız SDK bağlamı kullanılmalıdır:

```python
from bs4 import BeautifulSoup

response = ctx.get(BASE_URL + "/authorized/", operation="sources",
                   raise_for_status=False)
if response.status_code in (404, 410):
    # Kaynak gerçekten yoksa [] dönün.
    pass
elif response.status_code != 200:
    raise ValueError(f"HTTP {response.status_code}")
else:
    doc = BeautifulSoup(response.body, "html.parser")
```

```python
response = ctx.post(BASE_URL + "/api/query", json={"id": "fixture"}, operation="extractor")
payload = response.json()
response = ctx.request("HEAD", "https://example.com/authorized/media.mp4", raise_for_status=False)
```

- `ctx.get(url, referer=None, headers=None, operation="catalog", **kwargs)`; `ctx.post` aynı parametrelerle; `ctx.request(method, url, referer=None, headers=None, operation="catalog", data=None, json=None, cookies=True, raise_for_status=True)`.
- GET, HEAD, POST, PUT, DELETE, OPTIONS desteklenir. `data` form sözlüğü/çift listesi/UTF-8 metin; `json` JSON gövdesi. Birlikte kullanılmaz.
- Yanıt: `body`, `text`, `url`, `content_type`, `status_code`, `headers` (ad → değer listesi), `json()`. 404/410 temiz yok sonucu olabilir. 401/403, 429, 5xx veya ağ hataları geçerli video olarak kabul edilmez.
- Motor HTTPS, TLS doğrulaması, 443, yerel adres kontrolü, 3 eşzamanlı istek, boyut/zaman aşımı ve yönlendirme sınırları uygular. Python'da doğrudan requests/urllib HTTP, WebSocket, tarayıcı JavaScript yürütme veya yeni yerel kütüphane kullanmayın.
- Özel API başlıkları geçerli HTTP kuralları ile kullanılabilir. Host, Connection, Content-Length, Accept-Encoding gibi taşıma başlıkları motor tarafından yönetilir. Farklı origin'e otomatik yönlendirmede özel başlıklar aktarılmaz. Çerez oturumu tek Python işlemiyle sınırlıdır, başka eklentiye aktarılmaz.
- Media3 medya başlıkları ayrı izin listesine tabidir: Accept, Accept-Language, User-Agent, Referer, Origin, Sec-CH-UA, Sec-CH-UA-Mobile, Sec-CH-UA-Platform, Sec-Fetch-Dest, Sec-Fetch-Mode, Sec-Fetch-Site. API Authorization/Cookie başlıklarının otomatik medya desteği yoktur.
- Başlıkları Python'da gerçek değerleriyle üretin. Android özel şablonları kendiliğinden çözmez.
- `ctx.log(...)` veya `print(...)` tanı için kullanılabilir. Android Studio Logcat: `tag:ZeroExtensions`. Hassas URL sorguları, erişim belirteçleri ve çerezleri paylaşmadan önce maskeleyin.
- Sonsuz döngü, site çapında tarama, sınırsız thread veya tekrar deneme kullanmayın. Uygulama açılışında oynatma tetiklemeyin.

## 9. Stable, Beta, sürüm ve yayınlama

`CHANNEL = "beta"` ile yeni paket önce Beta kanalına alınabilir. Test tamamlanınca sadece CHANNEL satırını `"stable"` yapın; bu satır ZIP'e girmez ve içeriği değişmediyse VERSION aynı kalabilir. CHANNEL belirtilmezse yeni/değişen paket Beta'da, değişmeyen Stable paket Stable'da kalır. Beta indeksinde tüm etkin kaynaklar yer alır. Güncel geçiş paketleri stable olarak tanımlanmıştır; gerçek yayımlama durumunu build sonrası indekslerden doğrulayın.

- Aynı VERSION ile farklı ZIP yayımlanamaz. Kod/metadata değişiminde VERSION artırın.
- Geri dönüş için eski kaynak kodunu daha büyük VERSION ile tekrar paketleyin. VERSION düşürülmez.
- `ENABLED = False` veya dosyanın silinmesi her iki kanaldan kaynağı kaldırır.
- Mevcut dört indeksi ve işaret ettikleri ZIP'leri koruyun; elle hash/indeks yazmayın. Build kullanılmayan paketleri temizler.
- Common değişirse tüm ilgili paketlerin sürümlerini artırın. Diğer plugin/extractor paketlerini gereksiz yere değiştirmeyin.

Windows PowerShell / diğer işletim sistemlerinde proje kökünde:

```bash
python -m pip install -r requirements.txt
python build.py
```

GitHub Actions → **ZeroIPTV Eklentilerini Paketle** → **Run workflow** aynı işlemler için dört indeks ve paket bütünlüğünü doğrular; çevrimdışı unittest adımı kaldırılmıştır. Yerel build yapıldıysa değişen kaynak, README, indeksler ve paketleri aynı commit'te gönderin. Workflow için repo yazma izni gerekir. Kanal/eklenti değişikliğini uygulamanın güncelleme kontrolü ile deneyin. Normal eklenti güncellemesinde yeniden APK derlemek gerekmez; SDK 4 özelliği için SDK 4 Android sürümü gereklidir.

### İndeks ve ZIP uyumluluğu

SDK 4 uygulaması **mevcut repo biçimini** kullanır. İlk satırı yanlışlıkla `ZEROIPTV-PYTHON-4` olarak değiştirmeyin.

| İndeks | İlk satır | TAB ayrımlı alanlar |
|---|---|---|
| repo.tsv / repo_beta.tsv | ZEROIPTV-PYTHON-3 | ID, VERSION, NAME, TYPE, BASE_URL, PREVIOUS_HOSTS, bölümler, paket, SHA-256 |
| extractors.tsv / extractors_beta.tsv | ZEROIPTV-EXTRACTORS-1 | ID, VERSION, paket, SHA-256 |

SDK 4 katalog-only sağlayıcılarda build TYPE'a göre bölüm alanını üretir: series → diziler,animeler; movie → filmler; mixed → diziler,filmler,animeler. Bunlar eski feed listeleri değil, mevcut indeksin içerik türü işaretleridir. Gerçek kapsam `find_sources` içinde kontrol edilir.

- Plugin: `packages/<id>-<version>.zip` → `zeroext_<id>_v<version>/__init__.py`.
- Extractor: `packages/extractor_<id>-<version>.zip` → `zeroextract_<id>_v<version>/__init__.py`.
- Her indekste en fazla 100 kayıt; plugin ZIP en fazla 100 dosya, dosya başı 500.000 bayt, toplam açılmış boyut 2 MB, ZIP de en fazla 2 MB. Extractor kaynak dosyası 500.000 bayt sınırına tabidir.
- Stable indeks: https://raw.githubusercontent.com/opitiopiti/zeroiptv-extensions/refs/heads/main/repo.tsv
- SHA-256 bütünlük denetimi dijital imza ve güvenli sandbox değildir. Yalnız güvenilen depodan paket kullanın; GitHub erişimlerini ve TLS doğrulamasını koruyun.

## 10. Test listesi

Otomatik unittest adımı workflow’dan kaldırılmıştır. Paket ve SHA-256 kontrolleri korunur. İşlevsel doğrulama için aşağıdaki kontrol listesi ve isteğe bağlı yerel fixture testleri kullanılır.

- [ ] Merkezi şablonlar, boş/geçersiz adaylar, eski host fallback ve alternatif URL biçimleri sınandı mı?
- [ ] AniArşiv sezon ve doğrulanmamış dil kısıtları korundu mu?

Her sağlayıcıyı güncellerken gerçek kaynak erişim hakkı bulunan HTML/API örneklerinden hassas bilgileri temizleyip çevrimdışı fixture testleri oluşturun.

- [ ] Film, dizi ve anime kapsamı doğru mu; desteklenmeyen tür `[]` dönüyor mu?
- [ ] Orijinal/yerel isim, noktalama, yıl, sezon ve bölüm eşleşmesi doğru mu?
- [ ] Yanlış bölüm yönlendirmesi, aynı adlı yanlış yapım ve HTTP 200 hata sayfası reddediliyor mu?
- [ ] `preferred_language=tr-sub` yalnız Türkçe altyazı; `tr-dub` yalnız Türkçe dublaj getiriyor mu?
- [ ] Dil bilinmiyorsa tahmin yapılmıyor mu? Birden fazla alternatifin key'i benzersiz mi?
- [ ] Keşif yalnız gereken sayfayı alıyor mu, seçilen tek extractor çözülüyor mu?
- [ ] Başlıklar, MIME, VTT/SRT adresleri ve Türkçe dil etiketi doğru mu?
- [ ] Hata sırasında boş listeyle yanlış kaynak yok sonucu karıştırılmıyor mu?
- [ ] Build iki kez aynı SHA-256 sonucunu veriyor mu; sürüm ve iki kanal tutarlı mı?
- [ ] Android'de iki dil seçimi, aynı dilde otomatik kaynak değişimi, kaldığı saniyeden devam, film/tek bölüm/sezon indir, çevrimdışı altyazı gerçekten çalışıyor mu?

Çevrimdışı fixture başarısı gerçek sitenin güncel HTML'sini ve gerçek cihazda oynatmayı garanti etmez. Bu sürümün testleri sentetik verilerdir; canlı site veya gerçek abonelik akışı ayrı doğrulanmalıdır.

## 11. SDK 3'ten geçiş — yalnız geriye uyumluluk için

DiziBox, JetFilmizle ve AniArşiv mevcut SDK3 fonksiyonlarını korur. Yeni SDK 4 sağlayıcıları bunlara ihtiyaç duymaz. Eski feed'leri tutan bir eklenti varsa build, dört feed fonksiyonundan gerçekten bulunanların bölüm listesini üretir ve eski `search(ctx, query)`, `get_details(ctx, path)`, `resolve(ctx, path)` fonksiyonlarını zorunlu tutar.

- `get_home(ctx, page=1)`, `get_series(ctx, page=1)`, `get_movies(ctx, page=1)`, `get_animes(ctx, page=1)` → `{"items": [...], "next": bool}`.
- Eski kart alanları: path, title, poster, label, kind (`series`, `movie`, `episode`).
- `search(ctx, query)` aynı kart sözleşmesini kullanır.
- `get_details(ctx, path)` → path, title, poster, plot, episodes, complete; episode öğeleri: path, title, season, number.
- Legacy `get_sources(ctx, path)` eski seçilebilir kaynak listesidir; `sub`, `dub`, `local`, `unknown` gibi eski kategoriler SDK3 ile uyumludur. Yeni `find_sources` yalnız doğrulanmış Türkçe kaynakları `tr-sub`, `tr-dub` olarak sınıflandırmalıdır; AniArşiv v7 için yukarıdaki dil kısıtı geçerlidir.
- Eski poster başlıkları isteğe bağlı `poster_headers`: Referer (HTTPS, sorgu/fragment yok), User-Agent, Accept, Accept-Language.
- SDK4 katalog-only sağlayıcılar eski SDK3 APK'larında geriye uyumlu değildir. Eski APK desteği gerekiyorsa gerçek eski fonksiyonları tutun veya Beta kanalında test edin. Eski yapının boş sahte fonksiyonlarını sırf uyum için yazmayın.
- SDK4 TMDB ekranı eski plugin katalog fonksiyonlarından veri beklemez. Eski fonksiyonları korumak yeni ekranda eski katalog görünmesi anlamına gelmez.

## 12. Diğer eklentileri AI ile dönüştürme talimatı

Bu README'yi, güncellenecek mevcut plugin Python dosyasını, varsa extractor kodunu ve erişim hakkınız bulunan gerçek HTML/API fixture örneklerini birlikte verin:

> ZeroIPTV SDK 4 sözleşmesine göre mevcut eklentiyi güncelle. TMDB katalog, poster ve sezon/bölüm listesini Android yönetiyor; yalnız find_sources(ctx, item) ve gerekirse resolve_source(ctx, source) ekle. TMDB ID'yi siteye zorla gönderme. Orijinal/yerel başlık, yıl, sezon ve bölüm ile gerçek içerik eşleştir; yanlış eşleşmede kaynak üretme. Siteye özgü doğrudan film/bölüm yolu varsa MOVIE_PATTERNS veya EPISODE_PATTERNS tanımla; Android title_candidates, slug_candidates ve candidate_paths alanlarını kullan, eski host için yerel fallback koru. Sezon içermeyen API tabanlı sağlayıcılarda şablonu zorlamadan kimliği doğrula. Tüm katalog ve sezonu tarama. preferred_language tr-sub/tr-dub seçimini uygula, diğer veya bilinmeyen dilleri döndürme. Kaynak key'leri sabit ve alternatifler arasında benzersiz olsun. Yalnız seçilen adayı çöz; var olan extractor'ı kullan. Sonuçta url, mimeType, headers, manifestHeaders, sources, audio, subtitles alanlarını döndür. Worker tabanlı extractor için bölüm 6.1’deki API adı eşlemesini kullan; dil kodlarını bölüm 6.2’ye göre aktar. Açıkça bulunan Türkçe VTT/SRT track'lerinin gerçek adreslerini, tr dil kodunu ve MIME türünü ver. Android başka yerde altyazı aramayacak. Ağ için ctx.get/ctx.post/ctx.request kullan; yeni bağımlılık ekleme. Eski SDK3 uyumu istenmişse gerçek eski fonksiyonları koru. Mevcut ID'yi değiştirme, VERSION artır. Yeni site yolları/API veya extractor yöntemleri uydurma. İsteğe bağlı yerel fixture ve cihaz testlerini planla; kaldırılan unittest dosyalarını zorunlu kılma. İlgisiz eklentilere/Android koduna dokunma. build.py ile paket ve dört indeksi üret.

