# Whale CEX Risk

[English](README.md) · **Türkçe**

**Canlı panel:** [whale-cex-risk-ilp8fbuzqwaf2zq7loyz4p.streamlit.app](https://whale-cex-risk-ilp8fbuzqwaf2zq7loyz4p.streamlit.app)

Ham Ethereum transfer verisinden kurulan, sızıntıya karşı korumalı bir erken uyarı sistemi. Her hafta, en büyük 1.000 LINK sahibinden ("balina") hangilerinin token'larının büyük bir kısmını merkezi bir borsaya (CEX) göndermek üzere olduğunu sıralıyor.

> **Ana sonuç.** Her hafta en riskli 50 balinaya uyarı verildiğinde, uyarıların **%17,8**'i 7 gün içinde büyük bir borsa transferiyle sonuçlanıyor. Bu, **rastgele seçimin ~10 katı** ve kalıcılık kuralının (%13,2) anlamlı biçimde üzerinde. Model, son 30 günde borsaya hiç göndermemiş balinaların "beklenmedik" transferlerinin **%23**'ünü de yakalıyor; kural bunları hiç göremiyor. LINK gibi likit bir token'da bu akışlar ertesi günlerin fiyatını **öngörmüyor**; değer, akışın önceden izlenmesinde.

![Risk sıralaması paneli](docs/img/panel_risk.jpg)

## Neden önemli

Borsaya transfer, satış baskısının yaygın kabul gören bir öncü göstergesi. Problem yapı olarak müşteri kaybı (churn), dolandırıcılık ve kredi riski skorlamasıyla aynı: davranışsal olay verisinden kurulan varlık × hafta paneli, nadir pozitif sınıf (%1,6) ve geleceğe ait bilginin kesinlikle kullanılmaması. Proje, dağınık açık veri üzerinde SQL ile çekimden kalibre edilmiş modele ve etkileşimli panele kadar tüm akışı gösteriyor.

## Ana bulgular

1. **Davranış borsa transferlerini öngörüyor.** Kalibre Random Forest PR-AUC 0,329; kural 0,239 (farkın blok bootstrap %95 güven aralığı: +0,070 – +0,109). 18 test ayının hepsinde kuralı geçiyor.
2. **Model adresleri değil davranışı öğreniyor.** Eğitimde hiç görülmemiş balinalarda PR-AUC 0,347, kuralda 0,173.
3. **En belirleyici sinyaller** (SHAP): borsaya son gönderimin yakınlığı, yakın zamanlı borsadan çekim, aktivite düzeyi ve **cüzdan yaşı (yeni cüzdanlar daha riskli)**.
4. **Balinalar yükselişte borsaya daha çok gönderiyor.** LINK 30 günde yükseldiğinde haftalık transfer oranı, düştüğü dönemlerin yaklaşık iki katı; denenen bütün 30 günlük rejim tanımlarında (LINK veya BTC, ±%10/15/20) geçerli. Modelin başarısında ise rejimler arasında güvenilir bir fark yok ([rejim analizi](docs/rejim_analizi.md)).
5. **LINK'te öngörücü fiyat etkisi yok.** Chainlink rezervinin Binance'e yaptığı 54 transfer ve en büyük balina transfer günleri üzerine olay çalışması (ETH'ye göre anormal getiri), ertesi gün ve hafta için anlamlı bir etki bulmuyor.
6. **Sonuçlar geleceğe bakan etiketlerden gelmiyor.** Borsa ve yatırma adresi sınıflandırması her ay yalnızca o tarihe kadar bilinenle yeniden yapıldığında (sıkı test), aynı balina-haftalarda PR-AUC farkı −0,009 (%95 GA −0,031 – +0,012) ([sıkı test](docs/siki_sizinti_testi.md)).
7. **DEX satışları borsa transferlerinin yanında küçük.** Aynı işlemdeki akışlardan swap tespit eden tek aylık pilot (LINK çıkışı, stablecoin/ETH girişi), balinaların DEX satışlarını borsa transfer hacminin ~%3'ü olarak ölçüyor; çoğu stablecoin karşılığı ([DEX pilotu](docs/dex_pilotu.md)).

## Veri ve yöntem

| Adım | Ne | Ayrıntı |
|---|---|---|
| Çekim | Google BigQuery `crypto_ethereum` | 4,76 M LINK transferi (Ekim 2022 – Aralık 2024), 725 bin adresin açılış bakiyesi, 1,56 M stablecoin girişi. Her sorgu önce dry-run ile ölçüldü; toplam 513 GB, 1 TB'lık ücretsiz kotanın içinde. |
| Borsa etiketleri | Dune Spellbook + Etherscan + çıkarım | 5.545 borsa cüzdanı; davranıştan tespit edilen 246 bin kullanıcı yatırma adresi |
| Bakiyeler | DuckDB | Haftalık bakiyeler; toplam arz (tam 1.000.000.000 LINK) ve negatif olmama ile doğrulandı |
| Hedef | Balina × hafta | 7 gün içinde bakiyenin ≥%20'si ve ≥100 bin $ borsaya giderse 1 (104.000 satırda 1.630 pozitif) |
| Özellikler | 19 adet, tamamı gözlem anından önce | Hareketsizlik, borsa giriş/çıkışları, işlem hızı, karşı taraflar, stablecoin girişi, cüzdan yaşı, piyasa rejimi |
| Validasyon | Walk-forward, 18 test ayı | Genişleyen pencere, eğitim ile test arasında 1 haftalık boşluk, rastgele bölme yok |
| Modeller | Kural, Logistic Regression, Random Forest, LightGBM | Isotonic kalibrasyon; hiperparametreler yalnızca iç doğrulama penceresinde ayarlandı |

## Sonuçlar (78.000 örneklem dışı tahmin)

| Model | PR-AUC | Precision@50 | Recall@50 | Beklenmedik transferler |
|---|---:|---:|---:|---:|
| Rastgele | 0,017 | %1,7 | – | – |
| Kural: son 30 günde borsaya göndermiş | 0,239 | %13,2 | %43,5 | %0,1 |
| Logistic Regression | 0,308 | %16,4 | %53,0 | %18,1 |
| **Random Forest (kalibre)** | **0,329** | **%17,8** | **%56,7** | **%23,2** |
| LightGBM (ayarlı) | 0,319 | %17,8 | %56,9 | %26,6 |

Test aylarına bakılmadan yapılan hiperparametre ayarı, önceden belirlenen Random Forest parametrelerini geçemedi; farklar anlamlı değil. Kalibrasyon tutuyor: model %30 dediğinde gerçekleşen oran %34.

![Cüzdan bazında açıklama](docs/img/panel_shap.jpg)

## Bulunan ve çözülen veri problemleri

| Problem | Etkisi | Çözüm |
|---|---|---|
| Kullanıcı yatırma adresleri açık etiket listelerinde yok | Borsaya giden hacmin %77'si bunlardan geçiyor | Dune yönteminden uyarlanan davranışsal tespit; Arkham'da 6/6 doğrulandı |
| Borsa sıcak/soğuk cüzdanları etiketlerde eksik | Coinbase'in iç transferi balinanın borsaya transferi gibi görünüyordu; Upbit yatırmaları görünmezdi | Yatırma örüntüleri ve doğrudan borsa akışlarından iç cüzdan çıkarımı, kontrat durumuyla filtrelendi |
| Etiketsiz kontratlar (MEV/arbitraj botları dahil) balina gibi görünüyor | Satırların %18'i ama pozitiflerin %30'u | Kendi kodu olan kontratlar (botlar, protokoller) fonksiyon imzalarıyla çıkarıldı; proxy cüzdanlar (Safe) tutulup işaretlendi |
| Chainlink rezerv cüzdanları | 54 düzenli transferle Binance'e 111 M LINK | Modelden çıkarıldı, fiyat etkisinde ayrı vaka olarak incelendi |

## Sınırlamalar

Tek token (LINK) ve tek dönem (2023–2024); düşüş piyasası haftaları az. Model **satışı değil, borsaya transfer riskini** tahmin ediyor: borsaya transfer her zaman satış değil, DEX satışları hedefin dışında (yalnızca tek aylık pilotta borsa hacminin ~%3'ü olarak ölçüldü). Borsa cüzdanı ve yatırma adresi tespiti sezgisel; küçük bir elle kontrol örneklemiyle doğrulandı. Ayrıntılar: [docs/model_sonuclari.md](docs/model_sonuclari.md).

## Repo yapısı

```
sql/        BigQuery sorguları (her biri maliyetini belgeliyor)
src/        akış adımları, modelleme ve analiz (run_pipeline.py hepsini sırayla çalıştırır)
tests/      veri kalitesi testleri (pytest)
app/        Streamlit paneli ve küçük veri özeti
docs/       bulgular, model sonuçları, fiyat etkisi
reference/  kaynağı ve tarihiyle elle doğrulanan adresler
```

## Nasıl çalıştırılır

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Panel, repodaki `app/data/` özetiyle çalışır; BigQuery gerekmez:

```bash
streamlit run app/streamlit_app.py
```

Her şeyi ham veriden yeniden üretmek için Google Cloud'a giriş yapın (`gcloud auth application-default login`), `GCP_PROJECT` değişkenini ayarlayın ve:

```bash
python src/run_pipeline.py --list
python src/run_pipeline.py --allow-bigquery
python -m pytest tests
```

BigQuery adımları, `--allow-bigquery` verilmedikçe ve çıktıları eksik olmadıkça asla yeniden çalışmaz (baştan üretim ana akış için ~513 GB, tek aylık DEX pilotu için ~42 GB tarar).

*Hacettepe Üniversitesi Veri ve Bilgi Mühendisliği tezsiz yüksek lisans dönem projesi. Yatırım tavsiyesi değildir.*
