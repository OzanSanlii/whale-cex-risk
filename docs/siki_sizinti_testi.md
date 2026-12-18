# Sıkı Sızıntı Testi: Zamana Bağlı Adres Sınıflandırması

Script: [src/strict_asof.py](../src/strict_asof.py) → `data/processed/predictions_strict.parquet` (kota kullanımı 0 GB, ~9 dakika)

## Neden

Ana akışta borsa cüzdanları, yatırma adresleri ve adres kategorileri **2022–2024'ün tamamındaki** davranışa ve sonradan (2026'da) yapılan Arkham kontrollerine dayanıyor. Örneğin bir adres Mart 2024'te yatırma adresi gibi davrandıysa, Temmuz 2023'teki tahminlerde de yatırma adresi kabul ediliyordu. Bu, modelin gördüğü özelliklere (borsa akışları) ve balina evrenine geleceğe ait bilgi sokabilir.

## Yöntem

Her test ayı M için sınıflandırma, **yalnızca M'den önce bilinebilecek** bilgiyle baştan yapıldı. Ana akışla **aynı fonksiyonlar** kullanıldı; tek fark girdinin M'de kesilmesi.

| Bileşen | Sıkı testte |
|---|---|
| Dune Spellbook etiketleri | Yalnızca eklenme tarihi M'den önce olanlar |
| Etherscan etiket arşivi | Yalnızca M ≥ Ekim 2023 ise (arşivin tarihi) |
| Elle doğrulamalar (Arkham, 2026) | Hiç kullanılmadı |
| Borsa iç cüzdanı çıkarımı, yatırma adresi tespiti | Yalnızca M'den önceki transferlerle |
| Balina evreni ve borsa akışı özellikleri | Bu "M'de bilinen" sınıflandırmayla |
| Hedef değişken | **Değişmedi.** Borsaya transferin en doğru tanımı (tüm dönem bilgisi) korundu. Sıkılaştırılan, modelin gördüğü şeyler; neyin "gerçek" olduğu değil. |

Sıkı test gerçekten çok daha az bilgiyle çalıştı:

| Test ayı | Bilinen etiket | Bilinen yatırma adresi |
|---|---:|---:|
| Temmuz 2023 | 632 | 43.180 |
| Aralık 2023 | 1.810 | 92.359 |
| Aralık 2024 | 2.970 | 203.064 |
| *Ana akış (tüm dönem)* | *5.545* | *227.277* |

## Sonuçlar

**1. Ham karşılaştırma yanıltıcı.** Sıkı testte RF PR-AUC'u 0,380 çıktı (ana akış 0,329). Ancak iki kurulumun test evreni farklı: her ay 37–104 adres sıkı testte balina sayılırken tam veride borsa cüzdanı, yatırma adresi ya da Chainlink rezervi olarak evren dışında. Bu 3.991 satırın pozitif oranı **%12,5** (genel %2,3); düzenli olarak borsaya gönderen, tahmini kolay hesaplar. Bu yüzden ham sayılar karşılaştırılamaz.

**2. Adil karşılaştırma: aynı balina-haftalar.** İki kurulumda ortak olan 74.009 satır (ana akışın %94,9'u, 1.282 pozitif, etiketler birebir aynı):

| Model | PR-AUC | Precision@50 |
|---|---:|---:|
| Ana akış RF | 0,326 | 0,175 |
| **Sıkı test RF** | **0,317** | **0,160** |
| Kural (ana akış) | 0,238 | 0,126 |
| Kural (sıkı test) | 0,198 | 0,106 |

Sıkı − ana akış RF farkı: **−0,009 [%95 GA: −0,031; +0,012]**, istatistiksel olarak anlamlı değil.

## Yorum

- **Geleceğe bakan sınıflandırmanın sonuçlara etkisi ihmal edilebilir düzeyde.** Model, her ay yalnızca o güne kadar bilinen bilgiyle çalıştığında da aynı balinalar üzerinde neredeyse aynı başarıyı gösteriyor. Raporlanan sonuçlar sızıntıdan kaynaklanmıyor.
- **Kural tabanlı yöntem daha çok etkileniyor** (0,238 → 0,198), çünkü tek dayanağı borsa akışı ve sıkı testte borsa adreslerinin bir kısmı henüz bilinmiyor. Model ise diğer davranışsal sinyallerle bu eksikliği büyük ölçüde telafi ediyor. Sıkı testte model ile kural arasındaki fark büyüyor (+0,125 [0,106; 0,145]).
- **Gerçek zamanlı bir sistem için önemli bir not:** Henüz tanınmamış borsa cüzdanları balina listesine girip yüksek risk alıyor. Gerçek kullanımda bunlar "doğru alarm" gibi görünür, ama aslında borsanın kendi iç hareketleridir. Borsa cüzdanı tespitinin düzenli olarak güncellenmesi bu yüzden canlı bir sistemin parçası olmalı.
