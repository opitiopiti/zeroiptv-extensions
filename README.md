# ZeroIPTV — Python SDK4

Python 3.11 · BeautifulSoup 4.13.4

## 1. Plugin yazımı

Dosya: `plugins/<id>.py`

TMDB katalog, poster, detay, sezon ve bölüm bilgilerini Android yönetir. Plugin yalnız seçilen film veya bölüm için doğrulanmış kaynakları bulur.

```python
ID = "ornek_site"
NAME = "Örnek Site"
VERSION = 1
TYPE = "series"  # series / movie / mixed
BASE_URL = "https://example.com"
PREVIOUS_HOSTS = ()
ENABLED = True
CHANNEL = "beta"

EPISODE_PATTERNS = (
    "/{slug}-{season}-sezon-{episode}-bolum/",
)


def find_sources(ctx, item):
    preferred = item.get("preferred_language")
    if preferred not in (None, "tr-sub", "tr-dub"):
        raise ValueError("Geçersiz dil")

    # Yetkili kaynaktan içerik ve dil eşleşmesini doğrula.
    matched = []
    return [s for s in matched
            if s["language"] in ("tr-sub", "tr-dub")
            and (preferred is None or s["language"] == preferred)][:100]


def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
```

`matched` gerçek sağlayıcıya göre doldurulur. `resolve_source` isteğe bağlıdır.

### Girdi alanları

- `tmdb_id`, `media_type` (`tv` / `movie`), `title`, `original_title`, `year`, `is_anime`
- `title_candidates`, `slug_candidates`, `candidate_paths`
- `season`, `episode`, `episode_title` (TV)
- `language` (katalog dili), `preferred_language` (yayın dili)

### Kaynak çıktısı

```python
{
    "name": "Örnek Kaynak",
    "extractor": "direct",
    "url": "https://example.com/authorized/master.m3u8",
    "language": "tr-sub",
    "key": "direct:tr-sub:main",
    "referer": "https://example.com/authorized/"
}
```

- Başlık, yıl, sezon ve bölüm eşleşmesini doğrula; TMDB ID'yi siteye zorlama.
- TV için `EPISODE_PATTERNS`, film için `MOVIE_PATTERNS` kullan; yalnız gerçek site yollarını tanımla. TV şablonunda `{slug}`, `{season}`, `{episode}`; filmde `{slug}` zorunludur. `{year}` isteğe bağlıdır.
- `candidate_paths` varsa kullan; yoksa sınırlı yerel fallback uygula.
- Tüm katalog veya sezonu tarama. Yalnız seçilen içeriği işle.
- Dil tercihini uygula; doğrulanmamış dil üretme. Her alternatif için sabit ve benzersiz `key` kullan.
- Kaynak yoksa `[]`, ağ/erişim hatasında açık istisna döndür.

## 2. Extractor yazımı

Dosya: `extractors/<id>.py`

```python
ID = "ornek"
VERSION = 1
ENABLED = True
CHANNEL = "beta"


def resolve(ctx, source):
    headers = {"Accept": "*/*"}
    if source.get("referer"):
        headers["Referer"] = source["referer"]

    response = ctx.get(
        source["url"], headers=headers, operation="extractor"
    )
    if not response.body.lstrip("\ufeff \r\n\t").startswith("#EXTM3U"):
        raise ValueError("Geçersiz HLS")

    return {
        "url": response.url,
        "mimeType": "application/x-mpegURL",
        "headers": headers,
        "manifestHeaders": headers,
        "subtitles": []
    }
```

Bu örnek doğrudan, yetkili HLS kaynağı içindir. Gerçek extractor yalnız doğrulanmış medya adreslerini döndürmelidir.

### Medya çıktısı

| Alan | Görevi |
|---|---|
| `url` | Oynatılabilir HTTPS adresi |
| `mimeType` | HLS: `application/x-mpegURL`, MP4: `video/mp4`, DASH: `application/dash+xml` |
| `headers` | Medya istek başlıkları |
| `manifestHeaders` | İlk manifest başlıkları |
| `sources` | Varsa kalite seçenekleri |
| `audio` | Varsa ayrı ses parçaları |
| `subtitles` | Harici altyazılar |
| `languages` | Dinamik yayın dili kategorileri |

### Dil yönetimi

- `tr-dub`: doğrulanmış Türkçe ses.
- `tr-sub`: doğrulanmış yabancı ses ve Türkçe altyazı.
- HLS `EXT-X-MEDIA` ve doğrulanmış altyazı metadata bilgilerini kullan.
- Yalnız gerçekten mevcut kategorileri döndür; bilinmeyen dili tahmin etme.

```python
# Her iki kategori doğrulanmışsa:
"languages": ["tr-sub", "tr-dub"]
```

Gerçek ses/altyazı dil kodları (`tr`, `en`, `und` vb.) kategori kodlarından ayrıdır. HLS içindeki ses ve altyazı gruplarını koru.

### Altyazı çıktısı

```python
"subtitles": [
    {
        "url": "https://example.com/authorized/tr.vtt",
        "language": "tr",
        "label": "Türkçe",
        "mimeType": "text/vtt"
    }
]
```

- VTT: `text/vtt`; SRT: `application/x-subrip`.
- Relatif adresleri doğru kaynak adresine göre tamamla.
- En fazla 50 doğrulanmış altyazı; yoksa `[]`.
- Altyazıyı indirme, değiştirme veya geciktirme. Gömülü izleri Media3'e bırak.

## 3. Ortak kod yazım kuralları

- Yalnız erişim hakkı bulunan kaynakları kullan.
- Normal `def` fonksiyonları kullan; import sırasında ağ isteği yapma.
- HTTP için yalnız `ctx.get()`, `ctx.post()`, `ctx.request()` kullan.
- Yeni çözümlemelerde doğrudan cihaz bağlantısını kullan; VPS, Worker, Proxy veya Redis bağımlılığı ekleme.
- HTTPS, TLS ve SDK erişim kontrollerini koru.
- Gerçek HTTP başlıklarını, URL sorgularını ve ses gruplarını koru.
- HTML hata sayfalarını medya olarak döndürme.
- Gereksiz istek, bağımlılık, yorum, tekrar ve sınırsız döngü ekleme.
- Kısa hata mesajları kullan; token ve hassas URL bilgilerini loglama.
- Video, ses ve altyazı indirme işlemlerini Android'e bırak.
- ID sabit kalmalı; kod değişiminde VERSION artırılmalı.
- Android çekirdeğine ve ilgisiz dosyalara dokunma.

Paketleme: `python build.py`. Mevcut indeks biçimlerini koru: `ZEROIPTV-PYTHON-3` ve `ZEROIPTV-EXTRACTORS-1`.
