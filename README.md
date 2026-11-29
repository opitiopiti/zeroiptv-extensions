# ZeroIPTV — Python Eklenti Deposu

**SDK 3 · Tek dosyalık Python eklentileri · Ortak Android / Android TV arayüzü**

Bu depo ZeroIPTV'nin eklenti kaynaklarını, otomatik paketlerini ve depo indeksini içerir. Bu README siteye ve eklenti sürümüne bağlı olmayan geliştirme sözleşmesidir. Yeni bir site eklemek veya mevcut bir siteyi güncellemek için normalde yalnızca `plugins/<id>.py` dosyası değiştirilir. Bu belge, genel testler, paketleyici ve GitHub Actions yalnız ortak SDK sözleşmesi değiştiğinde güncellenir.

Uygulama Kotlin, Chaquopy, Python 3.11 ve Media3 kullanır. Xtream API girişi zorunludur; eklenti sistemi ayrı katalog, detay, arama ve favori verileriyle çalışır. Siteye özgü mantık Python'da kalır. Yeni oynatıcı, harici proxy veya siteye özel Kotlin kodu gerekmez; mevcut SDK'nın desteklemediği bir özellik için ayrıca uygulama değişikliği gerekebilir.

## 1. Hızlı başlangıç

1. `plugins/<id>.py` dosyasını oluşturun. Yeni eklenti `VERSION = 1` ile başlar.
2. Aşağıdaki metadata ve fonksiyon sözleşmesine uyun. Yalnız gerçekten desteklenen içerik bölümlerini tanımlayın.
3. GitHub'a Python dosyasını yükleyin; **Actions → ZeroIPTV Eklentilerini Paketle → Run workflow** seçeneğini çalıştırın.
4. İş akışı başarılı olunca uygulamadaki Eklentiler → Yenile seçeneğini kullanın.

Mevcut eklentide her yayınlanan değişiklikte `VERSION` değerini artırın. SDK değişmediği sürece yeni APK gerekmez. Geri alma için eski kodu daha yüksek sürüm numarasıyla yayınlayın. Eklentiyi kaldırmak için kaynak dosyasını silin veya `ENABLED = False` yapın ve iş akışını yeniden çalıştırın.

## 2. Depo yapısı

```text
zeroiptv-extensions/
├── .github/workflows/build.yml
├── plugins/
│   └── <id>.py              # Her site için bir Python dosyası
├── common/                  # İsteğe bağlı ortak yardımcılar
│   ├── __init__.py
│   └── utils.py
├── build.py                 # Sabit paketleyici
├── test_plugins.py          # Sabit genel testler
├── requirements.txt         # Ortak bağımlılıklar
├── repo.tsv                 # Otomatik üretilir
├── packages/                # Otomatik üretilen sürümlü ZIP'ler
└── README.md
```

`plugins/` altında klasör tabanlı eklenti kullanmayın. Diğer sağlayıcıları import etmeyin. Gerektiğinde `from .common.utils import ...` biçiminde göreli import kullanabilirsiniz. `common/` değişirse ilgili paketler yeniden üretilir; hash değişikliklerini aynı sürüm altında yayınlamamak için tüm etkin eklentilerin VERSION değerlerini artırın.

Varsayılan depo indeksi: [repo.tsv](https://raw.githubusercontent.com/opitiopiti/zeroiptv-extensions/refs/heads/main/repo.tsv). İlk temiz kurulumda GitHub erişimi gerekir; daha önce indirilmiş geçerli paketler çevrimdışı önbellekten kullanılabilir. Eklenti üyeliğini başarılı depo yenilemesindeki indeks belirler.

## 3. Metadata ve fonksiyonlar

Her Python dosyasının başında aşağıdaki yedi literal sabit bulunmalıdır:

```python
ID = "orneksite"
NAME = "Örnek Site"
VERSION = 1
TYPE = "series"
BASE_URL = "https://example.com"
PREVIOUS_HOSTS = ()
ENABLED = True
```

| Alan | Kural |
| --- | --- |
| `ID` | Dosya adıyla aynı, kalıcı; `[a-z][a-z0-9_]{0,49}` |
| `NAME` | 1–100 karakterlik görünen ad |
| `VERSION` | Pozitif tam sayı, 2147483647'den küçük; her yayında artırılır |
| `TYPE` | `series`, `movie` veya `mixed`; bölüm seçimini belirlemez |
| `BASE_URL` | HTTPS origin; yol, sorgu, port ve sondaki `/` yok |
| `PREVIOUS_HOSTS` | Eski domainlerin listesi veya tuple; protokol/yol yok |
| `ENABLED` | Python `True` veya `False` |

Anime için ayrı bir TYPE değeri yoktur. Bölümlü anime `series`, tek parça film `movie`, ikisini sunan kaynak `mixed` olabilir. Gerçek kart türünü her öğede `kind` belirler. Domain değişirse ID ve içerik yollarını koruyun, BASE_URL ve PREVIOUS_HOSTS güncelleyip VERSION artırın.

### İçerik bölümleri

| Fonksiyon | Ekran | Kart türü |
| --- | --- | --- |
| `get_home(ctx, page=1)` | Son Bölümler | `episode` (veya doğrudan oynatılabilir `movie`) |
| `get_series(ctx, page=1)` | Diziler | `series` |
| `get_movies(ctx, page=1)` | Filmler | `movie` |
| `get_animes(ctx, page=1)` | Animeler | `series`, `episode`, `movie` |

En az bir içerik fonksiyonu zorunludur. Olmayan bölüme boş fonksiyon eklemeyin. Fonksiyonun varlığı bölümün gösterilmesini sağlar. Örneğin yalnız anime kataloğu ve yeni anime bölümleri sunan bir eklenti `get_animes` ve `get_home` tanımlar; Diziler ve Filmler fonksiyonlarını tanımlamaz. Popüler, Trend, Türler gibi ek sekmeler yoktur.

Ayrıca her eklentide şu üç fonksiyon zorunludur:

- `search(ctx, query)` — arama.
- `get_details(ctx, path)` — detay ve bölüm listesi.
- `resolve(ctx, path)` — oynatılacak medya.

Tümü üst düzey normal `def` olmalı ve tam iki konumsal parametre almalıdır. `async def`, dinamik alias, `*args`, `**kwargs` veya keyword-only parametre kullanmayın. Import sırasında ağ isteği yapmayın. Siteye özel yardımcılar aynı dosyada kalmalıdır.

## 4. HTTP, Logcat ve ayrıştırma

```python
from bs4 import BeautifulSoup

def get_document(ctx, path, operation="catalog"):
    response = ctx.get(BASE_URL + path, operation=operation)
    return BeautifulSoup(response.body, "html.parser"), response.url
```

### Genel HTTP API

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
- `operation` değerleri: `catalog`, `search`, `details`, `season`, `resolve`, `extractor`.
- HTTP metodu, durum, süre, URL (query değerleri maskeli) ve başlık adları `tag:ZeroExtensions` debug filtresindedir. İstek gövdesi, yanıt içeriği ve özel başlık değerleri yazılmaz. URL path'lerine hassas değer koymayın.
- HTTPS, 443, yerel adres kontrolü, 3 eşzamanlı istek, 2.000.000 bayt yanıt, 256.000 bayt istek gövdesi, en çok 5 HTTP adımı ve mevcut işlem zaman aşımı korunur. TLS doğrulaması kapatılamaz. Bu ağ katmanı erişim engelini aşmaz; API erişim yetkisi gereklidir.
- Media3 oynatma başlıkları ayrı, eski SDK 3 izin listesine bağlıdır: `Accept`, `Accept-Language`, `User-Agent`, `Referer`, `Origin`, `Sec-CH-UA`, `Sec-CH-UA-Mobile`, `Sec-CH-UA-Platform`, `Sec-Fetch-Dest`, `Sec-Fetch-Mode`, `Sec-Fetch-Site`. API'deki özel başlıklar otomatik medya isteklerine aktarılmaz. Oynatıcıya yeni kimlik doğrulama/DRM protokolü eklenmedi.
- Python 3.11 ve BeautifulSoup 4.13.4 mevcut. Ağ için doğrudan `urllib`/`requests` kullanmayın. WebSocket, tarayıcı JavaScript yürütme, multipart/binary upload veya yeni yerel kütüphaneler bu SDK kapsamı dışında.

## 5. Katalog, arama ve ortak kart sözleşmesi

Her liste ve arama fonksiyonu Python `dict` döndürür. JSON metni döndürmeyin. Aşağıdaki örnekler yalnız veri biçimini gösterir; gerçek kaynak bağlantıları değildir.

```python
# get_home(ctx, page=1) dönüş örneği
{
    "items": [
        {
            "path": "/ornek-dizi/bolum-7/",
            "title": "Örnek Dizi",
            "poster": "https://example.com/poster.jpg",
            "kind": "episode",
            "season": 1,
            "number": 7,
            "year": 2026,
            "label": "S01E07",
        }
    ],
    "next": False,
}
```

```python
# get_series / get_animes / get_movies dönüş örneği
{
    "items": [
        {"path": "/ornek-icerik/", "title": "Örnek İçerik",
         "poster": "https://example.com/poster.jpg", "kind": "series", "year": 2026}
    ],
    "next": True,
}
```

| Alan | Tip | Açıklama |
| --- | --- | --- |
| `items` | list | Kart listesi |
| `next` | bool | Sonraki sayfanın olup olmadığı |
| `path` | str | Kalıcı, domain bağımsız yol; `/` ile başlar, `//` ile başlamaz |
| `title` | str | İçeriğin gerçek adı; bölüm numarası veya yıl eklemeyin |
| `poster` | str | Tam HTTPS görsel URL'si veya boş metin |
| `kind` | str | `episode`, `series`, `movie`; açıkça belirtin |
| `season` | int / None | Biliniyorsa pozitif sezon numarası |
| `number` | int / None | Biliniyorsa pozitif bölüm numarası |
| `year` | int / None | Biliniyorsa yayın yılı (1900–2199) |
| `label` | str | İsteğe bağlı eski SDK uyumluluk alanı; kart altında gösterilmez |

`page` 1'den başlar. Kaynak sayfalamasını kullanın; bir çağrıda tüm siteyi taramayın. Sayfa yoksa `next=False`. Tek seferlik son bölümler akışında sonraki sayfalar boş olmalıdır. Gerçek boş sonuç `{"items": [], "next": False}` biçimindedir; HTTP veya ayrıştırma hatasını boş sonuç olarak gizlemeyin. Kaynak hatasında istisna üretin. Aynı sayfada aynı içerik yolunu tekrarlamayın.

`search(ctx, query)` aynı sözleşmeyi döndürür. Arama sorgusunu URL kodlamasıyla iletin. Mevcut arama tek sayfalıdır; `next=False` kullanın. Arama ve favoriler ortak ana navigasyondadır, kaynak kimliği korunur.

### Ortak arayüz kuralları

- Diziler, Filmler ve Animeler aynı poster kartı tasarımını kullanır. Poster altında yalnız içerik adı bulunur; yıl, sezon/bölüm metni yazılmaz. Favorilerde kaynak etiketi korunur.
- Son bölüm kartında `kind="episode"` ve gerçek `season`, `number` değerleri gönderilir. Uygulama sağ üstte `S01E07` biçiminde gösterir. Yalnız bölüm numarası biliniyorsa `E07`, numara bilinmiyorsa rozet gösterilmez. Kaynağın düz bölüm listesi gerçekten tek sezon olarak modelleniyorsa sezon 1 kullanılabilir. Bilinmeyen bölüm numarasını uydurmayın.
- Puan varsa bölüm rozetiyle çakışmaması için sağ alta taşınır. Tamamen küçük veya büyük harfli başlıkların görünümü uygulamada düzenlenir; kaynak başlığını ve kimliğini değiştirmeyin.
- Bilgi panelinde içerik adı, yıl, puan, türler ve açıklama mevcutsa gösterilir. Eklenti panelinde toplam sezon/bölüm sayısı ve seçili bölüm etiketi gösterilmez. Xtream API paneli kendi mevcut davranışını korur.
- `year` kartta değil bilgi paneli için yedek metadata olarak kullanılır. TMDB mevcut arayüzün zenginleştirme kaynağıdır; Python'da ayrı panel veya TMDB istemcisi yazmayın.
- Bölüm kartı doğrudan oynatma hedefi, dizi/anime seri kartı detay hedefi, film kartı film detay/oynatma hedefidir. `path` buna uygun olmalıdır.

### Round Robin (dönüşümlü sıralama)

Aynı sekmeyi destekleyen tüm etkin eklentiler uygulamada birleştirilir. Her sayfa için sırayla her kaynaktan bir kart alınır: A1 → B1 → C1 → A2 → B2 → C2. Bir kaynakta kart kalmazsa diğerleri devam eder. Ardından sonraki sayfaya geçilir. Başlangıç sırası motorun feed sırasına bağlıdır. Yalnız `get_home` sunan etkin kaynaklar Son Bölümler akışına katılır. Her eklenti kendi kaynağının sırasını korumalı, başka eklentilerin içeriklerini kendisi birleştirmemelidir.

## 6. Detay ve bölüm listesi

```python
# get_details(ctx, path) dönüş örneği
{
    "path": "/ornek-dizi/",
    "title": "Örnek Dizi",
    "poster": "https://example.com/poster.jpg",
    "plot": "Örnek açıklama.",
    "episodes": [
        {"path": "/ornek-dizi/bolum-1/", "title": "1. Bölüm", "season": 1, "number": 1},
        {"path": "/ornek-dizi/bolum-2/", "title": "2. Bölüm", "season": 1, "number": 2},
    ],
    "complete": True,
}
```

`path`, `title`, `episodes` zorunludur; `poster` ve `plot` boş olabilir. Bölüm yolları benzersiz, `season` ve `number` tam sayı olmalıdır. Bölümleri sezon ve bölüm numarasına göre sıralayın. Film için `episodes=[]` ve `path` oynatılabilecek film yolu olmalıdır. `complete=False` kısmi detay sonucunu belirtir; motor eski kayıtlarla birleştirebilir. Tam sonuçta `complete=True` kullanın.

Detay çağrısı kullanıcı içeriği açtığında gerçekleşir; kart odaklandığında site detay API'si zorunlu olarak çağrılmaz. Hazır detay önbelleği ve mevcut TMDB paneli kullanılır. `get_details` sonucundaki özel `year`, `rating`, `actors` alanları kaynak detay modelinde okunmaz; yıl için kart alanını kullanın.

## 7. Video çözümleme — resolve ve HTTP başlıkları

`resolve(ctx, path)` sadece kullanıcı oynatmayı seçtiğinde çalışır. Video dosyasını Python indirmez ve dönüştürmez; erişim yetkisi olan oynatılabilir HTTPS medya URL'sini ve başlıkları döndürür. `url` bir HTML sayfası değil gerçek HLS/MP4/DASH kaynağı olmalıdır. Geçerli yetkilendirme yoksa açık hata üretin.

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

## 8. Önbellek ve uygulama davranışı

- Depo, katalog, son bölümler, arama ve detay için ortak süre 30 dakikadır. Uygulama açılışında Xtream oturumundan sonra eklenti deposu kontrol edilir ve kataloglar hazırlanır.
- Önbellek sağlayıcı, sürüm, bölüm, sayfa ve sorguya göre ayrılır. Eski başarılı veriler hata halinde kullanılabilir. Manuel Yenile desteklenir. Uygulama kapalıyken periyodik kontrol garanti edilmez.
- Posterler gerçek kaynağın görselleri olmalıdır. Ekran tasarımı, kart boyutu, kumanda navigasyonu, favoriler ve oynatıcı seçimi Android tarafından yönetilir.
- Video çözümleme yalnız oynatma isteğinde yapılır. Katalog açılışında bütün video kaynaklarını çözmeyin, uzun döngüler ve sınırsız paralel istekler kullanmayın.

## 9. Paketleme, yayınlama ve genel testler

Yerel kontrol için depo kökünde:

```bash
python -m pip install -r requirements.txt
python build.py
python -m unittest -v test_plugins
```

GitHub Actions sırası: bağımlılıkları kur → `build.py` → genel testler → indeks ve SHA-256 doğrulaması → eski/kaldırılan paketleri temizle → `repo.tsv` ve `packages/` değişikliklerini commit/push et. İş akışı elle tetiklenir; depo yazma izni gerektirir. Başarısız testten sonra otomatik yayın adımı çalışmaz. Git geçmişindeki eski dosyalar silinmez.

`test_plugins.py` sağlayıcıdan bağımsızdır. Python sözdizimini, metadata ve fonksiyon imzalarını, etkin eklentilerin indekse uygunluğunu, paket içeriğini, SHA-256 ve tekrarlanabilir paketlemeyi kontrol eder. Eklentiyi import edip çalıştırmaz, siteye istek göndermez ve video oynatmaz. Yeni eklenti için genel test dosyasına özel fixture veya isim eklemek gerekmez. Siteye özgü ayrıştırma ve canlı oynatma doğrulaması ayrıca yapılmalıdır.

### İndeks biçimi

`repo.tsv` başlığı `ZEROIPTV-PYTHON-3` ve her satır 9 tab ayrımlı alandan oluşur:

```text
ID  VERSION  NAME  TYPE  BASE_URL  PREVIOUS_HOSTS  SECTIONS  PACKAGE_PATH  SHA256
```

Yukarıdaki satır açıklamadır; gerçek indeks dosyası tab karakterleriyle ayrılır. Eski domainler ve bölüm ID'leri virgülle ayrılır. Bölüm ID'leri `sonbolumler`, `diziler`, `filmler`, `animeler` olabilir. Paket yolu `packages/<id>-<version>.zip`, iç modül adı `zeroext_<id>_v<version>` olur. `build.py` alfabetik dosya sırasıyla paketler; kaynakları AST ile inceler. En fazla 100 etkin eklenti; paket başına 100 dosya, dosya başına 500.000 bayt, toplam açılmış boyut ve ZIP boyutu en fazla 2.000.000 bayt. İndeks veya ZIP dosyalarını elle düzenlemeyin.

## 10. Hata ayıklama ve güvenlik

Android Studio Logcat filtresi: `tag:ZeroExtensions`. HTTP durumu, süre, işlem adı ve sağlayıcı ID'sini kontrol edin. HTTP 200 tek başına video oynatılabildiğini göstermez. 401/403 durumunda yetkili erişim koşullarını inceleyin; kısıtlamayı aşmaya çalışmayın. Paylaşılan hata çıktılarında parola, cookie, token ve imzalı URL değerlerini gizleyin.

Yalnız erişim ve dağıtım hakkınız bulunan kaynakları kullanın. Eklenti paketi çalıştırılabilir Python kodudur; SHA-256 bütünlük kontrolüdür, dijital imza veya güvenlik sandbox'ı değildir. Depoya yazma yetkisini koruyun, güvenilmeyen kodu çalıştırmayın. SDK'ya Xtream hesap bilgileri verilmez; bu, kötü niyetli Python koduna karşı tam izolasyon anlamına gelmez.

## 11. Yeni eklenti hazırlama talimatı

Bir geliştiriciye veya kod üreten araca bu README ile birlikte sitenin mevcut Python/Kotlin kaynak kodunu ve gerçek HTML/JSON örneklerini verin. Aşağıdaki talimat tekrar kullanılabilir:

> ZeroIPTV SDK 3 sözleşmesine uygun, tek dosyalık `plugins/<id>.py` hazırla. Mevcut kaynak kodundaki doğrulanmış ayrıştırma mantığını koru. Yalnız desteklenen katalog fonksiyonlarını tanımla; `search`, `get_details` ve `resolve` zorunlu olsun. Kartlarda `kind`, `path`, `title`, `poster` ve biliniyorsa `year`, `season`, `number` alanlarını kullan. Tüm ağ çağrılarını `ctx` ile yap. Sayfalama, kaynak sırası, medya başlıkları ve altyazı sözleşmesini koru. Bilinmeyen API adresi, bölüm numarası veya oynatma yöntemi uydurma. Yeni eklentide VERSION=1, mevcut eklentide VERSION artır. Tam Python dosyasını ver. Başka eklentileri, Android/Xtream kaynaklarını, README'yi, genel testleri, build.py veya build.yml dosyalarını değiştirme. Doğrulanamayan noktaları ve test sınırlarını açıkça belirt.

**Temel kural:** Yeni bir site eklerken yalnızca ilgili Python dosyası değişir; ortak SDK ve yayınlama altyapısı sabit kalır.
