# Piyasa Rejimine Göre Ayrıntılı Analiz

Script: [src/regime_analysis.py](../src/regime_analysis.py). Belirsizlik, rejim içindeki haftalar yeniden örneklenerek hesaplandı (blok bootstrap, 1.000 örneklem, %95 güven aralığı).

## Sorular

1. Rejim tanımı değiştiğinde sonuçlar değişiyor mu?
2. Rejimler arasındaki farklar anlamlı mı, yoksa az sayıda haftadan mı kaynaklanıyor? Özellikle ana tanımda yalnızca 14 test haftası olan düşüş dönemi.

## Rejim tanımları

Hepsi hafta başından önceki günün kapanış fiyatıyla hesaplanır; geleceğe bakmaz.

| Tanım | Gösterge | Eşik |
|---|---|---|
| **LINK30_15** (ana tanım) | LINK 30 günlük getiri | ±%15 |
| LINK30_10 | LINK 30 günlük getiri | ±%10 |
| LINK30_20 | LINK 30 günlük getiri | ±%20 |
| LINK7_7 | LINK 7 günlük getiri | ±%7 |
| BTC30_10 | BTC 30 günlük getiri (piyasa geneli) | ±%10 |

## 1. Borsaya transfer oranı rejime göre (104 haftanın tamamı)

| Tanım | Düşüş (hafta / oran) | Yatay | Yükseliş | Yükseliş − düşüş | %95 GA |
|---|---|---|---|---:|---|
| **LINK30_15** | 18 / %0,95 | 48 / %1,38 | 38 / %2,09 | **+1,14 puan** | [0,73; 1,54] |
| LINK30_10 | 25 / %1,00 | 38 / %1,42 | 41 / %2,05 | +1,06 puan | [0,65; 1,42] |
| LINK30_20 | 13 / %1,06 | 65 / %1,40 | 26 / %2,23 | +1,17 puan | [0,68; 1,68] |
| LINK7_7 | 20 / %1,56 | 54 / %1,41 | 30 / %1,85 | +0,30 puan | [−0,14; +0,74] |
| BTC30_10 | 7 / %0,73 | 55 / %1,41 | 42 / %1,91 | +1,19 puan | [0,55; 1,69] |

**Sonuç: "Balinalar yükselişte borsaya daha çok gönderiyor" bulgusu sağlam.** 30 günlük bütün tanımlarda (LINK veya BTC, eşik %10, %15 ya da %20) yükseliş dönemindeki oran düşüş dönemininin yaklaşık iki katı ve fark anlamlı. Kısa vadeli (7 günlük) hareketlerde ise anlamlı bir fark yok. Etki, günlük dalgalanmalara değil orta vadeli yükselişlere bağlı; bu da kâr realizasyonu yorumuyla tutarlı.

## 2. Model başarısı rejime göre (78 örneklem dışı test haftası)

| Tanım | Rejim | Hafta | Pozitif | RF PR-AUC [%95 GA] | RF − kural [%95 GA] | Precision@50 |
|---|---|---:|---:|---|---|---:|
| **LINK30_15** | Düşüş | 14 | 137 | 0,276 [0,230; 0,353] | +0,096 [0,018; 0,179] | 0,123 |
| | Yatay | 31 | 446 | 0,379 [0,334; 0,423] | +0,088 [0,046; 0,128] | 0,165 |
| | Yükseliş | 33 | 746 | 0,310 [0,271; 0,351] | +0,087 [0,068; 0,108] | 0,214 |
| LINK30_10 | Düşüş | 19 | 195 | 0,329 [0,259; 0,402] | +0,084 [0,022; 0,145] | 0,132 |
| | Yatay | 25 | 383 | 0,366 [0,318; 0,412] | +0,096 [0,055; 0,139] | 0,170 |
| | Yükseliş | 34 | 751 | 0,312 [0,278; 0,353] | +0,087 [0,069; 0,110] | 0,211 |
| LINK30_20 | Düşüş | 10 | 111 | 0,262 [0,223; 0,341] | +0,059 [−0,016; +0,126] | 0,138 |
| | Yatay | 44 | 658 | 0,352 [0,310; 0,397] | +0,101 [0,074; 0,132] | 0,170 |
| | Yükseliş | 24 | 560 | 0,315 [0,274; 0,365] | +0,078 [0,054; 0,106] | 0,209 |
| LINK7_7 | Düşüş | 17 | 261 | 0,334 [0,280; 0,399] | +0,068 [0,015; 0,123] | 0,180 |
| | Yatay | 36 | 589 | 0,298 [0,251; 0,351] | +0,088 [0,066; 0,115] | 0,166 |
| | Yükseliş | 25 | 479 | 0,367 [0,329; 0,410] | +0,102 [0,069; 0,142] | 0,195 |
| BTC30_10 | Düşüş | 6 | 44 | 0,252 [0,209; 0,378] | +0,043 [−0,057; +0,180] | 0,073 |
| | Yatay | 40 | 612 | 0,335 [0,293; 0,381] | +0,100 [0,068; 0,129] | 0,167 |
| | Yükseliş | 32 | 673 | 0,330 [0,293; 0,373] | +0,082 [0,064; 0,104] | 0,212 |

**Sonuçlar:**

- **Rejimler arasında güvenilir bir başarı farkı yok.** Ana tanımda düşüş dönemi en zayıf görünüyordu (0,276), ama güven aralıkları diğer rejimlerle örtüşüyor ve tanım değişince sıralama değişiyor (7 günlük tanımda düşüş, yatay dönemden daha iyi). Önceki raporlardaki "en zayıf düşüşte" yorumu bu yüzden **bir eğilim bile değil; az sayıda haftanın yarattığı bir görüntü.**
- **Model, 15 rejim-tanım kombinasyonunun 13'ünde kuralı anlamlı biçimde geçiyor.** Fark sıfırı içeren iki durum, çok az haftalı düşüş dönemleri (LINK30_20: 10 hafta, BTC30_10: 6 hafta). Bunlar "model düşüşte işe yaramıyor" değil, "bu kadar az veriyle bir şey söylenemez" anlamına geliyor.
- **Precision@50 yükselişte daha yüksek** (~0,21'e karşı ~0,13). Ama bu büyük ölçüde temel oranın yükselişte daha yüksek olmasından kaynaklanıyor (bkz. 1. bölüm); PR-AUC'ta aynı fark yok.

## 3. Küçük örneklemin etkisi

Ana tanımda RF PR-AUC güven aralığının genişliği:

| Rejim | Test haftası | GA genişliği |
|---|---:|---:|
| Düşüş | 14 | 0,124 |
| Yatay | 31 | 0,089 |
| Yükseliş | 33 | 0,079 |

Düşüş dönemindeki belirsizlik, yükseliş döneminin ~1,6 katı. 2023–2024 ağırlıklı olarak yükseliş ve yatay bir dönem olduğu için, modelin uzun bir düşüş piyasasındaki davranışı bu veriyle güvenilir biçimde ölçülemiyor. Bu, rapora yazılması gereken bir sınırlama: daha uzun bir dönem (ör. 2022 ayı piyasası) eklenmeden düşüş rejimi hakkında sonuç çıkarılmamalı.

## Özet

| Soru | Cevap |
|---|---|
| Balinalar yükselişte borsaya daha çok mu gönderiyor? | **Evet**, 30 günlük bütün tanımlarda anlamlı (~2 kat). 7 günlük hareketlerde değil. |
| Model rejime göre farklı mı çalışıyor? | **Güvenilir bir fark yok.** Model her rejimde kuralı geçiyor; görünen farklar tanıma bağlı ve güven aralıkları örtüşüyor. |
| Düşüş dönemindeki az gözlem sonucu etkiliyor mu? | **Evet.** Güven aralığı ~1,6 kat daha geniş; 6–10 haftalık düşüş tanımlarında model–kural farkı bile ölçülemiyor. |
