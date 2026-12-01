# ZeroIPTV V30 — Python SDK 3 Geliştirici Rehberi

Bu belge ZeroIPTV Android uygulaması için site eklentisi (plugin) ve bağımsız medya çözücüsü (extractor) geliştirme, test etme ve yayınlama sözleşmesidir. Kotlin, Chaquopy, Python 3.11 ve BeautifulSoup 4.13.4 kullanılır. Eklentiler gerçek Python modülleridir; sonuçlar Python `dict` ve `list` olarak döndürülür. Yalnız erişim ve dağıtım hakkınız bulunan kaynakları kullanın.

## 1. Mimari ve depo düzeni

Plugin katalog, arama, detay, sezon/bölüm ve kaynak keşfinden sorumludur. Extractor yalnız seçilen kaynağı oynatılabilir medya sonucuna dönüştürür. Aynı extractor farklı pluginler tarafından kullanılabilir. Yeni extractor kimlikleri Android tarafında sabit bir listeye bağlı değildir.

```text
Plugin → get_home / get_series / get_movies / get_animes
       → search / get_details
       → get_sources(ctx, path)
       → Kullanıcı kaynak seçer
       → resolve_source(ctx, source) veya ctx.extract(...)
       → Extractor.resolve(ctx, source)
       → url + mimeType + headers + manifestHeaders + subtitles
       → Android Media3 oynatıcı
```

```text
zeroiptv-extensions/
├── plugins/             # Her site için tek Python dosyası
├── extractors/          # Her çözücü için tek Python dosyası
├── common/              # Pluginlerin ortak yardımcıları
├── packages/            # Otomatik ZIP paketleri
├── repo.tsv             # Stable plugin indeksi
├── repo_beta.tsv        # Beta plugin indeksi
├── extractors.tsv       # Stable extractor indeksi
├── extractors_beta.tsv  # Beta extractor indeksi
├── build.py
├── test_plugins.py
├── test_extractors.py
├── requirements.txt
└── .github/workflows/   # Paketleme ve silme iş akışları
```

Plugin metadata alanı `TYPE` içerik kategorisidir; extractor için zorunlu değildir. Medya biçimi ise `mimeType` ile ifade edilir; `type: "hls"` SDK medya sözleşmesinin parçası değildir.

## 2. Dört sabit içerik bölümü

| Tek dosyadaki fonksiyon | Ekran adı | Kart türü (`kind`) |
|---|---|---|
| `get_home(ctx, page=1)` | Son Bölümler | `episode` |
| `get_series(ctx, page=1)` | Diziler | `series` |
| `get_movies(ctx, page=1)` | Filmler | `movie` |
| `get_animes(ctx, page=1)` | Animeler | `series`, `episode` veya `movie` |

- Dört fonksiyon isteğe bağlıdır; en az biri bulunmalıdır. Fonksiyon varsa ilgili bölüm gösterilir, yoksa hiç gösterilmez. Boş `def`, `pass`, `...` ile sahte fonksiyon tanımlamayın. Sıra sabittir: Son Bölümler → Diziler → Filmler → Animeler.
- `build.py` dosyayı çalıştırmadan AST ile üst düzey `def` tanımlarını bulur ve `repo.tsv` üretir. Android paketi çalıştırırken gerçek çağrılabilir fonksiyonların indeksle eşleşmesini kontrol eder. Fonksiyon eklemek veya kaldırmak için APK değiştirilmez; VERSION artırılır ve paket yeniden üretilir.
- `get_popular`, `get_genres` vb. yardımcı olabilir ama yeni ekran bölümü oluşturmaz. Özel row listeleri ve kategori paneli yoktur. Arama ve favoriler ana navigasyondadır; yenileme eklentiler alt menüsündedir.
- Sağlayıcı seçimi yoktur; içerik türüne göre bütün etkin sağlayıcılar ortak katalogda gösterilir. Açılışta ilk sayfalar hazırlanır. Anime filmse `kind="movie"`, bölümlü anime ise `kind="series"` veya `"episode"` döndürün. Ayrı anime oynatıcısı yoktur.

## 3. Dosya düzeni ve metadata



Her site için yalnız bir `.py` dosyası yazılır. Eski `plugins/dizibox/` benzeri klasörler SDK 3 oluşturucusu tarafından kullanılmaz. Paket oluşturucu tek dosyayı ZIP içindeki sürüme özel `__init__.py` olarak paketler; bunu kendiniz oluşturmayın. İsteğe bağlı `common/` yardımcılarını tüm paketlere sürümlü olarak ekler. `from .common.utils import absolute_https, text` gibi göreli import kullanılabilir; diğer eklentileri import etmeyin. `common/` değişirse tüm aktif eklentilerin VERSION değerlerini artırın, çünkü paket hash'leri değişir. DiziBox tek başına gerekli yardımcıları içerir.

### Dosyanın üst kısmındaki metadata

```python
ID = "orneksite"                 # dosya adıyla aynı, kalıcı
NAME = "Örnek Site"
VERSION = 1                      # pozitif tam sayı, her değişiklikte artır
TYPE = "mixed"                   # series / movie / mixed
BASE_URL = "https://example.com"  # yalnız HTTPS origin, sonda / yok
PREVIOUS_HOSTS = ()               # eski domainler, protokol/yol yok
ENABLED = True
```

Yedi metadata alanı zorunlu, üst düzey ve literal değer olmalıdır (hesaplanan ifadeler değil). ID küçük ASCII harfle başlar, küçük harf/rakam/alt çizgi kullanır, en fazla 50 karakterdir. Domain değiştiğinde ID değiştirmeden BASE_URL ve PREVIOUS_HOSTS güncellenir; VERSION artırılır. İçerik yolları `/ornek-dizi/` gibi domain bağımsız olmalıdır. Poster, altyazı ve gerçek medya için tam HTTPS URL kullanılır.

### Fonksiyon kuralları

Build için zorunlu: `search(ctx, query)`, `get_details(ctx, path)`, `resolve(ctx, path)`. V30 kaynak seçimi için ayrıca `get_sources(ctx, path)` tanımlayın; `resolve_source(ctx, source)` isteğe bağlıdır. Dört içerik fonksiyonundan en az biri zorunludur. Tüm bu fonksiyonlar üst düzey normal `def`, iki konumsal parametre olmalıdır; `async def`, decorator ile değiştirme, dinamik alias veya iç içe fonksiyon kullanmayın. Liste fonksiyonları için `page=1` önerilir. Sezon, bölüm, şifreleme, HTTP başlığı ve diğer yardımcı fonksiyonların isimleri serbesttir; hepsini aynı dosyada yazın. Android işlemleri arka plan thread'inde çağırır. Import sırasında ağ isteği veya uzun işlem başlatmayın.


## 4. HTTP, Logcat ve ayrıştırma

```python
from bs4 import BeautifulSoup

def get_document(ctx, path, operation="catalog"):
    response = ctx.get(BASE_URL + path, operation=operation)
    return BeautifulSoup(response.body, "html.parser"), response.url
```

### Genel HTTP API (V23)

```python
response = ctx.get("https://example.com/api/list", headers={"Accept": "application/json", "X-Client": "example"}, operation="catalog")
data = response.json()
response = ctx.post("https://example.com/api/form", data={"id": "123"}, operation="resolve")
response = ctx.post("https://example.com/api/query", json={"page": 1}, operation="search")
response = ctx.request("GET", "https://example.com/api/status", raise_for_status=False)
```

- `ctx.get(url, referer=None, headers=None, operation="catalog", **kwargs)` eski SDK 3 eklentileriyle uyumludur. `ctx.post` aynı parametreleri alır; varsayılan işlem `extractor`.
- `ctx.request(method, url, referer=None, headers=None, operation="catalog", data=None, json=None, cookies=True, raise_for_status=True)`. GET, HEAD, POST, PUT, DELETE ve OPTIONS kabul edilir. POST/PUT için `data` form sözlüğü, çift listesi veya ham UTF-8 metin; `json` JSON olarak gönderilir. İkisi birlikte kullanılamaz. İçerik türü otomatik atanır, Python başlığıyla değiştirilebilir.
- Yanıt: `body`, `text`, `url`, `content_type`, `status_code`, `headers` (başlık adı → değer listesi), `json()`. Başarısız HTTP durumları varsayılan olarak istisna üretir; `raise_for_status=False` ile yanıt okunabilir. Ağ/TLS hataları yine istisnadır.
- API başlıklarının adı/değeri Python tarafından belirlenir; sağlayıcı veya domain adına göre Kotlin kuralı yoktur. Geçerli başlık adları, en fazla 64 alan, 4096 karakterlik değerler; kontrol karakterleri ve taşıma/proxy başlıkları kabul edilmez. Örneğin `Host`, `Connection`, `Content-Length`, `Accept-Encoding` motor tarafından yönetilir. Başka origin'e otomatik yönlendirmede özel başlıklar aktarılmaz; gövdeli yönlendirme reddedilir. Gerekirse hedefe yetkili ayrı istek açıkça yapılır.
- Cookie jar her Python işlemine özeldir (`get_home`, `search`, `resolve` vb.); aynı işlemdeki çağrılar oturumu paylaşır. İşlemler arasında kalıcı çerez saklanmaz. `cookies=False` otomatik çerezleri devre dışı bırakır. Başka sağlayıcıyla oturum paylaşılmaz.
- HTTP tanısı için `tag:ZeroExtensions` kullanın. Log ayrıntısı Android sürümüne göre değişebilir; hassas başlıkları, çerezleri ve imzalı URL değerlerini paylaşmadan önce maskeleyin.
- HTTPS, 443, yerel adres kontrolü, 3 eşzamanlı istek, 2 MB yanıt, 256 KB istek gövdesi, 5 yönlendirme ve mevcut işlem zaman aşımı korunur. TLS doğrulaması kapatılamaz. Bu ağ katmanı erişim engelini aşmaz; API erişim yetkisi gereklidir.
- Media3 oynatma başlıkları ayrı, eski SDK 3 izin listesine bağlıdır: `Accept`, `Accept-Language`, `User-Agent`, `Referer`, `Origin`, `Sec-CH-UA`, `Sec-CH-UA-Mobile`, `Sec-CH-UA-Platform`, `Sec-Fetch-Dest`, `Sec-Fetch-Mode`, `Sec-Fetch-Site`. API'deki özel başlıklar otomatik medya isteklerine aktarılmaz. Oynatıcıya yeni kimlik doğrulama/DRM protokolü eklenmedi.
- Python 3.11 ve BeautifulSoup 4.13.4 mevcut. Ağ için doğrudan `urllib`/`requests` kullanmayın. WebSocket, tarayıcı JavaScript yürütme, multipart/binary upload veya yeni yerel kütüphaneler bu SDK kapsamı dışında.

## 5. Liste fonksiyonları ve dönüş biçimi

Her içerik fonksiyonu aşağıdaki Python sözlüğünü döndürür. `page` 1'den başlar. Motor sayfa numarasını ve cache'i yönetir; sayfanın kendisini baştan sona taramayın.

```python
# Tek eklenti dosyasında (sentetik sözleşme örneği)
def get_series(ctx, page=1):
    return {
        "items": [
            {"path": "/sample-series/", "title": "Örnek Dizi",
             "poster": "https://example.com/poster.jpg", "label": "2026", "kind": "series"}
        ] if page == 1 else [],
        "next": False,
    }
```

| Alan | Tip | Açıklama |
|---|---|---|
| `items` | list | İçerik kartları; zorunlu |
| `next` | bool | Gerçekten sonraki sayfa varsa True |
| `path` | str | Kalıcı site içi yol; `/` ile başlar, `//` ile başlamaz |
| `title` | str | Görünen film/dizi adı |
| `poster` | str | Tam HTTPS görsel adresi veya boş metin |
| `label` | str | Örn. `1. Sezon 5. Bölüm`; yoksa boş |
| `kind` | str | `episode`, `series`, `movie`; açıkça belirtin |

`get_home(ctx, page=1)` için aynı sözleşme ve `kind="episode"`; `get_movies(ctx, page=1)` için `kind="movie"`; `get_animes(ctx, page=1)` için ve gerçek içerik türü kullanılır. Sonraki sayfa yoksa `next=False`. Gerçek boş sonuç `{"items": [], "next": False}`; kaynak hatasını boş katalog gibi döndürmeyin, istisna üretin. Böylece son başarılı cache korunabilir.

## 6. Arama — search

```python
def search(ctx, query):
    # Siteye uygun arama ve URL kodlaması burada yapılır.
    return {"items": [], "next": False}
```

Arama seçili eklenti genelindedir; seçili içerik sekmesiyle filtrelenmesi zorunlu değildir. Aynı kart sözleşmesini döndürür. Arama sayfalaması bu sürümde yoktur. `query` metindir, URL'ye eklemeden önce uygun biçimde kodlayın. Örnekteki boş sonuç yalnız sözleşmeyi göstermek içindir; gerçek eklenti kaynak aramasını uygulamalıdır.

## 7. Bilgi paneli, sezon ve bölümler — get_details

```python
def get_details(ctx, path):
    return {
        "path": "/sample-series/",     # dizinin kalıcı ana yolu
        "title": "Örnek Dizi",
        "poster": "https://example.com/poster.jpg",
        "plot": "Örnek açıklama.",
        "episodes": [
            {"path": "/sample-series-s1-e1/", "title": "1. Bölüm", "season": 1, "number": 1},
            {"path": "/sample-series-s1-e2/", "title": "2. Bölüm", "season": 1, "number": 2},
        ],
        "complete": True,
    }
```

`path`, `title`, `episodes` zorunludur. `poster` ve `plot` boş olabilir. `season` ve `number` tam sayı; `path` ve `title` metin olmalıdır. Film için `episodes=[]`, `path` filmin oynatılacak yolu. Diziye son bölüm kartından girildiğinde `path` mümkünse dizinin ana yoluna normalleştirilir. Sezon ve bölüm yardımcı fonksiyonlarının isimleri serbesttir; `get_details` bunları çağırıp **tek** sonuç döndürür. Eksik sezon isteği varsa `complete=False`; mevcut cache'deki bölümlerle birleştirilir. Tam başarıda `complete=True`. Sezon ve bölüm sırasını sayısal tutun, aynı yolları tekrarlamayın.

Kartın üzerine gelindiğinde motor site detayını otomatik çekmez; hazır detay cache'i ve mevcut TMDB paneli kullanılır. `get_details` içerik açıldığında çağrılır. `year`, `rating`, `actors` gibi özel alanlar bu SDK'nın kaynak detay modelinde okunmaz; bunlar için mevcut TMDB arayüzü kullanılmaya devam eder. Panel tasarımı Kotlin'dedir, `detailpanel.py` yazmayın.

## 8. V30 kaynak keşfi ve seçimi

`get_sources(ctx, path)` bir liste döndürür. Site/metadata isteği yapılabilir, fakat bütün embed adresleri çözülmez. Kaynaklar kullanıcıya seçenek olarak sunulur. Seçilen kaynak dışında extractor çalıştırmayın.

```python
def get_sources(ctx, path):
    # Temsili: gerçek sitede yetkili metadata yanıtından alınır.
    return [{
        "name": "Örnek (ALTYAZI)",
        "extractor": "direct",
        "url": "https://example.com/authorized/master.m3u8",
        "language": "sub",
        "key": "direct:sub",
        "referer": BASE_URL + "/",
    }]


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
```

| Alan | Açıklama |
|---|---|
| `name` | Kullanıcıya gösterilen kaynak adı |
| `extractor` | Extractor modülünün ID değeri |
| `url` | Seçilen embed veya doğrudan medya adresi |
| `language` | `sub`, `dub`, `local`, `unknown` gibi sabit kaynak dili kategorisi |
| `key` | Bölümler arasında sabit, alternatifler arasında benzersiz kaynak kimliği |
| `referer` | Gerekiyorsa gerçek kaynak sayfası |

Kaynak payload'ında diğer çözümleme alanları taşınabilir. `resolve_source` yoksa runtime doğrudan `ctx.extract` çağırır. Siteye özel aracı iframe veya POST işlemi gerekiyorsa seçilen kaynak için `resolve_source` içinde yapılır. Sezon indirmesinde `extractor + language + key` tam ve tekil eşleşmelidir. Farklı bölümlerde aynı sağlayıcı/dil/varyant için aynı key kullanılır; farklı alternatiflerde aynı key kullanılmaz. Eşleşme yoksa otomatik başka sağlayıcıya geçilmez.

`resolve(ctx, path)` eski SDK çağrıları ve build sözleşmesi için korunur. Eski istemci desteği hedefleniyorsa gerçek medya sözlüğü döndüren legacy uygulama korunmalıdır. V30'da kaynak keşfi ve çözümleme ayrıdır.

## 9. Extractor geliştirme

`extractors/<id>.py` oluşturun. `ID`, `VERSION`, `ENABLED` üst düzey literal değerlerdir. ID dosya adıyla aynı olmalıdır; küçük ASCII harfle başlar, küçük harf/rakam/alt çizgi içerir, en fazla 50 karakterdir. VERSION pozitif tam sayıdır ve 2147483647'den küçüktür. `CHANNEL` isteğe bağlıdır. `NAME`, `TYPE`, `BASE_URL`, `PREVIOUS_HOSTS` extractor metadata zorunlulukları değildir.

Aşağıdaki örnek, yalnız izinli doğrudan HLS adresi kabul eden sentetik bir extractor şablonudur. Depodaki `direct.py` daha fazla uzantıyı destekler. Gerçek embed extractor'ında `ctx.get` ile yetkili sayfayı okuyup doğrulanmış HTML/API alanlarından medya adresi çıkarılır; erişim engelinde açık hata üretilir.

```python
CHANNEL = "beta"
ID = "ornek_hls"
VERSION = 1
ENABLED = True

from urllib.parse import urlsplit


def resolve(ctx, source):
    url = source["url"]
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname
            or parsed.username or parsed.password):
        raise ValueError("Geçersiz HTTPS adresi")
    if not parsed.path.lower().endswith(".m3u8"):
        raise ValueError("HLS adresi gerekli")
    headers = dict(source.get("headers") or {})
    if source.get("referer"):
        headers["Referer"] = source["referer"]
    return {
        "url": url,
        "mimeType": "application/x-mpegURL",
        "headers": dict(headers),
        "manifestHeaders": dict(headers),
        "subtitles": [],
    }
```

Plugin kaynak kaydında `extractor="ornek_hls"` kullanıldığında runtime ilgili paketi seçer. Yeni extractor bir site tarafından çağrılmıyorsa katalogda kendiliğinden görünmez. APK'ya yeni sağlayıcı veya extractor eklemek gerekmez; SDK'nın mevcut yeteneklerini aşan yeni protokoller istisnadır.

## 10. Ortak medya sonucu ve HTTP başlıkları

Extractor `resolve(ctx, source)` ve legacy plugin `resolve(ctx, path)` oynatma için çağrılır. Video dosyasını Python indirmez ve dönüştürmez; erişim yetkisi olan oynatılabilir HTTPS medya URL'sini ve başlıkları döndürür. `url` bir HTML sayfası değil gerçek HLS/MP4/DASH kaynağı olmalıdır. Geçerli yetkilendirme yoksa açık hata üretin.

```python
# Aynı dosyada başlık sözlükleri — örnek
M3U8_HEADERS = {"Accept": "*/*"}
SEGMENT_HEADERS = {"Accept": "*/*"}
```

```python
# Aynı dosyada resolve — sentetik dönüş örneği (gerçek video değildir)

def resolve(ctx, path):
    # Gerçek eklentide yetkili kaynak API'sinden medya URL'sini alın.
    return {
        "url": "https://example.com/authorized/master.m3u8",
        "mimeType": "application/x-mpegURL",
        "manifestHeaders": dict(M3U8_HEADERS),
        "headers": dict(SEGMENT_HEADERS),
        "subtitles": [
            {"url": "https://example.com/authorized/tr.vtt", "language": "tr",
             "label": "Türkçe", "mimeType": "text/vtt"}
        ],
    }
```

| Alan | Görev |
|---|---|
| `url` | Gerçek oynatılabilir HTTPS adresi (zorunlu) |
| `mimeType` | HLS için `application/x-mpegURL`, MP4 için `video/mp4`, DASH için `application/dash+xml` veya boş (otomatik) |
| `manifestHeaders` | İlk manifest isteğinin başlıkları |
| `headers` | Diğer medya isteklerinin ortak başlıkları (alt manifest, segment, vb.) |
| `subtitles` | İsteğe bağlı liste, yoksa `[]` |

Başlık değerleri tamamlanmış metin olmalıdır; gerekiyorsa dinamik değerleri Python içinde oluşturun. SDK genel amaçlı `{sourceUrl}` şablonlarını otomatik çözmez. Altyazıda `url` ve `mimeType` zorunlu, `language` ve `label` isteğe bağlı. WebVTT için `text/vtt`, SRT için `application/x-subrip`. HLS içindeki çoklu ses ve altyazı Media3 tarafından desteklenir; Python sonucu ayrı ses listesi kabul etmez. Dizi ve anime bölümleri `SeriesPlayer`, film ve anime filmleri `MoviesPlayer` ile açılır. Oynatma adresi kalıcı katalog cache'ine yazılmaz.

## 11. Önbellek ve çalışma sırası

- Uygulama açılışında, başarılı Xtream oturumundan sonra GitHub kontrolü yapılır; anasayfa bunu beklemez. Python ilk katalog/detay/oynatma çağrısında başlatılır.
- Depo, liste, arama ve detay cache süresi 30 dakikadır. Ekranda eski kayıt varsa gösterilir, ihtiyaç halinde yenilenir. Bir bölüm yalnız görünürken veya ilgili detay/arama akışı sırasında yenilenir; dört bölüm sürekli topluca taranmaz. Uygulama kapalıyken 30 dakikalık kontrol garanti edilmez.
- Manuel yenileme ve depo yenileme mevcuttur. Kaynak hatasında eski katalog korunur. Eklenti paketi/indeks yükseltilince yeni bölüm metadatası güncellenir. İçerik cache'i eklenti sürümü, sekme, sayfa ve arama bazında ayrılır. Her içerik fonksiyonu kendi kaynak kartının posterini döndürür; farklı sekmelerin posterlerini veya kart kimliklerini birleştirmeyin. Son Bölümler bölüm görselini, Diziler dizi afişini, Filmler film afişini, Animeler anime afişini kullanır. Aynı görsel URL’sinin Coil önbelleğinde paylaşılması normaldir.
- `ctx.get` ağ sınırlarını uygular; Python'da sonsuz döngü, sınırsız thread, toplu site taraması ve beklemeler kullanmayın. Gerekirse sınırlı paralellik kullanın. Oynatma işlemini açılışta tetiklemeyin.

## 12. Stable / Beta ve yayınlama

Yeni plugin veya extractor için VERSION=1 kullanın. Kod veya ayar değiştiğinde VERSION artırın. Eski kodu geri yüklemek için de daha yüksek sürümle yayınlayın. `common/` değişirse onu içeren tüm pluginlerin sürümünü artırın.

```python
CHANNEL = "beta"
# Test tamamlandıktan sonra yalnız bu satırı değiştirin:
# CHANNEL = "stable"
```

CHANNEL tek satır ve sütun başında olmalıdır; ZIP içine alınmaz. Belirtilmezse yeni/değişmiş kaynak Beta olur, değişmemiş stable kaynak stable kalır. Beta indeksi tüm etkin kaynakları içerir. Stable paket Beta testi sırasında korunur. Beta'dan stable'a terfide yalnız CHANNEL değişirse aynı VERSION ve aynı paket korunur. Aynı VERSION ile farklı paket içeriği yayınlanamaz; sürüm düşürülemez. `ENABLED=False` veya dosyanın silinmesi kaynağı iki kanaldan da kaldırır. Kanal değişikliği uygulama işlemi yeniden başlatıldığında geçerli olur.

Proje kökünde Python 3.11 ile:

```bash
python -m pip install -r requirements.txt
python build.py
python -m unittest -v test_plugins test_extractors
```

Mevcut dört indeks ve paketleri koruyun; elle düzenlemeyin. GitHub Actions → **ZeroIPTV Eklentilerini Paketle** → **Run workflow** ile oluşturma ve doğrulama yapılabilir. Yerel üretim tercih edilirse kaynaklar, indeksler ve ZIP paketleri aynı commit içinde gönderilir. Workflow için yazma izni gerekir. Uygulamada yenileyin veya yeniden açın. Normal eklenti güncellemesinde APK derlenmez.

### Otomatik indeks biçimleri

| İndeks | İlk satır | Satır alanları (TAB ayrımlı) |
|---|---|---|
| `repo.tsv`, `repo_beta.tsv` | `ZEROIPTV-PYTHON-3` | ID, VERSION, NAME, TYPE, BASE_URL, PREVIOUS_HOSTS, bölüm ID'leri, paket yolu, SHA-256 |
| `extractors.tsv`, `extractors_beta.tsv` | `ZEROIPTV-EXTRACTORS-1` | ID, VERSION, paket yolu, SHA-256 |

Plugin bölüm ID'leri: `sonbolumler,diziler,filmler,animeler`. Plugin ZIP: `packages/<id>-<version>.zip`, modül: `zeroext_<id>_v<version>/__init__.py`. Extractor ZIP: `packages/extractor_<id>-<version>.zip`, modül: `zeroextract_<id>_v<version>/__init__.py`. Extractor kaynak dosyası en fazla 500.000 bayt; her indeks en fazla 100 kayıt. SDK plugin paketinde en fazla 100 dosya, dosya başına 500 KB, toplam açılmış boyut 2 MB sınırı belgelenmiştir. ZIP içindeki dosyaları elle üretmeyin.

Varsayılan stable plugin indeksi: https://raw.githubusercontent.com/opitiopiti/zeroiptv-extensions/refs/heads/main/repo.tsv

Android seçilen extractor paketini gerektiğinde indirir ve SHA-256 değerini doğrular. SHA-256 dijital imza değildir.

## 13. Kontrol ve hata ayıklama

- Fonksiyon adları birebir doğru mu? Yalnız gerçekten desteklenen içerik fonksiyonları var mı? Dosyanın VERSION değeri arttı mı?
- Tüm kartların `kind`, `path`, `title` değerleri doğru mu? Sayfalama gerçekten sona eriyor mu? Bölümler tekil ve sıralı mı?
- Manifest ve segment başlıkları ayrı mı? Kaynak erişim yetkisi var mı? JSON değil, Python sözlükleri mi dönüyor?
- `python build.py` ve `python -m unittest -v test_plugins test_extractors` testleri geçiyor mu? Repo ve paket aynı commit'te mi?
- Android Studio Logcat filtresi `tag:ZeroExtensions`. Repo/paket HTTP istekleri, katalog ve oynatıcı HTTP sonuçları görünür. 200 tek başına video başarısı anlamına gelmez. Hata durumunda HTTP satırları, kullanılan eklenti sürümü ve ilgili kaynak fixture'ını paylaşın.

- `get_sources` yalnız keşif yapıyor mu? Seçilen tek extractor çağrılıyor mu? Kaynak key değerleri bölümden bağımsız ve benzersiz mi?
- Stable/Beta indeksleri ve paketleri korunuyor mu? Aynı VERSION ile paket içeriği değiştirilmiş mi?
- Altyazılarda `url`, `mimeType`, isteğe bağlı `language` ve `label` doğru mu? 401/403 durumları açık hata olarak işleniyor mu?

## 14. Güvenlik ve uyumluluk

Eklentiler uygulama yetkileriyle çalışabilen Python kodudur. SHA-256 bütünlük kontrolü izolasyon veya bağımsız imza sağlamaz. Xtream hesap bilgileri SDK'ya verilmez; bu gerçek sandbox değildir. GitHub yazma izinlerini koruyun, güvenilmeyen paketleri çalıştırmayın. TLS doğrulamasını kapatmayın; 401/403 gibi hataları medya biçimi hatasıyla karıştırmayın. Geçerli yetkilendirme yoksa açık hata verin. HTTP 200 yanıtı da tek başına oynatılabilir video anlamına gelmez.

### Görsel başlıkları

Katalog, arama ve detay nesnelerinde isteğe bağlı `poster_headers` kullanılabilir. Yalnız Referer (HTTPS, sorgu/fragment yok), User-Agent, Accept ve Accept-Language kabul edilir. Cookie, Authorization ve diğer başlıklar yok sayılır. Başlıklar yalnız ilgili poster URL'sine uygulanır. Görsel hata tanısı için desteklenen sürümlerde `tag:ZeroExtensionImages` kullanılabilir. Dizi/anime detayları aynı sezon/bölüm ekranı üzerinden gösterilir.

## 15. Yapay zekâ ile yeni eklenti hazırlama talimatı

Bu README'yi, erişim hakkınız olan sitenin mevcut kodunu ve gerçek HTML/API fixture örneklerini birlikte verin. Aşağıdaki talimatı kullanabilirsiniz:

> ZeroIPTV V30 / SDK 3 sözleşmesine uygun plugin ve gerekiyorsa bağımsız extractor hazırla. Plugin için `plugins/<id>.py`, extractor için `extractors/<id>.py` tam kodunu ver. Yalnız desteklenen katalog fonksiyonlarını tanımla; search, get_details, legacy resolve ve V30 get_sources sözleşmesini koru. Kaynak keşfinde bütün embed'leri çözme; yalnız seçilen kaynağı ctx.extract ile çöz. Kaynak key değerini bölümden bağımsız ve alternatifler arasında benzersiz tut. Tüm ağ isteklerini ctx.get, ctx.post veya ctx.request üzerinden yap. Yeni bağımlılık ekleme; Python 3.11 ve BeautifulSoup kullan. Medya sonucunda url, mimeType, headers, manifestHeaders, subtitles alanlarını; altyazıda language ve mimeType alanlarını doğru kullan. İçerik path değerleri domain bağımsız olsun. Yeni dosyada VERSION=1, değişiklikte VERSION artır. Bilinmeyen seçicileri, API yollarını veya oynatma yöntemlerini uydurma. Çevrimdışı fixture testlerini ve yayınlama adımlarını ver. Android, Xtream, oynatıcı ve ilgisiz eklentileri değiştirme. İndeksleri elle yazma.

## 16. Belgenin kapsamı

Bu rehber arşivdeki V30 README, SDK3.md, CHANNELS.md ve build.py üzerinden birleştirilmiştir. Eski V14/V16/V23 sürüm geçiş notları genel geliştirme sözleşmesinden ayrılmış, güncel mimari önceliklendirilmiştir. Örnek URL ve veriler sentetiktir. Canlı site erişimi, APK derlemesi ve cihaz oynatma davranışı bu doküman hazırlanırken test edilmemiştir.
