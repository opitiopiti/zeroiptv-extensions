# ZeroIPTV V30 — Python SDK 3 + merkezi extractor

Bu depo Android V30 için site kataloglarını ve video çözücülerini ayrı paketler halinde yayınlar. SDK 3'ün `repo.tsv` şeması ve eski `resolve(ctx, path)` korunur; V29 istemcisi eski çözümleyiciyi kullanabilir. Yalnız erişim yetkiniz olan içeriklerle kullanın.

## Dosyalar

- `plugins/`: dizibox, aniarsiv, jetfilmizle (tek dosya/site; katalog ve kaynak keşfi).
- `extractors/`: dbx, direct, playerx, tau, videopark, vidmoly, streamwish, jwplayer (ortak açık kaynak ayrıştırıcı).
- `common/`: SDK 3 ortak yardımcıları.
- `repo.tsv`: site paketleri; `extractors.tsv`: bağımsız extractor paketleri.
- `packages/`: build.py çıktıları; GitHub Actions otomatik üretir ve test eder.
- `SDK3.md`: katalog, arama, detay, HTTP ve medya dönüş biçimlerinin önceki ayrıntılı sözleşmesi.

## Yeni V30 sözleşmesi

Site eklentisi katalog fonksiyonları ve legacy `resolve(ctx, path)` yanında `get_sources(ctx, path)` tanımlar. Ağ isteği yalnız site/metadata içindir; bütün embed'leri çözümlemeyin. Örnek (temsili):

```python
def get_sources(ctx, path):
    return [dict(name="Örnek (ALTYAZI)", extractor="direct", url="https://example.com/a.m3u8", language="sub", key="direct:sub", referer="https://example.com/")]

def resolve_source(ctx, source):
    return ctx.extract(source["extractor"], source)
```

`name` görüntülenen metindir. `language` sub/dub/local/unknown gibi sabit değerdir. `key` bölümden bağımsız sağlayıcı/dil/varsa açık varyant kimliğidir. Android sezon indirmede extractor + language + key ile **tam ve tekil** eşleşme yapar. Kaynak yoksa otomatik başka sağlayıcıya geçmez. Aynı key'i farklı alternatifler için kullanmayın. `url`, referer ve diğer çözümleme alanları kaynak payload'ına eklenebilir. `resolve_source` verilmezse Android runtime doğrudan `ctx.extract` çağırır. Siteye özel aracı iframe/POST çözümü `resolve_source` içinde kalabilir.

Extractor modülü `ID`, `VERSION`, `ENABLED` ve `resolve(ctx, source)` içermelidir. `ctx.get`, `ctx.post`, `ctx.request` kullanın; sonucu `url`, `mimeType`, `headers`, `manifestHeaders`, `subtitles` alanlarıyla döndürün. Android kaynak adlarını sabit listelemez. Yeni extractor eklemek için kendi `.py` dosyasını oluşturun; bir site onu çağırıyorsa APK değişmeden kullanılabilir. Yeni Python bağımlılığı eklemeyin; BeautifulSoup ve Python standart kütüphanesi kullanın.

## Yayınlama

```bash
python -m pip install -r requirements.txt
python build.py
python -m unittest -v test_plugins test_extractors
```

Her değişen dosyanın VERSION değerini artırın. `common` değişiminde onu içeren tüm plugin paketleri için VERSION artırılır. `repo.tsv` ve `extractors.tsv` elle değiştirilmez. Tüm dosyaları GitHub ana dizinine yükleyin, Actions > ZeroIPTV Eklentilerini Paketle > Run workflow çalıştırın. İndeks ve ZIP'ler birlikte commit edilir. Android seçilen extractor'ı gerektiğinde indirir, SHA-256 kontrol eder; indeks 30 dakika aralıkla kullanım sırasında yenilenir. İndeksin kendisi güvenilen GitHub deposundan HTTPS ile alınır; SHA dijital imza değildir.



