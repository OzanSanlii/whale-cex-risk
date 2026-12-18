# Model Sonuçları (Walk-Forward Validasyon)

> **Terim notu.** Modelin çıktısı bir **borsaya (CEX) transfer riski**dir, satış tahmini değildir. Borsaya gönderilen token her zaman satılmaz (teminat, saklama, başka bir hesaba aktarım olabilir) ve DEX'te yapılan satışlar bu hedefe girmez. Bu belgede "pozitif", "transfer" ve "beklenmedik transfer" ifadeleri yalnızca borsaya büyük transferi anlatır.

Script: [src/train_evaluate.py](../src/train_evaluate.py) → `data/processed/predictions.parquet`

## Kurulum

- **Veri:** 104.000 balina-hafta, 19 özellik ([ozellikler.md](ozellikler.md)), pozitif oranı %1,57.
- **Walk-forward:** İlk test ayı Temmuz 2023; Aralık 2024'e kadar 18 test ayı. Her test ayı için model, etiket penceresi test başlangıcından en az 1 hafta önce biten **tüm** geçmiş haftalarla yeniden eğitildi (genişleyen pencere). Rastgele bölme yapılmadı.
- **Örneklem dışı değerlendirme:** 78.000 balina-hafta (78 hafta), pozitif oranı %1,70.

| Model | Açıklama |
|---|---|
| `rule` | Kural tabanlı baseline: skor = son 30 günde borsaya gönderilen LINK / bakiye |
| `logreg` | Logistic Regression, `class_weight='balanced'`, medyan doldurma + eksiklik göstergesi, işaretli log1p, standartlaştırma |
| `rf` | Random Forest (300 ağaç, `min_samples_leaf=20`, `class_weight='balanced'`), isotonic kalibrasyon |

## Sonuçlar

| Model | PR-AUC | Precision@50 | Recall@50 | Beklenmedik Recall@50 | Brier |
|---|---:|---:|---:|---:|---:|
| Rastgele tahmin (referans) | 0,017 | 0,017 | — | — | — |
| `rule` | 0,239 | 0,132 | 0,435 | 0,001 | — |
| `logreg` | 0,308 | 0,164 | 0,530 | 0,181 | 0,175 |
| **`rf`** | **0,329** | **0,178** | **0,567** | **0,232** | **0,013** |

*Precision@50 ve Recall@50 haftalık hesaplanıp ortalandı. "Beklenmedik" pozitifler: son 30 günde borsaya hiç göndermemiş balinaların pozitifleri.*

**Ölçülebilir sonuç:** Her hafta en riskli 50 balina için uyarı verildiğinde, uyarıların **%17,8'i** 7 gün içinde gerçekten borsaya büyük transferle sonuçlanıyor. Kural tabanlı yöntemde bu oran %13,2, rastgele seçimde %1,7 (~10 kat iyileşme). Bu 50 uyarı, haftanın pozitiflerinin **%57'sini** yakalıyor.

**Modelin asıl katkısı beklenmedik transferlerde.** Kural tabanlı yöntem, yakın zamanda borsaya göndermemiş balinaların transferlerini tanımı gereği hiç yakalayamıyor (%0,1). Random Forest bu pozitiflerin **%23'ünü** ilk 50'ye sokuyor. Proje önerisindeki 1. araştırma sorusunun cevabı: davranış metrikleri, basit kalıcılık kuralının ötesinde anlamlı bir öngörü sağlıyor.

## Piyasa rejimine göre (PR-AUC)

Rejim, LINK'in 30 günlük getirisine göre: düşüş < −%15, yükseliş > +%15, arası yatay.

| Rejim | Hafta | Pozitif | `rule` | `logreg` | `rf` |
|---|---:|---:|---:|---:|---:|
| Düşüş | 14 | 137 | 0,180 | 0,265 | 0,276 |
| Yatay | 31 | 446 | 0,291 | 0,355 | 0,379 |
| Yükseliş | 33 | 746 | 0,223 | 0,291 | 0,310 |

Model her rejimde kural tabanlı yöntemi geçiyor. Ana tanımda en iyi sonuç yatay piyasada, en zayıf sonuç düşüşte görünüyor; ancak [ayrıntılı rejim analizi](rejim_analizi.md) bu farkın güvenilir olmadığını gösterdi: güven aralıkları örtüşüyor ve rejim tanımı değişince sıralama değişiyor. Düşüş döneminde yalnızca 14 test haftası olduğu için belirsizlik ~1,6 kat daha geniş.

## Kalibrasyon (`rf`)

| Tahmin dilimi | Gözlem | Ortalama tahmin | Gerçekleşen oran |
|---|---:|---:|---:|
| 0 – %1 | 62.882 | %0,6 | %0,7 |
| %1 – %2 | 10.374 | %1,3 | %1,7 |
| %2 – %5 | 2.377 | %3,2 | %4,0 |
| %5 – %10 | 666 | %6,9 | %11,0 |
| %10 – %20 | 837 | %14,6 | %17,0 |
| %20 – %50 | 578 | %30,8 | %33,9 |
| %50 – %100 | 286 | %79,2 | %75,2 |

Kalibre edilmiş Random Forest'ın olasılıkları gerçekleşen oranlara yakın; orta dilimlerde riski hafifçe olduğundan düşük gösteriyor. Logistic Regression'ın Brier skoru (0,175) yüksek, çünkü `class_weight='balanced'` olasılıkları yukarı kaydırıyor ve kalibrasyon uygulanmadı. Bu model yalnızca sıralama için karşılaştırıldı.

## Sınırlamalar ve sonraki adımlar

- Proxy kontratlar (`is_proxy`) ve fon/OTC hesapları için ayrı performans raporu.
- Chainlink rezervinin Binance transferleri, fiyat etkisi analizinde ayrı vaka olarak incelenecek.

## İstatistiksel anlamlılık (haftalara göre blok bootstrap)

Script: [src/bootstrap_ci.py](../src/bootstrap_ci.py). Aynı haftadaki balinalar aynı piyasa koşulunu paylaştığı için satırlar değil haftalar yerine koyarak örneklendi (1.000 örneklem, 78 hafta).

| Metrik | `rule` | `logreg` | `rf` | `rf − rule` | `rf − logreg` |
|---|---|---|---|---|---|
| PR-AUC | 0,240 [0,213; 0,272] | 0,309 [0,278; 0,341] | 0,330 [0,301; 0,361] | **+0,090 [0,070; 0,109]** | +0,021 [0,003; 0,036] |
| Precision@50 | 0,132 [0,116; 0,149] | 0,164 [0,145; 0,184] | 0,178 [0,157; 0,201] | **+0,046 [0,033; 0,059]** | +0,014 [0,005; 0,022] |

*Ortalama [%95 güven aralığı].* Random Forest'ın kural tabanlı yönteme üstünlüğü her iki metrikte de anlamlı; 1.000 örneklemin hiçbirinde fark sıfıra inmedi. Logistic Regression'a üstünlüğü küçük ama anlamlı (PR-AUC'da örneklemlerin %0,9'unda fark ≤ 0).

## SHAP: özellik önemi (2. araştırma sorusu)

Script: [src/shap_analysis.py](../src/shap_analysis.py) → `data/processed/shap_2024_12.parquet`. Random Forest, Aralık 2024 testindeki eğitim kümesiyle eğitildi; o ayın 4.000 örneklem dışı balina-haftası (133 pozitif) açıklandı.

| Sıra | Özellik | Pay | Yön* | Yorum |
|---:|---|---:|---:|---|
| 1 | `days_since_cex_send` | %21,2 | − | Borsaya yakın zamanda gönderen tekrar gönderiyor |
| 2 | `cex_out_30d_ratio` | %12,2 | + | Son 30 günde bakiyeye oranla borsaya gönderilen miktar |
| 3 | `address_age_days` | %10,8 | − | **Yeni cüzdanlar daha riskli** |
| 4 | `cex_in_30d_ratio` | %8,5 | + | Borsadan çekim yapanlar borsaya geri gönderiyor |
| 5 | `counterparties_30d` | %6,9 | + | Çok sayıda adresle işlem yapan aktif hesaplar |
| 6 | `dormancy_days` | %5,8 | − | Uzun süre hareketsiz kalanlar düşük riskli |
| 7 | `is_proxy` | %5,1 | + | Proxy kontratlar (Safe vb.) daha riskli |
| 8 | `bal_chg_4w` | %4,5 | + | |
| 9 | `tx_z` | %4,1 | − | |
| 10 | `rank` | %3,7 | − | |
| 11 | `ret_30d` | %3,3 | + | **Yükselen piyasada risk artıyor** |
| … | `stable_in_30d_ratio` | %1,7 | + | Tek başına güçlü sinyal, ama aktivite özellikleriyle örtüşüyor |

*Yön: özellik değeri ile SHAP katkısı arasındaki sıra korelasyonunun işareti (+: değer arttıkça risk artar).*

**Yorum.** Model ağırlıklı olarak borsa ile yakın zamanlı etkileşime (gönderim ve çekim) ve genel aktivite düzeyine dayanıyor. Bunun yanında iki bağımsız sinyal öne çıkıyor: **yeni cüzdanlar** ve **yükselen piyasa**. `tx_z`'nin yönünün negatif çıkması, tek değişkenli analizdeki ani işlem artışı sinyalinin diğer aktivite özellikleri hesaba katıldıktan sonra zayıfladığını gösteriyor.

## Güvenilirlik ve aşırı öğrenme (overfitting) kontrolü

**1. Eğitim ve test başarısı arasındaki fark** (kalibrasyonsuz Random Forest, PR-AUC):

| Test ayı | Eğitim | Test |
|---|---:|---:|
| 2023-10 | 0,666 | 0,320 |
| 2024-04 | 0,694 | 0,373 |
| 2024-10 | 0,698 | 0,405 |

Model eğitim verisine testtekinden belirgin biçimde daha iyi uyuyor; yani bir miktar aşırı öğrenme var. Random Forest'ta bu beklenen bir durum (ağaçlar eğitim örneklerini görür). Raporlanan bütün metrikler ise **yalnızca test (örneklem dışı) tahminlerinden** hesaplandığı için bu farktan etkilenmiyor. Fark, daha güçlü düzenlileştirme veya hiperparametre ayarıyla iyileştirme payı olduğunu gösteriyor.

**2. Aylara göre istikrar:** Random Forest, 18 test ayının **18'inde** kural tabanlı yöntemi geçti. Aylık PR-AUC 0,27 ile 0,50 arasında. Zamanla bozulma yok: ilk 9 ayın ortalaması 0,357, son 9 ayın ortalaması 0,349.

**3. Model adresleri mi ezberliyor, davranışı mı öğreniyor?** Örneklem dışı tahminler, adresin test ayından önceki eğitim verisindeki durumuna göre ayrıldı:

| Grup | Gözlem | Pozitif oranı | PR-AUC (kural) | PR-AUC (RF) |
|---|---:|---:|---:|---:|
| Eğitimde hiç görülmemiş balinalar | 7.558 | %4,72 | 0,173 | **0,347** |
| Eğitimde görülmüş, geçmişte borsaya göndermiş | 4.308 | %10,61 | 0,543 | 0,604 |
| Eğitimde görülmüş, geçmişte hiç göndermemiş | 66.134 | %0,78 | 0,052 | 0,065 |

Model, **eğitimde hiç görmediği balinalarda** da kuralın iki katı başarı gösteriyor (0,347'ye karşı 0,173; temel oranın ~7 katı). Bu, başarının belirli adresleri tanımaktan değil, davranış kalıplarından geldiğini gösteriyor. En zor grup, geçmişte hiç göndermemiş tanıdık balinalar: model temel oranın ~8 katına ulaşıyor ama mutlak başarı düşük.

**4. Kalan riskler:**

- **Model seçimi:** Üç model aynı test dönemi üzerinde karşılaştırıldı ve en iyisi raporlandı. Hiperparametreler önceden sabitlendi, test sonuçlarına göre ayarlanmadı; bu yüzden seçim yanlılığı küçük.
- **Sonradan bilinen bilgiyle etiketleme:** Yatırma adresi, borsa iç cüzdanı ve kontrat sınıflandırmaları 2022–2024'ün tamamındaki davranışa ve 2026'daki Arkham etiketlerine dayanıyor. Hedef değişken için bu kabul edilebilir (gerçeğin en iyi tanımı). Ancak borsa akışı özellikleri ve balina evreni de bu sınıflandırmayı kullandığı için küçük bir geleceğe bakma etkisi olabilir. Sıkı bir test için sınıflandırmanın her ay yalnızca o aya kadarki veriyle yeniden yapılması gerekir.
- **Tek token ve tek dönem:** Sonuçlar LINK ve 2023–2024 piyasasına ait.

## Hiperparametre ayarı

Script: [src/tune_evaluate.py](../src/tune_evaluate.py) → `data/processed/predictions_tuned.parquet`, `tuning_choices.csv`

**Yöntem (teste bakmadan seçim):** Her test ayı için eğitim penceresinin son 8 haftası iç doğrulama kümesi olarak ayrıldı (araya 1 haftalık boşlukla). Parametre ızgarası iç eğitimde eğitilip iç doğrulamada PR-AUC ile karşılaştırıldı. Seçilen parametrelerle model tüm eğitim penceresinde yeniden eğitildi (RF ve LightGBM isotonic kalibrasyonla). Test ayı seçimde hiç kullanılmadı.

| Model | Izgara |
|---|---|
| Logistic Regression | C ∈ {0,01; 0,1; 1} |
| Random Forest | min_samples_leaf ∈ {5, 20, 50, 100} × max_features ∈ {sqrt, 0,5} |
| LightGBM | num_leaves ∈ {15, 31, 63} × min_child_samples ∈ {20, 100} (300 ağaç, öğrenme oranı 0,05) |

**Sonuçlar (78.000 örneklem dışı tahmin):**

| Model | PR-AUC | Precision@50 | Recall@50 | Beklenmedik Recall@50 |
|---|---:|---:|---:|---:|
| Kural tabanlı | 0,239 | 0,132 | 0,435 | 0,001 |
| **Random Forest (varsayılan)** | **0,329** | **0,178** | 0,567 | 0,232 |
| Random Forest (ayarlı) | 0,321 | 0,174 | 0,558 | 0,219 |
| LightGBM (ayarlı) | 0,319 | 0,178 | 0,569 | 0,266 |
| Logistic Regression (ayarlı) | 0,309 | 0,165 | 0,533 | 0,185 |

**Varsayılan Random Forest'a göre fark** (haftalara göre blok bootstrap, 1.000 örneklem, ortalama [%95 GA]):

| Model | PR-AUC farkı | Precision@50 farkı |
|---|---|---|
| Random Forest (ayarlı) | −0,008 [−0,018; +0,001] | −0,004 [−0,009; +0,001] |
| LightGBM (ayarlı) | −0,010 [−0,026; +0,009] | 0,000 [−0,006; +0,006] |
| Logistic Regression (ayarlı) | −0,019 [−0,035; −0,003] | −0,013 [−0,021; −0,004] |

**Yorum:**

- **Ayar başarıyı artırmadı.** Ayarlı Random Forest ve LightGBM, varsayılan Random Forest'tan istatistiksel olarak ayırt edilemiyor (güven aralıkları sıfırı içeriyor). Logistic Regression anlamlı biçimde geride kalıyor.
- **Seçilen parametreler aydan aya değişiyor** (ör. Random Forest'ta 5 farklı kombinasyon seçildi). 8 haftalık iç doğrulama kümesinde ~100 pozitif var; kombinasyonlar arasındaki farklar bu gürültünün içinde kalıyor.
- **Seçimden kaynaklanan iyimserlik:** Seçilen parametrelerin iç doğrulama PR-AUC'u (RF 0,370, LightGBM 0,364) test sonuçlarından yüksek. Bu, aynı kümede seçim yapıp ölçmenin yarattığı beklenen iyimserlik ve test ayının seçimde kullanılmamasının neden önemli olduğunu gösteriyor.
- **Önceden sabitlenen varsayılan parametreler** (`min_samples_leaf=20`, `max_features="sqrt"`) zaten ızgaranın iyi bölgesinde. Bu, önceki sonuçların şanslı bir parametre seçiminden kaynaklanmadığını da doğruluyor.
- LightGBM beklenmedik transferlerde daha yüksek bir oran yakaladı (%26,6'ya karşı %23,2), ama genel metriklerde fark yok.

**Karar:** Son model **varsayılan Random Forest** olarak kalıyor. Daha basit, eşit derecede iyi ve parametreleri test sonuçlarından bağımsız olarak önceden belirlendi.
