# DEX Satışları: Tek Aylık Pilot (Mart 2024)

Script: [src/dex_pilot.py](../src/dex_pilot.py). Sorgular: [06](../sql/06_whale_link_outflows.sql), [07](../sql/07_whale_value_inflows.sql), [08](../sql/08_whale_eth_inflows.sql). Faturalanan: 42,3 GB.

## Soru

Hedef değişken yalnızca **borsaya (CEX) transferi** ölçüyor. Balinalar LINK'i merkezi borsaya göndermeden Uniswap gibi merkeziyetsiz borsalarda (DEX) da satabilir. Bu satışlar ne kadar büyük; projeye eklenmeli mi?

## Swap tanımı

Bir cüzdanın DEX router'ına LINK göndermesi tek başına satış sayılmadı. **Aynı işlem içinde** iki koşul birlikte arandı:

1. Balinadan LINK çıkışı,
2. **Aynı balinaya** değerli bir varlık girişi: WETH, USDC, USDT, DAI, WBTC ya da yerel ETH (router'ın WETH'i ETH'ye çevirip iç transferle gönderdiği durum, `traces` tablosundan).

Bu tanım Uniswap, 1inch, CowSwap gibi bütün DEX ve aggregator'ları tek kuralla yakalar. Likidite eklemede gelen LP token'ları, köprü transferleri ve karşılıksız gönderimler kendiliğinden dışarıda kalır.

## Sonuçlar (balina evrenindeki 3.750 adres)

| Balinaların LINK çıkışı | İşlem | Hacim |
|---|---:|---:|
| Borsaya transfer | 2.370 | 26,1 M LINK |
| **DEX swap** | 143 | **0,75 M LINK** |
| Diğer (cüzdanlar arası, köprü, likidite, staking vb.) | 1.673 | 38,1 M LINK |

| Swap'ta alınan varlık | İşlem | Hacim payı |
|---|---:|---:|
| USDC | 46 | %52,2 |
| USDT | 21 | %31,3 |
| ETH (yerel) | 70 | %15,2 |
| DAI | 3 | %0,7 |
| WETH | 3 | %0,6 |

Büyük swap'lar (≥10.000 LINK, ~180 bin $): **21**, bunlardan yalnızca **1'i ETH** karşılığı.

En büyük swap'lar fiyatla tutarlı: ör. 47.882 LINK → 984.336 USDT (LINK başına ~20,6 $; Mart 2024 fiyat aralığında).

## Sonuçlar ve karar

- **Balinaların DEX satışları, borsaya transferin yanında küçük:** hacmin **~%3'ü** (0,75 M'ye karşı 26,1 M LINK). CEX odaklı hedef değişken, satış baskısının büyük kısmını kapsıyor.
- **Büyük DEX satışları stablecoin karşılığı yapılıyor.** Yerel ETH, swap hacminin %15'ini ama büyük swap'ların yalnızca %5'ini oluşturuyor. 606 GB'lık `traces` çekimi bu yüzden gereksiz bulundu.
- **Karar:** DEX satışları ayrı bir hedef olarak modellenmedi (5. geliştirme maddesi uygulanmadı). DEX pozitifleri çok seyrek olacağı için ayrı bir model anlamlı olmazdı. Birleşik "CEX veya DEX" hedefi ise etiketleri yalnızca biraz değiştirirdi.

## Sınırlamalar

- **Tek ay.** Oran, farklı piyasa dönemlerinde değişebilir. Tüm dönem için ölçüm (~394 GB) yapılmadı.
- **Alıcı farklıysa kaçar.** Satışın karşılığı başka bir adrese gönderiliyorsa (ör. farklı bir alıcı belirlenmişse) swap tespit edilemez.
- **"Diğer" çıkışlar büyük** (38 M LINK): cüzdanlar arası aktarım, staking, köprü, OTC. Bunların bir kısmı dolaylı satış olabilir (ör. başka bir cüzdana aktarıp oradan satmak); bu proje kapsamında izlenmedi.
